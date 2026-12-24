"""Render the documented README subset without external Markdown dependencies."""
import base64, html, json, re
from pathlib import Path

here=Path(__file__).resolve().parent
intro,*sections=(here.parent/'README.md').read_text().split('\n## ')
ids=['idea','how','install','advanced','faq','arch']
assert len(ids)==len(sections)
nav=[]
main=[]
flow=[]

def inline(text):
    return re.sub(r'`([^`]+)`',r'<code>\1</code>',html.escape(text))

def emphasis(value):
    return re.sub(r'\*\*(.+?)\*\*',r'<strong>\1</strong>',inline(value))

def table(block):
    cells_html=[]
    rows=[[inline(c.strip()) for c in row.strip('|').split('|')] for row in block.splitlines()]
    assert len(rows)>2 and all(len(row)==len(rows[0]) for row in rows)
    cells_html.append('<table><thead><tr>'+''.join(f'<th scope="col">{c}</th>' for c in rows[0])+'</tr></thead><tbody>')
    for row in rows[2:]:
        cells=''.join(f'<td data-col="{rows[0][i]}">{c}</td>' for i,c in enumerate(row))
        cells_html.append('<tr>'+cells+'</tr>')
    cells_html.append('</tbody></table>')
    return ''.join(cells_html)

flow_links={'workflow':'A 调度','verification':'B 验证','delivery-flow':'C 交付'}
for num,(key,section) in enumerate(zip(ids,sections),1):
    header,*blocks=section.strip().split('\n\n')
    label,title=header.split(' | ')
    nav.append(f'<a href="#{key}"><span>{num:02}</span>{label}</a>')
    main.append(f'<section id="{key}"><small>{num:02}　/　{label}</small><h2>{title}</h2>')
    if key=='idea':
        main.append('<p>'+inline(blocks.pop(0))+'</p><div class="cols">')
        for _ in range(2):
            heading,example,description=blocks.pop(0),blocks.pop(0),blocks.pop(0)
            assert heading.startswith('### ')
            main.append('<div><h3>'+inline(heading[4:])+'</h3><article><p>'+inline(example)+'</p><p>'+emphasis(description)+'</p></article></div>')
        main.append('</div><p class="note">'+emphasis(blocks.pop(0))+'</p>')
    parts=iter(blocks)
    first=True
    for block in parts:
        diagram=re.fullmatch(r'!\[(.+?)\]\(docs/(architecture|workflow|verification|delivery-flow)\.svg\)',block)
        if key=='arch' and diagram:
            alt,name=diagram.groups()
            svg=base64.b64encode((here/(name+'.svg')).read_bytes()).decode()
            label='架构图' if name=='architecture' else '流程图'
            links=''
            if name in flow_links:
                links='<div class="flowLinks">'+''.join(
                    f'<a href="#diagram-{target}"'+(' aria-current="location"' if target==name else '')+f'>{title}</a>'
                    for target,title in flow_links.items())+'</div>'
            main.append(f'<figure class="architecture" id="diagram-{name}">{links}<button type="button" aria-label="放大{inline(alt)}" data-label="{label}" aria-expanded="false">放大{label}</button><div class="diagramScroll" tabindex="0" aria-label="{label}，可滚动查看"><img alt="{inline(alt)}" src="data:image/svg+xml;base64,{svg}"></div></figure>')
        elif block.startswith('| '):
            main.append(table(block))
        elif block.startswith('#### '):
            q=inline(block[5:])
            if key=='how':
                if not flow:main.append((here/'map.html').read_text())
                mechanism,example=next(parts),next(parts)
                assert example.startswith('**案例演示**')
                body='<p>'+inline(mechanism)+'</p><p>'+emphasis(example)+'</p>'
                result=next(parts)
                if result.startswith('- '):
                    body+='<ul>'+''.join('<li>'+inline(line[2:])+'</li>' for line in result.splitlines())+'</ul>'
                    result=next(parts)
                elif result.startswith('| '):
                    body+=table(result)
                    result=next(parts)
                assert result.startswith('**阶段成果**')
                flow.append([*q.split(' | '),body+'<p class="outcome">'+emphasis(result)+'</p>'])
            else:
                answer=inline(next(parts))
                opened=' open' if first else ''
                main.append(f'<details{opened}><summary>{q}</summary><p>{answer}</p></details>')
                first=False
        elif block.startswith('### '):
            anchor=' id="cost"' if block.startswith('### 如何控制调用成本') else (' id="publish"' if block.startswith('### 按需发布') else '')
            main.append('<h3'+anchor+'>'+inline(block[4:])+'</h3>')
        elif block.startswith('```'):
            assert block.endswith('```')
            code=html.escape('\n'.join(block.splitlines()[1:-1]))
            main.append('<pre>'+code+'</pre>')
        else:
            main.append('<p>'+emphasis(block)+'</p>')
    main.append('</section>')
assert len(flow)==6
overview,links=intro.split('开源地址 · ',1)
repo='https://github.com/shelby982/shelby-agent-console'
assert links.startswith(f'[{repo[8:]}]({repo})')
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
sidebar='<aside aria-label="文章目录"><button id="tocBtn" aria-expanded="false" aria-controls="tocList">目录　<span>典型场景</span></button><div id="tocList"><b>阅读目录</b>'+''.join(nav)+'</div></aside>'
page=page.replace('@@MAIN@@','<div class="manual">'+sidebar+'<div class="chapters">'+''.join(main)+'</div></div>')
page=page.replace('@@FLOW@@',json.dumps(flow,ensure_ascii=False))
assert '@@' not in page
dest=here.parent/'dist/dsh-agent.html'
dest.parent.mkdir(exist_ok=True)
dest.write_text(page)
print(dest)
