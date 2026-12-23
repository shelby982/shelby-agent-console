"""Publish only the verified artifact, never the project directory."""
import hashlib,html,json,re,subprocess,runpy
from pathlib import Path
from html.parser import HTMLParser
from urllib.parse import urlsplit

class PageTitle(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = {'title': [], 'h1': []}
        self.active = None
        self.svg = 0

    def handle_starttag(self, tag, attrs):
        if tag == 'svg':
            self.svg += 1
        if not self.svg and tag in self.parts and not self.parts[tag]:
            self.active = tag
        if tag == 'br' and self.active:
            self.parts[self.active].append(' ')

    def handle_endtag(self, tag):
        if tag == 'svg':
            self.svg = max(0, self.svg-1)
        if tag == self.active:
            self.active = None

    def handle_data(self, text):
        if self.active and not self.svg:
            self.parts[self.active].append(text)

def page_title(content):
    parser = PageTitle()
    parser.feed(content)
    parser.close()
    for tag in ('title', 'h1'):
        value = ' '.join(''.join(parser.parts[tag]).split())
        if value:
            return value
    return ''

class Resources(HTMLParser):
    def handle_starttag(self,tag,attrs):
        for k,v in attrs:
            if not v:continue
            if k in ('src','srcset','poster') or (k=='href' and tag in ('link','base')):
                if not v.startswith(('data:','#')):raise ValueError('报告依赖单独的资源，请先导出独立离线网页')

def snapshot(c,b):
    data=c['request'](c,dict(action='needLibrary'))
    x=next((i for i in data['items'] if i['id']==b['id']),None)
    if not x or x.get('partial') or x.get('stale'):raise ValueError('成果尚未完整验收')
    if x.get('page'):
        if x['status'] not in ('已交付','待验收'):raise ValueError('请先确认当前版本')
        path=c['ROOT']/'index.html'
        digest=x['page']['hash']
    else:
        if x['status'] not in ('已验证','已确认'):raise ValueError('请先完成核验')
        path=c['ROOT']/data['directory']/x['file']
        digest=x['versions'][x['current']]['hash']
    if path.resolve()!=path or not path.is_relative_to(c['ROOT']) or '..' in path.parts or path.stat().st_size>8*1024*1024:
        raise ValueError('只支持 8 MiB 以内的工作区文件')
    raw=path.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=digest or b.get('version')!=digest:raise ValueError('版本变化，请刷新成果')
    content=raw.decode('utf-8-sig')
    if path.suffix.lower() in ('.txt','.md','.rst'):
        content='<meta charset="utf-8"><style>pre{white-space:pre-wrap;overflow-wrap:anywhere;font:17px/1.85 system-ui;max-width:760px;margin:6vh auto;padding:0 5vw}</style><pre>'+html.escape(content)+'</pre>'
    elif path.suffix.lower() in ('.html','.htm'):
        Resources().feed(content)
    else:raise ValueError('请先导出独立网页或文本')
    if re.search(r'file://(?=[a-z0-9/])|/Users/|BEGIN .*PRIVATE KEY|sk-[a-zA-Z0-9_-]{18,}',content,re.I):
        raise ValueError('检测到本机路径或疑似密钥，请先制作公开版')
    return content

def remote(cfg,data):
    host=cfg['host']
    if not re.fullmatch(r'[a-zA-Z0-9_][\w.-]*@[A-Za-z0-9.-]+',host):raise ValueError('无效发布目标')
    cmd=['/usr/bin/ssh','-i',str(Path.home()/'.ssh/shelby_publish'),'-oIdentitiesOnly=yes',
         '-oBatchMode=yes','-oStrictHostKeyChecking=yes','-oConnectTimeout=8',host,'shelby-publish']
    p=subprocess.run(cmd,input=json.dumps(data,ensure_ascii=False),encoding='utf8',capture_output=True,timeout=60,cwd=Path.home())
    if p.returncode:raise ValueError('发布服务器操作失败，请检查 SSH 连接、权限和线上版本后刷新')
    return json.loads(p.stdout)

def request(c,b):
    config=Path.home()/'.config/agentctl/publish.json'
    if not config.is_file() or config.resolve()!=config:raise ValueError('尚未配置发布渠道，请先连接自己的站点。')
    cfg=json.loads(config.read_text())
    url=cfg['url'].rstrip('/')+'/'
    if urlsplit(url).scheme not in ('https','http') or not urlsplit(url).hostname:raise ValueError('站点地址错误')
    key=hashlib.sha256((str(c['ROOT'])+'\0'+b['id']).encode()).hexdigest()[:24]
    op=b['op']
    if op in ('wxPreview','wxSend'):
        wx=runpy.run_path(str(Path(__file__).with_name('wechat_channel.py')))
        return wx['request'](b,snapshot(c,b),url+key+'.html',key)
    data=dict(key=key,op=op,previous=b.get('previous'))
    pageTitle=''
    if op=='status' and b.get('version'):
        try:
            pageTitle=page_title(snapshot(c,b))
        except (ValueError,OSError):
            pass  # Keep withdrawal available even if the source is no longer publishable.
    if op!='status':
        if b.get('confirm')!=url+key+'.html':raise ValueError('发布目标变化')
        if op=='publish':
            content=snapshot(c,b)
            pageTitle=page_title(content)
            title=pageTitle or b['title'].strip()
            if not pageTitle and not 1<=len(title)<=120:raise ValueError('请填写 1 至 120 字标题')
            data.update(title=title,version=b['version'],content=content)
        elif op!='withdraw':raise ValueError('无效操作')
    if cfg.get('provider')=='github-pages':
        pages=runpy.run_path(str(Path(__file__).with_name('pages_store.py')))
        if url!='https://'+pages['domain']+'/':raise ValueError('发布域名与站点配置不符')
        if op=='withdraw' and key in cfg.get('legacyKeys',[]):
            legacy=remote(cfg,dict(key=key,op='status'))
            if legacy:
                if legacy['version']!=cfg['legacyKeys'][key]:raise ValueError('旧站版本已变，请先核对旧链接')
                if pages['request'](dict(key=key,op='status'))!=data['previous']:raise ValueError('线上版本已变化')
                remote(cfg,dict(key=key,op='withdraw',previous=legacy))
        result=pages['request'](data)
        return dict(record=result,url=url+key+'.html',home=url,pageTitle=pageTitle,provider='github-pages')
    return dict(record=remote(cfg,data),url=url+key+'.html',home=url,pageTitle=pageTitle)
