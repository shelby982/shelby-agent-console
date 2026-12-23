"""Recompute the Snake acceptance result from raw samples and network evidence."""
import json
from pathlib import Path
import runpy
import sys
from zipfile import ZipFile

ROOT=Path(__file__).resolve().parents[1]


def audit(root,key):
    v=runpy.run_path(str(ROOT/'runner/verify.py'))
    base=root/'.agentctl'
    task=json.loads((base/'tasks.json').read_text())[key]
    delivery=task['delivery']
    report,out=v['inspect'](root,key,delivery['evidence'],delivery['manifest'])
    def require(value,message):
        if not value:
            raise ValueError(message)
    require(report['task']==key and report['id']==delivery['evidence'] and report['status']=='PASS','证据归属或状态错误')
    require(v['digest']((base/delivery['path']/'result.md').read_bytes())==delivery['resultHash'],'交付被更改')
    review=task['runs'][-1]
    require(task['state']=='completed' and review['review'] and review.get('verdict')=='PASS' and
            task['runs'][-2]==delivery and review['agent']!=task['agent'],'缺少对应独立验收')
    require((base/review['path']/'result.md').read_text().splitlines()[0].strip()=='PASS','审查结论不匹配')
    with ZipFile(out/'trace.zip') as z:
        require(z.testzip() is None,'轨迹包损坏')
        requests=[json.loads(line)['snapshot'] for line in z.read('trace.network').splitlines()]
    origin=json.loads((out/'environment.json').read_text())['origin']
    require({r['request']['url'] for r in requests if r['response']['status']==200}==
            {origin+'/snake/'+n for n in ['index.html','main.js','game.js','style.css']},'必要资源未加载')
    require(not json.loads((out/'console.json').read_text())['errors'],'控制台异常')
    samples=json.loads((out/'samples.json').read_text())
    require([s['step'] for s in samples]==['load','R','ArrowDown','Space','pause','Space','R','ArrowUp','end',
            'ArrowDown','ArrowLeft','ArrowUp','ArrowRight','s','a','w','d'],'按键序列异常')
    for s,wait in zip(samples,[0,0,200,0,500,300,0,2000,300]+[175]*8):
        require(s['wait']==wait and wait<=s['elapsed']<=wait+100,'采样时间异常')
    start,reset,down,paused,after,resume,restart,end,stable,*keys=[s['value'] for s in samples]
    require(len(start['snake'])==3 and start['score']==0 and not start['gameOver'],'初始状态错误')
    require(down['snake'][0]['y']==reset['snake'][0]['y']+1,'方向错误')
    require(paused['paused'] and paused==after and not resume['paused'] and after['snake']!=resume['snake'],'暂停或恢复异常')
    require(restart['score']==0 and len(restart['snake'])==3,'重置异常')
    require(end['gameOver'] and stable==end,'结束后状态变化')
    require(all(k['scrollY']==0 for k in keys),'页面滚动')
    checks=json.loads((out/'test-results.json').read_text())
    require(len(checks)==10 and all(c['ok'] and c['expected']==c['actual'] for c in checks),'断言异常')
    require('fail 0' in (out/'unit.log').read_text() and report['unitPassed']>=16,'单测未通过')
    return dict(status='PASS',task=key,run=report['id'],files=len(report['files']),samples=len(samples),
                requests=len(requests),checks=len(checks),review=review['agent'])


if __name__=='__main__':
    print(json.dumps(audit(Path.cwd().resolve(),sys.argv[1])))
