import json,os,subprocess,tempfile
from pathlib import Path
with tempfile.TemporaryDirectory() as tmp:
    d=Path(tmp).resolve()
    home=d/'测试 Mac'
    profile=home/'.dsh/profiles/desktop'
    profile.mkdir(parents=True)
    manifest=profile/'package.json'
    before={'dependencies':{'demo':'1'},'dsh':{'profile':{'bundles':['demo']}}}
    manifest.write_text(json.dumps(before))
    env=dict(HOME=str(home),DSH_HOME=str(home/'.dsh'),PATH='/usr/bin:/bin:/usr/sbin:/sbin',ELECTRON_RUN_AS_NODE='1')
    subprocess.run(['ditto','-x','-k','dist/Shelby-Mac-1.0.0.zip',str(d)],check=True)
    top=d/'Shelby 1.0.0'
    def cmd(n):
        subprocess.run([next(top.glob(n+'*.command'))],env=env,check=True)
    cmd('01')
    cmd('02')
    app=home/'Library/Application Support/Shelby Console/app'
    work=home/'Shelby Workspace'
    js="""import {dispatch} from './desktop/index.mjs'
for (let action of ['projects','needList']) {
 const r=await dispatch(new Request('http://localhost/api',{method:'POST',headers:{'content-type':'application/json','x-poteto-client':'desktop-v1'},body:JSON.stringify({action})}))
 let data=await r.json()
 if(data.error)throw Error(data.error)
 console.log(action,Object.keys(data))
 if(action==='projects'&&data.projects[0].path!==process.env.HOME+'/Shelby Workspace')throw Error('workspace')
}"""
    subprocess.run(['/Applications/DeepSeek Harness.app/Contents/MacOS/DeepSeek Harness','--input-type=module','-e',js],env=env,cwd=app,check=True)
    py=(app/'desktop/python-path').read_text()
    def cli(*args):
        return subprocess.check_output([py,'-I',app/'agentctl',*args],env=env,cwd=work,text=True)
    print(cli('create','--agent','dsh','离线验收'))
    cmd('01')
    assert 'T001' in cli('status')
    cmd('03')
    assert json.loads(manifest.read_text())==before and (work/'.agentctl/tasks.json').exists() and not app.exists()
    print('PASS')
