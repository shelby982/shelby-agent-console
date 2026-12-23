"""Local resource policy. No model calls or workspace-controlled pricing."""
import contextlib,fcntl,hashlib,json,os,re,runpy,shutil,tempfile,time
from pathlib import Path

MODES={'economy':'经济优先','speed':'效率优先','quality':'质量优先','unattended':'无人值守'}
DEFAULT=dict(mode='economy',daily=0,reserve=0)
CONTENT=r'文案|创意|分镜|故事线|润色|头脑风暴|话术|商机分析|汇报大纲|内容策划|汇报提纲|改写|提炼卖点|撰写.{0,10}(报告|方案)|根据.{1,12}(摘要|归纳|对比|总结)'
LOCAL=r'本地|工作区|目录|文件路径|源代码|源码|脚本|链接检查|运行|浏览器|测试|单元|校验|核[实验]|查证|调研|检索|联网|网页抓取|原件|验收|部署|保密|敏感|隐私|禁止外发|\.\w{2,5}\b'
COMPLEX=r'交叉核实|开放式|技术调研|证据链|事实核查|关键结论|原始出处|架构|跨系统|多来源|多源|复杂|疑难|核实|原始信息|故障'
def account():
    # Separate login environments and client installations without storing credentials.
    sources=[str(shutil.which(k)) for k in ('codex','dsh')]
    sources += [str(os.environ.get(k,'')) for k in ('DEEPSEEK_API_KEY','DSH_HOME','CODEX_HOME','AGENTCTL_DSH_PATCH','AGENTCTL_DSH_AUTH')]
    return hashlib.sha256(json.dumps(sources).encode()).hexdigest()[:24]

@contextlib.contextmanager
def locked():
    root=Path.home().resolve()/'.config/agentctl'
    root.mkdir(parents=True,exist_ok=True,mode=0o700)
    path=root/'economy.json'
    guard=root/'economy.lock'
    if path.resolve()!=path or guard.resolve()!=guard:raise ValueError('资源策略路径异常')
    with guard.open('a') as fd:
        fcntl.flock(fd,fcntl.LOCK_EX)
        state=json.loads(path.read_text()) if path.exists() else {}
        before=json.dumps(state)
        yield state
        if json.dumps(state)!=before:
            with tempfile.NamedTemporaryFile('w',dir=root,delete=False) as f:
                json.dump(state,f)
                f.flush()
                os.fsync(f.fileno())
            os.replace(f.name,path)

def config(body):
    cfg={k:body.get(k) for k in DEFAULT}
    if cfg['mode'] not in MODES or any(type(cfg[k])!=int or not 0<=cfg[k]<=100000 for k in ('daily','reserve')):
        raise ValueError('请选择策略，并使用 0–100000 范围内的整数')
    with locked() as state:
        if 'doubaoAuto' in body:
            if type(body['doubaoAuto']) is not bool:raise ValueError('无效的豆包自动发送选项')
            state.setdefault('doubaoProjects',{})[str(Path.cwd())]=body['doubaoAuto']
        state['policy']=cfg
    return current()

def parse(data):
    dsh=data.get('dsh','')
    values=re.findall(r'剩余 (\d+)%',data.get('codex',''))
    cash=re.search(r'CNY (-?\d+(?:\.\d+)?)',dsh)
    return dict(codex=min(map(int,values)) if values else None,
                balance=float(cash[1]) if cash else None,empty='· 不可用' in dsh)

def observe(data):
    with locked() as state:
        a=state.setdefault(account(),{})
        a.update(parse(data),at=time.time())
        if a['empty'] or a['balance']==0:a['tripped']=True
        elif a['balance'] is not None and a['balance']>0:a.pop('tripped',None)
    return current()

def view(state):
    cfg={**DEFAULT,**state.get('policy',{})}
    a=state.get(account(),{})
    fresh=0<=time.time()-a.get('at',0)<300
    money=a.get('balance') if fresh else None
    codex=a.get('codex') if fresh else None
    count=state.get('used',0) if state.get('day')==time.strftime('%Y-%m-%d') else 0
    stop=''
    if a.get('tripped') or fresh and a.get('empty'):stop='DeepSeek 余额耗尽，请充值后重新查询'
    elif cfg['daily'] and count>=cfg['daily']:stop='今日 DSH 调用预算已用完'
    elif cfg['reserve'] and money is None:stop='余额未知，无法确认 DSH 保留金额'
    elif money is not None and money<=cfg['reserve']:stop='DSH 余额已达保留金额'
    return dict(**cfg,doubaoAuto=state.get('doubaoProjects',{}).get(str(Path.cwd()),False),used=count,stop=stop,balance=money,codex=codex,fresh=fresh)

def current():
    with locked() as state:return view(state)

def refresh():
    status=current()
    if status['fresh']:return status
    # Never start a project-local executable to query an account.
    base=Path.home()
    if not (os.getenv('DEEPSEEK_API_KEY') or (base/'.dsh/.credentials.yaml').is_file() or (base/'.codex/auth.json').is_file()):
        return status
    if any(Path(path).resolve().is_relative_to(Path.cwd()) for k in ('codex','dsh') if (path:=shutil.which(k))):
        return status
    bal=runpy.run_path(str(Path(__file__).with_name('balances.py')))
    return observe(bal['live']())

def preflight(engine):
    q=current()
    if not q['fresh']:
        q=refresh()
    if engine=='dsh' and q['stop']:raise ValueError(q['stop'])
    if engine=='codex' and q['codex']==0:raise ValueError('Codex 额度已耗尽，请刷新额度或等待重置')

def admit(engine):
    with locked() as state:
        q=view(state)
        if engine=='codex':
            if q['codex']==0:raise ValueError('Codex 额度已耗尽，请刷新额度或等待重置')
            return
        if engine!='dsh':return
        if q['stop']:raise ValueError(q['stop'])
        state.update(day=time.strftime('%Y-%m-%d'),used=q['used']+1)

def trip():
    with locked() as state:
        state.setdefault(account(),{}).update(tripped=True,at=0)

def route(rows,reasons,goal,q,allow_manual):
    required={i for r in rows for i in r.get('depends',[]) if i not in r.get('optional',[])}
    for i,r in enumerate(rows):
        title=r['title']
        explicit='目标提及' in reasons[i]
        manual=q.get('doubaoAuto') or allow_manual and q['mode']!='unattended'
        restricted=re.search('禁止外发|涉密|禁止分享|保密|隐私|敏感',goal) or re.search(LOCAL,title+' '+r.get('accept',''))
        if r['agent']=='doubao':
            if not manual or (restricted or i+1 in required or r.get('outputs') or q['mode']=='speed' or q['codex']==0) and not re.search('豆包|doubao',goal,re.I):
                if re.search('豆包|doubao',goal,re.I):raise ValueError('当前为无人值守，请改用有人交接模式或取消指定豆包')
                r['agent']='codex'
                reasons[i]='自动执行链路排除手动交接'
                continue
            else:continue
        if explicit or r['write'] or '高风险' in reasons[i]:continue
        def assign(agent,why):
            r['agent']=agent
            reasons[i]=MODES[q['mode']]+' · '+why
        content=re.search(CONTENT,title) and not restricted
        if manual and content and i+1 not in required and not r.get('outputs') and q['mode'] in ('economy','quality','unattended') and q['codex']!=0:
            assign('doubao','豆包客户端自动执行，Codex 复核' if q.get('doubaoAuto') else '免费内容任务，人工确认交接，Codex 复核')
        elif re.search(COMPLEX,title) and q['codex']!=0:
            assign('codex','关键事实与复杂分析优先使用订阅')
        elif q['stop']:
            assign('codex',q['stop']+'，需恢复 DSH 后独立复核')
        elif q['codex'] is not None and q['codex']<20 and q['balance'] is not None and q['balance']>=10:
            assign('dsh','保留 Codex 额度用于独立验收')
        elif '同项目' in reasons[i] and q['mode'] in ('economy','unattended'):continue
        elif q['mode']=='speed' and q['balance'] is not None and q['balance']>=20 and '同项目' not in reasons[i]:
            assign('dsh','余额充足，常规任务分流')
        elif q['mode']=='quality' and q['codex']!=0:
            assign('codex','加强证据核查，保留独立复核')
        elif q['balance'] is not None and q['balance']<20 and q['codex'] is not None and q['codex']>=20 and '同项目' not in reasons[i]:
            assign('codex','DSH 余额较低，优先订阅执行，保留 DSH 复核')
        if q['codex']==0:reasons[i]+=' · Codex 已耗尽，双端复核需等待恢复'

def batch(c,body):
    """One workspace, one plan. Validate all task revisions before committing the queue."""
    import io
    items=body.get('items')
    if not isinstance(items,list) or not 2<=len(items)<=12:raise ValueError('每次请选择 2 至 12 项')
    importing=body['action']=='returnBatch'
    def unique(pairs):
        if len(dict(pairs))!=len(pairs):raise ValueError('重复的任务编号')
        return dict(pairs)
    if importing:
        answers=json.loads(body['text'],object_pairs_hook=unique)
        if not isinstance(answers,dict) or set(answers)!={i['id'] for i in items} or any(not isinstance(v,str) or not v.strip() for v in answers.values()):
            raise ValueError('请完整返回每个任务的非空文本，编号不能增减')
    prompts={}
    with c['queue']() as tasks:
        rows=[]
        for i in items:
            t=c['get'](tasks,i['id'])
            if not t.get('plan') or t['agent']!='doubao' or t['write'] or t.get('schedule') or t.get('paused') or c['missing'](tasks,t):
                raise ValueError('仅支持同计划的就绪豆包只读任务')
            if hashlib.sha256(json.dumps(t,sort_keys=True).encode()).hexdigest()!=i.get('version'):
                raise ValueError('任务已变化，请刷新并重新交接')
            if importing and t['state']!='external':raise ValueError('任务尚未交接')
            if not importing and t['state'] not in ('pending','external','rework','blocked'):raise ValueError('任务状态不支持批量交接')
            rows.append(t)
        if len({t['plan'] for t in rows})!=1 or len({t['id'] for t in rows})!=len(items):
            raise ValueError('任务必须同计划且不能重复')
        for t in rows:
            with contextlib.redirect_stdout(io.StringIO()) as buf:
                c['manual'](tasks,t,'import' if importing else 'export',answers[t['id']] if importing else '')
            prompts[t['id']]=buf.getvalue().strip()
    if importing:return dict(message='已分别登记，等待逐项独立复核')
    return dict(message='以下是互相独立的任务。仅返回一个 JSON 对象，键为原任务编号，值为对应的完整答复字符串。不要省略或新增编号。\n'+json.dumps(prompts,ensure_ascii=False,indent=2))
