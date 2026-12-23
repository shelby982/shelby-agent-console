"""One durable integration per workspace. Caller owns the workspace write lock."""
import hashlib
import os
from pathlib import Path
import sqlite3
import tempfile
from contextlib import closing,contextmanager


@contextmanager
def connect(c):
    path=c["BASE"]/"integration.sqlite"
    if path.resolve()!=path:
        raise ValueError("事务目录重定向")
    with closing(sqlite3.connect(path)) as db:
        db.execute("PRAGMA synchronous=FULL")
        db.execute("PRAGMA fullfsync=ON")
        db.execute("CREATE TABLE IF NOT EXISTS tx(id TEXT PRIMARY KEY, task TEXT, status TEXT, updated TEXT)")
        db.execute("CREATE TABLE IF NOT EXISTS files(tx TEXT,name TEXT,prior BLOB,mode INTEGER,expected TEXT)")
        with db:
            yield db


def sync(directory):
    fd=os.open(directory,os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def begin(c,key,tx,edits,prior):
    with connect(c) as db:
        if db.execute("SELECT 1 FROM tx WHERE status IN ('APPLYING','VERIFIED')").fetchone():
            raise ValueError("尚有未恢复事务")
        db.execute("INSERT INTO tx VALUES(?,?,?,?)",(tx,key,"APPLYING",c["now"]()))
        for name,data in edits.items():
            old,mode=prior.get(name,(None,None))
            db.execute("INSERT INTO files VALUES(?,?,?,?,?)",(tx,name,old,mode,hashlib.sha256(data).hexdigest()))
    sync(c["BASE"])


def mark(c,tx,state):
    with connect(c) as db:
        db.execute("UPDATE tx SET status=?,updated=? WHERE id=?",(state,c["now"](),tx))
        if state in ("COMMITTED","ROLLED_BACK"):
            db.execute("DELETE FROM files WHERE tx=?",(tx,))


def restore(c,tx):
    conflicts=[]
    with connect(c) as db:
        files=db.execute("SELECT name,prior,mode,expected FROM files WHERE tx=?",(tx,)).fetchall()
    for name,prior,mode,expected in files:
        target=c["ROOT"]/name
        if (target.resolve()!=target or not target.is_relative_to(c["ROOT"]) or ".." in Path(name).parts
            or any(p.startswith(".") for p in Path(name).parts)):
            raise ValueError("不安全的事务文件")
        current=target.read_bytes() if target.exists() else None
        if current==prior:
            continue
        if current is None or hashlib.sha256(current).hexdigest()!=expected:
            conflicts.append(name)
            continue
        if prior is None:
            target.unlink()
        else:
            with tempfile.NamedTemporaryFile(dir=target.parent,delete=False) as tmp:
                tmp.write(prior)
                os.fchmod(tmp.fileno(),mode)
                tmp.flush()
                os.fsync(tmp.fileno())
            os.replace(tmp.name,target)
        sync(target.parent)
    if conflicts:
        raise ValueError("事务恢复保留了外部修改，需核对 "+str(conflicts))
    mark(c,tx,"ROLLED_BACK")


def recover(c):
    if not (c["BASE"]/"integration.sqlite").exists():
        return
    with connect(c) as db:
        pending=db.execute("SELECT id,task,status FROM tx WHERE status IN ('APPLYING','VERIFIED')").fetchall()
    for tx,key,state in pending:
        with c["queue"]() as tasks:
            t=tasks.get(key,{})
            if state=="VERIFIED" and t.get("state")=="completed" and t["delivery"].get("gate",{}).get("review")==tx:
                mark(c,tx,"COMMITTED")
                continue
            restore(c,tx)
            if t and t["runs"][-1]["path"]==tx:
                c["change"](t,"interrupted","恢复未提交事务，已还原原文件，保留已验证副本")
