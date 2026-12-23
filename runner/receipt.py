"""Verify a managed delivery without launching workers or inferring model authenticity."""
import json
import sqlite3
from contextlib import closing


def receipt(c,key):
    with c["queue"]() as tasks:
        t=c["get"](tasks,key)
        if t["state"]!="completed":
            raise ValueError("任务未完成")
        c["check_proof"](t)
        runs=t["runs"]
        result=dict(task=key,requirement=t["title"],accept=t["accept"],status=t["state"],
                    runs=[{k:r.get(k) for k in ("path","agent","review","outcome","verdict","started","finished","metrics","manual")} for r in runs])
        result["reportedTokens"]=sum((r.get("metrics",{}).get("usage") or {}).get("tokens",0) or 0 for r in runs)
        result["missingUsage"]=sum(not (r.get("metrics",{}).get("usage") or {}).get("tokens") for r in runs)
        delivery=t["delivery"]
        if delivery.get("gate"):
            qa=c["gate_module"]()
            meta=delivery["gate"]
            tx=meta["review"]
            with closing(sqlite3.connect((c["BASE"]/"integration.sqlite").as_uri()+"?mode=ro",uri=True)) as db:
                row=db.execute("SELECT status FROM tx WHERE id=? AND task=?",(tx,key)).fetchone()
                if not row or row[0]!="COMMITTED":
                    raise ValueError("未确认持久化事务")
            after=qa["proof"](c["BASE"]/tx,"regression",meta["regression"])
            result.update(gate=meta,transaction=row[0],checks=after,
                          changedSince=[n for n,v in after["files"].items() if not (c["ROOT"]/n).is_file() or qa["digest"](c["ROOT"]/n)!=v])
        elif delivery.get("evidence"):
            result["runner"]=delivery["evidence"]
        else:
            result["scope"]="无强制运行证据"
        return result
