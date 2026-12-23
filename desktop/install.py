"""Register the local bundle in the existing DSH desktop profile, preserving other bundles."""
from pathlib import Path
import json, os, shutil, sys, tempfile, time

source = Path(__file__).resolve().parent
profile = Path(os.environ.get("DSH_HOME", Path.home()/".dsh"))/"profiles"/"desktop"
manifest = profile/"package.json"
original = manifest.read_bytes()
doc = json.loads(original)
name = json.loads((source/"package.json").read_text())["name"]
bundles = doc["dsh"]["profile"]["bundles"]
deps = doc["dependencies"]
link = profile/"node_modules"/name
spec = "link:" + str(source)
if deps.get(name, spec)!=spec or (os.path.lexists(link) and (not link.is_symlink() or link.resolve()!=source)):
    sys.exit("已有不同来源的同名插件，未覆盖")
if '--remove' in sys.argv:
    bundles[:] = [k for k in bundles if k!=name]
    deps.pop(name,None)
else:
    if name not in bundles:
        bundles.append(name)
    deps[name] = spec
    link.parent.mkdir(parents=True,exist_ok=True)
    if not link.is_symlink():
        link.symlink_to(source,target_is_directory=True)
if doc!=json.loads(original):
    backup = profile/("package.json.bak-agentctl-"+str(time.time_ns()))
    shutil.copy2(manifest,backup)
    print("配置备份",backup)
    with tempfile.NamedTemporaryFile(dir=profile,delete=False) as f:
        f.write((json.dumps(doc,ensure_ascii=False,indent=2)+"\n").encode())
    if manifest.read_bytes()!=original:
        os.unlink(f.name)
        sys.exit("配置已变化，取消写入")
    os.replace(f.name,manifest)
if '--remove' in sys.argv and link.is_symlink():
    link.unlink()
print("已移除桌面插件" if '--remove' in sys.argv else "已注册桌面插件",name)
