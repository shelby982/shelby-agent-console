"""Expose verified dependencies separately from an unfinished integration."""
import hashlib,json,re,runpy,sqlite3
from pathlib import Path

def checked(root,name,sha):
    path=root/name
    if not path.is_relative_to(root) or path.resolve()!=path or not path.is_file():
        return None
    raw=path.read_bytes()
    return raw if hashlib.sha256(raw).hexdigest()==sha else None

def captions(root,files):
    rows={}
    for name,sha in files.items():
        if not name.endswith('.md'):continue
        try:
            data=checked(root,name,sha)
            if not data:continue
            for line in data.decode().splitlines():
                cells=[part.strip() for part in line.strip('|').split('|')]
                if len(cells)==4 and cells[0].lower().endswith(('.png','.jpg','.jpeg')):
                    rows[cells[0]]=(cells[1]+' · '+cells[3])[:600]
        except (OSError,UnicodeError):
            continue
    return rows

def gaps(base,tasks,t):
    if t.get('write') or t['state'] in ('running','reviewing','completed') or not t.get('plan'):
        return {}
    if not re.search(r'缺图[^。；]{0,80}(?:失败|不通过)|(?:全部|所有)图片必须齐全',t.get('accept','')):
        return {}
    out={}
    for key in t.get('deps',[]):
        if key not in tasks:continue
        dep=tasks[key]
        gate=dep.get('delivery',{}).get('gate',{})
        if dep['state']!='completed' or not gate.get('regression') or dep.get('plan')!=t['plan']:continue
        if not any(n.lower().endswith(('.png','.jpg','.jpeg')) for n in gate.get('changed',[])):continue
        try:
            raw=checked(base,gate['review']+'/regression/report.json',gate['regression'])
            if not raw:raise ValueError()
            report=json.loads(raw)
            if report['contract'].get('profiles')!=['images']:continue
            missing=[]
            for name,sha in report['files'].items():
                if not name.endswith('.md'):continue
                data=checked(base.parent,name,sha)
                if not data:raise ValueError()
                for line in data.decode().splitlines():
                    match=re.match(r'^\|\s*(\d+)\s+(?:未取图|缺图|待补图)[，, ]*([^|]*)\|',line)
                    if match:missing.append(match[1]+' '+match[2].strip()[:100])
            if missing:out[key]='待补原图 · '+'、'.join(missing)
        except (OSError,ValueError,KeyError,TypeError):
            out[key]='图片来源记录待复验'
    return out

def collect(c,tasks,t):
    reasons=gaps(c['BASE'],tasks,t)
    if not reasons:return
    receipt=runpy.run_path(str(Path(__file__).with_name('receipt.py')))['receipt']
    images=[]
    reports=[]
    for k in t['deps']:
        dep=tasks[k]
        if dep['state']!='completed' or dep.get('plan')!=t['plan']:continue
        try:
            proof=receipt(c,k)
            run=dep['delivery']
            if dep['write']:
                check=proof['checks']
                if check['contract'].get('profiles')!=['images']:continue
                notes=captions(c['ROOT'],check['files'])
                for file,sha in sorted(check['files'].items()):
                    if file in proof['changedSince'] or not file.lower().endswith(('.png','.jpg','.jpeg')):continue
                    try:valid=checked(c['ROOT'],file,sha)
                    except OSError:continue
                    if valid:
                        images.append(dict(file=file,hash=sha,task=k,caption=notes.get(Path(file).name,'')))
            else:
                last=dep['runs'][-1]
                if last.get('verdict')!='PASS' or last['agent']==run['agent'] or dep['runs'][-2]!=run:continue
                raw=checked(c['BASE'],run['path']+'/result.md',run['method']['resultHash'])
                if raw:
                    body=raw.decode().split('\n### 验证结果')[0].strip()
                    reports.append(dict(task=k,title=dep['title'],text=body[:12000]))
        except (ValueError,OSError,KeyError,IndexError,sqlite3.Error,c['Error']):
            continue
    if not images and not reports:return
    return dict(id='partial-'+t['id'],work=t.get('need',{}).get('id'),name=t['title'],
                plan=t['plan'],task=t['id'],partial=True,accept='、'.join(reasons.values()),
                file=' '.join(i['file'] for i in images),images=images,reports=reports,
                status='部分可用',versions=[],current=None,stale=[],level=1)
