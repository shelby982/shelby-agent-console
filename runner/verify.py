"""Approved local test profiles. No arbitrary shell command is accepted."""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import tempfile
import time
import uuid

HERE = Path(__file__).resolve().parent
FILES = ("index.html","style.css","main.js","game.js","game.test.js","package.json")
PROOF = ("environment.json","test-results.json","samples.json","console.json","initial.png","paused.png","end.png","trace.zip")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def sources(root):
    result = {}
    for name in FILES:
        path = root/"snake"/name
        if path.resolve()!=path or not path.is_file() or path.stat().st_size>2**21:
            raise ValueError("缺少或不支持的项目文件 "+name)
        result[name]=path.read_bytes()
    return result


def hashes(data):
    return {name:digest(content) for name,content in data.items()}


def fingerprint(root):
    return hashes(sources(root)) | {"runner":digest((HERE/"snake.cjs").read_bytes()),
                                   "profile":digest(Path(__file__).read_bytes())}


def folder(base,key):
    if not re.fullmatch(r"T[0-9]{3,}|regression",key):
        raise ValueError("无效验收编号")
    dest=base/"evidence"/key
    if dest.resolve()!=dest:
        raise ValueError("证据目录不能重定向")
    return dest


def save(path,value):
    tmp=path.with_name(uuid.uuid4().hex)
    tmp.write_text(json.dumps(value,ensure_ascii=False,indent=2))
    tmp.replace(path)


def invoke(args,cwd,out,env,timeout=45):
    with out.open("ab") as log:
        proc=subprocess.Popen(args,cwd=cwd,env=env,stdout=log,stderr=subprocess.STDOUT,
                              start_new_session=True,stdin=subprocess.DEVNULL)
        try:
            return proc.wait(timeout)
        except BaseException:
            try:
                os.killpg(proc.pid,signal.SIGKILL)
            except ProcessLookupError:
                pass
            proc.wait()
            raise


def run(core,key="regression",preflight=False):
    base,root=core["BASE"],core["ROOT"]
    with core["lock"]("verification.lock"),core["lock"]("workspace.lock",shared=True):
        runid=time.strftime("%Y%m%d-%H%M%S-")+uuid.uuid4().hex[:8]
        out=folder(base,key)/runid
        out.mkdir(parents=True)
        report=dict(id=runid,task=key,started=core["now"](),profile="snake",
                    status="ENVIRONMENT",stages={},preflight=preflight)
        try:
            data=sources(root)
            report["sources"]=fingerprint(root)
            if hashes(data)!= {k:report["sources"][k] for k in FILES}:
                raise ValueError("快照期间源文件变化")
            node=shutil.which("node")
            if not node:
                raise ValueError("未检测到 Node")
            env={k:v for k,v in os.environ.items() if k in ("HOME","PATH","TMPDIR","LANG","NODE_PATH")}
            env["NODE_PATH"]=os.pathsep.join(filter(None,[env.get("NODE_PATH"),
                str(Path.home()/".cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules"),
                "/opt/homebrew/lib/node_modules/openclaw/node_modules"]))
            with tempfile.TemporaryDirectory() as tmp:
                work=Path(tmp).resolve()
                app=work/"snake"
                app.mkdir()
                for name,content in data.items():
                    (app/name).write_bytes(content)
                cmd=[node,str(HERE/"snake.cjs"),str(out)]
                stages=report["stages"]
                for attempt in range(2):
                    code=invoke(cmd+["preflight"],work,out/"preflight.log",env,20)
                    stages["preflight"]=code
                    if not code:
                        break
                    time.sleep(1)
                if code:
                    raise ValueError("无法启动浏览器或监听本机端口，详见 preflight.log")
                if preflight:
                    stages["dependencies"]=invoke([node,"--check","main.js"],app,out/"build.log",env)
                    if not stages["dependencies"]:
                        stages["dependencies"]=invoke([node,"--permission","--allow-fs-read="+str(app),
                            "--test","--test-isolation=none","game.test.js"],app,out/"unit.log",env)
                    if stages["dependencies"]:
                        log=out/"unit.log" if (out/"unit.log").exists() else out/"build.log"
                        raise ValueError("项目预检失败 "+log.read_text(errors="replace")[:400])
                    report["status"]="READY"
                else:
                    stages["syntax"]=int(max(invoke([node,"--check",f],app,out/"build.log",env)!=0
                                         for f in ("game.js","main.js","game.test.js")))
                    if stages["syntax"]:
                        report["status"]="FAIL"
                    else:
                        stages["unit"]=invoke([node,"--permission","--allow-fs-read="+str(app),
                                               "--test","--test-isolation=none","game.test.js"],app,out/"unit.log",env)
                        unit=(out/"unit.log").read_text(errors="replace")
                        counts=re.search(r"pass (\d+)",unit)
                        report["unitPassed"]=int(counts[1]) if counts else 0
                        stages["browser"]=invoke(cmd,work,out/"browser.log",env)
                        checks=json.loads((out/"test-results.json").read_text())
                        report.update(executed=len(checks),passed=sum(c["ok"] for c in checks))
                        if stages["browser"]==2:
                            report["status"]="ENVIRONMENT"
                        elif stages["browser"] or stages["unit"] or any(not c["ok"] for c in checks):
                            report["status"]="FAIL"
                        elif report["unitPassed"]<16 or len(checks)!=10 or not all((out/f).is_file() and (out/f).stat().st_size for f in PROOF):
                            report["status"]="EVIDENCE"
                        else:
                            report["status"]="PASS"
                if fingerprint(root)!=report["sources"]:
                    report["status"]="STALE"
        except (OSError,ValueError,subprocess.TimeoutExpired) as e:
            report["error"]=str(e)[:500]
        report["finished"]=core["now"]()
        report["files"]={p.name:digest(p.read_bytes()) for p in out.iterdir() if p.is_file()}
        save(out/"manifest.json",report)
        if not preflight and report["status"]!="PASS":
            with core["queue"]() as tasks:
                for item in tasks.values():
                    if key!=item["id"] and not (key=="regression" and item.get("delivery",{}).get("evidence")):
                        continue
                    item["lastFailure"]={"id":runid,"scope":key,"status":report["status"]}
                    if item["state"] not in core["ACTIVE"]:
                        core["change"](item,"needs_verification",f"{runid} {report['status']}，需复验")
        return report


def inspect(root,key,runid,expected=None):
    if not re.fullmatch(r"\d{8}-\d{6}-[0-9a-f]{8}",runid):
        raise ValueError("无效证据编号")
    out=folder(root/".agentctl",key)/runid
    manifest=out/"manifest.json"
    if manifest.resolve()!=manifest:
        raise ValueError("非法证据路径")
    raw=manifest.read_bytes()
    report=json.loads(raw)
    if expected and digest(raw)!=expected:
        raise ValueError("验收清单已变动")
    if report.get("status")=="PASS" and (report.get("passed")!=10 or report.get("executed")!=10
            or report.get("unitPassed",0)<16 or not set(PROOF).issubset(report["files"])):
        raise ValueError("缺少完整的运行证据")
    for name,sha in report["files"].items():
        p=out/name
        if not re.fullmatch(r"[a-z-]+\.(json|log|png|zip)",name) or p.resolve()!=p or digest(p.read_bytes())!=sha:
            raise ValueError("证据校验失败 "+name)
    if report.get("sources")!=fingerprint(root):
        raise ValueError("源码或测试规则变化，需重新验收")
    return report,out


def publish(core,key):
    with core["lock"](key+".lock"):
        with core["queue"]() as tasks:
            t=core["get"](tasks,key)
            core["check_expected"](t)
            previous = t.get("delivery",{})
            rerun = t["state"]=="completed" and previous.get("evidence")
            if (not rerun and t["state"] not in ("needs_verification","blocked","failed","pending","review_pending","interrupted")
                    or t.get("schedule") or t.get("paused") or t["write"] or core["missing"](tasks,t)
                    or "snake/index.html" not in t["accept"] or "__snake" not in t["accept"]):
                raise ValueError("需要未完成且依赖已通过的只读 snake 浏览器验收任务")
        report=run(core,key)
        if report["status"]!="PASS":
            return report
        with core["lock"]("workspace.lock",shared=True),core["queue"]() as tasks:
            if tasks[key]!=t:
                raise ValueError("任务已改变，不提交")
            item=tasks[key]
            report,out=inspect(core["ROOT"],key,report["id"])
            path=f"runs/{key}/local-{uuid.uuid4().hex[:12]}"
            dest=core["BASE"]/path
            dest.mkdir(parents=True)
            evidence=out.relative_to(core["ROOT"])
            result=("独立本地 Runner 实测，验收时请核对本轮原始状态、时间及截图，忽略旧版报告。\n"
                    +str(evidence)+"\n"+json.dumps(report,ensure_ascii=False)+"\n"
                    +(out/"test-results.json").read_text()+"\n"+(out/"unit.log").read_text()[-600:])
            core["save"](dest/"result.md",result)
            record=dict(agent="runner",review=False,started=report["started"],finished=report["finished"],
                     path=path,mode="isolated-copy",evidence=report["id"],outcome="review_pending",
                     manifest=digest((out/"manifest.json").read_bytes()),resultHash=digest(result.encode()))
            item["runs"].append(record)
            item.pop("lastFailure",None)
            item["delivery"]=record
            core["change"](item,"review_pending","本地运行通过，等待独立验收")
        return report
