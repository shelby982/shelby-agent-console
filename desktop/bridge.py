"""One desktop request per process, scoped to a registered local project."""
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
import uuid

ROOT = Path(__file__).resolve().parents[1]
REGISTRY = Path.home() / ".config" / "agentctl" / "workspaces"


def projects():
    result = {"default": Path.home()/"Shelby Workspace"}
    for entry in sorted(REGISTRY.glob("*.json")):
        if entry.is_symlink() or not entry.is_file():
            continue
        path = Path(json.loads(entry.read_text()))
        if path.is_absolute() and path not in result.values():
            result[entry.stem] = path
    return result


def choose():
    script = '''try
    set projectDir to choose folder with prompt "添加可信项目，允许 Agent 调度台读取任务并在此执行计划"
    return POSIX path of projectDir
on error number -128
    return ""
end try'''
    output = subprocess.check_output(["/usr/bin/osascript", "-e", script], text=True)
    path = output.removesuffix("\n")
    if not path:
        return None
    root = Path(path).resolve(strict=True)
    if not root.is_dir() or root == Path("/") or (root / ".agentctl").is_symlink():
        raise ValueError("请选择有效的项目目录")
    for key, known in projects().items():
        if root == known:
            return key
    REGISTRY.mkdir(mode=0o700, parents=True, exist_ok=True)
    key = uuid.uuid4().hex
    tmp = REGISTRY / (key + ".tmp")
    with tmp.open("x") as stream:
        json.dump(str(root), stream)
    tmp.rename(tmp.with_suffix(".json"))
    return key


def request(body):
    if not isinstance(body, dict):
        raise ValueError("无效请求")
    if body.get("action") == "choose":
        return {"selected": choose()}
    known = projects()
    if body.get("action") in ("schedules", "schedule", "toggle","watch","watchStatus","policy","setPolicy"):
        service = runpy.run_path(str(ROOT/"desktop/service.py"))
        return service["api"](body, known)
    if body.get("action")=="needOverview":
        result=[]
        module=runpy.run_path(str(ROOT/"desktop/needs.py"))
        for key,project in known.items():
            try:
                if project.resolve()!=project or (project/'.agentctl').is_symlink():
                    continue
                db=module["load"](project/'.agentctl')
                result.extend(dict(workspace=key,name=project.name,id=x['id'],goal=x['versions'][-1]['fields']['goal'][:180],revision=len(x['versions'])) for x in db["items"].values())
            except (OSError,ValueError,KeyError):
                continue
        return dict(items=result)
    if body.get("action") == "projects":
        return {"projects": [{"key": key, "path": str(path),
                "name": path.name}
                for key, path in known.items()]}
    root = known.get(body.get("workspace", "default"))
    if not root or not root.is_dir() or root.resolve() != root:
        raise ValueError("工作区不可用，请重新选择")
    base = root / ".agentctl"
    if base.is_symlink():
        raise ValueError("不支持符号链接状态目录")
    base.mkdir(mode=0o700, exist_ok=True)
    # agentctl captures its cwd at import. Only load code from the installation.
    previous = Path.cwd()
    try:
        os.chdir(root)
        ctl = runpy.run_path(str(ROOT / "agentctl"))
        dashboard = runpy.run_path(str(ROOT / "dashboard.py"))
        if body.get("action") in ("methodList","methodPin","methodPreview"):
            return ctl["capabilities"]()["settings"](ctl,body)
        if body.get('action')=='sitePublish':
            ctl['request']=runpy.run_path(str(ROOT/'desktop/needs.py'))['request']
            return runpy.run_path(str(ROOT/'desktop/publish.py'))['request'](ctl,body)
        if str(body.get("action","")).startswith("need"):
            return runpy.run_path(str(ROOT/"desktop/needs.py"))["request"](ctl,body)
        if body.get("action") in ("deliveryList","deliveryOpen","deliveryFeedback","deliveryCheck"):
            return runpy.run_path(str(ROOT/"desktop/deliveries.py"))["request"](ctl,body,dashboard["command"])
        if body.get("action") in ("qaAppend","qaDraft","qaRecord","qaRun","proof","evidence","feedback","verify","focus","daily","previewGame","issues","repair","retest","resolve"):
            return runpy.run_path(str(ROOT/"runner/center.py"))["api"](root,body,dashboard["command"])
        return dashboard["handle"](root, ctl["queue"], ctl["plan_snapshot"], body)
    finally:
        os.chdir(previous)


if __name__ == "__main__":
    os.umask(0o077)
    try:
        if Path.cwd().resolve() != ROOT:
            raise ValueError("项目目录不匹配")
        result = request(json.load(sys.stdin))
    except Exception as exc:
        result = {"error":str(exc)[:500]}
    print(json.dumps(result,ensure_ascii=False))
