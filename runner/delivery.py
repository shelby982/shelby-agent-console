"""Local knowledge-site delivery check, independent of task completion."""
import hashlib,json,re,subprocess,shutil,runpy
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit,unquote

class Page(HTMLParser):
    def __init__(self,path):
        super().__init__()
        self.ids=set()
        self.duplicates=set()
        self.links=[]
        self.headings=[]
        self.section=False
        self.content=[]
        self.heading=False
        self.feed(path.read_text())
        self.close()

    def handle_starttag(self,tag,attrs):
        attr=dict(attrs)
        if tag=="section":
            self.section=True
        if attr.get('id'):
            if attr['id'] in self.ids:
                self.duplicates.add(attr['id'])
            self.ids.add(attr['id'])
        if tag=='a' and 'href' in attr:
            self.links.append(attr['href'])
        if tag=='h2':
            self.heading=True
        if tag=='meta' and attr.get('http-equiv','').lower()=='refresh':
            raise ValueError('成果页不能自动跳转')

    def handle_endtag(self,tag):
        if tag=="section":
            self.section=False
        if tag=='h2':
            self.heading=False

    def handle_data(self,text):
        if self.section and text.strip():
            self.content.append(text.strip())
        if self.heading and text.strip():
            self.headings.append(text.strip())

def settings(base):
    f=base/'delivery.json'
    if f.resolve()!=f:
        raise ValueError('交付配置重定向')
    if not f.exists():
        return None
    cfg=json.loads(f.read_text())
    if not isinstance(cfg,dict) or not isinstance(cfg.get('pdf'),str) or not re.fullmatch(r'[\w-]+\.pdf',cfg['pdf']):
        raise ValueError('交付配置需要站内 PDF 文件名')
    return cfg

def audit(site,pdf):
    def local(name):
        f=site/name
        if not f.is_relative_to(site) or f.resolve()!=f or not f.is_file() or not f.stat().st_size:
            raise ValueError('交付文件缺失或路径越界 '+name)
        return f
    issues=site_findings(site)
    if issues:
        raise ValueError(' / '.join(issues))
    if site.name=='广东电网营销域梳理':
        source_check(site)
    home,report='index.html','synthesis.html'
    pages={name:Page(local(name)) for name in (home,report,'knowledge.html')}
    required={home:{report,pdf,'knowledge.html','assets.html','templates.html'},
              report:{home,'knowledge.html','assets.html','templates.html'},
              'knowledge.html':{home,report}}
    for name,page in pages.items():
        targets=set()
        for href in page.links:
            link=urlsplit(href)
            if link.scheme or link.netloc:
                continue
            target=unquote(link.path) or name
            path=local(target)
            targets.add(target)
            if link.fragment and target.endswith('.html'):
                other=pages.get(target) or Page(path)
                if unquote(link.fragment) not in other.ids:
                    raise ValueError(name+' 锚点失效 '+href)
        missing=required[name]-targets
        if missing:
            raise ValueError(name+' 缺少入口 '+', '.join(sorted(missing)))
    doc=pages[report]
    verify_report(doc,local(pdf))
    return {n:hashlib.sha256(local(n).read_bytes()).hexdigest() for n in (home,report,pdf,'knowledge.html','assets.html','templates.html')}


def verify_report(doc,pdf_path=None):
    for key in ('scope','chains','layers','plan'):
        if key not in doc.ids or key in doc.duplicates:
            raise ValueError('综合报告章节缺失或重复  '+key)
    if len(doc.headings)<4 or not doc.content:
        raise ValueError('综合报告正文或章节不足')
    if pdf_path is None:
        return
    tool=shutil.which('pdftotext',path='/opt/homebrew/bin:/usr/local/bin:/usr/bin')
    if not tool:
        raise ValueError('缺少 pdftotext，无法核对 PDF 章节')
    result=subprocess.run([tool,"-raw",str(pdf_path),'-'],capture_output=True,timeout=20)
    compact=lambda s:re.sub(r'\s+','',s)
    text=compact(result.stdout.decode())
    if result.returncode or len(doc.headings)<4 or any(compact(h) not in text for h in doc.headings):
        raise ValueError('PDF 与网页章节不一致，请重新导出并检查分页')
    if not doc.content or any(compact(part) not in text for part in doc.content):
        raise ValueError('PDF 缺少网页正文或表格内容，请同步导出')



def requirements(base):
    config=settings(base)
    items=config.get("requirements",{}) if config else {}
    if not isinstance(items,dict) or len(items)>32:
        raise ValueError("交付清单无效")
    for key,item in items.items():
        if (not re.fullmatch(r'[A-Za-z][A-Za-z0-9_-]{0,31}',key) or not isinstance(item,dict)
                or any(not isinstance(item.get(f),str) or not item[f].strip() or len(item[f])>500
                       for f in ('name','file','accept'))
                or not re.fullmatch(r'[\w-]+\.(?:html|pdf)',item['file'])):
            raise ValueError('无效交付物 '+key)
    return items


def coverage(items,rows):
    bound={k for row in rows for k in row.get('outputs',[])}
    if bound!=set(items):
        raise ValueError('交付物漏项或未知编号 '+', '.join(sorted(bound^set(items))))


def summary(root,base,project,group):
    pid=group[0]["plan"]
    if not re.fullmatch(r'P[0-9a-f]{12}',pid):
        raise ValueError('无效计划')
    site=root/project["directory"]
    path=base/(pid+'.delivery.json')
    if path.resolve()!=path:
        raise ValueError('交付记录路径重定向')
    record=json.loads(path.read_text()) if path.exists() else {}
    cfg=settings(base)
    entries=group[0].get('requirements') or requirements(base)
    names={'index.html','knowledge.html','synthesis.html','assets.html','templates.html','materials-index.html',cfg['pdf']}
    names.update(item['file'] for item in entries.values())
    status=record.get('status','未检查')
    reason=record.get('reason','')
    files=record.get('files',{})
    if status=='PASS':
        expected=hashlib.sha256(json.dumps(files,sort_keys=True).encode()).hexdigest()[:16]
        if expected!=record.get("version") or record.get("plan")!=pid:
            status,reason='STALE','缺少有效的计划版本，请重新检查'
        if (group[0].get('requirements',{}) and group[0]['requirements']!=requirements(base)
                or any(t['state']!='completed' for t in group)
                or not {'index.html','synthesis.html','knowledge.html','templates.html','assets.html',cfg['pdf']}<=files.keys()
                or not {v['file'] for v in entries.values()}<=files.keys()):
            status,reason='STALE','任务状态、交付要求或文件清单已变化'
        for name,digest in files.items():
            file=site/name
            if (name not in names or file.resolve()!=file or not file.is_file()
                    or hashlib.sha256(file.read_bytes()).hexdigest()!=digest):
                status,reason='STALE','文件已变化，需复验 '+name
                break
    if status=='PASS' and record.get('siteVersion') and record['siteVersion']!=site_digest(site):
        status,reason='STALE','站点或验证基线有变化，需重新终验'
    versions=[]
    for f in sorted(base.glob(pid+'.*.receipt.json'),reverse=True):
        if f.resolve()==f and re.fullmatch(r'P[0-9a-f]{12}\.[0-9a-f]{16}\.receipt\.json',f.name):
            version=json.loads(f.read_text())
            versions.append(dict(version=version['version'],checked=version['checked'],names=list(version['files'])))
    return dict(plan=pid,need=record.get("need"),status=status,reason=reason,checked=record.get('checked',''),
        version=record.get('version',''),versions=sorted(versions,key=lambda v:v['checked'],reverse=True),
        files=[n for n in files if n in names] if status=='PASS' else [],
        requirements=entries,mapping=record.get('mapping',{}),done=sum(t['state']=='completed' for t in group),
        total=len(group),recovery=[dict(task=t['id'],**t['recovery']) for t in group if t.get('recovery')],
        blockers=[t['id']+' '+t['state'] for t in group if t['state'] in ('blocked','failed','needs_verification','interrupted')])

def site_findings(site):
    """Release-specific invariants for the Guangdong knowledge site."""
    if site.name != '广东电网营销域梳理':
        return []
    errors=[]
    def text(name):
        f=site/name
        if f.resolve()!=f or not f.is_file():
            errors.append(name+' 缺失或重定向')
            return ''
        return f.read_text()
    home=text('index.html')
    knowledge=text('knowledge.html')
    assets=text('assets.html')
    materials=text('materials-index.html')
    ops=text('operations.html')
    if re.search(r'早期版本\s*PDF',home):
        errors.append('D01 index.html PDF 版本标签过期')
    for key,target in [('D9','systems.html'),('D10','operations.html'),('D11','painpoints.html')]:
        for cls in ('nv','dcard'):
            links=re.findall(r'<a class="'+cls+r'" href="([^"]+)">(?:(?!</a>).)*?<span class="n">'+key+'</span>',knowledge,re.S)
            if links!=[target]:
                errors.append(f'D03 knowledge.html {key} {cls} 应指向 {target}')
    card=re.search(r'D10</span><h3>.*?</a>',knowledge,re.S)
    if card and any(n not in ops for n in re.findall(r'\d[\d,]*(?=\s*个|\s*单)',card[0])):
        errors.append('D03 D10 摘要数字与 operations.html 不符')
    if '历史章名“知识结构 11 层与掌握度”' not in assets:
        errors.append('D04 assets.html S22 历史章名失真')
    ids=re.findall(r'<td data-label="编号">([^<]+)</td>',assets)
    if not ids or len(ids)!=len(set(ids)) or f'共 {len(ids)} 项' not in materials:
        errors.append(f'D05 materials-index.html 核对资产数量及编号，登记 {len(ids)} 项')
    if '年度多生 36,540' in ops or not re.search(r'全部解决[^。\n]*预计[^。\n]*36,540',ops):
        errors.append('D03 operations.html 36,540 单必须注明全部解决条件及预测口径')
    return errors

def source_check(site):
    return runpy.run_path(str(Path(__file__).with_name('site_sources.py')))['check'](site)

def site_digest(site):
    h=hashlib.sha256()
    for p in sorted(site.rglob('*')):
        if p.suffix in ('.html','.js','.css','.pdf','.md','.py','.json','.svg','.txt') and p.is_file() and p.resolve()==p:
            h.update(p.relative_to(site).as_posix().encode()+b'\0'+hashlib.sha256(p.read_bytes()).digest())
    return h.hexdigest()

def final_site(task,project):
    return (not task.get('write',True) and project and project.get('directory')=='广东电网营销域梳理'
            and set(task.get('outputs',[]))=={f'D{i:02}' for i in range(1,8)})

def precheck(site,base,folder,save):
    version=site_digest(site)
    issues=site_findings(site)
    if issues:
        details=dict(version=version,action='repair-source',issues=issues)
        save(folder/'repair.json',json.dumps(details,ensure_ascii=False,indent=2))
        raise ValueError('先修订源文件并重建，再重跑只读终验。'+' / '.join(issues))
    audit(site,settings(base)['pdf'])
    try:
        proc=subprocess.run(['node',str(Path(__file__).with_name('site_qa.cjs')),str(site)],
                            capture_output=True,text=True,timeout=100)
    except subprocess.TimeoutExpired as exc:
        raise ValueError('浏览器实测超时，检查本机 Chrome') from exc
    save(folder/'chrome.log',proc.stderr[-2000:]+'\n'+proc.stdout)
    if proc.returncode:
        raise ValueError('浏览器实测未通过，见 '+str(folder/'chrome.log'))
    data=json.loads(proc.stdout)
    if data.get('errors')!=[] or len(data['checks'])!=36 or site_digest(site)!=version:
        raise ValueError('浏览器证据不完整或交付文件已变化')
    data.update(version=version,externalTargets=source_check(site))
    tests=base/'site-tests.json'
    if tests.is_file() and tests.resolve()==tests:
        suite=json.loads(tests.read_text())
        if suite.get('version')==version:
            data['tests']=suite.get('log','')[:2000]
    proof=folder/'site-qa.json'
    save(proof,json.dumps(data,ensure_ascii=False,indent=2))
    return ('本轮 Runner 只读实测证据 '+str(proof)+'，版本 '+version+
            '。外部相对链接去重后核实 '+str(data['externalTargets'])+' 个目标。共享盘原件按文件映射，依赖挂载与读取权限，未复制原件。'
            '离线 Chrome 逐个点击总览三类角色的全部链接，检查 11 页 × 3 个视口的整页宽度、正文加载及脚本错误，'
            '并实测三个 #page= 路由的 hashchange 正文切换。记录格式为页面、宽、高、滚动宽、正文长度。'
            '请核对实测记录及现有页面，自行复核内容与可读性，动态路由不是静态 id。'
            '同版本测试记录仅作证据：'+data.get('tests','无'))
