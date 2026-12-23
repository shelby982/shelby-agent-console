"""Build a portable DSH desktop bundle from release inputs only."""
import tempfile,subprocess,shutil,hashlib,json,zipfile,os
from pathlib import Path
src=Path(__file__).resolve().parents[1]
os.chdir(src)
subprocess.run(['node','desktop/build.mjs'],check=True)
out=src/'dist/Shelby-Mac-1.0.0.zip'
out.parent.mkdir(exist_ok=True)
with tempfile.TemporaryDirectory() as tmp:
    top=Path(tmp)/'Shelby 1.0.0'
    dest=top/'app'
    if not Path('runner/node_modules/playwright-core/LICENSE').is_file():raise SystemExit('请先运行 npm ci --prefix runner')
    names='agentctl dashboard.py planning.py dsh-stored.yml dsh-plugin/index.mjs dsh-plugin/cordis.patch.yml board/app.js board/index.html board/style.css desktop/client.js desktop/index.mjs desktop/icon.svg desktop/package.json desktop/cordis.patch.yml desktop/journal.html runner/package.json runner/package-lock.json'.split()
    for glob in ['desktop/*.py','desktop/locale/*.json','runner/*.py','runner/*.swift','runner/*.cjs','runner/*.js','runner/node_modules/playwright-core/**/*']:
        names.extend(str(p) for p in src.relative_to(src).glob(glob) if p.is_file() and not p.name.startswith('.'))
    for name in names:
        p=dest/name
        p.parent.mkdir(exist_ok=True,parents=True)
        shutil.copyfile(name,p)
    (dest/'agentctl').chmod(0o755)
    files={}
    for name in names:
        data=(dest/name).read_bytes()
        files[name]=hashlib.sha256(data).hexdigest()
    (top/'files.json').write_text(json.dumps(files,indent=1,sort_keys=True))
    shutil.copyfile('packaging/setup.py',top/'setup.py')
    shutil.copyfile('packaging/start.html',top/'00 使用指南.html')
    for name,mode in [('01 安装或升级','install'),('02 环境检查','check'),('03 卸载','remove')]:
        p=top/(name+'.command')
        p.write_text(Path('packaging/launch').read_text().replace('MODE',mode))
        p.chmod(0o755)
    with zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED) as z:
        for p in sorted(top.rglob('*')):
            if p.is_file():z.write(p,p.relative_to(tmp))
    out.with_suffix('.sha256').write_text(hashlib.sha256(out.read_bytes()).hexdigest()+'  '+out.name+'\n')
    print(out,out.stat().st_size,len(files))
