"""Loopback-only dashboard. All changes go through agentctl."""
import runpy
import hashlib
import json
import mimetypes
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = Path(__file__).resolve().parent
LIMIT = 512 * 1024


def revision(task):
    return hashlib.sha256(json.dumps(task, sort_keys=True).encode()).hexdigest()


def checked_file(root, path):
    if not isinstance(path, str) or not path or path.startswith("/") or ".." in Path(path).parts:
        raise ValueError("无效路径")
    target = root / path
    if target.resolve() != target or not target.is_file():
        raise ValueError("文件不存在或路径为符号链接")
    return target


def artifact(root, task, index, item):
    if type(index) != int or not 0 <= index < len(task["runs"]):
        raise ValueError("无此轮次")
    run = task["runs"][index]
    if item is None:
        if not re.fullmatch(r"runs/"+re.escape(task["id"])+r"/[a-z0-9-]+",run["path"]):
            raise ValueError("无效记录")
        path = checked_file(root, ".agentctl/"+run["path"]+"/result.md")
    else:
        files = run.get("metrics",{}).get("files",[])
        if type(item) != int or not 0 <= item < len(files):
            raise ValueError("无此交付物")
        name = files[item]
        if any(p.startswith(".") for p in Path(name).parts) or re.search(
                r"secret|credential|password|token|\.key$|\.pem$", name, re.I):
            raise ValueError("不支持查看敏感文件")
        path = checked_file(root, name)
    with path.open("rb") as f:
        buf = f.read(LIMIT+1)
    if b"\0" in buf or path.suffix.lower() in (".pdf",".png",".jpg",".jpeg",".webp",".zip"):
        return {"text":"二进制文件，请在项目目录中打开。"}
    return {"text": buf[:LIMIT].decode("utf8","replace") + ("\n（仅显示前 512 KiB）" if len(buf)>LIMIT else "")}


def command(root, argv, data=None, expected=None):
    env = dict(os.environ)
    if expected:
        env["AGENTCTL_EXPECT"] = expected
    p = subprocess.run([sys.executable,"-I",str(HERE/"agentctl"), *argv],cwd=root,
                       text=True,input=data or "",capture_output=True,env=env)
    if p.returncode and not p.stdout.strip():
        raise ValueError(p.stderr.strip()[-500:] or "操作未完成")
    return p.stdout.strip()


def handle(root, queue, snapshot, body):
    action = body.get("action")
    if action in ('prepareBatch','returnBatch'):
        return json.loads(command(root,['doubao-batch'],json.dumps(body,ensure_ascii=False)))
    if action=='resourcePolicy':
        return runpy.run_path(str(HERE/'runner/economy.py'))['config'](body)
    if action in ("quotaList","quotaSave"):
        ctl=runpy.run_path(str(HERE/"agentctl"))
        return runpy.run_path(str(HERE/"runner/balances.py"))["read"](body,ctl["save"])
    if action in ("plan","route"):
        goal = body.get("goal")
        if not isinstance(goal,str) or len(goal)>6000 or not goal.strip():
            raise ValueError("请填写具体目标")
        mode = body.get("planner","auto")
        if mode not in ("auto","dsh","codex","dual"):
            raise ValueError("规划模式无效")
        return json.loads(command(root, ["plan","--interactive","--planner",mode,"--preview" if action=="route" else "--report","-"],goal))
    if action == "enqueue":
        return json.loads(command(root, ["enqueue"],json.dumps(body.get("rows"))))
    with queue() as tasks:
        if action == "state":
            plans = {t["plan"] for t in tasks.values() if t.get("plan")}
            items=runpy.run_path(str(HERE/"runner/delivery.py"))["requirements"](root/".agentctl") if (root/".agentctl/delivery.json").exists() else {}
            gaps=runpy.run_path(str(HERE/'runner/partial.py'))['gaps']
            ctl=runpy.run_path(str(HERE/"agentctl"))
            auto=ctl['economy']()['current']()['doubaoAuto']
            return {"root":str(root),"doubaoAuto":auto,"requirements":items,"tasks":[dict(t,desktopBusy=ctl['desktop_busy'](t),version=revision(t),assetGaps=gaps(root/'.agentctl',tasks,t)) for t in tasks.values()],
                    "plans":{pid:snapshot(tasks,pid) for pid in plans}}
        key = body.get("id")
        if not isinstance(key,str):
            raise ValueError("缺少任务编号")
        ver = body.get("version")
        if action in ("start","pause"):
            if not re.fullmatch(r"P[a-f0-9]{12}",key) or ver != snapshot(tasks,key):
                raise ValueError("计划已变化，请刷新")
            argv = ["start",key,"--expected",ver] if action=="start" else ["stop",key]
        else:
            if not re.fullmatch("T[0-9]{3,}",key) or key not in tasks:
                raise ValueError("无此任务")
            t=tasks[key]
            if action=="file":
                return artifact(root,t,body.get("index"),body.get("item"))
            if ver != revision(t):
                raise ValueError("任务已变化，请刷新")
            data=None
            if action in ("export","import","cancel","openDoubao"):
                if t["agent"]!="doubao" or t["write"]:raise ValueError("仅限豆包只读交接")
                if action=="openDoubao":
                    if t["state"]!="external":raise ValueError("请先准备交接")
                    subprocess.run(["/usr/bin/open","-b","com.bot.pc.doubao"],timeout=10,check=True)
                    return dict(message="已请求打开豆包")
                if action=="import":
                    data=body.get("text")
                    if not isinstance(data,str) or not data.strip():raise ValueError("请粘贴豆包回复")
            elif action not in ("run","resume","review","stop","handoff"):
                raise ValueError("不支持此操作")
            argv = [action,key]
            if action=="handoff":
                if body.get("agent") not in ("dsh","codex","doubao"):
                    raise ValueError("无效平台")
                argv.extend(["--agent",body["agent"]])
    return {"message":command(root,argv,data if action=="import" else None,expected=ver)}


def serve(root, port, opening, queue, snapshot):
    token = secrets.token_urlsafe(32)

    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args):
            pass

        def send(self,code,data,mime="application/json; charset=utf-8"):
            raw = data if isinstance(data,bytes) else json.dumps(data,ensure_ascii=False).encode()
            self.send_response(code)
            self.send_header("Content-Type",mime)
            self.send_header("Content-Length",str(len(raw)))
            self.send_header("Cache-Control","no-store")
            self.send_header("X-Content-Type-Options","nosniff")
            self.send_header("Referrer-Policy","no-referrer")
            self.send_header("Content-Security-Policy","default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'; style-src 'self' 'unsafe-inline'")
            self.end_headers()
            try:
                self.wfile.write(raw)
            except (BrokenPipeError,ConnectionResetError):
                pass

        def do_GET(self):
            if self.path == "/favicon.ico": return self.send(204,b"")
            if self.headers.get("Host") != host or self.path not in ("/","/app.js","/style.css"):
                return self.send(404,{})
            path = HERE / "board" / ("index.html" if self.path=="/" else self.path[1:])
            self.send(200,path.read_bytes(),mimetypes.guess_type(path.name)[0]+"; charset=utf-8")

        def do_POST(self):
            if (self.headers.get("Host")!=host or self.headers.get("Origin")!=origin or self.path!="/api"
                or not secrets.compare_digest(self.headers.get("Authorization","").encode(),("Bearer "+token).encode())):
                return self.send(403,{"error":"访问凭证失效，请使用启动器打开的页面"})
            try:
                length=int(self.headers.get("Content-Length","0"))
                if not 0<length<=LIMIT:
                    raise ValueError("请求长度不正确")
                body=json.loads(self.rfile.read(length))
                if not isinstance(body,dict):
                    raise ValueError("无效请求")
                self.send(200,handle(root,queue,snapshot,body))
            except Exception as exc:
                self.send(400,{"error":str(exc)[:500]})

    with ThreadingHTTPServer(("127.0.0.1",port), Handler) as server:
        host="127.0.0.1:"+str(server.server_port)
        origin="http://"+host
        url=origin+"/#"+token
        print("项目看板",url,flush=True)
        if opening:
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
