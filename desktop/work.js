// A revision belongs to a work. Legacy plans stay separate until explicitly linked.
let workItems=[],workSignature='',workRefresh=0
function paintWork(){
 const host=$('workProgress')
 if(!host)return
 const groups=new Map()
 for(const t of tasks){
   if(t.schedule||t.need)continue
   const key=t.plan||t.id
   if(!groups.has(key))groups.set(key,[])
   groups.get(key).push(t)
 }
 const sections=[[],[],[]]
 for(const x of workItems){
   const v=x.versions.at(-1),p=x.plans.at(-1)
   const open=x.status!=='已交付'
   const attention=['待处理','待验收','待复验','待澄清','待规划','待确认草案'].includes(x.status)
   const focus=p?.revision===v.revision?p.tasks.find(t=>['blocked','failed','interrupted','needs_verification','running','reviewing'].includes(t.state)):null
   const t=focus&&tasks.find(t=>t.id===focus.id)
   const local=tasks.find(t=>t.plan===p?.plan&&p?.revision===v.revision&&desktopReady(t)&&!(doubaoAuto&&['pending','rework'].includes(t.state)))
   const gap=Object.values(t?.assetGaps||{}).join('、')
   const hint=gap?gap+' · 查看可用成果':local?'待豆包客户端交接 · '+local.title:t?.diagnosis?.action||focus?.title||x.questions[0]||(v.revision>1?'第 '+v.revision+' 版 · '+v.message:v.fields.deliverable)
   sections[attention?0:open?1:2].push('<article class="workItem" data-work="'+esc(x.id)+'"><div class="workLine"><span class="workStatus '+(attention?'warn':'')+'">'+esc(x.status)+'</span><small>'+esc(v.at)+'</small></div>'+
     '<h3>'+esc(v.fields.goal.length>60?v.fields.goal.slice(0,60)+'…':v.fields.goal)+'</h3><p>'+esc(hint||'')+'</p>'+
     '<div class="actions"><button data-need="'+esc(x.id)+'">'+(attention?'查看并处理':'继续工作')+'</button>'+
     (local?button('豆包交接','doubao',local.id,'primary')+(batchGroup(local).length>1?button('批量交接','batch',local.id):''):'')+
     (x.page?'<button class="primary" data-webwork="'+esc(x.id)+'">'+(x.page.revision===v.revision?'打开网页':'打开上版网页')+' ↗</button>':x.primary?'<button class="primary" data-primary="'+esc(x.id)+'">打开主要成果</button>':p?'<button data-result="'+esc(p.plan)+'">查看成果</button>':'')+'</div></article>')
 }
 let html=sections.map((rows,i)=>rows.length?'<h2>'+['需要你确认','进行中','历史工作'][i]+'</h2>'+rows.join(''):'').join('')
 const legacy=[...groups.values()].reverse()
 const card=g=>'<div class="workLine workItem"><span>'+esc(g[0].title.slice(0,90))+'</span><div class="actions">'+(g[0].plan?'<button data-progress="'+esc(g[0].plan)+'">计划进度</button><button data-result="'+esc(g[0].plan)+'">查看成果</button>':button('执行详情','detail',g[0].id))+'</div></div>'
 const old=legacy.filter(g=>g.every(t=>['completed','cancelled'].includes(t.state)))
 html+=legacy.filter(g=>!old.includes(g)).map(card).join('')+(old.length?'<details class="sheet"><summary>早期独立计划 · '+old.length+'</summary>'+old.map(card).join('')+'</details>':'')
 if(host.dataset.signature===html)return
 host.dataset.signature=html
 host.innerHTML=html
 for(const el of host.querySelectorAll('[data-need]'))el.onclick=needSafe(()=>showNeeds(el.dataset.need))
 for(const el of host.querySelectorAll('[data-webwork]'))el.onclick=needSafe(()=>api('needOpenPage',{id:el.dataset.webwork,page:workItems.find(x=>x.id===el.dataset.webwork).page}))
 for(const el of host.querySelectorAll('[data-primary]'))el.onclick=needSafe(()=>api('deliveryOpen',workItems.find(x=>x.id===el.dataset.primary).primary))
 for(const el of host.querySelectorAll('[data-result]'))el.onclick=needSafe(()=>showDeliveries(el.dataset.result))
 for(const el of host.querySelectorAll('[data-progress]'))el.onclick=()=>selectPlan(el.dataset.progress)
}
async function syncWork(force=false){
 if(needsPage.hidden||$('dialog').open)return
 const signature=JSON.stringify(tasks.map(t=>[t.id,t.state,t.paused,t.runs.length]))
 if(!force&&signature===workSignature)return
 const token=++workRefresh,view=needRequest
 const result=await api('needList')
 if(token!==workRefresh||view!==needRequest||needsPage.hidden)return
 workSignature=signature
 for(const x of result.items){
   const prior=workItems.find(y=>y.id===x.id)
   if(prior&&prior.status!==x.status&&['待处理','待验收','待复验','已交付'].includes(x.status))
     notice(x.versions.at(-1).fields.goal.slice(0,36)+' · '+x.status)
 }
 const previous=workItems.find(x=>x.id===needsPage.dataset.current)
 workItems=result.items
 paintWork()
 const item=workItems.find(x=>x.id===needsPage.dataset.current)
 if(item&&$('workStage')){
   const changed=$('workStage').dataset.status!==item.status||JSON.stringify(previous?.plans)!==JSON.stringify(item.plans)
   if(changed){
     $('workUpdate').hidden=false
     $('workUpdate').textContent='查看最新进度 · '+item.status
     if($('needSign'))$('needSign').disabled=true
   }
 }
}
async function methodSettings(role='codex:develop'){
 const data=await api('methodList')
 const roles=['codex','dsh','doubao'].flatMap(engine=>Object.entries(data.methods).filter(([key])=>engine!=='doubao'||['research','qa','delivery'].includes(key)).map(([key,label])=>[engine+':'+key,name(engine)+' · '+label]))
 const rows=new Map()
 for(const t of tasks){
   const run=t.runs.find(r=>!r.review&&r.method?.skills?.length)
   if(!run)continue
   const key=name(run.agent)+' · '+run.method.skills.map(s=>s.label+' '+s.hash.slice(0,6)).join(' + ')
   const stat=rows.get(key)||{total:0,first:0,done:0}
   if(!['completed','blocked','failed'].includes(t.state))continue
   stat.total++
   if(t.state==='completed'){
     stat.done++
     if(t.runs.length===2&&t.runs[1].verdict==='PASS')stat.first++
   }
   rows.set(key,stat)
 }
 const options=roles.map(([key,label])=>'<option value="'+esc(key)+'" '+(key===role?'selected':'')+'>'+esc(label)+(data.pins[key]?' · 已固定':'')+'</option>').join('')
 modal('能力与策略','<p>仅用于当前项目。按任务阶段自动选择工作方法，执行和复核分别配置。已发现 '+data.count+' 个不同版本，短技能可选全文，长技能按章节选择。</p>'+
   '<label>平台与阶段<select id="methodRole">'+options+'</select></label>'+
   '<label>补充技能<select id="methodPick"><option value="">仅用内置方法</option>'+data.sources.map(s=>'<option value="'+s.hash+'">'+esc(s.label)+' · '+s.hash.slice(0,10)+'</option>').join('')+'</select></label>'+
   '<label>装配范围<select id="methodPart"></select></label>'+
   '<p id="methodPath" style="overflow-wrap:anywhere"></p><pre id="methodText" style="white-space:pre-wrap;overflow-wrap:anywhere;max-height:220px;overflow:auto"></pre>'+
   '<p>保存后会把选中正文发送给对应模型。请先检查内容，不包含凭据或额外授权。外部技能不会自动运行脚本，诊断阶段优先保留内置检查。</p>'+
   '<button id="pinMethod" class="primary">保存当前阶段</button>'+
   '<h3>本项目执行效果</h3><small>按首次执行组合统计已结束的任务，包含失败和阻塞。历史无版本记录的任务不参与。</small>'+
   ([...rows].map(([k,s])=>'<p>'+esc(k)+'<br>首验通过 '+s.first+' / '+s.total+'　最终完成 '+s.done+' / '+s.total+'</p>').join('')||'<p>尚无带版本的执行记录。</p>'))
 const picker=$('methodPick'),prev=data.pins[role]||''
 $('methodRole').onchange=e=>methodSettings(e.target.value).catch(e=>notice(e.message,true))
 picker.value=prev.split('.')[0]
 const part=$('methodPart'),submit=$('pinMethod')
 let generation=0
 const show=async()=>{
  const seq=++generation
  submit.disabled=true
  part.innerHTML=''
  $('methodText').textContent=''
  const item=data.sources.find(s=>s.hash===picker.value)
  $('methodPath').textContent=item?.path||(picker.selectedIndex<0?'固定版本已缺失，请重新选择或解除固定。':'不加载外部技能')
  if(!item){submit.disabled=false;return}
  const {parts}=await api('methodPreview',{digest:item.hash})
  if(seq!==generation||!picker.isConnected)return
  part.innerHTML=parts.map(v=>'<option value="'+v.token+'">'+esc(v.title)+'</option>').join('')
  if(parts.some(v=>v.token===prev))part.value=prev
  const preview=()=>{$('methodText').textContent=parts.find(v=>v.token===part.value)?.text||'无可装配章节'}
  part.onchange=preview
  preview()
  submit.disabled=!parts.length
 }
 const load=()=>show().catch(e=>notice(e.message,true))
 load()
 picker.onchange=load
 submit.onclick=needSafe(async()=>{
    await api('methodPin',{role,previous:prev,digest:part.value})
    notice('已保存，下一轮执行时生效')
    await methodSettings(role)
 })
}
