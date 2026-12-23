"""Named, explicit source copies. Never apply or execute a proposal implicitly."""
from pathlib import Path
import hashlib
import json
import os
import re
import tempfile
import subprocess


def content(root,name):
    p=root/name
    if not name or Path(name).is_absolute() or any(x.startswith(".") for x in name.split("/")) or p.resolve()!=p:
        raise ValueError("文件必须是项目内的普通相对路径")
    if not p.is_file() or p.stat().st_size>8*1024**2:
        raise ValueError("无法复制文件 "+name)
    return p.read_bytes()


def sha(data):
    return hashlib.sha256(data).hexdigest()


def link_errors(root,edits):
    changed=[n for n in edits if n.endswith((".js",".mjs"))]
    if not changed:
        return []
    sources={}
    total=0
    for directory,dirs,files in os.walk(root):
        dirs[:]=[n for n in dirs if not n.startswith(".") and n not in ("node_modules","venv","__pycache__")]
        for filename in files:
            if not filename.endswith((".js",".mjs")) or filename.startswith("."):
                continue
            name=(Path(directory)/filename).relative_to(root).as_posix()
            raw=edits[name] if name in edits else content(root,name)
            total+=len(raw)
            if total>32*1024**2:
                return ["模块检查超过 32 MiB，未合入"]
            sources[name]=raw.decode()
    for name in changed:
        sources[name]=edits[name].decode()
    try:
        result=subprocess.run(["node","--no-warnings","--experimental-vm-modules",str(Path(__file__).with_name("link.cjs"))],
            input=json.dumps(dict(files=sources,changed=changed)),capture_output=True,text=True,timeout=15)
    except subprocess.TimeoutExpired:
        return ["模块链接超时"]
    return [result.stderr[:500]] if result.returncode else []


def manage(core,args):
    root=core["ROOT"]
    parent=core["BASE"]/"lanes"
    if not re.fullmatch("[a-zA-Z0-9_-]{1,50}",args.name) or parent.resolve()!=parent:
        raise ValueError("无效工作区名称")
    slot=parent/args.name
    work=slot/"work"
    state=slot/"baseline.json"
    if work.resolve()!=work or state.resolve()!=state:
        raise ValueError("隔离目录不能重定向")
    with core["lock"]("workspace.lock",shared=not args.apply),core["lock"]("lanes.lock"):
        if args.files:
            if args.apply:
                raise ValueError("先建立副本并检查差异")
            data={name:content(root,name) for name in args.files}
            work.mkdir(parents=True)
            for name,value in data.items():
                path=work/name
                path.parent.mkdir(parents=True,exist_ok=True)
                path.write_bytes(value)
            core["save"](state,json.dumps({k:sha(v) for k,v in data.items()}))
        base=json.loads(state.read_text())
        if (work/".agentctl").is_symlink():
            raise ValueError("非法副本队列")
        (work/".agentctl").mkdir(exist_ok=True)
        with core["lock"](str(work/".agentctl/workspace.lock")):
            edits={}
            conflicts=[]
            for name,original in base.items():
                value=content(work,name)
                if sha(value)==original:
                    continue
                edits[name]=value
                if sha(content(root,name))!=original:
                    conflicts.append(name)
            module_errors=link_errors(root,edits)
            if args.apply:
                if module_errors:
                    raise ValueError("模块链接失败 "+str(module_errors))
                if conflicts:
                    raise ValueError("原文件已变化，拒绝覆盖 "+str(conflicts))
                # Only selected files may enter the source tree. Preserve file mode.
                for name,value in edits.items():
                    target=root/name
                    with tempfile.NamedTemporaryFile(dir=target.parent,delete=False) as f:
                        f.write(value)
                        os.fchmod(f.fileno(),target.stat().st_mode & 0o777)
                    os.replace(f.name,target)
                    base[name]=sha(value)
                core["save"](state,json.dumps(base))
            print(json.dumps(dict(work=str(work),changed=list(edits),conflicts=conflicts,
                                  moduleErrors=module_errors,applied=args.apply),ensure_ascii=False))


def snapshot(core,folder,scope=None,selection=None):
    import shutil
    root=core["ROOT"]
    if selection is not None:
        names=selection
    elif scope:
        names={}
        for name in [*scope["inputs"],scope["entry"]]:
            src=root/name
            if src.resolve()!=src:
                raise ValueError("报告输入重定向")
            if name==scope["entry"] and not src.exists():
                continue
            if not src.is_file():
                raise ValueError("缺少报告输入 "+name)
            names[name]=(0,src.stat().st_size)
    else:
        names=core["inventory"]()
    if names is None or sum(v[1] for v in names.values())>256*1024**2:
        raise ValueError("自动副本超过 15000 个文件或 256 MiB，请使用具名副本缩小范围")
    work=folder/"work"
    work.mkdir()
    base={}
    for name in names:
        src=root/name
        if src.resolve()!=src:
            raise ValueError("副本来源重定向 "+name)
        dest=work/name
        dest.parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(src,dest)
        base[name]=sha(dest.read_bytes())
    core["save"](folder/"baseline.json",json.dumps(base))
    return work,base


def merge(core,work,base,regression=None,journal=None,directory=None):
    root=core["ROOT"]
    current=core["inventory"](work)
    if current is None or set(base)-set(current):
        raise ValueError("存在删除或未纳入快照的变更，请检查保留的工作副本")
    edits={}
    prior={}
    for name in current:
        path=work/name
        if path.resolve()!=path:
            raise ValueError("副本文件重定向")
        if sha(path.read_bytes())==base.get(name):
            continue
        value=content(work,name)
        target=root/name
        if target.resolve()!=target or target.is_symlink():
            raise ValueError("目标路径重定向")
        if target.exists():
            previous=content(root,name)
            if sha(previous)!=base.get(name):
                raise ValueError("集成冲突，拒绝覆盖 "+name)
            prior[name]=(previous,target.stat().st_mode & 0o777)
        elif name in base:
            raise ValueError("原文件已删除 "+name)
        edits[name]=value
    if directory:
        errors=link_errors(root/directory,{k[len(directory)+1:]:v for k,v in edits.items()})
    else:
        errors=link_errors(root,edits)
    if errors:
        raise ValueError("模块链接失败 "+str(errors))
    applied=[]
    if journal:
        journal(edits,prior)
    try:
        for name,value in edits.items():
            target=root/name
            target.parent.mkdir(exist_ok=True,parents=True)
            with tempfile.NamedTemporaryFile(dir=target.parent,delete=False) as f:
                f.write(value)
                f.flush()
                os.fsync(f.fileno())
                os.fchmod(f.fileno(),(work/name).stat().st_mode & 0o777)
            try:
                if name in prior:
                    if content(root,name)!=prior[name][0]:
                        raise ValueError("合入期间文件发生变化 "+name)
                    os.replace(f.name,target)
                else:
                    os.link(f.name,target)
                applied.append(name)
                if journal:
                    journal(None,target.parent)
            finally:
                Path(f.name).unlink(missing_ok=True)
        if regression:
            regression(applied)
    except BaseException:
        if journal:
            journal(None,None)
            raise
        for name in reversed(applied):
            target=root/name
            if target.is_file() and content(root,name)==edits[name]:
                if name in prior:
                    target.write_bytes(prior[name][0])
                    target.chmod(prior[name][1])
                else:
                    target.unlink()
        raise
    return applied
