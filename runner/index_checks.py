"""Cross-check enterprise metadata for the GD knowledge-site source index."""
import re

def check(site,base):
    index=(site/'00_资料包索引.md').read_text()
    gaps=(site/'22_待补清单.md').read_text()
    errors=[]
    rows=[[x.strip() for x in row.strip('|').split('|')] for row in index.splitlines() if row.startswith('|')]
    header=next((r for r in rows if r[0]=='口径' and '一级业务' in r),[])
    cols=['范围','一级业务','二级业务','业务能力','流程']
    if not all(k in header for k in cols):
        errors.append('R1 统计表缺范围或独立业务层级列')
    else:
        for key,values in [('企业架构管理系统 V3.0',['102','663','2443','4914']),
                           ('南网宣贯 v2.1',['173','629','2153','3516']),
                           ('企业架构蓝图·应用架构明细',['—']*4)]:
            row=next((r for r in rows if r[0]==key),[])
            if (len(row)!=len(header) or '19' not in row[header.index('范围')]
                or [row[header.index(k)].replace(',','') for k in cols[1:]]!=values):
                errors.append('R1 统计口径错位 '+key)
    for name,data in [('索引',index),('待补清单',gaps)]:
        refs=re.findall(r'\.agentctl/history/(T\d+-before-00\.md)',data)
        proof=base/'history'/refs[0] if refs else None
        if not proof or proof.resolve()!=proof or not proof.is_file():
            errors.append('R2 缺历史台账 '+name)
            continue
        lines=proof.read_text().splitlines()
        for n in (101,109):
            if len(lines)<n or '用户确认不看' not in lines[n-1] or lines[n-1].split('|')[1].strip() not in data or str(n) not in data:
                errors.append(f'R2 {name} 无法查证第{n}行')
    if not re.search(r'\[现状·A\] GD/省侧本批/BA-02/R148[^\n]*flow-a1\.html 业务全景',index):
        errors.append('R3 BA-02/R148 证据分级或入口偏离65号基线')
    return errors+chapters(site,index)


def chapters(site,index):
    """Check file-specific numeric chapter ranges where source headings are numbered."""
    errors=[]
    for n,row in enumerate(index.splitlines(),1):
        if not row.startswith('|') or '§' not in row:
            continue
        parts=[x.strip() for x in row.strip('|').split('|')]
        if len(parts)!=5:
            continue
        refs=re.findall(r'(\d{2})\s*§(\d+)(?:[–—-]§?(\d+))?',parts[2])
        common=re.search(r'各页\s*§(\d+)[–—-]§?(\d+)',parts[2])
        if common:
            refs.extend((key,*common.groups()) for key in re.findall(r'\[(\d{2})\]\(',parts[-1]))
        for key,start,end in refs:
            files=[f for f in site.glob(key+'_*.md') if '通讯录' not in f.name and f.resolve()==f]
            if len(files)!=1:
                continue
            heads=set(re.findall(r'^#{2,4}\s*(\d+)',files[0].read_text(),re.M))
            for missing in sorted({start,end or start}-heads):
                errors.append(f'索引第{n}行 {files[0].name} 无 §{missing}')
    return errors
