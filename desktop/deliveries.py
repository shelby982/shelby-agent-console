"""Desktop package view. Paths are resolved from the project policy, never supplied by the UI."""
import json,subprocess,re,runpy
from pathlib import Path

def request(c,body,command):
    base=c["BASE"]
    delivery=c["delivery_module"]()
    cfg=delivery["settings"](base)
    if not cfg:
        return dict(configured=False)
    scope=c["gate_module"]()["profiles"]["project"]["policy"](c)
    if not scope:
        raise ValueError("当前项目缺少知识站范围")
    root=c["ROOT"]
    with c["queue"]() as tasks:
        plans=list(dict.fromkeys(t["plan"] for t in tasks.values() if t.get("plan")))
        if not plans:
            return dict(configured=True,plans=[],requirements=delivery["requirements"](base))
        pid=body.get("plan") or plans[-1]
        group=c["plan_rows"](tasks,pid)
    action=body["action"]
    if action=="deliveryCheck":
        command(root,["delivery",pid])
    with c["lock"]("workspace.lock",shared=True), c["queue"]() as tasks:
        group=c["plan_rows"](tasks,pid)
        data=delivery["summary"](root,base,scope,group)
        data.update(configured=True,plans=plans)
        for k in data["requirements"]:
            data["mapping"].setdefault(k,[t["id"] for t in group if k in t.get("outputs",[])])
        if action in ("deliveryOpen","deliveryFeedback"):
            if not data['version'] or data['status']!='PASS' or body.get('version')!=data['version']:
                raise ValueError('成果未通过或版本已变化，请重新检查')
        if action=='deliveryOpen':
            file=body.get('file')
            if file not in data['files']:
                raise ValueError('仅可打开本计划已核验的成果')
            library=runpy.run_path(str(Path(__file__).resolve().parents[1]/'runner/outcomes.py'))['catalog'](c,tasks,{'items':{}})
            if any(x['file']==file and x['stale'] for x in library['items']):
                raise ValueError('上游成果已经变化，请复核依赖')
            target=root/scope['directory']/file
            if target.suffix.lower() in ('.html','.htm'):
                runpy.run_path(str(Path(__file__).with_name('open_page.py')))['open_page'](target)
            else:
                subprocess.run(['/usr/bin/open',str(target)],check=True,timeout=8)
        if data["version"] and data['status']=='PASS':
            if not re.fullmatch('[0-9a-f]{16}',data['version']):
                raise ValueError('无效成果版本')
            feedback=base/(pid+'.'+data['version']+'.feedback.json')
            if feedback.resolve()!=feedback:
                raise ValueError('反馈文件被重定向')
            data['feedback']=json.loads(feedback.read_text()) if feedback.exists() else []
            if action=='deliveryFeedback':
                message=body.get('message')
                if not isinstance(message,str) or not 0<len(message.strip())<=2000:
                    raise ValueError('请填写 1 至 2000 字的反馈')
                data['feedback'].append(dict(at=c['now'](),message=message.strip()))
                c['save'](feedback,json.dumps(data['feedback'],ensure_ascii=False))
        return data
