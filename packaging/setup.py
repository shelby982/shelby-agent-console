"""Per-user DSH bundle manager. Never remove task or project directories."""
import hashlib,json,os,shutil,subprocess,sys,tempfile
from pathlib import Path
here=Path(__file__).resolve().parent
home=Path.home()
base=home/'Library/Application Support/Shelby Console'
target=base/'app'
workspace=home/'Shelby Workspace'
profile=Path(os.environ.get('DSH_HOME',home/'.dsh'))/'profiles/desktop'
app=Path('/Applications/DeepSeek Harness.app/Contents')
mode=sys.argv[1]
os.umask(0o077)

def check(condition,msg):
    if not condition:raise ValueError(msg)

def verify(root):
    manifest=json.loads((here/'files.json').read_text())
    for name,digest in manifest.items():
        f=root/name
        check(not f.is_symlink() and f.is_file() and hashlib.sha256(f.read_bytes()).hexdigest()==digest,'文件丢失或已变更 '+name)
    return manifest

def register(*args):
    subprocess.run([sys.executable,'-I',target/'desktop/install.py',*args],check=True)

def run():
    print('Shelby    /    Agent 调度台    1.0.0\n')
    check(not base.is_symlink() and not target.is_symlink(),'安装位置不可使用软链接')
    if mode=='remove':
        if not target.exists():return print('本机尚未安装此版本。')
        check((target/'.shelby-console').is_file(),'目录来源不明，已停止')
        plist=home/'Library/LaunchAgents/local.shelby.agentctl.plist'
        if plist.exists():
            import plistlib
            if str(target/'desktop/service.py') in plistlib.loads(plist.read_bytes()).get('ProgramArguments',[]):
                subprocess.run([sys.executable,'-I',target/'desktop/service.py','remove'],check=True)
        register('--remove')
        dest=Path(tempfile.mkdtemp(prefix='Shelby-',dir=home/'.Trash' if (home/'.Trash').is_dir() and os.access(home/'.Trash',os.W_OK) else base))
        target.rename(dest/'app')
        print('已注销插件，程序已移至',dest,'。项目、历史和账号均保留。')
        return
    files=verify(here/'app')
    print('✓ 安装包完整    Python',sys.version.split()[0])
    os.environ['PATH']=str(home/'bin')+':'+str(home/'.local/bin')+':'+os.environ['PATH']+':'+str(app/'Resources/runtime/cli/bin')+':/Applications/ChatGPT.app/Contents/Resources/codex-cli/bin'
    for exe in ('dsh','codex','node'):
        print(exe,shutil.which(exe) or '未检测到')
    check((profile/'package.json').is_file(),'请先安装并打开 DeepSeek Harness，完成初始化后退出。')
    host=app/'MacOS/DeepSeek Harness'
    check(host.is_file(),'请将 DeepSeek Harness.app 安装到 /Applications。')
    probe="""const {createRequire}=require('node:module')
const cli='/Applications/DeepSeek Harness.app/Contents/Resources/app.asar/dsh/node_modules/@deepseek-ai/dsh-desktop-host/lib/cli.js'
const lib=createRequire(cli).resolve('@deepseek-ai/dsh-tools')
import(require('node:url').pathToFileURL(lib)).then(m=>{if(typeof m.defineTool!=='function')process.exit(1);console.log('READY')})"""
    proc=subprocess.run([host,'-e',probe],env=dict(os.environ,ELECTRON_RUN_AS_NODE='1'),capture_output=True,timeout=20)
    check(proc.returncode==0 and b'READY' in proc.stdout,'DSH 桌面接口与此版本不兼容，未修改插件配置。')
    doc=json.loads((profile/'package.json').read_text())
    name='@dsh-local/poteto-agentctl'
    spec=doc['dependencies'].get(name)
    check(not spec or spec=='link:'+str(target/'desktop'),'已有其他来源的调度台，未覆盖。')
    print('✓ DSH 配置可用')
    if mode=='check':
        if target.exists():verify(target)
        print('已注册' if spec else '待安装')
        return
    check(mode=='install','未知操作')
    check(not workspace.is_symlink() and not (workspace/'.agentctl').is_symlink(),'工作区不能为软链接')
    workspace.mkdir(exist_ok=True,mode=0o700)
    base.mkdir(parents=True,exist_ok=True)
    check(not target.exists() or (target/'.shelby-console').is_file(),'安装目录已有其他文件，未覆盖')
    with tempfile.TemporaryDirectory(dir=base) as tmp:
        stage=Path(tmp)/'next'
        for name in files:
            dest=stage/name
            dest.parent.mkdir(parents=True,exist_ok=True)
            shutil.copy2(here/'app'/name,dest)
        verify(stage)
        (stage/'agentctl').chmod(0o700)
        (stage/'.shelby-console').write_text('1.0.0')
        (stage/'desktop/python-path').write_text(sys.executable)
        backup=base/'previous'
        if target.exists():
            if backup.exists():backup.rename(base/('previous-'+os.urandom(4).hex()))
            target.rename(backup)
        try:
            stage.rename(target)
            register()
        except Exception:
            if target.exists():target.rename(stage)
            if backup.exists():backup.rename(target)
            raise
    print('✓ 安装完成。重新打开 DeepSeek Harness，在侧栏或「更多」选择 Agent 调度台。\n默认工作区',workspace)
if __name__=='__main__':
    try:run()
    except Exception as e:sys.exit('未完成 · '+str(e))
