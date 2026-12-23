"""Check relative evidence links. Explicit --link only, with a verified mount root."""
from pathlib import Path
from urllib.parse import unquote,urlsplit
from html.parser import HTMLParser
import argparse,json,os

class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.paths=[]
    def handle_starttag(self,tag,attrs):
        if tag!='a':return
        link=urlsplit(dict(attrs).get('href') or '')
        if link.scheme or link.netloc:return
        name=unquote(link.path)
        if name.startswith('../'):
            rel=Path(name[3:])
            if rel.is_absolute() or '..' in rel.parts or not rel.parts:
                raise ValueError('外部资料路径越界 '+name)
            self.paths.append(rel)

def collect(site):
    links=Links()
    for page in site.glob('*.html'):
        if page.is_symlink():raise ValueError('页面重定向 '+page.name)
        links.feed(page.read_text())
        links.close()
    return set(links.paths)

def check(site):
    targets=collect(site)
    missing=[]
    for rel in sorted(targets):
        p=site.parent/rel
        if not p.exists() or (rel.suffix and (not p.is_file() or not p.stat().st_size or not os.access(p,os.R_OK))):
            missing.append(str(rel))
    if missing:raise ValueError(f'外部引用不可用 {len(missing)} 项，检查共享盘及来源映射 '+str(missing[:3]))
    return len(targets)

def link(site,drive):
    if not drive.is_dir() or drive.resolve()!=drive:raise ValueError('核实共享盘根目录')
    roots={}
    for key,name in [('业务架构','evidence.json'),('01-学习文档','training_sources.json')]:
        f=site/name
        if f.resolve()!=f:raise ValueError('来源配置重定向')
        root=Path(json.loads(f.read_text())['folder']).parent
        if root.resolve()!=root or not root.is_relative_to(drive) or root.name!=key:
            raise ValueError('来源目录不在指定挂载点或目录名不符')
        roots[key]=root
    pairs=[]
    for rel in sorted(collect(site)):
        if rel.parts[0] not in roots:continue
        src=roots[rel.parts[0]].joinpath(*rel.parts[1:])
        dst=site.parent/rel
        if (src.suffix.lower() not in {'.vsdx','.pptx','.zip','.pdf','.docx'} or
            src.resolve()!=src or not src.is_file() or not src.stat().st_size or dst.parent.resolve()!=dst.parent):
            raise ValueError('原件缺失或重定向 '+str(rel))
        if dst.is_symlink() and dst.resolve()==src:continue
        if os.path.lexists(dst):raise ValueError('不覆盖已有路径 '+str(rel))
        pairs.append((dst,src))
    created=[]
    try:
        for dst,src in pairs:
            dst.parent.mkdir(exist_ok=True,parents=True)
            if dst.parent.resolve()!=dst.parent:raise ValueError('目录已变化')
            dst.symlink_to(src)
            created.append((dst,src))
        check(site)
    except BaseException:
        for dst,src in reversed(created):
            if dst.is_symlink() and dst.readlink()==src:dst.unlink()
        raise
    return len(created)

if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('site',type=Path)
    ap.add_argument('--link',type=Path)
    args=ap.parse_args()
    site=args.site.resolve(strict=True)
    if args.link:print('new mappings',link(site,args.link))
    print('external references',check(site))
