"""Per-project admission and on-device reporting for the background service."""
from pathlib import Path
import json
import runpy
import time
import re

HERE=Path(__file__).resolve().parent
idle_seconds=runpy.run_path(str(HERE/"resources.py"))["idle_seconds"]


def load(db,key):
    row=db.execute("SELECT * FROM policies WHERE workspace=?",(key,)).fetchone()
    return dict(row) if row else dict(tokens=0,calls=0,idle=0,daily="",last="",error="")


def usage(root):
    path=root/".agentctl/tasks.json"
    if path.resolve()!=path:
        raise ValueError("任务文件已重定向")
    data=json.loads(path.read_text()) if path.exists() else {}
    day=time.strftime("%Y-%m-%d")
    runs=[r for t in data.values() if t.get("schedule") for r in t["runs"]
          if not r.get("ledger") and r["started"].startswith(day) and r.get("agent") in ("codex","dsh")]
    tokens=[(r.get("metrics",{}).get("usage") or {}).get("tokens") for r in runs]
    for f in (root/".agentctl/admissions").glob(day+"-*.json"):
        try:
            tokens.append(json.loads(f.read_text())["tokens"])
        except (KeyError,ValueError,OSError):
            tokens.append(None)
    return dict(calls=len(tokens),tokens=sum(n or 0 for n in tokens),unknown=tokens.count(None))


def config(db,root,key,body):
    if not root or root.resolve()!=root or not root.is_dir():
        raise ValueError("项目不可用")
    if body["action"]=="setPolicy":
        for field,limit in [("tokens",1000000000),("calls",10000),("idle",3600)]:
            n=body.get(field)
            if type(n)!=int or not 0<=n<=limit:
                raise ValueError("预算或空闲时间超出范围")
        daily=body.get("daily")
        if not isinstance(daily,str) or not re.fullmatch(r"(?:(?:[01]\d|2[0-3]):[0-5]\d)?",daily):
            raise ValueError("时间格式应为 HH:MM")
        db.execute("""INSERT INTO policies(workspace,root,tokens,calls,idle,daily) VALUES(?,?,?,?,?,?)
                    ON CONFLICT(workspace) DO UPDATE SET root=excluded.root,tokens=excluded.tokens,
                    calls=excluded.calls,idle=excluded.idle,daily=excluded.daily,error=''""",
                   (key,str(root),body["tokens"],body["calls"],body["idle"],daily))
    return dict(settings=load(db,key),used=usage(root))


def block(db,key,root,model=True,background=True):
    cfg=load(db,key)
    if cfg.get("root",str(root))!=str(root):
        return "项目路径已变化"
    if background and cfg["idle"]:
        idle=idle_seconds()
        if idle is None or idle<cfg["idle"]:
            return "等待用户空闲"
    if model and (cfg["calls"] or cfg["tokens"]):
        used=usage(root)
        if cfg["calls"] and used["calls"]>=cfg["calls"]:
            return "今日调用次数已用完"
        if cfg["tokens"] and (used["unknown"] or used["tokens"]>=cfg["tokens"]):
            return "今日用量缺失" if used["unknown"] else "今日 Token 已达阈值"
    return ""


def reports(db,projects,notify):
    day=time.strftime("%Y-%m-%d")
    for row in db.execute("SELECT * FROM policies WHERE daily!='' AND daily<=? AND last!=? AND retry<=?",
                          (time.strftime("%H:%M"),day,int(time.time()))).fetchall():
        root=projects.get(row["workspace"])
        try:
            if not root or str(root)!=row["root"] or root.resolve()!=root or not root.is_dir():
                raise ValueError("项目路径已变化")
            command=runpy.run_path(str(HERE.parent/"dashboard.py"))["command"]
            center=runpy.run_path(str(HERE.parent/"runner/center.py"))
            result=center["api"](root,{"action":"daily"},command)
            if notify(row,"交付日报 · "+result["text"].splitlines()[2]) is False:
                raise ValueError("日报已生成，本机通知提交失败")
            db.execute("UPDATE policies SET last=?,error='',retry=0 WHERE workspace=?",(day,row["workspace"]))
        except Exception as e:
            db.execute("UPDATE policies SET error=?,retry=? WHERE workspace=?",(str(e)[:120],int(time.time())+600,row["workspace"]))


def owner(root):
    for p in root.parents:
        if p.name=="lanes" and p.parent.name==".agentctl":
            return p.parent.parent
    return root


class ResourcePressure(ValueError):
    pass


def admission(root,background=True,model=True,reserve=False):
    """Check policy by canonical project path. Serialize the check and reservation."""
    import fcntl,sqlite3,uuid
    from contextlib import closing
    root=owner(root)
    base=root/".agentctl"
    if base.resolve()!=base:
        raise ValueError("状态目录已重定向")
    if background and (base/"focus").exists():
        raise ValueError("用户优先，已停止派发")
    if background:
        reason=runpy.run_path(str(HERE/"resources.py"))["pressure"]()
        if reason:
            raise ResourcePressure(reason)
    ledger=base/"admissions"
    if ledger.resolve()!=ledger:
        raise ValueError("用量目录已重定向")
    ledger.mkdir(exist_ok=True,mode=0o700)
    dbpath=Path.home()/"Library/Application Support/shelby/jobs.db"
    with (ledger/"gate.lock").open("a") as fd:
        fcntl.flock(fd,fcntl.LOCK_EX)
        if dbpath.is_file():
            with closing(sqlite3.connect(dbpath)) as db:
                db.row_factory=sqlite3.Row
                for row in db.execute("SELECT workspace FROM policies WHERE root=?",(str(root),)):
                    reason=block(db,row[0],root,model,background)
                    if reason:
                        raise ValueError(reason)
        if reserve:
            path=ledger/(time.strftime("%Y-%m-%d")+"-"+uuid.uuid4().hex+".json")
            path.write_text('{"tokens":null}')
            return path


def settle(path,folder):
    metrics=folder/"metrics.json"
    if metrics.is_file() and not metrics.is_symlink():
        usage_data=json.loads(metrics.read_text()).get("usage") or {}
        if type(usage_data.get("tokens")) is int:
            tmp=path.with_suffix(".tmp")
            tmp.write_text(json.dumps({"tokens":usage_data["tokens"]}))
            tmp.replace(path)
