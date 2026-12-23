"""Read-only provider probes. Return only allowlisted quota fields."""
import runpy,json,os,subprocess,sys,time,ssl,http.client,concurrent.futures
from pathlib import Path
from decimal import Decimal

def amount(value):
    n=Decimal(str(value))
    if not n.is_finite() or abs(n)>10**12 or n.as_tuple().exponent < -12:raise ValueError()
    return format(n,'f')

def deepseek():
    if os.getenv('AGENTCTL_DSH_PATCH'):return '自定义配置，未查询'
    mode=os.getenv('AGENTCTL_DSH_AUTH','auto')
    key=os.getenv('DEEPSEEK_API_KEY') if mode!='stored' else None
    if not key and mode!='env':
        import yaml
        file=Path(os.environ.get('DSH_HOME',Path.home()/'.dsh'))/'.credentials.yaml'
        if file.is_absolute() and file.resolve()==file and file.is_file():
            key=yaml.safe_load(file.read_text())['refs'].get('DEEPSEEK_API_KEY')
    if not key or not key.startswith('sk-'):return '未找到可查询的 DeepSeek API 凭据'
    ctx=ssl.create_default_context()
    if not ctx.get_ca_certs():
        import certifi
        ctx.load_verify_locations(certifi.where())
    conn=http.client.HTTPSConnection('api.deepseek.com',timeout=6,context=ctx)
    try:
        conn.request('GET','/user/balance',headers={'Authorization':'Bearer '+key})
        response=conn.getresponse()
        if response.status!=200:return '查询失败 · HTTP '+str(response.status)
        data=json.loads(response.read(65536))
    finally:conn.close()
    rows=[x['currency']+' '+amount(x['total_balance']) for x in data['balance_infos'] if x['currency'] in ('CNY','USD')]
    return (' / '.join(rows) or '未返回余额')+(' · 不可用' if data.get('is_available') is False else '')

def windows(data):
    rows=[]
    for slot in ('primary','secondary'):
        x=data.get(slot)
        if not x:continue
        minutes=x.get('windowDurationMins')
        duration={300:'5 小时',10080:'每周',1440:'每日'}.get(minutes,str(minutes)+' 分钟' if minutes else '当前周期')
        left=max(0,100-int(x['usedPercent']))
        rows.append(duration+'剩余 '+str(left)+'%'+(time.strftime(' · %m-%d %H:%M 重置',time.localtime(x['resetsAt'])) if x.get('resetsAt') else ''))
    credits=data.get('credits') or {}
    if credits.get('hasCredits') and credits.get('balance') is not None:rows.append('点数 '+amount(credits['balance']))
    return ' / '.join(rows) or '当前账号未提供额度'

def codex():
    p=subprocess.Popen(['codex','app-server'],cwd=Path.home(),stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True)
    try:
        for msg in [dict(id=1,method='initialize',params=dict(clientInfo=dict(name='shelby',version='1'))),dict(method='initialized'),dict(id=2,method='account/rateLimits/read',params=None)]:
            print(json.dumps(msg),file=p.stdin,flush=True)
            if 'id' in msg:
                for line in p.stdout:
                    reply=json.loads(line)
                    if reply.get('id')==msg['id']:break
                else:raise ValueError()
                if 'error' in reply:return '额度不可用，请检查 Codex 登录'
        return windows(reply['result']['rateLimits'])
    finally:
        p.terminate()
        try:p.wait(timeout=1)
        except subprocess.TimeoutExpired:p.kill();p.wait()

def manual(body,save):
    path=Path.home()/'.config/agentctl/doubao-quota.json'
    if path.resolve()!=path:raise ValueError('额度文件路径异常')
    if body.get('action')=='quotaSave':
        unit=body.get('unit')
        if unit not in ('次','点','元','%'):raise ValueError('请选择额度单位')
        try:
            value=amount(body['value'])
            if not 0<=Decimal(value)<=(100 if unit=='%' else 10**12):raise ValueError()
        except Exception:raise ValueError('请输入有效剩余额度') from None
        path.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
        save(path,json.dumps(dict(value=value,unit=unit,at=time.strftime('%Y-%m-%d %H:%M'))))
    if not path.is_file():return '免费使用 · 手动交接 · 未登记'
    x=json.loads(path.read_text())
    return amount(x['value'])+x['unit']+' · 手动登记于 '+x['at']

def probe(name):
    try:
        result=subprocess.run([sys.executable,'-I',str(Path(__file__).resolve()),name],capture_output=True,text=True,timeout=10,cwd=Path.home())
        return result.stdout.strip() if not result.returncode and result.stdout.strip() else '查询失败，请检查登录或连接'
    except subprocess.TimeoutExpired:return '查询超时'

def read(body,save):
    local=manual(body,save)
    if body['action']=='quotaSave':return dict(doubao=local)
    data=live()
    eco=runpy.run_path(str(Path(__file__).with_name('economy.py')))
    return dict(**data,doubao=local,policy=eco['observe'](data))
    
def live():
    with concurrent.futures.ThreadPoolExecutor(2) as pool:
        a,b=pool.map(probe,['codex','dsh'])
    return dict(codex=a,dsh=b,at=time.strftime('%Y-%m-%d %H:%M:%S'))

if __name__=='__main__':
    try:print({'codex':codex,'dsh':deepseek}[sys.argv[1]]())
    except Exception:sys.exit(1)
