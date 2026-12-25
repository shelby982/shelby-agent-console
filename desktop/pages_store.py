"""Publish only rendered public files to a dedicated, single-snapshot Pages branch."""
import fcntl, html, json, os, re, runpy, shutil, subprocess, tempfile
from pathlib import Path

store = runpy.run_path(str(Path(__file__).with_name('site_store.py')))
base = Path.home()/'.config/agentctl/pages-shelby'
settings=json.loads((base.parent/'publish.json').read_text())
repo=settings['repository']
domain=settings['url'].split('/')[2]
if not re.fullmatch(r'https://github[.]com/[A-Za-z0-9_-]+/[A-Za-z0-9_.-]+[.]git',repo):raise ValueError('请配置自己的 GitHub 仓库')

def git(path,*args):
    env = {k:v for k,v in os.environ.items() if not k.startswith('GIT_')}
    env.update(GIT_TERMINAL_PROMPT='0', GIT_CONFIG_GLOBAL='/dev/null')
    p = subprocess.run(['/usr/bin/git','-c','credential.helper=','-c',
        'credential.helper=!'+str(Path.home()/'.local/bin/gh')+' auth git-credential',
        '-c','core.hooksPath=/dev/null','-c','user.name=shelby',
        '-c','user.email=archive@localhost',*args],
        cwd=path,env=env,capture_output=True,text=True,timeout=80)
    if p.returncode:
        raise ValueError('GitHub Pages 同步失败，请核对网络、授权或远端版本。'+p.stderr[-280:])
    return p.stdout.strip()

def head():
    return git(base,'ls-remote',repo,'refs/heads/main').split()[0]

def current():
    rev=(base/'current').read_text().strip()
    if not re.fullmatch('[0-9a-f]{40}',rev):raise ValueError('无效站点版本')
    return rev

def activate(rev):
    store['write'](base/'current',rev)

def journal(web, rows):
    import html, datetime
    template=Path(__file__).with_name('journal.html').read_text(encoding='utf8')
    entries=[]
    for key,row in sorted(rows.items(),key=lambda item:item[1]['time'],reverse=True):
        title=html.escape(row['title'])
        date=datetime.datetime.fromisoformat(row['time']).astimezone(
            datetime.timezone(datetime.timedelta(hours=8))).strftime('%Y.%m.%d')
        category='随笔'
        for pattern,label in [('Three[.]js|创意编程','创意编程'),('调度台|开发|小程序|编程','工具开发'),('报告|研究|调研','研究报告'),('指南|教程','实践指南')]:
            if re.search(pattern,title,re.I):
                category=label
                break
        name,_,subtitle=title.partition('｜')
        heading=name+'<span>｜'+subtitle+'</span>' if subtitle and name else title
        entries.append(f'<a class="entry" href="./{key}.html"><small>{date}</small><div><strong>{heading}</strong></div><small>{category}</small><i>↗</i></a>')
        target=web/(key+'.html')
        raw=target.read_text(encoding='utf8')
        start,sep,content=raw.partition('<iframe ')
        if not sep or '<style>' not in start:raise ValueError('无法识别公开页结构')
        nav="""<style>body{margin:0;background:#f8f5eb;color:#203931}nav{height:48px;display:flex;align-items:center;justify-content:space-between;padding:0 5vw;border-bottom:1px solid #abb0a7;box-sizing:border-box}a{color:inherit;text-decoration:none;font:14px sans-serif}b{font:bold italic 23px Georgia}em{color:#d95632}iframe{display:block;width:100%;height:calc(100vh - 48px);height:calc(100dvh - 48px);border:0}nav+nav,html.embedded nav{display:none}html.embedded iframe{height:100vh;height:100dvh}</style><script>if(self!==top && location.href==="about:srcdoc")document.documentElement.classList.add("embedded")</script><nav data-journal><a href="./"><b>shelby<em>.</em></b></a><a href="./#notes">← 山海手记 · 文章目录</a></nav>"""
        # A bare fragment in srcdoc resolves against the outer page URL.
        if 'href=&quot;#toc&quot;' in content and 'data-journal-fragments' not in content:
            handler="""<script data-journal-fragments>
window.addEventListener('click', event => {
  if (event.defaultPrevented || event.button || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
  const link = event.target.closest?.('a[href^="#"]');
  if (!link || link.target || link.hasAttribute('download')) return;
  const hash = link.getAttribute('href');
  let id;
  try { id = decodeURIComponent(hash.slice(1)); } catch { return; }
  const target = document.getElementById(id);
  if (!target) return;
  event.preventDefault();
  if (location.hash !== hash) location.hash = hash;
  target.scrollIntoView({block:'start'});
});
</script>"""
            end=content.rfind('&lt;/body&gt;')
            if end>=0:
                content=content[:end]+html.escape(handler)+content[end:]
        store['write'](target,start.partition('<style>')[0]+nav+sep+content)
    store['write'](web/'index.html',template.replace('{{entries}}',''.join(entries) or '<p>暂无公开文章</p>'))

def send(stage,old):
    if old and not re.fullmatch("[0-9a-f]{40}",old):raise ValueError("无效发布基线")
    web=stage/'public'
    rows=json.loads((stage/'records.json').read_text())
    (web/'CNAME').write_text(domain+'\n')
    (web/'.nojekyll').touch()
    files=['index.html','CNAME','.nojekyll']
    for k in rows:
        if not re.fullmatch('[0-9a-f]{24}',k):raise ValueError('无效页面')
        files.append(k+'.html')
    if any((web/f).is_symlink() or not (web/f).is_file() for f in files):
        raise ValueError('公开页面不完整')
    journal(web,rows)
    git(web,'init','-q')
    git(web,'add','--',*files)
    rev=git(web,'commit-tree',git(web,'write-tree'),'-m','Publish public archive')
    dest=base/rev
    if dest.exists():raise ValueError('请稍后重试')
    stage.rename(dest)
    web=dest/'public'
    try:
        git(web,'push','--force-with-lease=refs/heads/main:'+old,repo,rev+':refs/heads/main')
    except Exception:
        if head()!=rev:raise
    activate(rev)
    shutil.rmtree(web/'.git',ignore_errors=True)
    if old and old!=rev and (base/old).is_dir():shutil.rmtree(base/old,ignore_errors=True)

def request(data):
    with (base/'lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        old=current()
        source=base/old
        if data['op']=='status':return store['apply'](dict(data,base=str(source)))
        if data['op'] not in ('publish','withdraw'):raise ValueError('无效操作')
        with tempfile.TemporaryDirectory(dir=base) as tmp:
            stage=Path(tmp)/'site'
            shutil.copytree(source,stage,ignore=shutil.ignore_patterns('.git'))
            result=store['apply'](dict(data,base=str(stage)))
            send(stage,old)
            return result
