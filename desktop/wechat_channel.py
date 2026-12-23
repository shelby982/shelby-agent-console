"""WeChat adapter. Never retry a write whose outcome is unknown."""
import contextlib, fcntl, hashlib, html, io, json, os, re, sys, tempfile
from html.parser import HTMLParser
from pathlib import Path

class Text(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts=[]
        self.skip=[]
    def handle_starttag(self,t,a):
        if t in ('script','style','head','nav','button','svg','template','noscript','dialog','iframe','canvas'):
            self.skip.append(t)
        if t in ('p','br','div','li','h1','h2','h3','section','tr','pre'):self.parts.append('\n')
    def handle_endtag(self,t):
        if self.skip and self.skip[-1]==t:self.skip.pop()
        if t in ('p','div','li','section','h1','h2','h3','pre'):self.parts.append('\n')
    def handle_data(self,d):
        if not self.skip:self.parts.append(d)
    def extract(self,source):
        self.feed(source)
        return '\n'.join(s.strip() for s in ''.join(self.parts).splitlines() if s.strip())

def connect():
    sys.path.insert(0,str(Path.home()/'.agents/skills/wechat-publisher/scripts'))
    import api,requests
    api.set_account('main')
    cfg=api.get_config('main')
    def post(action,payload):
        token=api.get_access_token(account_name='main')
        r=requests.post('https://api.weixin.qq.com/cgi-bin/'+action,params={'access_token':token},
                        data=json.dumps(payload,ensure_ascii=False).encode(),timeout=25,allow_redirects=False)
        r.raise_for_status()
        return r.json()
    return cfg,api.upload_thumb_image,post

def cover(title,path):
    from PIL import Image,ImageDraw,ImageFont
    img=Image.new('RGB',(900,383),'#f7f3e8')
    pen=ImageDraw.Draw(img)
    pen.ellipse((663,50,819,206),fill='#d95632')
    for y,color in [(200,'#b6c2ac'),(246,'#6e9283'),(300,'#193e36')]:
        pen.polygon([(0,383),(420,y+92),(640,y),(730,y+36),(900,y-54),(900,383)],fill=color)
    font='/System/Library/Fonts/Supplemental/Songti.ttc'
    pen.text((46,40),'shelby  /  山海手记',font=ImageFont.truetype(font,26),fill='#be4826')
    f=ImageFont.truetype(font,44)
    lines=['']
    for ch in title:
        if pen.textlength(lines[-1]+ch,font=f)>550:lines.append('')
        lines[-1]+=ch
    if len(lines)>4:lines[3]=lines[3][:-1]+'…'
    pen.multiline_text((44,104),'\n'.join(lines[:4]),font=f,fill='#193e36',spacing=11)
    img.save(path)

def deliver(b,source,url,key,root=None):
    cfg,upload,post=connect()
    account=cfg['account_name']+' · '+cfg.get('author','')
    token=hashlib.sha256(cfg['app_id'].encode()).hexdigest()[:16]
    root=root or Path.home()/'.config/agentctl/wechat'
    root.mkdir(mode=0o700,parents=True,exist_ok=True)
    path=root/(key+'-'+token+'-'+hashlib.sha256(source.encode()).hexdigest()+'.json')
    def save():
        with tempfile.NamedTemporaryFile('w',dir=root,delete=False) as f:json.dump(state,f)
        os.replace(f.name,path)
    with path.with_suffix('.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        state=json.loads(path.read_text()) if path.exists() else {}
        def result():
            return dict(account=account,accountKey=token,status=state.get('status','未提交'),
                        text=state.get('text') or Text().extract(source),title=state.get('title',''),
                        locked=bool(state.get('draft') or state.get('pending')),linked=state.get('link',''))
        if b['op']=='wxPreview':return result()
        if b.get('accountKey')!=token or b.get('confirm')!=url:raise ValueError('请重新确认发布目标')
        if state.get('publish'):
            res=post('freepublish/get',{'publish_id':state['publish']})
            if 'publish_status' in res:
                state['status']={0:'已发布',1:'发布中'}.get(res['publish_status'],'请在公众号后台核查发布状态 '+str(res['publish_status']))
                save()
            return result()
        if state.get('pending'):return result()
        title=b['wxTitle'].strip()
        body=b['text'].strip()
        link=url if b.get('linked') else ''
        if not 0<len(title)<=64 or not body or len(body)>20000:raise ValueError('微信标题限 1 至 64 字，正文限 1 至 20000 字')
        if re.search(r'file://|/Users/|BEGIN .*PRIVATE KEY|sk-[a-zA-Z0-9_-]{18,}',title+body,re.I):raise ValueError('请移除本机路径或密钥')
        def write(action,data,field):
            state.update(pending=True,status='提交结果待核实，请检查公众号后台，勿重复提交')
            save()
            res=post(action,data)
            if res.get('errcode'):
                state.update(pending=False,status=('已有草稿，' if state.get('draft') else '')+'微信拒绝，错误码 '+str(res['errcode']))
                save()
                return False
            if not res.get(field):return False
            state['pending']=False
            return res[field]
        existing=bool(state.get('draft'))
        if not existing:
            content=''.join('<p style="font-size:16px;line-height:1.85;color:#213d34;margin:16px 0">'+html.escape(line)+'</p>' for line in body.splitlines() if line.strip())
            if len(content.encode())>1000000:raise ValueError('微信排版后正文过长')
            if state.get('title')!=title or not state.get('thumb'):
                with tempfile.TemporaryDirectory() as tmp:
                    image=Path(tmp)/'cover.png'
                    cover(title,image)
                    state.update(thumb=upload(image),title=title)
                    save()
            article=dict(title=title,author=cfg.get('author',''),content=content,thumb_media_id=state['thumb'],content_source_url=link)
            state.update(text=body,link=link,html=content)
            draft=write('draft/add',{'articles':[article]},'media_id')
            if not draft:return result()
            state.update(draft=draft,status='已存草稿')
            save()
        if b.get('formal') is True:
            if (title,body,link)!=(state['title'],state['text'],state['link']):raise ValueError('已有不同草稿，请在公众号后台核对')
            if existing:
                remote=post('draft/get',{'media_id':state['draft']}).get('news_item',[])
                if len(remote)!=1 or remote[0].get('title')!=title or (remote[0].get('content_source_url') or '')!=link or Text().extract(remote[0].get('content',''))!=Text().extract(state['html']):
                    state.update(status='草稿已变化或无法核对，请在公众号后台确认')
                    save()
                    return result()
            pid=write('freepublish/submit',{'media_id':state['draft']},'publish_id')
            if pid:
                state.update(publish=pid,status='已提交正式发布，再次点击可查询进度')
                save()
        return result()

def request(*args):
    with contextlib.redirect_stdout(io.StringIO()),contextlib.redirect_stderr(io.StringIO()):
        try:return deliver(*args)
        except Exception:
            raise ValueError('微信操作未确认，请检查后台、账号配置和 IP 白名单，再刷新状态') from None
