"""Desktop evidence access, feedback and opt-in background regression."""
import base64
import json
import os
from pathlib import Path
import re
import runpy
import subprocess
import sys
import time

HERE=Path(__file__).resolve().parent
V=runpy.run_path(str(HERE/"verify.py"))
PROFILES=runpy.run_path(str(HERE/"profiles.py"))
REGEX=r"\d{8}-\d{6}-[0-9a-f]{8}"


def workspace(root):
    base=root/".agentctl"
    if base.resolve()!=base:
        raise ValueError("非法状态目录")
    return base


def listing(root,limit=50):
    base=workspace(root)
    items=[]
    try:
        current=V["fingerprint"](root)
    except (OSError,ValueError):
        current=None
    parent=base/"evidence"
    if parent.resolve()!=parent:
        raise ValueError("非法证据目录")
    for p in sorted(parent.glob("*/*/manifest.json"),key=lambda f:f.parent.name,reverse=True):
        if p.resolve()!=p or not re.fullmatch(REGEX,p.parent.name):
            continue
        if not re.fullmatch("T[0-9]{3,}|regression",p.parent.parent.name):
            continue
        r=json.loads(p.read_text())
        item={k:r.get(k) for k in ("status","started","finished","preflight","unitPassed","passed","executed","error")}
        item.update(task=p.parent.parent.name,id=p.parent.name,current=bool(current and r.get("sources")==current))
        items.append(item)
    today=[r for r in items if r["started"][:10]==time.strftime("%Y-%m-%d") and not r["preflight"]]
    return dict(items=items[:limit],total=len(today),passed=sum(r["status"]=="PASS" for r in today),
                paused=(base/"focus").exists(),supported=(root/"snake/index.html").is_file())


def detail(root,key,uid):
    if not re.fullmatch(REGEX,uid):
        raise ValueError("无效编号")
    out=V["folder"](workspace(root),key)/uid
    if out.resolve()!=out:
        raise ValueError("证据路径已重定向")
    def read(name,limit=512000):
        p=out/name
        if p.resolve()!=p or not p.is_file() or p.stat().st_size>limit:
            return b""
        return p.read_bytes()
    report=json.loads(read("manifest.json"))
    try:
        V["inspect"](root,key,uid)
        valid=True
    except (OSError,ValueError) as e:
        valid=False
        report["warning"]=str(e)
    screenshots={n:base64.b64encode(read(n,1500000)).decode() for n in ("initial.png","paused.png","end.png") if read(n,1500000)}
    logs={f:read(f).decode(errors="replace") for f in ("preflight.log","unit.log","browser.log","build.log","console.json","samples.json")}
    return dict(report=report,valid=valid,path=str(out),images=screenshots,logs=logs,checks=json.loads(read("test-results.json") or b"[]"))


def replay(root,text,command):
    # Match only known acceptance cases; feedback never becomes executable input.
    cases={
        "页面与控制台":r"控制台|白屏|console",
        "初始状态":r"初始|开局",
        "向下移动":r"向下|下键|arrowdown",
        "暂停":r"暂停|空格|pause",
        "继续":r"恢复|继续|resume",
        "重置":r"重置|重开|重新开始",
        "撞墙结束":r"撞墙|游戏结束|gameover",
        "结束后稳定":r"结束后|死后",
        "方向键滚动":r"方向键.*滚动",
        "WASD 滚动":r"wasd.*滚动",
    }
    matched=[name for name,pattern in cases.items() if re.search(pattern,text,re.I)]
    if not matched:
        return {"status":"待人工复现，未匹配已有场景"}
    result=json.loads(command(root,["verify"]))
    fresh=detail(root,result["task"],result["id"])
    checks=[c for c in fresh["checks"] if c["title"] in matched]
    status="场景断言未发现异常，仍需核对反馈"
    if not fresh["valid"] or len(checks)!=len(matched):
        status="复测受阻"
    elif any(not c["ok"] for c in checks):
        status="匹配场景断言失败"
    return {"status":status,"matched":matched,"path":fresh["path"],"run":result["id"]}


def api(root,body,command):
    action=body["action"]
    base=workspace(root)
    if action in ("previewGame","issues","feedback","repair","retest","resolve"):
        return runpy.run_path(str(HERE/"issues.py"))["dispatch"](root,body,command,globals())
    if action=="qaAppend":
        requirement=body.get("requirement")
        PROFILES["draft"](requirement)
        return json.loads(command(root,["qa","--append",requirement]))
    if action=="qaDraft":
        return PROFILES["draft"](body.get("requirement"))
    if action=="qaRecord":
        return json.loads(command(root,["qa","--run","--record"]))
    if action=="qaRun":
        return json.loads(command(root,["qa","--run"]))
    if action=="evidence":
        result=listing(root)
        result["qa"]=PROFILES["contract"]({"BASE":base})
        result["detected"]=PROFILES["detect"](root)
        return result
    if action=="daily":
        day=time.strftime("%Y-%m-%d")
        data=listing(root,None)
        tasks=json.loads(command(root,["status","--json"]))
        lines=[f"# {day} 项目交付日报",str(root),f"当天验收通过 {data['passed']}/{data['total']} 轮",""]
        for t in tasks.values():
            if any(h[0].startswith(day) for h in t["history"]):
                lines.append(f"- {t['id']} · {t['state']} · {t['title'].splitlines()[0][:180]}")
        issues=[t for t in tasks.values() if t["state"] in ("blocked","interrupted","failed","needs_verification","rework")]
        lines.extend(["",f"## 未解决任务 {len(issues)} 项"])
        for t in issues:
            lines.append(f"- {t['id']} · {t['agent']} · {t['state']} · {t['history'][-1][-1][:300]}")
        lines.extend(["","## 当日验收"])
        for row in data["items"]:
            if row["started"].startswith(day):
                lines.append(f"- {row['id']} · {row['task']} · {row['status']} · "+("当前版本" if row["current"] else "历史或无快照"))
                if row["status"] not in ("PASS","READY"):
                    evidence=detail(root,row["task"],row["id"])
                    reasons=[c["title"] for c in evidence["checks"] if not c["ok"]]
                    lines.append("  - "+(row.get("error") or "、".join(reasons) or "请检查日志"))
        reports=base/"reports"
        if reports.resolve()!=reports:
            raise ValueError("非法日报目录")
        reports.mkdir(exist_ok=True)
        dest=reports/(day+".md")
        text="\n".join(lines)+"\n"
        import tempfile
        with tempfile.NamedTemporaryFile(mode="w",dir=reports,delete=False) as f:
            f.write(text)
        os.replace(f.name,dest)
        return dict(text=text,path=str(dest))
    if action=="focus":
        marker=base/"focus"
        if body.get("paused") is True:
            if not marker.exists():
                marker.open("x").close()
        elif body.get("paused") is False:
            marker.unlink(missing_ok=True)
        else:
            raise ValueError("请指定暂停状态")
        return listing(root)
    if action=="verify":
        args=["verify"]
        if body.get("preflight"):
            args.append("--preflight")
        if body.get("task"):
            args.extend(["--task",body["task"]])
        return json.loads(command(root,args,expected=body.get("version")))
    data=detail(root,body["task"],body["id"])
    if action=="proof":
        return data
    raise ValueError("未知验收操作")


def record_failure(root,r):
    """Queue analysis once per failed source and assertion set. Never start a model."""
    import hashlib
    report,out=V["inspect"](root,"regression",r["id"])
    if report["status"]!="FAIL":
        raise ValueError("缺陷证据状态不符")
    tests=out/"test-results.json"
    failed=[c["title"] for c in json.loads(tests.read_text()) if not c["ok"]] if tests.exists() else []
    uid=hashlib.sha256(json.dumps([report["sources"],failed],sort_keys=True).encode()).hexdigest()[:12]
    issues=runpy.run_path(str(HERE/"issues.py"))
    dest=issues["directory"](root)/(uid+".json")
    if dest.exists():
        return uid
    text="后台回归失败 "+("、".join(failed) or "构建或单元测试")
    row=dict(agent="codex",write=False,depends=[],title=f"只读定位 {uid} {text}，核对 {out}",
             accept="逐项提供失败原因、复现步骤、预期值与修复建议")
    cmd=runpy.run_path(str(HERE.parent/"dashboard.py"))["command"]
    ticket=json.loads(cmd(root,["enqueue"],json.dumps([row])))
    replay=dict(status="匹配场景断言失败" if failed else "测试失败",matched=failed,run=r["id"])
    V["save"](dest,dict(id=uid,text=text,origin=str(out),agent="codex",analysis=ticket["tasks"][0],
                        replay=replay,status="待定位",created=time.strftime("%Y-%m-%d %H:%M:%S")))
    return uid


def tick(db,projects,notify):
    # One supervised local runner, no project-provided launch commands.
    now=int(time.time())
    for job in db.execute("SELECT * FROM watches WHERE enabled=1 AND due<=? ORDER BY due",(now,)).fetchall():
        k=job["workspace"]
        def update(**kw):
            db.execute("UPDATE watches SET "+",".join(x+"=?" for x in kw)+" WHERE workspace=?",(*kw.values(),k))
        root=projects.get(k)
        try:
            if not root or str(root)!=job["root"] or root.resolve()!=root:
                raise ValueError("项目不存在")
            base=workspace(root)
            if (base/"focus").exists():
                update(status="用户优先",due=now+10)
                continue
            try:
                general=(base/"qa.json").exists() and not (root/"snake/index.html").is_file()
                signature=PROFILES["signature"](root) if general else json.dumps(V["fingerprint"](root),sort_keys=True)
            except (OSError,ValueError) as exc:
                if any((root/"snake"/n).resolve()!=root/"snake"/n for n in V["FILES"]):
                    raise ValueError("项目输入发生路径重定向") from exc
                delay=min(300, 5*2**min(job["attempts"],6))
                if not job["attempts"]:
                    notify(job,"等待项目输入恢复")
                update(status="等待文件恢复 "+str(exc)[:80],signature="",candidate="",
                       attempts=job["attempts"]+1,due=now+delay)
                continue
            if job["signature"]==signature and job["status"] not in ("环境恢复中","运行中","用户优先"):
                update(due=now+15)
                continue
            if job["status"]=="用户优先" and signature==job["signature"]:
                update(status="等待变更",due=now+15)
                continue
            if signature!=job["candidate"]:
                update(candidate=signature,due=now+6,status="等待文件稳定",attempts=0)
                continue
            block=runpy.run_path(str(HERE.parent/"desktop/policy.py"))["block"]
            reason=block(db,k,root,model=False)
            if reason:
                update(status=reason,due=now+15)
                continue
            if job["attempts"]>=3:
                update(status="环境恢复中",attempts=0,due=now+600)
                notify(job,"回归环境需检查，十分钟后重试")
                continue
            update(status="运行中",due=now+60,attempts=job["attempts"]+1)
            if general:
                idle=runpy.run_path(str(HERE.parent/"desktop/resources.py"))["idle_seconds"]()
                if idle is None or idle<600:
                    update(status="等待空闲十分钟",due=now+30,attempts=0)
                    continue
            args=["qa","--run"] if general else ["verify"]
            p=subprocess.run([sys.executable,"-I",str(HERE.parent/"agentctl"),*args],
                             cwd=root,text=True,capture_output=True,timeout=210,
                             env={**os.environ,"SHELBY_WATCH_IDLE":str(runpy.run_path(str(HERE.parent/"desktop/policy.py"))["load"](db,k)["idle"])})
            if not p.stdout:
                if "锁忙" in p.stderr:
                    update(status="等待项目空闲",due=now+10,attempts=job["attempts"])
                    continue
                raise ValueError(p.stderr[:200])
            r=json.loads(p.stdout)
            if r["status"]=="YIELD":
                update(status="用户优先",attempts=job["attempts"],due=now+15)
                continue
            if r["status"]=="FAIL":
                try:
                    PROFILES["register"](root,r) if general else record_failure(root,r)
                except (OSError,ValueError,KeyError) as exc:
                    update(status="缺陷登记重试",due=now+60)
                    notify(job,"缺陷登记失败 "+str(exc)[:80])
                    continue
            if r["status"] in ("ENVIRONMENT","STALE","EVIDENCE"):
                update(status="环境恢复中",due=now+30*(2**job["attempts"]))
            else:
                update(signature=signature,status=r["status"],due=now+15,attempts=0)
                notify(job,"自动回归 "+r["status"])
            return
        except (OSError,ValueError,subprocess.TimeoutExpired) as e:
            update(status="需检查 "+str(e)[:100],enabled=0)
            notify(job,"回归已暂停")
