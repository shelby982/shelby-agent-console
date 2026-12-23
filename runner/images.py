"""Explicit, project-relative image delivery contract. No executable project hooks."""
from pathlib import Path
import hashlib, json, re

FORMATS={'.png':'PNG','.jpg':'JPEG','.jpeg':'JPEG'}

def validate(spec):
    files=spec.get('files')
    if set(spec)!={'profiles','files'} or spec['profiles']!=['images'] or not isinstance(files,list) or not 1<=len(files)<=64:
        raise ValueError('图片验收需要独立的文件清单')
    for name in files:
        if (not isinstance(name,str) or not name or len(name)>500 or Path(name).is_absolute()
                or str(Path(name))!=name or any(s.startswith('.') for s in Path(name).parts)
                or re.search(r'[\\\x00-\x1f]',name) or Path(name).suffix.lower() not in (*FORMATS,'.md')):
            raise ValueError('无效图片或来源说明路径')
    if len(set(files))!=len(files) or not any(Path(n).suffix.lower() in FORMATS for n in files):
        raise ValueError('至少指定一张图片，且文件不可重复')
    return spec

def inspect(root,spec):
    from PIL import Image
    rows={}
    for name in validate(spec)['files']:
        f=root/name
        if f.resolve()!=f or not f.is_file() or not 0<f.stat().st_size<=48*1024*1024:
            raise ValueError('文件缺失、重定向或大小异常 '+name)
        suffix=f.suffix.lower()
        row=rows[name]=dict(sha256=hashlib.sha256(f.read_bytes()).hexdigest())
        if suffix=='.md':
            if not f.read_text(encoding='utf8').strip():raise ValueError('来源说明为空')
            continue
        try:
            with Image.open(f,formats=[FORMATS[suffix]]) as im:
                w,h=im.size
                if min(w,h)<16 or w*h>24000000 or getattr(im,'n_frames',1)!=1:
                    raise ValueError('尺寸超限或非静态图')
                row.update(width=w,height=h,format=im.format)
                im.verify()
            with Image.open(f,formats=[FORMATS[suffix]]) as im:
                im.load()
                if 'A' in im.getbands() and not im.getchannel('A').getbbox():raise ValueError('全透明')
                if all(a==b for a,b in im.convert('RGB').getextrema()):raise ValueError('纯色空图')
        except (OSError,SyntaxError,ValueError,Image.DecompressionBombError) as e:
            raise ValueError('图片验收失败 '+name+' '+str(e)) from e
    return dict(ok=True,files=rows)

def restore(c,t,spec,bundle,pin):
    src=Path(bundle)
    old=t['runs'][-1]
    revision=(t['state']=='rework' and old.get('review') and old.get('verdict')=='REWORK'
              and len(t['runs'])>=2 and t['runs'][-2].get('imageRecovery'))
    if revision:
        old=t['runs'][-2]
    folder=c['BASE']/old['path']
    if ((not revision and t['state']!='failed') or old.get('review') or old['agent']!=t['agent']
        or (not revision and '缺少受信任的运行验证配置' not in t['history'][-1][-1])
        or not old.get('method',{}).get('resultHash') or folder.resolve()!=folder
        or folder.parent!=c['BASE']/'runs'/t['id'] or src.resolve()!=src or src.is_relative_to(c['ROOT'])):
        raise ValueError('只允许复验缺少配置的隔离图片副本')
    c['capabilities']()['validate'](folder,old)
    baseline=json.loads((folder/'baseline.json').read_text())
    if c['gate_module']()['tree'](c,c['ROOT'])!=baseline or set(baseline).intersection(spec['files']):
        raise ValueError('工作区已变化或将覆盖已有文件')
    report=inspect(src,spec)
    if hashlib.sha256(json.dumps(report,sort_keys=True).encode()).hexdigest()!=pin:
        raise ValueError('图片包摘要不符')
    reused=[n for n,v in report['files'].items() if (folder/'work'/n).is_file() and c['gate_module']()['digest'](folder/'work'/n)==v['sha256']]
    if not reused:raise ValueError('未复用原副本')
    return baseline,report,reused,old["path"]
