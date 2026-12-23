'use strict'
const $=id=>document.getElementById(id)
const key=location.hash.slice(1)||sessionStorage.getItem('access')||''
sessionStorage.setItem('access',key)
history.replaceState(null,'',location.pathname)
const esc=v=>String(v??'').replace(/[&<>"']/g,c=>'&#'+c.charCodeAt(0)+';')
const fmt=n=>n==null?'—':n.toLocaleString('zh-CN')
const sec=n=>n==null?'—':n<60?n.toFixed(1)+' 秒':Math.floor(n/60)+' 分 '+Math.floor(n%60)+' 秒'
const name=a=>a==='runner'?'Local Runner':a==='doubao'?'豆包':a==='dsh'?'DSH':'Codex'
const strategyNames={economy:'经济优先',speed:'效率优先',quality:'质量优先',unattended:'无人值守'}
const tabs=['任务看板','依赖关系','交付物','用量统计']
const laneNames=['待执行','执行中','待验收','需处理','已完成']
const colors=['#71817c','#2868be','#906029','#bd4931','#117557']
const states={needs_verification:[3,'需复验'],pending:[0,'待执行'],running:[1,'执行中'],review_pending:[2,'待验收'],reviewing:[2,'验收中'],failed:[3,'失败'],blocked:[3,'阻塞'],rework:[3,'需返工'],external:[3,'外部处理'],stopped:[3,'已停止'],interrupted:[3,'已中断'],completed:[4,'已完成']}
const live=t=>['running','reviewing'].includes(t.state)
let doubaoAuto=false
const desktopReady=t=>!t.desktopBusy&&t.agent==='doubao'&&!t.paused&&!missing(t).length&&(['pending','rework','external','blocked'].includes(t.state)||(['failed','stopped','interrupted'].includes(t.state)&&!t.runs.at(-1)?.review))
const state=t=>t.desktopBusy?[1,'豆包自动执行中']:doubaoAuto&&desktopReady(t)&&['pending','rework'].includes(t.state)?[0,'待豆包自动执行']:Object.keys(t.assetGaps||{}).length?[3,"待补素材"]:desktopReady(t)?[3,t.state==='external'?'等待豆包回复':'待豆包交接']:t.paused&&!live(t)?[3,'计划已暂停']:states[t.state]||[3,t.state]
const tag=t=>'<span class="tag" style="--accent:'+colors[state(t)[0]]+'">'+esc(state(t)[1])+'</span>'
const button=(txt,op,id='',cl='')=>'<button class="'+cl+'" data-op="'+op+'" data-id="'+esc(id)+'">'+esc(txt)+'</button>'
let quotaSnapshot=null,quotaInFlight=null,quotaTime=0
let tasks=[], plans={}, tab=0, last='', busy=false, timer, draft=null
const find=id=>tasks.find(t=>t.id===id)
const missing=t=>t.deps.filter(k=>find(k)?.state!=='completed'||t.assetGaps?.[k])
const runRows=ts=>ts.flatMap(t=>t.runs.map((r,i)=>({...r,t,i})))
const usage=rs=>rs.filter(r=>r.metrics?.usage)
const tokens=rs=>usage(rs).length?usage(rs).reduce((n,r)=>n+r.metrics.usage.tokens,0):null
function elapsed(r){
  if(r.metrics?.seconds!=null)return r.metrics.seconds
  const parse=s=>Date.parse(s.replace(' ','T'))
  if(!r.finished&&(!live(r.t)||r.i!==r.t.runs.length-1))return null
  return Math.max(0,((r.finished?parse(r.finished):Date.now())-parse(r.started))/1000)
}
function notice(msg,bad=false){
  clearTimeout(timer)
  const n=$('notice')
  if($('dialog').open)$('dialog').append(n)
  else document.body.append(n)
  n.hidden=false;n.className=bad?'bad':'';n.textContent=msg
  timer=setTimeout(()=>n.hidden=true,bad?7000:3800)
}
async function api(action,data={}){
  const res=await fetch('/api',{method:'POST',headers:{Authorization:'Bearer '+key,'Content-Type':'application/json'},body:JSON.stringify({action,...data})})
  const result=await res.json()
  if(!res.ok)throw Error(result.error||'请求失败')
  return result
}
async function refresh(force=false){
  if(busy)return
  busy=true
  try{
    const result=await api('state')
    $('signal').className=''
    $('signal').textContent='已同步 '+new Date().toLocaleTimeString('zh-CN',{hour12:false})
    const check=JSON.stringify(result)
    if(force||last!==check||result.tasks.some(live)){
      doubaoAuto=!!result.doubaoAuto;projectRequirements=result.requirements||{};last=check;tasks=result.tasks;plans=result.plans
      const projectName=result.root.split('/').pop()
      $('project').textContent=projectName
      $('root').textContent=result.root
      const old=$('plan').value
      if($('plan').options.length!==Object.keys(plans).length+1){
        $('plan').innerHTML='<option value="">全部计划</option>'+Object.keys(plans).reverse().map(p=>'<option>'+esc(p)+'</option>').join('')
        $('plan').value=old
      }
      render()
    }
  }catch(e){$('signal').className='off';$('signal').textContent='连接中断';if(force)notice(e.message,true)}
  finally{busy=false}
}
function card(t){
  const a=live(t)?t.runs.at(-1).agent:t.agent
  return '<button class="card" data-op="detail" data-id="'+esc(t.id)+'"><div class="row"><span class="mono">'+esc(t.id)+'</span>'+tag(t)+'</div><p>'+esc(t.title)+'</p><div class="row"><small>'+name(a)+' · '+(t.write&&t.state!=='reviewing'?'可写':'只读')+'</small><small>'+esc(live(t)?sec(elapsed({...t.runs.at(-1),t,i:t.runs.length-1})):missing(t).length?'等待 '+missing(t).join('、'):t.deps.length?'依赖 '+t.deps.join('、'):t.runs.length+' 次记录')+'</small></div></button>'
}
function render(){
  const plan=$('plan').value,engine=$('engine').value,q=$('search').value.toLowerCase().trim()
  const all=tasks.filter(t=>(!plan||t.plan===plan)&&(!q||[t.id,t.title,t.plan].join(' ').toLowerCase().includes(q)))
  const ts=all.filter(t=>!engine||(live(t)?t.runs.at(-1).agent:t.agent)===engine)
  const rs=runRows(all).filter(r=>!r.manual&&r.agent!=='runner'&&(!engine||r.agent===engine))
  const count=i=>ts.filter(t=>state(t)[0]===i).length
  const metrics=[['任务总数',ts.length,count(4)+' 已完成 · '+count(0)+' 待执行'],['正在执行',ts.filter(live).length,'含正在验收的任务'],['待处理',count(3),'另有 '+ts.filter(t=>t.state==='review_pending').length+' 项待验收'],['调用次数',rs.length,'执行和验收 · 不含人工'],['已记录 Token',tokens(rs),usage(rs).length+' / '+rs.length+' 次有用量']]
  $('stats').innerHTML=metrics.map(([l,n,h])=>'<div class="metric">'+l+'<b>'+fmt(n)+'</b><small>'+h+'</small></div>').join('')
  $('agents').innerHTML=['dsh','codex','doubao'].map(a=>{
    const runs=runRows(all).filter(r=>r.agent===a&&(a==='doubao'||!r.manual))
    const handoffs=all.filter(t=>t.agent==='doubao'&&desktopReady(t)).length
    const active=all.filter(t=>live(t)&&t.runs.at(-1).agent===a)
    return '<button class="agent '+(engine===a?'active':'')+'" data-op="engine" data-id="'+a+'"><span class="avatar '+a+'">'+(a==='codex'?'&gt;_':a==='doubao'?'豆':'D')+'</span><span><strong>'+(a==='dsh'?'DeepSeek Harness':name(a))+'</strong><small>'+esc(a==='doubao'?(handoffs?handoffs+' 项待交接':'本地客户端'):active.length?active.map(t=>t.id+(t.state==='reviewing'?' 验收':' 执行')).join(' · '):'暂无运行任务')+'</small></span><span class="tail">'+runs.length+(a==='doubao'?' 次交接<small>人工回填':' 次调用<small>'+fmt(tokens(runs))+' Token')+'</small></span><span class="quotaStrip" data-quota="'+a+'"></span></button>'
  }).join('')
  paintQuotas()
  $('tabs').innerHTML=tabs.map((v,i)=>button(v,'tab',i,i===tab?'active':'')).join('')
  $('controls').innerHTML=plan?'<span class="mono">'+esc(plan)+'</span>'+button('启动计划','start',plan,'primary')+button('暂停计划','pause',plan,'danger')+'<small>操作包含此计划内的所有任务</small>':''
  let view=$('view')
  if(!tasks.length){view.innerHTML='<div class="blank"><h2>从一个目标开始</h2><p>选择规划模式，或自行指定任务和负责人。创建后可检查计划再启动。</p>'+button('新建第一个计划','create','','primary')+'</div>';return}
  if(tab===3){view.innerHTML=usageView(rs);return}
  if(!ts.length){view.innerHTML='<div class="blank">没有匹配的任务</div>';return}
  if(tab===0)view.innerHTML='<div class="kanban">'+laneNames.map((label,i)=>'<div class="lane"><h3><i class="dot" style="background:'+colors[i]+'"></i>'+label+'<span class="count">'+count(i)+'</span></h3>'+(ts.filter(t=>state(t)[0]===i).reverse().map(card).join('')||'<div class="empty">暂无任务</div>')+'</div>').join('')+'</div>'
  if(tab===1)graph(ts)
  if(tab===2)view.innerHTML=filesView(runRows(ts).reverse())
}
function graph(ts){
  const depth=new Map(),visible=new Set(ts.map(t=>t.id))
  for(const t of ts)depth.set(t.id,Math.max(0,...t.deps.filter(d=>visible.has(d)).map(d=>(depth.get(d)??0)+1)))
  const cols=Array.from({length:Math.max(...depth.values())+1},()=>[])
  ts.forEach(t=>cols[depth.get(t.id)].push(t))
  $('view').innerHTML='<div class="panel"><small>从左向右按依赖排列 · 同列任务没有相互依赖 · 仅连线当前可见任务</small><div class="graph" id="graph"><svg id="edges"></svg>'+cols.map(c=>'<div class="col">'+c.map(card).join('')+'</div>').join('')+'</div></div>'
  draw()
}
function draw(){
  if(!$('graph'))return
  const box=$('graph').getBoundingClientRect(), svg=$('edges')
  svg.setAttribute('width',box.width);svg.setAttribute('height',box.height)
  const pos=new Map([...$('graph').querySelectorAll('.card')].map(e=>[e.dataset.id,e.getBoundingClientRect()]))
  let lines=''
  for(const [id,b] of pos)for(const d of find(id).deps){
    if(!pos.has(d))continue
    const a=pos.get(d),x=a.right-box.left,y=a.top+a.height/2-box.top,u=b.left-box.left,v=b.top+b.height/2-box.top
    const color=find(d).state==='completed'?'#269976':'#93a59e'
    lines+='<path d="M'+x+' '+y+' C'+(x+30)+' '+y+' '+(u-30)+' '+v+' '+(u-5)+' '+v+'" fill="none" stroke="'+color+'" stroke-width="1.5"/><path fill="'+color+'" d="M'+u+' '+v+'l-7 -4v8z"/>'
  }
  svg.innerHTML=lines
}
window.addEventListener('resize',draw)
function table(head,rows){
  return '<table><thead><tr>'+head.map(h=>'<th>'+h+'</th>').join('')+'</tr></thead><tbody>'+rows.map(row=>'<tr>'+row.map(c=>'<td>'+c+'</td>').join('')+'</tr>').join('')+'</tbody></table>'
}
function fileLinks(t,r,i){
  return (r.metrics?.files||[]).map((f,j)=>'<div>'+button(f,'file',t.id+':'+i+':'+j,'link')+'</div>').join('')
}
function filesView(rows){
  if(!rows.length)return '<div class="blank">任务执行后，这里会显示各轮结果和验收意见。</div>'
  return '<div class="panel"><small>交付文本保留各轮版本。文件为写入期间检测到的新增或变更项，预览读取当前内容。</small>'+table(['任务','轮次','执行者','时间','记录','变更文件'],rows.map(r=>[button(r.t.id,'detail',r.t.id,'link'),r.i+1,name(r.agent),esc(r.started),r.finished?button(r.review?'验收意见':'执行结果','file',r.t.id+':'+r.i,'link'):'进行中',fileLinks(r.t,r,r.i)||'—']))+'</div>'
}
function firstReview(rs,agent){
  const seen=new Set()
  let pass=0
  for(const r of rs){
    if(r.review||r.agent!==agent||seen.has(r.t.id))continue
    const index=r.t.runs.findIndex(v=>v.review&&['completed','rework','blocked'].includes(v.outcome))
    if(index<1||r.t.runs[index].manual)continue
    const execution=r.t.runs.slice(0,index).reverse().find(v=>!v.review)
    if(execution?.manual||execution?.agent!==agent)continue
    seen.add(r.t.id)
    if(r.t.runs[index].outcome==='completed')pass++
  }
  return seen.size?Math.round(pass/seen.size*100)+'% ('+pass+'/'+seen.size+')':'—'
}
function usageView(rs){
  const by=['dsh','codex','doubao'].map(a=>{
    const list=rs.filter(r=>r.agent===a),n=tokens(list)
    const seconds=list.map(elapsed).filter(x=>x!=null)
    return [name(a),firstReview(rs,a),list.length,usage(list).length,sec(seconds.length?seconds.reduce((a,b)=>a+b,0):null),fmt(n)+'<div class="meter"><i style="width:'+(100*(n||0)/(tokens(rs)||1))+'%"></i></div>']
  })
  return costSummary(rs)+'<div class="panel"><h3>平台用量</h3>'+table(['平台','首验通过率','调用','有用量记录','累计运行时间','Token 占比'],by)+'<small>首验按首次明确通过或退回归属执行者，排除环境和证据问题。累计时长包含并发时间。缺失值显示 —，不含草案生成、外部导入与独立对话。</small></div><div class="panel"><h3>调用明细</h3>'+table(['任务','开始时间','平台','阶段','用时','输入','输出','缓存读取','总 Token'],[...rs].sort((a,b)=>b.started.localeCompare(a.started)).map(r=>{
    const u=r.metrics?.usage
    return [button(r.t.id,'detail',r.t.id,'link'),esc(r.started),name(r.agent),r.review?'验收':'执行',sec(elapsed(r)),fmt(u?.input),fmt(u?.output),fmt(u?.cached),fmt(u?.tokens)]
  }))+'<small>总量采用平台上报值。Codex 的输入已含缓存读取，DSH 会单列缓存。用量不代表实际账单。</small></div>'
}
function modal(title,html){
  $('title').textContent=title
  $('body').innerHTML=html
  $('dialog').showModal()
  $('dialog').scrollTop=0
}
function detail(id){
  const t=find(id)
  let issue={ENVIRONMENT:'验收环境受阻 · 修复环境后重验',EVIDENCE:'证据不足 · 补充证据后重验',ARCHITECTURE:'架构问题 · 需重新规划'}[t.runs.at(-1)?.verdict]
  if(t.state==='needs_verification')issue=t.write?'写入证据已失效，请重新执行并审查副本':t.delivery?.method&&!t.delivery?.evidence?'执行证据已变化，请重新执行并复核':'当前交付无效，请在验收中心复验'
  if(Object.keys(t.assetGaps||{}).length)issue=Object.values(t.assetGaps).join('；')+'。请先补齐并复验素材，工作详情可查看现有成果。'
  let actions=issue?'<small>'+esc(issue)+'</small>':''
  if(t.write&&t.delivery?.gate&&['completed','review_pending'].includes(t.state)){
    const g=t.delivery.gate
    actions+='<small>'+esc(g.regression?'副本验证、审查与集成回归均通过':'副本已验证，尚未完成合入')+' · '+esc(g.changed.join('、'))+'</small>'
  }
  if(live(t))actions=button('停止任务','stop',id,'danger')
  if(desktopReady(t)){
    if(doubaoAuto&&t.state!=='external')actions+=button('豆包自动执行', ['failed','stopped','interrupted'].includes(t.state)?'resume':'run',id,'primary')
    actions+=button(t.state==='external'?'回填豆包回复':'准备豆包交接','doubao',id)
  }
  else if(!t.paused&&!missing(t).length){
    if(((t.write||t.delivery?.method&&!t.delivery?.evidence)&&t.state==='needs_verification')||['pending','rework','blocked'].includes(t.state))actions+=button(t.state==='pending'?'执行一轮':'重新执行','run',id,'primary')
    if(['stopped','failed','interrupted'].includes(t.state))actions+=button(issue?'重新验收':'重试该阶段','resume',id,'primary')
    if(t.state==='review_pending')actions+=button('交叉验收','review',id,'primary')
  }
  if(!t.schedule&&t.runs.at(-1)?.verdict==='ARCHITECTURE')actions+=button('重新规划','replan',id,'primary')
  if(t.schedule&&!live(t))actions+='<small>由后台调度管理</small>'
  if(!Object.keys(t.assetGaps||{}).length&&!t.schedule&&['pending','rework','blocked','failed','stopped','interrupted'].includes(t.state))actions+=button('转交 '+name(t.agent==='dsh'?'codex':'dsh'),'handoff',id)
  if(t.agent==='doubao'&&t.state==='external')actions+=button('取消交接','cancelLocal',id)
  if(!Object.keys(t.assetGaps||{}).length&&!t.write&&!t.schedule&&['pending','rework','blocked','failed','stopped','interrupted'].includes(t.state))actions+=t.agent==='doubao'?button('转交 DSH','toDsh',id):button('转交豆包','toDoubao',id)
  if(desktopReady(t)&&batchGroup(t).length>=2)actions+=button('同计划批量交接','batch',id)
  if(t.plan)actions+=button('查看所属计划','scope',t.plan)
  modal(id+' 任务详情','<div class="row">'+tag(t)+'<small>'+name(t.agent)+' · '+(t.write?'工作区可写':'只读')+'</small></div><h3>目标</h3><p>'+esc(t.title)+'</p><h3>验收标准</h3><p>'+esc(t.accept)+'</p><div class="line">前置任务 '+(t.deps.map(d=>button(d,'detail',d,'link')).join(' ')||'无')+'</div><div class="actions">'+actions+'</div><h3>执行记录</h3>'+([...t.runs].reverse().map((r,k)=>{
    const i=t.runs.length-1-k
    const m=r.method
    const method=m?'<div class="sheet"><b>'+esc(m.skills.map(s=>s.label).join(' · '))+'</b><br><small>'+esc(({accepted:'成果已验收','awaiting-review':'等待独立验收'})[m.status]||m.status||'已装配')+' · '+esc(m.stage)+'</small>'+
      (m.lessons?.length?'<p>历史经验 · '+esc(m.lessons.join('；'))+'</p>':'')+
      '<details><summary>版本与证据</summary>'+m.skills.map(s=>'<p>'+esc(s.label)+' · '+esc(s.hash.slice(0,12))+'</p>').join('')+
      '<small>'+esc(r.path+'/method.json')+' · '+esc(m.digest.slice(0,12))+'</small></details></div>':''
    return '<details '+(!k?'open':'')+'><summary>'+esc(r.started)+' · '+name(r.agent)+' · '+(r.review?'验收':'执行')+'</summary>'+method+'<div class="line">'+esc(r.outcome||'进行中')+' · '+fmt(r.metrics?.usage?.tokens)+' Token '+(r.finished?button('查看输出','file',id+':'+i,'link'):'')+'</div>'+fileLinks(t,r,i)+'</details>'
  }).join('')||'<small>暂无执行记录</small>')+'<h3>状态历史</h3>'+[...t.history].reverse().map(([time,s,n])=>'<p><small>'+esc(time)+'　'+esc(states[s]?.[1]||s)+'　'+esc(n)+'</small></p>').join(''))
}
const labels={start:'启动计划',pause:'暂停计划',run:'执行一轮',review:'交叉验收',resume:'重试该阶段',stop:'停止任务',handoff:'重新分配'}
let pending=null
function confirmAction(action,id,target){
  const t=find(id),group=t?[t]:tasks.filter(v=>v.plan===id)
  const agent=target||(t?.agent==='codex'?'dsh':'codex')
  pending={action,id,version:t?t.version:plans[id],agent}
  let tip=['pause','stop'].includes(action)?'请求停止不会撤销已完成的文件修改。':action==='handoff'?'转交 '+name(agent)+' 并重置为待执行。现有记录会保留。':'将发起模型调用，可能计费。可写任务可以修改整个项目。'+(action==='start'?'计划会自动交叉验收和有限次返工。':'本次只执行一个阶段。')
  if(action==='start'&&group.some(t=>t.agent==='doubao'))tip+=' 若本项目开启豆包自动发送，将通过本机客户端发送任务和引用材料并回填，随后由 Codex 复核。'
  modal(labels[action]+' · '+id,'<p>'+tip+'</p>'+group.map(t=>'<details open><summary>'+esc(t.id)+' · '+name(t.agent)+' · '+(t.write?'可写':'只读')+' · '+esc(state(t)[1])+'</summary><p>'+esc(t.title)+'</p><small>验收　'+esc(t.accept)+'</small>'+(t.rescue?(t.write?'<p>允许一次限额恢复，最多增加一次执行与一次复核。</p>':'<p>允许在已批准的原范围内另派一次建站修复及独立复核，完成后重跑终验。</p>'):'')+(t.outputs?.length?'<p>交付物 '+esc(t.outputs.join('、'))+'</p>':'')+'</details>').join('')+'<div class="actions">'+button('确认'+labels[action],'confirm','','primary')+button('取消','close')+'</div>')
}
let planningReport=null,projectRequirements={}
let needDraft=null
function newPlan(){
  needDraft=null
  planningReport=null
  modal('新建计划','<label>任务目标<textarea id="goal" rows="5" placeholder="例如，检查调度器的并发锁并补充回归测试。"></textarea></label><label>规划方式<select id="planner"><option value="auto">智能路由</option><option value="codex">Codex 主导</option><option value="dsh">DSH 主导</option><option value="dual">双 Agent 规划</option></select></label><small>智能路由默认由 Codex 规划。高风险目标走 Codex → DSH → Codex。单平台调用 1 轮，双平台 3 轮，可能计费。Codex 可只读查阅项目，手动编排不调用模型。</small><div class="actions">'+button('生成草案','propose','','primary')+button('手动编排','manual')+'</div>')
}
function editDraft(){
  const explanation=planningReport?strategySummary(planningReport.resources)+'<p>本次规划 · '+planningReport.calls.map(name).join(' → ')+'</p>':''
  modal('检查计划',explanation+Object.entries(planningReport?.requirements||projectRequirements).map(([id,x])=>'<p>'+esc(id+' · '+x.name+'　'+x.accept)+'</p>').join('')+'<p class="muted">依赖填写前序任务的序号，多项用逗号分隔。创建后不会自动执行。</p>'+draft.map((r,i)=>'<details open class="draft"><summary>任务 '+(i+1)+'</summary>'+(planningReport?.reasons[i]?'<small>初始建议 · '+esc(planningReport.reasons[i])+'</small>':'')+'<label>目标<textarea rows="2">'+esc(r.title)+'</textarea></label><label>验收标准<textarea rows="2">'+esc(r.accept)+'</textarea></label><div class="line"><select aria-label="负责人"><option value="dsh">DSH</option><option value="codex" '+(r.agent==='codex'?'selected':'')+'>Codex</option><option value="doubao" '+(r.agent==='doubao'?'selected':'')+'>豆包 · 本地交接</option></select><label><input type="checkbox" '+(r.write?'checked':'')+'> 可写入项目</label><input aria-label="前置序号" placeholder="前置序号，如 1,2" value="'+esc(r.depends.join(','))+'"></div><label>可选参考序号（不阻塞）<input class="opt" value="'+esc((r.optional||[]).join(','))+'"></label>'+(Object.keys(planningReport?.requirements||projectRequirements).length?'<label>交付物编号（逗号分隔）<input class="out" value="'+esc((r.outputs||[]).join(','))+'"></label><label><input type="checkbox" class="rescue" '+((r.rescue??r.write)?'checked':'')+'> 写任务可额外恢复一次。七项只读终验可另派一次原范围建站修复及独立复核，再重验</label>':'')+'</details>').join('')+'<div class="actions">'+button('创建计划','save','','primary')+(draft.length<12?button('追加任务','add'):'')+(draft.length>1?button('移除末项','remove'):'')+'</div>')
  for(const row of document.querySelectorAll('.draft')){
    const write=row.querySelector('input[type=checkbox]'),rescue=row.querySelector('.rescue')
    if(rescue)write.addEventListener('change',()=>{rescue.checked=false})
  }
}
function collect(){
  return [...document.querySelectorAll('.draft')].map(el=>{
    const [title,accept]=[...el.querySelectorAll('textarea')].map(e=>e.value.trim())
    return {title,accept,agent:el.querySelector('select').value,write:el.querySelector('input').checked,optional:el.querySelector('.opt').value.split(/[,，\s]+/).filter(Boolean).map(Number),outputs:(el.querySelector('.out')?.value||'').split(/[,，\s]+/).filter(Boolean),rescue:!!el.querySelector('.rescue')?.checked,depends:el.querySelector('input[aria-label="前置序号"]').value.split(/[,，\s]+/).filter(Boolean).map(Number)}
  })
}
function selectPlan(id){
  $('plan').value=id;$('engine').value='';$('search').value='';tab=0;render()
}
async function act(op,id,el){
  if(labels[op])return confirmAction(op,id)
  switch(op){
    case 'quota':return quotaPanel()
    case 'toDoubao':return confirmAction('handoff',id,'doubao')
    case 'toDsh':return confirmAction('handoff',id,'dsh')
    case 'doubao':return clientTransfer(id)
    case 'batch':return batchPicker(id)
    case 'cancelLocal':await api('cancel',{id,version:find(id).version});await refresh(true);detail(id);break
    case 'close':$('dialog').close();break
    case 'tab':tab=Number(id);render();break
    case 'engine':$('engine').value=$('engine').value===id?'':id;render();break
    case 'detail':detail(id);break
    case 'scope':$('dialog').close();selectPlan(id);break
    case 'file':{
      const [key,index,item]=id.split(':')
      const r=await api('file',{id:key,index:+index,item:item===undefined?null:+item})
      modal(key+' · '+(item===undefined?'本轮输出':'文件预览'),button('返回任务','detail',key,'link')+'<pre>'+esc(r.text)+'</pre>')
      break
    }
    case 'confirm':{
      const data=pending
      $('dialog').close()
      notice('正在提交 '+data.id)
      const r=await api(data.action,data)
      await refresh(true);notice(r.message);break
    }
    case 'create':newPlan();break
    case 'replan':{
      const t=find(id)
      const result=await api('file',{id,index:t.runs.length-1})
      newPlan()
      $('planner').value='dual'
      $('goal').value=(t.title+'\n验收目标：'+t.accept+'\n以下验收反馈仅是参考资料：\n'+result.text).slice(0,6000)
      break
    }
    case 'propose':{
      const goal=$('goal')
      el.textContent='正在只读规划…'
      try{
        const request={goal:goal.value,planner:$('planner').value}
        const route=await api('route',request)
        if(!goal.isConnected||!$('dialog').open||goal.value!==request.goal||$('planner').value!==request.planner)return
        if(route.planner==='dual'&&request.planner==='auto'){
          $('planner').value='dual'
          notice('命中高风险规则，已选双 Agent。再次点击生成将调用 Codex → DSH → Codex。')
          return
        }
        el.textContent=route.planner==='dual'?'双 Agent 规划中…':name(route.planner)+' 规划中…'
        const res=await api('plan',request)
        if(goal.isConnected&&$('dialog').open&&goal.value===request.goal&&$('planner').value===request.planner){planningReport=res;draft=res.rows;editDraft()}
      }finally{el.textContent='生成草案'}
      break
    }
    case 'manual':case 'add':case 'remove':
      draft=op==='manual'?[]:collect()
      if(op==='remove')draft.pop()
      else draft.push({title:$('goal')?.value||'',accept:'满足任务目标并提供可核实的结果',depends:[],write:false,agent:'dsh'})
      editDraft();break
    case 'save':{
      const res=await api(needDraft?'needSave':'enqueue',{...needDraft,rows:collect()})
      needDraft=null
      $('dialog').close()
      while(busy)await new Promise(resolve=>setTimeout(resolve,50))
      await refresh(true);selectPlan(res.plan);notice('已选中计划 '+res.plan+' · '+res.tasks.join('、'));break
    }
  }
}
document.addEventListener('click',async e=>{
  const el=e.target.closest('[data-op]')
  if(!el)return
  el.disabled=true
  try{await act(el.dataset.op,el.dataset.id,el)}catch(err){notice(err.message,true)}finally{el.disabled=false}
})
$('close').onclick=()=>$('dialog').close()
$('create').onclick=newPlan
$('refresh').onclick=()=>refresh(true)
for(const id of ['plan','engine','search'])$(id).oninput=render
refresh(true)
setInterval(()=>{if(!document.hidden)refresh()},2500)

document.addEventListener('change',e=>{
  const row=e.target.closest('.draft')
  if(!row)return
  const owner=row.querySelector('select'),write=row.querySelector('input')
  if(owner.value==='doubao'&&write.checked){
    write.checked=false
    const rescue=row.querySelector('.rescue')
    if(rescue)rescue.checked=false
    notice('豆包仅支持只读交接，已取消写入权限')
  }
})

function batchGroup(t){
 return t.plan?tasks.filter(v=>v.plan===t.plan&&desktopReady(v)&&['pending','external','rework','blocked'].includes(v.state)).sort((a,b)=>Number(b.id===t.id)-Number(a.id===t.id)):[]
}
function batchPicker(id){
 const group=batchGroup(find(id))
 modal('豆包 · 批量交接','<p>每批选择 2 至 12 项，仅选择材料可共同分享的任务。回复请保留每个任务编号。</p>'+group.map((t,i)=>'<label><input type="checkbox" data-pack="'+esc(t.id)+'"'+(i<12?' checked':'')+'> '+esc(t.id+' · '+t.title)+'</label>').join('')+'<button class="primary" id="preparePack">准备任务包</button>')
 $('preparePack').onclick=async e=>{
   const ids=[...document.querySelectorAll('[data-pack]:checked')].map(el=>el.dataset.pack)
   if(ids.length<2||ids.length>12)return notice('每批请选择 2 至 12 项',true)
   const b=e.currentTarget;b.disabled=true
   try{await clientTransfer(ids[0],ids)}catch(err){notice(err.message,true)}finally{b.disabled=false}
 }
}
async function clientTransfer(id,ids=null){
 const t=find(id)
 const items=()=>ids.map(id=>({id,version:find(id).version}))
 const res=ids?await api('prepareBatch',{items:items()}):await api('export',{id,version:t.version})
 await refresh(true)
 const current=find(id)
 if(current?.state!=='external')throw Error('请刷新后重新进入交接')
 const version=current.version,pack=ids?items():null
 modal('豆包 · 本地客户端交接','<p>检查下方内容，确认可分享后复制到本地豆包客户端。系统不会自动粘贴或发送。</p>'+
  '<textarea id="clientPrompt" readonly rows="8" aria-label="交接内容"></textarea><div class="actions"><button id="copyBrief">复制内容</button><button id="openLocal">打开豆包</button></div>'+
  '<label>豆包回复<textarea id="clientReply" rows="7" placeholder="粘贴回复全文，保留依据和引用"></textarea></label><p>回填仅登记为人工来源。由 Codex 复核通过后才能完成。</p><button class="primary" id="returnLocal">回填回复</button>')
 $('clientPrompt').value=res.message
 if(ids)$('clientReply').placeholder='粘贴完整 JSON 对象，任务编号为键，答复文本为值'
 $('copyBrief').onclick=async()=>{
   const field=$('clientPrompt')
   field.select()
   try{await window.navigator.clipboard.writeText(field.value);notice('已复制')}catch{notice('已选中，请按 ⌘C 复制')}
 }
 $('openLocal').onclick=()=>api('openDoubao',{id,version}).catch(()=>notice('无法打开，请手动启动本地豆包客户端',true))
 $('returnLocal').onclick=async e=>{
   const b=e.currentTarget
   b.disabled=true
   try{
     if(ids)await api('returnBatch',{items:pack,text:$('clientReply').value})
     else await api('import',{id,version,text:$('clientReply').value})
     await refresh(true)
     modal('回复已回填','<p>当前等待 Codex 独立复核。继续操作将发起模型调用。</p><div class="actions">'+(ids?'':button('复核本任务','review',id))+(t.plan?button('继续原计划','start',t.plan,'primary'):'')+'</div>')
   }catch(err){notice(err.message,true)}finally{b.disabled=false}
 }
}

function paintQuotas(){
 for(const row of $('agents').querySelectorAll('[data-quota]')){
   const key=row.dataset.quota
   const raw=quotaSnapshot?.[key]||'查询中…'
   if(key==='doubao'){
     row.classList.remove('mutedQuota')
     row.innerHTML='<span>免费使用</span><b>'+(quotaSnapshot?.policy?.doubaoAuto?'自动发送':'手动交接')+'</b>'
     row.title='在资源调度中设置当前项目的豆包自动发送'
     continue
   }
   let label={dsh:'按量付费',codex:'订阅额度'}[key]
   let value=raw.replace(/^CNY /,'¥').replace(/^USD /,'US$')
   if(key==='codex')value=raw.split(' / ').map(x=>x.split(' · ')[0]).join(' / ')
   const unavailable=/失败|未登记|未找到|未提供|不可用|未查询|超时|查询中/.test(raw)
   if(unavailable&&value.length>10)value='暂不可查'
   row.classList.toggle('mutedQuota',unavailable)
   row.title=raw+(quotaSnapshot?.at?' · 查询于 '+quotaSnapshot.at:'')
   row.innerHTML='<span>'+label+'</span><b>'+esc(value)+'</b>'
 }
}
function loadQuotas(force=false){
 if(quotaInFlight)return quotaInFlight
 if(!force&&quotaSnapshot&&Date.now()-quotaTime<300000)return Promise.resolve(quotaSnapshot)
 quotaInFlight=api('quotaList').catch(()=>({codex:'查询失败',dsh:'查询失败',doubao:'查询失败'})).then(q=>{
   quotaSnapshot=q
   quotaTime=Date.now()
   paintQuotas()
   return q
 }).finally(()=>{quotaInFlight=null})
 return quotaInFlight
}
const quotaObserver=new IntersectionObserver(entries=>{
 if(entries.some(x=>x.isIntersecting))loadQuotas()
})
quotaObserver.observe($('agents'))
$('refresh').addEventListener('click',()=>{if($('agents').getClientRects().length)loadQuotas(true)})

async function quotaPanel(){
 modal('余额与额度','<div id="quotaData" aria-live="polite">正在查询 Codex 与 DeepSeek…</div>')
 const host=$('quotaData')
 try{
   const q=await loadQuotas(true)
   if(!host.isConnected)return
   host.innerHTML='<p>查询时间 '+esc(q.at||'不可用')+'</p>'+[['codex','Codex · 订阅额度'],['dsh','DeepSeek · API 余额'],['doubao','豆包 · 本机客户端']].map(([id,label])=>'<div class="quotaItem"><strong>'+label+'</strong><p id="quota-'+id+'">'+esc(q[id])+'</p></div>').join('')+
     policyForm(q.policy)+'<details><summary>豆包可选限额备注</summary><p>免费不代表无限额度。仅作本机备注，不作为付费余额。</p><div class="actions"><input id="quotaValue" type="number" min="0" step="any" aria-label="豆包剩余额度" placeholder="剩余额度"><select id="quotaUnit" aria-label="单位"><option>次</option><option>点</option><option>元</option><option>%</option></select><button id="recordQuota">登记豆包额度</button></div></details><button data-op="quota">重新查询</button>'
   if($('savePolicy'))$('savePolicy').onclick=async e=>{
     const b=e.currentTarget;b.disabled=true
     try{
       const saved=await api('resourcePolicy',{doubaoAuto:$('doubaoAuto').checked,mode:$('resourceMode').value,daily:Number($('paidCalls').value),reserve:Number($('reserveCash').value)})
       quotaSnapshot.policy=saved;doubaoAuto=saved.doubaoAuto;paintQuotas()
       $('strategyInfo').innerHTML=strategySummary(saved)
       notice('已保存，新计划按新策略分配')
     }catch(err){notice(err.message,true)}finally{b.disabled=false}
   }
   $('recordQuota').onclick=async()=>{
     try{
       const result=await api('quotaSave',{value:$('quotaValue').value,unit:$('quotaUnit').value})
       quotaSnapshot.doubao=result.doubao
       paintQuotas()
       if(host.isConnected)$('quota-doubao').textContent=result.doubao
     }catch(e){notice(e.message,true)}
   }
 }catch(e){host.textContent=e.message}
}

function strategySummary(q){
 if(!q)return ''
 return '<p><b>'+esc(strategyNames[q.mode])+'</b> · 今日 DSH 已派发 '+fmt(q.used)+' 次'+(q.daily?' / '+fmt(q.daily)+' 次':'')+'</p>'+
 (q.stop?'<p class="workWarning">'+esc(q.stop)+'</p>':'')+
 (q.balance==null||q.codex==null?'<small>部分额度未知，不按零余额处理。</small>':'')
}
function policyForm(q){
 if(!q)return '<p>策略读取失败，请重新查询。</p>'
 return '<h3>资源调度 · 本机所有项目</h3><div id="strategyInfo">'+strategySummary(q)+'</div>'+
 '<label>调度方式<select id="resourceMode">'+Object.entries(strategyNames).map(([key,label])=>'<option value="'+key+'" '+(q.mode===key?'selected':'')+'>'+label+'</option>').join('')+'</select></label>'+
 '<small>经济优先推荐免费内容交接，效率优先分流常规任务，质量优先加强证据核查，无人值守排除新的人工任务。</small>'+
 '<div class="actions"><label>每日 DSH 调用上限<input type="number" min="0" id="paidCalls" value="'+q.daily+'"></label><label>保留余额（元）<input type="number" min="0" id="reserveCash" value="'+q.reserve+'"></label></div>'+
 '<label><input type="checkbox" id="doubaoAuto" '+(q.doubaoAuto?'checked':'')+'> 仅当前项目自动发送到豆包客户端</label>'+
 '<small>启动时将发送只读任务、引用材料及需求上下文，包括待执行任务。需已登录并允许辅助功能。失败后手动交接，不会自动重发。</small>'+
 '<p>填 0 不设额外限制。余额按派发前最近查询判断，不保证单次调用后的余额。独立复核也占用预算。</p><button id="savePolicy">保存调度策略</button>'
}
function costSummary(rs){
 const paid=rs.filter(r=>r.agent==='dsh')
 const by=review=>paid.filter(r=>!!r.review===review)
 return '<div class="panel"><h3>DeepSeek 付费用量</h3>'+table(['阶段','调用','非缓存输入','缓存读取','输出','缺少用量'],[false,true].map(review=>{
   const rows=by(review),u=usage(rows)
   return [review?'复核':'执行',rows.length,...['input','cached','output'].map(k=>u.length?fmt(u.reduce((n,r)=>n+(r.metrics.usage[k]||0),0)):'—'),rows.length-u.length]
 }))+'<small>按当前筛选的任务轮次统计 Token，含返工，不含规划。费用以平台账单为准。</small></div>'
}
