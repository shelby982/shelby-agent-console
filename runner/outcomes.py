"""Project-local publication history. Read paths are derived from verified receipts."""
import difflib,hashlib,json,re,os,tempfile
from html.parser import HTMLParser
from pathlib import Path

def digest(data):
    return hashlib.sha256(data).hexdigest()

def blob(base,key):
    if not re.fullmatch('[a-f0-9]{64}',key):
        raise ValueError('无效内容版本')
    p=base/'outcomes'/key
    if p.resolve()!=p:
        raise ValueError('成果存储路径重定向')
    return p

def snapshot(base,site,files):
    for name,key in files.items():
        if Path(name).name!=name or not name.endswith(('.pdf','.html')):
            raise ValueError('成果文件名不合法')
        p=site/name
        if p.resolve()!=p or not p.is_file():
            raise ValueError('成果路径发生变化')
        data=p.read_bytes()
        if digest(data)!=key:
            raise ValueError('登记期间成果已变化 '+name)
        dst=blob(base,key)
        dst.parent.mkdir(mode=0o700,exist_ok=True)
        if dst.exists():
            if digest(dst.read_bytes())!=key:
                raise ValueError('成果快照损坏')
            continue
        with tempfile.NamedTemporaryFile(dir=dst.parent,delete=False) as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(f.name,dst)

class Reader(HTMLParser):
    def __init__(self):
        super().__init__()
        self.lines=[]
        self.skip=0
    def handle_starttag(self,tag,attrs):
        if tag in ('style','script','head','noscript'):self.skip+=1
    def handle_endtag(self,tag):
        if tag in ('style','script','head','noscript'):self.skip=max(0,self.skip-1)
    def handle_data(self,data):
        if not self.skip and data.strip():self.lines.append(' '.join(data.split()))

def extract(data,name):
    if name.endswith('.pdf'):
        return ['PDF · '+str(len(data))+' 字节 · '+digest(data)[:12]]
    reader=Reader()
    reader.feed(data[:2000000].decode('utf8','replace'))
    return reader.lines

def history(base,groups):
    rows={}
    for f in [*base.glob('P*.receipt.json'),*base.glob('P*.delivery.json')]:
        pid=f.name.split('.')[0]
        if pid not in groups or f.resolve()!=f:continue
        record=json.loads(f.read_text())
        if record.get('plan')!=pid or record.get('status')!='PASS':continue
        version=digest(json.dumps(record['files'],sort_keys=True).encode())[:16]
        if record.get('version')!=version or f.name not in (pid+'.delivery.json',pid+'.'+version+'.receipt.json'):continue
        rows[pid,version]=record
    return sorted(rows.values(),key=lambda x:x['checked'])

def catalog(c,tasks,db):
    base=c['BASE']
    d=c['delivery_module']()
    if not d['settings'](base):return dict(items=[],configured=False)
    policy=c['gate_module']()['profiles']['project']['policy'](c)
    if not policy:return dict(items=[],configured=False)
    manifest=d['requirements'](base)
    groups={}
    for t in tasks.values():
        if t.get('plan'):groups.setdefault(t['plan'],[]).append(t)
    records=history(base,groups)
    latest=None
    for pid in reversed(list(dict.fromkeys(r['plan'] for r in records))):
        report=d['summary'](c['ROOT'],base,policy,groups[pid])
        if report['status']=='PASS':
            latest=report
            break
    items=[]
    for key,spec in manifest.items():
        name=spec['file']
        versions=[]
        for rec in records:
            group=groups[rec['plan']]
            if name not in rec['files'] or group[0].get('requirements',manifest).get(key,{}).get('file')!=name:continue
            sha=rec['files'][name]
            need=group[0].get('need') or {}
            owner=need.get('id')
            signed=any(s['plan']==rec['plan'] and s['version']==rec['version'] for s in db['items'].get(owner,{}).get('signoffs',[]))
            current=bool(latest and latest['plan']==rec['plan'] and latest['version']==rec['version'])
            writes=not need or key in need['fields']['scope']
            refs=[x for x in need.get('inputs',[]) if x['id']!=key]
            if versions and not writes:
                refs=versions[-1]['inputs']
                owner=versions[-1]['work']
                signed=versions[-1]['signed'] and versions[-1]['hash']==sha
            if not versions and not writes:
                owner=None
                signed=False
                refs=[]
            v=dict(hash=sha,plan=rec['plan'],bundle=rec['version'],at=rec['checked'],work=owner,
                   signed=signed,current=current,stored=blob(base,sha).is_file(),inputs=refs)
            if versions and versions[-1]['hash']==sha:
                if not versions[-1]['current']:versions[-1].update(v)
            else:versions.append(v)
        current=next((i for i,v in enumerate(versions) if v['current']),None)
        top=versions[current] if current is not None else None
        status=('已确认' if top['signed'] else '已验证') if top else ('待更新' if versions else '草稿')
        level=1 if name=='index.html' else 3 if name=='materials-index.html' else 2
        items.append(dict(id=key,name=spec['name'],file=name,level=level,accept=spec['accept'],
                          versions=versions,current=current,status=status,stale=[]))
    trusted={x['id']:x['versions'][x['current']]['hash'] for x in items if x['current'] is not None}
    for _ in items:
        for x in items:
            if x['current'] is None:continue
            refs=x['versions'][x['current']]['inputs']
            x['stale']=[r['id'] for r in refs if trusted.get(r['id'])!=r['hash']]
            if x['stale']:
                x['status']='待更新'
                trusted.pop(x['id'],None)
    return dict(items=sorted(items,key=lambda x:x['level']),configured=True,plan=latest and latest['plan'],
                directory=policy['directory'],latest=list(groups)[-1] if groups else None)

def inputs(data,selected):
    found=[]
    for x in data['items']:
        if x['id'] not in selected or x['status'] not in ('已确认','已验证'):continue
        v=x['versions'][x['current']]
        found.append(dict(id=x['id'],name=x['name'],file=data['directory']+'/'+x['file'],hash=v['hash'],version=v['bundle']))
    if {r['id']:r['hash'] for r in found}!=selected:
        raise ValueError('引用成果已变化或不可用，请重新选择')
    return found

def preview(c,data,body):
    x=next((x for x in data['items'] if x['id']==body['id']),None)
    if not x:raise ValueError('成果不存在')
    def lines(i):
        if type(i)!=int or not 0<=i<len(x['versions']):raise ValueError('版本不存在')
        v=x['versions'][i]
        p=blob(c['BASE'],v['hash'])
        if not p.is_file() and v['current']:p=c['ROOT']/data['directory']/x['file']
        if p.resolve()!=p or not p.is_file():return None
        raw=p.read_bytes()
        if digest(raw)!=v['hash']:raise ValueError('版本内容变化，请刷新')
        return extract(raw,x['file'])
    i=body['index']
    current=lines(i)
    if x['versions'][i]['hash']!=body['hash']:raise ValueError('版本列表已更新')
    prior=lines(i-1) if i and current else None
    delta='无可比较的上一版快照'
    if prior is not None:
        delta='\n'.join(difflib.unified_diff(prior[:3000],current[:3000],n=1,lineterm=''))[:10000] or '预览范围内未发现文字变化'
    return dict(text='\n'.join(current)[:24000] if current is not None else '此历史版本仅有回执，未存储原文',diff=delta)

def baseline(c,data):
    if not data.get('plan'):return
    files={x['file']:x['versions'][x['current']]['hash'] for x in data['items'] if x['current'] is not None}
    snapshot(c['BASE'],c['ROOT']/data['directory'],files)

def verify_inputs(c,need):
    if not need.get('inputs'):return
    project=c['gate_module']()['profiles']['project']['policy'](c)
    manifest=c['delivery_module']()['requirements'](c['BASE'])
    for ref in need['inputs']:
        if ref['id'] in need['fields']['scope']:continue
        spec=manifest.get(ref['id'])
        if not project or not spec:raise ValueError('引用配置已变化')
        p=c['ROOT']/project['directory']/spec['file']
        if p.resolve()!=p or not p.is_file() or digest(p.read_bytes())!=ref['hash']:
            raise ValueError('引用成果已变化，请复核 '+ref['name'])
