"""Managed writes use a sealed candidate and two independent QA runs."""
import contextlib
import hashlib
import json
from pathlib import Path
import runpy

profiles=runpy.run_path(str(Path(__file__).with_name("profiles.py")))
journal=runpy.run_path(str(Path(__file__).with_name("journal.py")))
lanes = runpy.run_path(str(Path(__file__).with_name("lanes.py")))


class Defect(ValueError):
    pass


def digest(path):
    if path.resolve() != path:
        raise ValueError("拒绝重定向 " + str(path))
    return hashlib.sha256(path.read_bytes()).hexdigest()


def tree(c, root):
    files = c["inventory"](root)
    if files is None:
        raise ValueError("超出验证范围")
    return {name: digest(root/name) for name in files}


def verify(c, root, folder, names, key):
    folder.mkdir()
    if not names:
        raise Defect("未检测到可交付变更")
    inputs={"snake/"+f for f in c["verification"]()["FILES"]}
    config=profiles["task_contract"](c,key) if "BASE" in c else {"profiles":[]}
    if "images" in config["profiles"] and set(names)!=set(config["files"]):
        raise Defect("图片与来源清单不一致 "+str(sorted(set(names)^set(config["files"]))[:5]))
    if "reportScope" in config and set(names)!={config["entry"]}:
        raise Defect("仅允许变更指定的独立报告 "+config["entry"])
    project=profiles["project"]
    if "projectScope" in config:
        forbidden=[name for name in names if not project["allowed"](name,config)]
        if forbidden:
            raise Defect("变更超出任务允许范围 "+str(forbidden[:6]))
    allowed=tuple(ext for profile in config["profiles"] for ext in profiles["TYPES"][profile])
    unsupported = [n for n in names if not n.lower().endswith((".txt",".md",".rst"))
                   and not (n=="app.py" and config.get("backend")=="wsgi")
                   and n not in inputs and not n.lower().endswith(allowed)]
    if unsupported and "projectScope" not in config:
        raise ValueError("缺少受信任的运行验证配置，禁止合入 "+str(unsupported[:5]))
    report = {"task":key, "files":{n:digest(root/n) for n in names}}
    for n in names:
        if n.lower().endswith((".txt",".md",".rst")) and not (root/n).read_text().strip():
            raise Defect("文档为空 "+n)
    if inputs.intersection(names) or (root/"snake/index.html").is_file():
        # Isolate unpublished reports from the live queue and watcher.
        v = c["verification"]()
        isolated = dict(c, ROOT=root, BASE=folder,
                        queue=lambda:contextlib.nullcontext({}),
                        lock=lambda *a,**kw:contextlib.nullcontext())
        result = v["run"](isolated,key)
        report["runner"] = result
        if result["status"] != "PASS":
            reason = f'{result["status"]} {result.get("passed",0)}/10 {folder}/evidence/{key}/{result["id"]}'
            raise (Defect if result["status"] == "FAIL" else ValueError)(reason)
    report["contract"]=config
    report["checks"]=profiles["execute"](c,root,folder,config)
    if "projectScope" in config:
        report["checks"]["knowledge"]=project["check"](c,root,folder,config,names,profiles["invoke"])
    for profile,result in report["checks"].items():
        if not result["ok"]:
            c["save"](folder/"failure.json",json.dumps(report,ensure_ascii=False))
            errors=result.get("briefing",{}).get("errors",[])
            if profile=="images":errors=result.get("errors",[])
            if profile=="knowledge":
                errors=[str(result)]
            raise Defect(f"{profile} 未通过 {folder}/failure.json "+" ".join(errors)[:1700])
    report["status"]="PASS"
    c["save"](folder/"report.json",json.dumps(report,ensure_ascii=False))
    return digest(folder/"report.json")


def proof(folder, stage, expected):
    path = folder/stage/"report.json"
    if digest(path) != expected:
        raise ValueError("验证报告已失效")
    report = json.loads(path.read_text())
    if report["status"] != "PASS":
        raise ValueError("未通过验收")
    if "runner" in report:
        r = report["runner"]
        out = path.parent/"evidence"/r["task"]/r["id"]
        for name, sha in r["files"].items():
            if digest(out/name) != sha:
                raise ValueError("原始证据变动 "+name)
    return report


def stage(c, folder, base, key):
    if json.loads((folder/"acceptance.json").read_text())["contract"]!=profiles["task_contract"](c,key):
        raise ValueError("验收配置已变化")
    work=folder/"work"
    candidate=tree(c,work)
    if set(base)-set(candidate):
        raise ValueError("拒绝删除文件")
    changed=[n for n in candidate if candidate[n]!=base.get(n)]
    before=verify(c,work,folder/"candidate",changed,key)
    if tree(c,work)!=candidate:
        raise ValueError("验证中副本发生变化")
    return dict(acceptance=digest(folder/"acceptance.json"),candidate=before,baseline=digest(folder/"baseline.json"),
                snapshot=hashlib.sha256(json.dumps(candidate,sort_keys=True).encode()).hexdigest(),
                result=digest(folder/"result.md"),changed=changed)


def integrate(c, task, folder, phase):
    key=task["id"]
    delivery=task["delivery"]
    source=c["BASE"]/delivery["path"]
    work=source/"work"
    gate=delivery["gate"]
    reviewed=proof(source,"candidate",gate["candidate"])
    def check():
        if json.loads((source/"acceptance.json").read_text())["contract"]!=profiles["task_contract"](c,key):
            raise ValueError("验收配置已变化")
        scope=profiles["report_scope"](c,key)
        if scope:
            for name in scope["inputs"]:
                if digest(c["ROOT"]/name)!=digest(work/name):
                    raise ValueError("上游报告已变更 "+name)
        if digest(source/"acceptance.json")!=gate["acceptance"] or json.loads((source/"acceptance.json").read_text())["accept"]!=task["accept"]:
            raise ValueError("验收标准已变更")
        if digest(source/"baseline.json")!=gate["baseline"] or digest(source/"result.md")!=gate["result"]:
            raise ValueError("交付内容已变动")
        if hashlib.sha256(json.dumps(tree(c,work),sort_keys=True).encode()).hexdigest()!=gate["snapshot"]:
            raise ValueError("待审副本已变动")
        if (folder/"stop").exists():
            raise ValueError("收到停止请求")
    check()
    def regression(applied):
        check()
        phase("已合入，执行集成回归")
        after=verify(c,c["ROOT"],folder/"regression",applied,task["id"])
        expected=reviewed.get("checks",{}).get("knowledge",{})
        if expected.get("phase")=="build-source" and expected.get("renderedHash"):
            actual=proof(folder,"regression",after)["checks"]["knowledge"]
            if expected["renderedHash"]!=actual.get("renderedHash"):
                raise Defect("合入后隔离构建输出与已审源码预览不一致")
        check()
        if any(digest(c["ROOT"]/n)!=digest(work/n) for n in applied):
            raise ValueError("集成期间文件已变动")
        c["save"](folder/"integrated.json",json.dumps(applied))
        gate.update(regression=after,review=folder.relative_to(c["BASE"]).as_posix(),
                    verdict=digest(folder/"result.md"))
    tx=folder.relative_to(c["BASE"]).as_posix()
    def persist(edits,info):
        if edits is not None:
            journal["begin"](c,task["id"],tx,edits,info)
        elif info is not None:
            journal["sync"](info)
        else:
            journal["restore"](c,tx)
    approved=profiles["task_contract"](c,key)
    lanes["merge"](c,work,json.loads((source/"baseline.json").read_text()),regression,persist,
                   approved.get("projectScope",{}).get("directory"))
    journal["mark"](c,tx,"VERIFIED")
    return gate


def seed_report(c,task,work,baseline,scope):
    """Resume from a reviewed candidate without replacing the live merge baseline."""
    delivery=task["delivery"]
    old=c["BASE"]/delivery["path"]
    meta=delivery["gate"]
    report=proof(old,"candidate",meta["candidate"])
    entry=scope["entry"]
    if (report["contract"]!=profiles["task_contract"](c,task["id"])
            or digest(old/"baseline.json")!=meta["baseline"]
            or json.loads((old/"baseline.json").read_text())!=baseline):
        raise ValueError("原始输入或验收配置已变化，不能复用旧页面")
    data=lanes["content"](old/"work",entry)
    if hashlib.sha256(data).hexdigest()!=report["files"].get(entry):
        raise ValueError("原候选页面已变化，拒绝复用")
    target=work/entry
    target.parent.mkdir(parents=True,exist_ok=True)
    target.write_bytes(data)


def seed_project(c,task,work,baseline,config):
    """Keep previously reviewed changes without reverting unrelated parallel merges."""
    delivery=task["delivery"]
    old=c["BASE"]/delivery["path"]
    meta=delivery["gate"]
    report=proof(old,"candidate",meta["candidate"])
    if report["contract"]!=config or digest(old/"baseline.json")!=meta["baseline"]:
        raise ValueError("上次副本基线或项目配置变化")
    prior=json.loads((old/"baseline.json").read_text())
    for name,expected in report["files"].items():
        if not profiles["project"]["allowed"](name,config) or baseline.get(name)!=prior.get(name):
            raise ValueError("不能覆盖其他任务更新 "+name)
        data=lanes["content"](old/"work",name)
        if hashlib.sha256(data).hexdigest()!=expected:
            raise ValueError("上次候选内容已变化 "+name)
        dest=work/name
        dest.parent.mkdir(parents=True,exist_ok=True)
        dest.write_bytes(data)

def recover_index(c,t,contract,expected,prompt):
    """Pin only the original single-file output from an unconfigured empty project."""
    old=t['runs'][-1]
    if (t['state']!='failed' or old['review'] or old['agent']!=t['agent']
        or old.get('outcome')!='failed' or not old.get('method',{}).get('resultHash')
        or '缺少受信任的运行验证配置' not in t['history'][-1][-1]
        or contract.get('profiles')!=['web'] or not contract.get('offlineReport')
        or contract.get('entry','index.html')!='index.html'):
        raise ValueError('仅可复验缺少配置的单页副本')
    source=c['BASE']/old['path']
    if source.resolve()!=source or source.parent!=c['BASE']/'runs'/t['id']:
        raise ValueError('副本来源不匹配')
    c['capabilities']()['validate'](source,old)
    if (not (source/'prompt.md').read_text().startswith(prompt)
        or tree(c,c['ROOT']) or json.loads((source/'baseline.json').read_text())!={}
        or tree(c,source/'work')!={'index.html':expected}):
        raise ValueError('输入、基线或网页摘要不匹配，禁止复用')
    return (source/'work/index.html').read_bytes(),(source/'result.md').read_text()
