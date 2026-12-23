"""Render the documented README subset without external Markdown dependencies."""
import base64, html, json, re
from pathlib import Path

here=Path(__file__).resolve().parent
intro,*sections=(here.parent/'README.md').read_text().split('\n## ')
ids=['idea','cases','how','install','faq','arch']
assert len(ids)==len(sections)
nav=[]
main=[]
flow=[]

def inline(text):
    return re.sub(r'`([^`]+)`',r'<code>\1</code>',html.escape(text))

for num,(key,section) in enumerate(zip(ids,sections),1):
    header,*blocks=section.strip().split('\n\n')
    label,title=header.split(' | ')
    nav.append(f'<a href="#{key}"><span>{num:02}</span>{label}</a>')
    main.append(f'<section id="{key}"><small>{num:02}　/　{label}</small><h2>{title}</h2>')
    if key=='idea':
        main.append('<p>'+inline(blocks.pop(0))+'</p><div class="cols">')
        for _ in range(3):
            heading,description=blocks.pop(0),blocks.pop(0)
            assert heading.startswith('### ')
            main.append('<div><h3>'+inline(heading[4:])+'</h3><p>'+inline(description)+'</p></div>')
        main.append('</div><p class="note">'+inline(blocks.pop(0))+'</p>')
    cases=0
    if key=='cases':
        main.append('<div class="tabs"><button aria-pressed="true">材料编写</button><button aria-pressed="false">网页研发</button></div>')
    parts=iter(blocks)
    first=True
    for block in parts:
        if block.startswith('| '):
            rows=[[inline(c.strip()) for c in row.strip('|').split('|')] for row in block.splitlines()]
            assert len(rows)>2 and all(len(row)==len(rows[0]) for row in rows)
            main.append('<table><thead><tr>'+''.join(f'<th scope="col">{c}</th>' for c in rows[0])+'</tr></thead><tbody>')
            for row in rows[2:]:
                cells=''.join(f'<td data-col="{rows[0][i]}">{c}</td>' for i,c in enumerate(row))
                main.append('<tr>'+cells+'</tr>')
            main.append('</tbody></table>')
        elif block.startswith('#### '):
            q=inline(block[5:])
            answer=inline(next(parts))
            if key=='how':
                if not flow:main.append((here/'map.html').read_text())
                flow.append([*q.split(' | '),answer])
            else:
                opened=' open' if first else ''
                main.append(f'<details{opened}><summary>{q}</summary><p>{answer}</p></details>')
                first=False
        elif block.startswith('### '):
            if key=='cases':
                main.append('<div class="case" hidden>' if cases else '<div class="case">')
                cases+=1
            anchor=' id="cost"' if block.startswith('### 如何控制调用成本') else (' id="publish"' if block.startswith('### 按需发布') else '')
            main.append('<h3'+anchor+'>'+inline(block[4:])+'</h3>')
        elif block.startswith('```'):
            assert block.endswith('```')
            code=html.escape('\n'.join(block.splitlines()[1:-1]))
            if key=='cases':
                main.append('<div class="template"><div class="row"><b>工作要求</b><button class="copy">复制模板</button></div><pre>'+code+'</pre></div></div>')
            else:main.append('<pre>'+code+'</pre>')
        else:
            if key=='cases' and cases==2 and block.startswith('小程序'):
                main.insert(-1,'<p class="note">'+inline(block)+'</p>')
            else:
                main.append('<p>'+inline(block)+'</p>')
    main.append('</section>')
assert len(flow)==6
overview,links=intro.split('开源地址 · ',1)
repo='https://github.com/shelby982/shelby-agent-console'
assert links.startswith(f'[{repo[8:]}]({repo})')
def emphasis(value):
    return re.sub(r'\*\*(.+?)\*\*',r'<strong>\1</strong>',inline(value))

paragraphs=overview.strip().split('\n\n')[2:]
lead=''.join('<p>'+emphasis(v)+'</p>' for v in paragraphs[:3])
cards,closing=paragraphs[3:11],paragraphs[11:]
management='<div class="managerGrid">'
for heading,description in zip(cards[::2],cards[1::2]):
    management+=f'<article><h3>{emphasis(heading)}</h3><p>{inline(description)}</p></article>'
management+='</div><div class="managerClose">'
management+=''.join('<p>'+emphasis(v)+'</p>' for v in closing)
management+=f'<p class="repoLink">开源地址 · <a href="{repo}" target="_blank" rel="noopener noreferrer">{repo[8:]} ↗</a></p></div>'
page=(here/'layout.html').read_text().replace('@@INTRO@@',lead).replace('@@MANAGEMENT@@',management)
sidebar='<aside aria-label="文章目录"><button id="tocBtn" aria-expanded="false" aria-controls="tocList">目录　<span>核心能力</span></button><div id="tocList"><b>阅读目录</b>'+''.join(nav)+'</div></aside>'
page=page.replace('@@MAIN@@','<div class="manual">'+sidebar+'<div class="chapters">'+''.join(main)+'</div></div>')
page=page.replace('@@FLOW@@',json.dumps(flow,ensure_ascii=False))
assert '@@' not in page
dest=here.parent/'dist/dsh-agent.html'
dest.parent.mkdir(exist_ok=True)
dest.write_text(page)
print(dest)
