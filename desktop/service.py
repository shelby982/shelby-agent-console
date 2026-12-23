"""Per-user scheduler. Each worker advances one read-only stage in one project."""
from contextlib import closing
import fcntl
import json
import os
from pathlib import Path
import plistlib
import runpy
import sqlite3
import subprocess
import sys
import time
import uuid

HERE = Path(__file__).resolve()
ROOT = HERE.parents[1]
POLICY=runpy.run_path(str(HERE.with_name("policy.py")))
HOME = Path.home()
DATA = HOME / "Library/Application Support/shelby"
LABEL = "local.shelby.agentctl"
PLIST = HOME / "Library/LaunchAgents" / (LABEL + ".plist")


def connect():
    DATA.mkdir(parents=True, exist_ok=True, mode=0o700)
    db = sqlite3.connect(DATA / "jobs.db", timeout=5, isolation_level=None)
    db.row_factory = sqlite3.Row
    db.execute("""CREATE TABLE IF NOT EXISTS jobs (
        id TEXT PRIMARY KEY, workspace TEXT, root TEXT, title TEXT, agent TEXT,
        due INTEGER, period INTEGER, remaining INTEGER, retries INTEGER, timeout INTEGER,
        cycle INTEGER DEFAULT 1, enabled INTEGER DEFAULT 1, status TEXT DEFAULT '等待执行',
        task TEXT DEFAULT '', last TEXT DEFAULT '', failures INTEGER DEFAULT 0)""")
    db.execute("""CREATE TABLE IF NOT EXISTS watches (
        workspace TEXT PRIMARY KEY, root TEXT, enabled INTEGER, due INTEGER,
        signature TEXT DEFAULT '', candidate TEXT DEFAULT '', attempts INTEGER DEFAULT 0,
        status TEXT DEFAULT '等待检查')""")
    db.execute("""CREATE TABLE IF NOT EXISTS policies (
        workspace TEXT PRIMARY KEY, root TEXT, tokens INTEGER, calls INTEGER, idle INTEGER,
        daily TEXT, last TEXT DEFAULT '', error TEXT DEFAULT '', retry INTEGER DEFAULT 0)""")
    return db


def api(body, projects):
    with closing(connect()) as db:
        return handle(db,body,projects)


def handle(db,body,projects):
    action = body["action"]
    now = int(time.time())
    if action in ("policy","setPolicy"):
        key=body.get("workspace","default")
        return POLICY["config"](db,projects.get(key),key,body)
    if action in ("watch","watchStatus"):
        key=body.get("workspace","default")
        root=projects.get(key)
        if action=="watch":
            enable=body.get("enable")
            if type(enable) is not bool or not root:
                raise ValueError("请指定项目与回归状态")
            if enable:
                center=runpy.run_path(str(ROOT/"runner/center.py"))
                center["workspace"](root)
                if (root/".agentctl/qa.json").exists() and not (root/"snake/index.html").is_file():
                    center["PROFILES"]["signature"](root)
                else:
                    center["V"]["fingerprint"](root)
            db.execute("INSERT OR REPLACE INTO watches(workspace,root,enabled,due) VALUES(?,?,?,?)",
                       (key,str(root),enable,now))
        row=db.execute("SELECT enabled,status FROM watches WHERE workspace=?",(key,)).fetchone()
        return dict(row) if row else {"enabled":0,"status":"未启用"}
    if action == "schedule":
        root = projects.get(body.get("workspace"))
        if not root or not root.is_dir() or root.resolve() != root or (root/'.agentctl').is_symlink():
            raise ValueError("工作区不可用")
        title = body.get("title")
        if not isinstance(title,str) or not 0 < len(title.strip()) <= 3000 or body.get("agent") not in ("codex","dsh"):
            raise ValueError("请填写任务并指定执行者")
        for field, low, high in [("due",now-300,now+366*86400),("period",0,525600),
                                 ("remaining",1,365),("retries",0,5),("timeout",10,3600)]:
            if type(body.get(field)) is not int or not low <= body[field] <= high:
                raise ValueError("调度参数超出范围 " + field)
        if not body["period"] and body["remaining"] != 1:
            raise ValueError("单次任务只能执行一次")
        db.execute("""INSERT INTO jobs(id,workspace,root,title,agent,due,period,remaining,retries,timeout)
                    VALUES(?,?,?,?,?,?,?,?,?,?)""",
                   (uuid.uuid4().hex,body["workspace"],str(root),title.strip(),body["agent"],
                    max(now,body["due"]),body["period"]*60,body["remaining"],body["retries"],body["timeout"]))
    elif action == "toggle":
        if type(body.get("enable")) is not bool:
            raise ValueError("无效操作")
        if not db.execute("UPDATE jobs SET enabled=? WHERE id=? AND remaining>0",
                          (body["enable"],body.get("id"))).rowcount:
            raise ValueError("调度已结束")
    elif action != "schedules":
        raise ValueError("操作无效")
    heartbeat = DATA / "heartbeat"
    return dict(online=heartbeat.exists() and time.time()-heartbeat.stat().st_mtime < 30,
                jobs=[dict(r) for r in db.execute("SELECT * FROM jobs ORDER BY remaining=0,due")])


def notify(job, message):
    script = '''on run argv
display notification (item 1 of argv) with title "shelby · 后台调度"
end run'''
    name = 'shelby' if job['workspace']=='default' else Path(job['root']).name
    try:
        subprocess.run(['/usr/bin/osascript','-e',script,f"{name} · {message}"],
                       check=True, timeout=8)
    except (OSError,subprocess.SubprocessError) as e:
        print("通知未送达", e, flush=True)
        return False
    return True


def advance(db, job, projects):
    uid = job["id"]
    root = projects.get(job["workspace"])
    if not root or str(root)!=job["root"] or not root.is_dir() or root.resolve()!=root:
        raise ValueError("项目不可用")
    base = root / ".agentctl"
    if (base/"focus").exists():
        db.execute("UPDATE jobs SET due=?,status='用户优先' WHERE id=?",(int(time.time())+15,uid))
        return
    if base.is_symlink() or (base/"tasks.json").is_symlink():
        raise ValueError("不支持符号链接队列")
    base.mkdir(mode=0o700,exist_ok=True)
    os.chdir(root)
    ctl = runpy.run_path(str(ROOT/"agentctl"))
    stamp = f"{uid}-{job['cycle']}"
    now = int(time.time())

    def update(**fields):
        sql = ",".join(f"{k}=?" for k in fields)
        db.execute(f"UPDATE jobs SET {sql} WHERE id=?", (*fields.values(),uid))

    with ctl["queue"]() as tasks:
        task = next((t for t in tasks.values() if t.get("schedule")==stamp),None)
        if task is None:
            if job["task"]:
                raise ValueError("已绑定任务丢失")
            key = f"T{len(tasks)+1:03}"
            if key in tasks:
                raise ValueError("队列编号冲突")
            task = tasks[key] = dict(id=key,schedule=stamp,title=job["title"],agent=job["agent"],
                write=False,deps=[],accept="完成目标并提供可核实的证据",timeout=job["timeout"],
                retries=0,rejected=0,history=[],runs=[])
            ctl["change"](task,"pending","后台定时任务")
    key = task["id"]
    state = task["state"]
    runs = task["runs"]
    if (task["write"] or task["agent"]!=job["agent"] or task["title"]!=job["title"]
            or task["timeout"]!=job["timeout"] or task["deps"]):
        raise ValueError("任务配置已更改")
    update(task=key)
    if state in ctl["ACTIVE"]:
        # A surviving child still owns the task lock. Never duplicate its call.
        update(status="等待原进程释放",due=now+15)
        return
    if state=="completed":
        left = job["remaining"]-1
        period = job["period"]
        due = job["due"] if not period else job["due"]+period
        update(remaining=left,cycle=job["cycle"]+1,task="",last=key+" 已完成",
               **({} if left else {"enabled":0}),
               status="等待下次执行" if left else "已完成",due=due,failures=0)
        notify(job,key+" 已完成")
        return
    if state=="interrupted" and (base/runs[-1]["path"]/"stop").exists():
        state="stopped"
    failures = sum(r.get("outcome") in (None,"failed","interrupted") for r in runs)
    if state in ("blocked","stopped","external") or failures>job["retries"] or len(runs)>=2+job["retries"]:
        message = key+" "+({"blocked":"验收未通过","stopped":"已停止"}.get(state,"重试预算耗尽"))
        update(status=message,last=message,remaining=0,enabled=0)
        notify(job,message)
        return
    verdict = runs[-1].get("verdict") if runs else None
    if state=="failed" and failures>job["failures"] and verdict in ("ARCHITECTURE","EVIDENCE"):
        message = key+(" 需重新规划" if verdict=="ARCHITECTURE" else " 需补充证据")
        update(status=message,enabled=0,failures=failures)
        notify(job,message)
        return
    if failures>job["failures"]:
        update(status="等待重试",failures=failures,due=now+30*2**(failures-1))
        return
    action = {"pending":"run","review_pending":"review","failed":"resume","interrupted":"resume"}[state]
    reason=POLICY["block"](db,job["workspace"],root)
    if reason:
        update(status=reason,due=now+(15 if reason=="等待用户空闲" else 60))
        return
    if not db.execute("UPDATE jobs SET status=? WHERE id=? AND enabled=1",
                      ("验收中" if state=="review_pending" else "执行中",uid)).rowcount:
        return
    try:
        ctl["perform"](key,action,schedule=stamp,expected_task=task)
    except ctl["Error"] as exc:
        update(status=str(exc)[:120],due=now+20)
        return
    update(due=int(time.time()),status="核对结果")


def worker(uid):
    with closing(connect()) as db:
        run_due(db,uid)


def run_due(db,uid):
    job = db.execute("SELECT * FROM jobs WHERE id=? AND enabled=1 AND remaining>0 AND due<=?",
                     (uid,int(time.time()))).fetchone()
    if not job:
        return
    try:
        projects = runpy.run_path(str(HERE.with_name("bridge.py")))["projects"]()
        advance(db,job,projects)
    except Exception as e:
        db.execute("UPDATE jobs SET enabled=0,status=? WHERE id=?",("需检查 "+str(e)[:120],uid))
        notify(job,"调度异常，已暂停")


def dispatch(db, lock, active, limit=2):
    """Reap children before picking the oldest due job per distinct project."""
    now=int(time.time())
    for root,(uid,proc) in list(active.items()):
        if proc.poll() is None:
            continue
        del active[root]
        if proc.returncode:
            db.execute("""UPDATE jobs SET due=?,status='工作进程退出，等待恢复'
                       WHERE id=? AND enabled=1 AND remaining>0""",(now+30,uid))
    if len(active)>=limit:
        return
    for uid,root in db.execute("""SELECT id,root FROM jobs WHERE enabled=1 AND remaining>0
                                AND due<=? ORDER BY due,rowid""",(now,)):
        if root in active:
            continue
        proc=subprocess.Popen([sys.executable,"-I",str(HERE),"worker",uid],
                              pass_fds=(lock.fileno(),))
        active[root]=(uid,proc)
        if len(active)>=limit:
            break


def serve():
    db = connect()
    with (DATA/"service.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        pressure=runpy.run_path(str(HERE.with_name("resources.py")))["pressure"]
        active = {}
        watch = report = None
        while True:
            (DATA/"heartbeat").touch()
            if (report is None or report.poll() is not None) and db.execute(
                    "SELECT 1 FROM policies WHERE daily!='' AND daily<=? AND last!=? AND retry<=? LIMIT 1",
                    (time.strftime("%H:%M"),time.strftime("%Y-%m-%d"),int(time.time()))).fetchone():
                report=subprocess.Popen([sys.executable,"-I",str(HERE),"reports"],pass_fds=(lock.fileno(),))
            if db.execute("SELECT 1 FROM jobs WHERE enabled=1 AND remaining>0 AND due<=? UNION ALL SELECT 1 FROM watches WHERE enabled=1 AND due<=? LIMIT 1",(int(time.time()),)*2).fetchone():
                reason=pressure()
                if reason:
                    db.execute("UPDATE jobs SET status=?,due=? WHERE enabled=1 AND due<=?",(reason,int(time.time())+30,int(time.time())))
                    db.execute("UPDATE watches SET status=?,due=? WHERE enabled=1 AND due<=?",(reason,int(time.time())+30,int(time.time())))
                    time.sleep(3)
                    continue
            if (watch is None or watch.poll() is not None) and db.execute(
                    "SELECT 1 FROM watches WHERE enabled=1 AND due<=? LIMIT 1",(int(time.time()),)).fetchone():
                watch=subprocess.Popen([sys.executable,"-I",str(HERE),"watch"],pass_fds=(lock.fileno(),))
            (DATA/"heartbeat").touch()
            dispatch(db,lock,active)
            time.sleep(3)


def install(remove=False):
    domain = f"gui/{os.getuid()}"
    if remove:
        if PLIST.exists():
            subprocess.run(["launchctl","bootout",domain,str(PLIST)],check=True)
            PLIST.unlink()
        return
    connect().close()
    PLIST.parent.mkdir(exist_ok=True)
    config = dict(Label=LABEL,ProgramArguments=[sys.executable,"-I",str(HERE),"serve"],
        KeepAlive=True,RunAtLoad=True,ThrottleInterval=10,WorkingDirectory=str(ROOT),
        EnvironmentVariables={"PATH":str(HOME/"bin")+":/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin:/Applications/DeepSeek Harness.app/Contents/Resources/runtime/cli/bin:/Applications/ChatGPT.app/Contents/Resources/codex-cli/bin"},
        StandardErrorPath=str(DATA/"service.log"),StandardOutPath=str(DATA/"service.log"))
    if PLIST.exists() and plistlib.loads(PLIST.read_bytes())!=config:
        raise ValueError("已有不同的服务配置，未覆盖")
    PLIST.write_bytes(plistlib.dumps(config))
    if subprocess.run(["launchctl","print",domain+"/"+LABEL],capture_output=True).returncode:
        subprocess.run(["launchctl","bootstrap",domain,str(PLIST)],check=True)


if __name__=="__main__":
    os.umask(0o077)
    cmd = sys.argv[1]
    if cmd=="serve":
        serve()
    elif cmd=="reports":
        projects=runpy.run_path(str(HERE.with_name("bridge.py")))["projects"]()
        with closing(connect()) as db:
            POLICY["reports"](db,projects,notify)
    elif cmd=="watch":
        projects=runpy.run_path(str(HERE.with_name("bridge.py")))["projects"]()
        with closing(connect()) as db:
            runpy.run_path(str(ROOT/"runner/center.py"))["tick"](db,projects,notify)
    elif cmd=="worker":
        worker(sys.argv[2])
    elif cmd in ("install","remove"):
        install(cmd=="remove")
    elif cmd=="status":
        print(json.dumps(api({"action":"schedules"},{}),ensure_ascii=False,indent=2))
