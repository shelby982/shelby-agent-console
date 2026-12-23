"""Static knowledge archive. Run over SSH with one JSON request on stdin."""
import os, sys, json, html, fcntl, tempfile, re, datetime
from pathlib import Path

def remove(path):
    try:path.unlink()
    except FileNotFoundError:pass

def write(path, data):
    with tempfile.NamedTemporaryFile('w',encoding='utf8',dir=path.parent,delete=False) as f:
        f.write(data)
        os.fchmod(f.fileno(),0o644)
    os.replace(f.name,path)

def index(rows):
    cards=[]
    for key,r in sorted(rows.items(),key=lambda pair:pair[1]['time'],reverse=True):
        cards.append('<a href="./'+key+'.html"><time>'+r['time'][:10]+'</time><strong>'+html.escape(r['title'])+'</strong><span>↗</span></a>')
    return HOME.replace('{{count}}', str(len(rows))).replace('{{cards}}', ''.join(cards))

HOME = '<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">\n<title>shelby · 研究与作品</title><style>\n*{box-sizing:border-box}body{margin:auto;max-width:1160px;padding:0 6vw;background:#faf9f5;color:#182a35;font:16px/1.7 system-ui,sans-serif}\nnav,footer,section,article{display:flex;align-items:center;justify-content:space-between;gap:18px}nav,footer{padding:22px 0;font:12px monospace;letter-spacing:.09em}b{font:bold 29px Georgia;letter-spacing:-.05em}b:after{content:".";color:#ea5734}nav,section,article,a{border-bottom:1px solid #c8cdc9}\narticle{padding:60px 0;position:relative}svg{width:39%;color:#205b76}h1{font:normal clamp(48px,6vw,78px)/1.16 Georgia,"Songti SC",serif;letter-spacing:-.04em;margin:20px 0}p,time,footer{color:#536571}small,time{font:13px monospace}small{color:#b53b21}section{padding:24px 0}h2{font-size:20px;margin:0}input{font:inherit;width:42%;border:1px solid #c8cdc9;background:none;padding:9px 14px;border-radius:24px}a{display:grid;grid-template-columns:115px 1fr auto;gap:16px;text-decoration:none;color:inherit;align-items:center;padding:22px 0}a:hover{color:#bb4425}strong{overflow-wrap:anywhere;font-size:19px}#empty{padding:38px 0;border-bottom:1px solid #c8cdc9}[hidden]{display:none}\n@media(max-width:680px){article{display:block;padding:35px 0 12px}svg{width:100%;height:170px}a{grid-template-columns:1fr auto}time{grid-column:1/-1}h1{font-size:44px}section{gap:6px}input{font-size:15px;width:48%}}\n</style><nav><b>shelby</b>PERSONAL ARCHIVE</nav>\n<article><div><small>01\u3000/\u3000FIELD NOTES</small><h1>研究与作品</h1><p>你好，我是 shelby。<br>这里记录我在产品设计、编程和 AI 协作中的实践。</p></div>\n<svg viewBox="0 0 360 260" aria-hidden="true"><circle fill="#eb6038" cx="244" cy="79" r="47"/><g id="lines" stroke="currentColor" fill="none" stroke-width="1.35"></g></svg></article>\n<section><h2>公开成果\u3000<small>{{count}} 篇</small></h2><input id="q" placeholder="搜索标题" aria-label="搜索标题" type="search"></section>\n<main>{{cards}}</main><p id="empty" hidden></p><footer>shelby\u3000/\u3000个人知识库 <span>DESIGN + CODE</span></footer>\n<script>\nfor(let i=0;i<32;i++){let y=i*3.3;document.querySelector(\'#lines\').insertAdjacentHTML(\'beforeend\',\'<path d="M8 \'+(121+y)+\' Q65 \'+(32+y*1.37)+\' 130 \'+(107+y)+\' T244 \'+(120+y*.82)+\' Q302 \'+(70+y)+\' 352 \'+(140+y)+\'"/>\')}\nconst q=document.querySelector(\'#q\'),e=document.querySelector(\'#empty\');function filter(){let n=0;for(const a of document.links){a.hidden=!a.textContent.toLowerCase().includes(q.value.trim().toLowerCase());if(!a.hidden)n++}e.hidden=n>0;e.textContent=document.links.length?\'没有匹配的成果\':\'第一篇作品还在整理中。\'}q.oninput=filter;filter()\n</script></html>\n'

def apply(data):
    base=Path(data['base'])
    if not base.is_absolute() or base.resolve()!=base or not base.is_dir():raise ValueError('站点目录未配置')
    web=base/'public'
    if web.resolve()!=web:raise ValueError('站点目录错误')
    if not web.exists():
        web.mkdir(mode=0o755)
        web.chmod(0o755)
    key=data['key']
    if not re.fullmatch('[0-9a-f]{24}',key):raise ValueError('无效报告编号')
    db=base/'records.json'
    target=web/(key+'.html')
    with (base/'store.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        rows=json.loads(db.read_text(encoding='utf8')) if db.exists() else {}
        if data['op']=='status':return rows.get(key)
        if data.get('previous')!=rows.get(key):raise ValueError('线上版本已变化')
        if data['op']=='publish':
            title=html.escape(data['title'])
            page='<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>'+title+'</title><style>body{margin:0}iframe{display:block;width:100%;height:100vh;height:100dvh;border:0}</style><iframe title="'+title+'" sandbox="allow-scripts" referrerpolicy="no-referrer" srcdoc="'+html.escape(data['content'])+'"></iframe></html>'
            rows[key]=dict(title=data['title'],version=data['version'],time=datetime.datetime.now(datetime.timezone.utc).isoformat())
        elif data['op']=='withdraw':
            rows.pop(key,None)
            page=None
        else:raise ValueError('无效操作')
        previous={p:p.read_text(encoding='utf8') if p.is_file() else None for p in (target,web/'index.html',db)}
        try:
            if page is None:remove(target)
            else:write(target,page)
            write(web/'index.html',index(rows))
            write(db,json.dumps(rows,ensure_ascii=False))
        except Exception:
            for p,value in previous.items():
                if value is None:remove(p)
                else:write(p,value)
            raise
        return rows.get(key)

if __name__=='__main__':
    data=json.loads(sys.stdin.buffer.read(54000000).decode('utf-8'))
    data['base']='/srv/shelby-library'
    print(json.dumps(apply(data)))
