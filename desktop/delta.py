"""Conservative revision routing for verified offline reports."""
import hashlib,re
from html.parser import HTMLParser

class Sections(HTMLParser):
    def __init__(self):
        super().__init__()
        self.stack=[]
        self.rows=[]
    def handle_starttag(self,tag,attrs):
        if tag in ('script','style','template','noscript') or any(k=='hidden' for k,_ in attrs):
            self.stack.append(tag)
        if not self.stack and tag in ('h1','h2','h3'):
            self.rows.append([tag,'',''])
    def handle_endtag(self,tag):
        if self.stack and self.stack[-1]==tag:self.stack.pop()
        elif self.rows and tag==self.rows[-1][0]:self.rows[-1][0]=''
    def handle_data(self,data):
        if self.rows and not self.stack:
            self.rows[-1][1 if self.rows[-1][0] else 2]+=data.strip()

def analyze(root,x,page):
    v=x['versions'][-1]
    prev=x['versions'][-2] if len(x['versions'])>1 else v
    if prev['revision']!=page['revision'] and not any(
            s.get('revision')==prev['revision'] and s.get('page')==page for s in x['signoffs']):
        return
    if (v['revision']!=prev['revision']+1 or x['questions'] or
        x['plans'][-1]['plan']!=page['plan'] or v['catalog']!=prev['catalog']):
        return
    old,new=prev['fields'],v['fields']
    msg=v['message'].strip().rstrip('。！')
    if any(old.get(k)!=new.get(k) for k in set(old)|set(new) if k!='constraints'):
        return
    if new['constraints']!=(old['constraints']+'\n'+v['message']).strip():return
    merge=re.fullmatch(r'(?:请)?(?:将|把)?([一二三四五六七八九十两\d]+个)?(?:已有|现有|上版)?(?:交付物|成果|内容|报告|网页)(?:合并|整合|汇总)(?:成|为|成为|到|至)(?:一份|一个|单个|同一)?(?:最终的?)?(?:交付成果|成果|网页|页面|报告)(?:[，,](?:包含|包括)(.+))?',msg)
    if not merge and not re.match(r'^(?:请)?(?:补充|新增|增加|添加|补齐|仅修改|只改)',msg):return
    raw=(root/'index.html').read_bytes()
    if hashlib.sha256(raw).hexdigest()!=page['hash']:raise ValueError('网页已变化')
    if not merge:
        return dict(kind='increment',summary='保留已验证网页，仅处理本次补充要求',changes=msg)
    count=merge[1]
    if count:
        n=count[:-1].replace('两','二')
        if n.isascii():n=n.lstrip('0')
        elif n in list('一二三四五六七八九十'):n=str('一二三四五六七八九十'.index(n)+1)
        if str(x['plans'][-1]['total'])!=n:return
    topics=re.split('以及|和|及|、|，|,',merge[2] or '')
    rules={'案例':'案例','方案':'方案','玩法研究网页':'研究结论','玩法研究':'研究结论','教程':'教程','操作步骤':'步骤','来源':'来源'}
    if not all(t in rules for t in topics):
        return dict(kind='integrate',summary='复用已有内容，按新要求整理交付方式',changes=msg)
    doc=Sections()
    doc.feed(raw.decode('utf-8'))
    missing=[t for t in topics if not any(rules[t] in title and len(body)>=40 for _,title,body in doc.rows)]
    if missing:
        return dict(kind='increment',summary='网页尚需核对或补齐'+ '、'.join(missing),changes=msg+'。仅核对并补齐缺项：'+'、'.join(missing))
    return dict(kind='reuse',summary='第 %d 版网页已通过回执及摘要复验，已定位%s。请核对内容后签收。'%(page['revision'],'、'.join(topics)),changes=msg)
