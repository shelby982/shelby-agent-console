const boardPage=document.querySelector('main')
boardPage.id='boardPage'
const projectNav=window.document.createElement('nav')
projectNav.id='projectNav'
projectNav.setAttribute('aria-label','工作区导航')
projectNav.innerHTML='<button id="needs" aria-controls="needsPage">工作</button><button id="needAll">项目</button><div class="utilities"><button id="boardHome" aria-controls="boardPage">执行看板</button><button id="options" aria-expanded="false">设置</button></div>'
const needsPage=window.document.createElement('main')
needsPage.id='needsPage'
needsPage.hidden=true
boardPage.before(projectNav,needsPage)
deliveryButton.textContent='成果'
$('needAll').before(deliveryButton)
const options=window.document.createElement('div')
options.className='workOptions'
options.hidden=true
const methodButton=window.document.createElement('button')
methodButton.textContent='能力与策略'
methodButton.id='methods'
methodButton.onclick=()=>methodSettings().catch(e=>notice(e.message,true))
options.append($('boardHome'),methodButton,centerButton,background,$('needAll'))
options.lastChild.textContent='跨项目工作'
projectNav.after(options)
$('options').onclick=()=>{
 options.hidden=!options.hidden
 $('options').setAttribute('aria-expanded',String(!options.hidden))
}
boardPage.hidden=true
document.querySelector('.brand').lastChild.textContent='Shelby'
deliveryButton.onclick=needLibraryClick
function needLibraryClick(){return showLibrary().catch(e=>notice(e.message,true))}
const needButton=$('needs')
let needRequest=0
const replyDrafts=new Map()
const pendingTargets=new Map()
function markTarget(id,x,v){
 pendingTargets.set(id,{[x.id]:v.hash})
 const badge=$('replyTarget')
 badge.hidden=false
 badge.textContent='本轮仅更新《'+x.name+'》 · 点击取消限定'
 badge.onclick=()=>{pendingTargets.delete(id);badge.hidden=true}
}
function showBoard(){
  libraryPage.hidden=true
  deliveryButton.removeAttribute("aria-current")
  needRequest++
  needsPage.hidden=true
  boardPage.hidden=false
  needButton.removeAttribute('aria-current')
  $('boardHome').setAttribute('aria-current','page')
  document.host.scrollTop=0
  render()
}
$('boardHome').onclick=showBoard
function openNeedPage(title,content,actions=''){
  libraryPage.hidden=true
  deliveryButton.removeAttribute("aria-current")
  if($('dialog').open)$('dialog').close()
  boardPage.hidden=true
  needsPage.hidden=false
  $('boardHome').removeAttribute('aria-current')
  needButton.setAttribute('aria-current','page')
  needsPage.innerHTML=(title?'<div class="needHeading"><h1>'+esc(title)+'</h1>'+actions+'</div>':'')+content
  document.host.scrollTop=0
}
const needFields={goal:'目标',audience:'使用者与场景',deliverable:'期望成果',accept:'验收标准',constraints:'补充约束'}
const memoryFields={background:'项目背景与长期目标',rules:'长期约束与偏好',decisions:'已确认决策及依据'}
const needInputs=(labels,data)=>Object.entries(labels).map(([k,v])=>'<label>'+v+'<textarea id="nf-'+k+'" rows="2" maxlength="'+(k==='goal'?6000:2000)+'">'+esc(data[k]||'')+'</textarea></label>').join('')
const needValues=labels=>Object.fromEntries(Object.keys(labels).map(k=>[k,$('nf-'+k).value]))
const needSafe=fn=>async e=>{
  const el=e?.currentTarget
  if(el)el.disabled=true
  try{await fn(e)}catch(err){notice(err.message,true)}finally{if(el)el.disabled=false}
}
needButton.onclick=needSafe(()=>{
  if(!needsPage.hidden&&!needsPage.dataset.current)return
  if(needsPage.hidden&&($('needReply')?.value||$('workGoal')?.value)){openSavedNeed();return}
  if($('needReply')?.value){replyDrafts.set(needsPage.dataset.current,$('needReply').value)}
  if(!needsPage.hidden)return showNeeds()
  return showNeeds(needsPage.dataset.current)
})
function openSavedNeed(){
  libraryPage.hidden=true
  deliveryButton.removeAttribute("aria-current")
  boardPage.hidden=true
  needsPage.hidden=false
  $('boardHome').removeAttribute('aria-current')
  needButton.setAttribute('aria-current','page')
  document.host.scrollTop=0
}
async function needAction(action,body){
  try{
    const r=await api(action,body)
    await showNeeds(r.id)
  }catch(e){notice(e.message,true)}
}
async function showNeeds(id){
 const token=++needRequest
 const state=await api('needList')
 if(token!==needRequest)return
 needsPage.dataset.current=id||''
 workItems=state.items
 const item=state.items.find(x=>x.id===id)
 const catalog=state.catalog
 const nav='<div class="row"><button id="needMemo">项目记忆 · '+state.memoryVersion+'</button></div>'
 const back=()=>{if($('needReply')?.value)replyDrafts.set(id,$('needReply').value);return showNeeds()}
 const on=(id,fn)=>{$(id).onclick=needSafe(fn)}
 async function edit(now,suggested){
   const f=suggested||now?.versions.at(-1).fields||{goal:$('workGoal')?.value||''}
   if(!now&&Object.keys(selectedRefs).length)f.scope=[]
   const refs=f.refs||(!now?selectedRefs:{})
   const data=Object.keys(catalog).length?await api('needLibrary'):{items:[]}
   if(token!==needRequest)return
   const picks=data.items.filter(trusted).map(x=>'<label><input type="checkbox" data-ref="'+esc(x.id)+'" value="'+x.versions[x.current].hash+'" '+(refs[x.id]===x.versions[x.current].hash?'checked':'')+'> '+esc(x.name)+' · V'+(x.current+1)+'</label>').join('')
   const expired=Object.keys(refs).filter(id=>!data.items.some(x=>trusted(x)&&x.id===id&&x.versions[x.current].hash===refs[id]))
   modal(suggested?'检查分析建议，保存后生效':now?'修改工作要求':'新建工作','<p class="muted">只填目标也可以保存，随后逐项澄清。未勾选的成果沿用已有版本，最终仍检查全套文件。</p>'+
     needInputs(needFields,f)+(expired.length?'<p class="workWarning">旧引用已失效，保存前请重新选择 · '+esc(expired.join('、'))+'</p>':'')+
     (picks?'<h3>引用已验证成果</h3>'+picks:'')+(Object.keys(catalog).length?'<h3>本轮更新范围</h3><p>至少选择一项。只勾选需要修改的成果。</p>':'')+Object.entries(catalog).map(([k,x])=>'<label><input type="checkbox" data-scope="'+esc(k)+'" '+(!f.scope||f.scope.includes(k)?'checked':'')+'> '+esc(k+' · '+x.name)+'　'+esc(x.accept)+'</label>').join('')+
     (now?'<label>变更说明<input id="changeReason" placeholder="说明本轮调整原因"></label>':'')+
     '<div class="actions"><button class="primary" id="needSubmit">保存工作</button><button id="needCancel">返回</button></div>')
   on('needCancel',()=>{if($('workGoal')){$('workGoal').value=$('nf-goal').value;$('dialog').close()}else showNeeds(now?.id)})
   on('needSubmit',()=>needAction(now?'needEdit':'needCreate',{id:now?.id,revision:now?.versions.length,message:$('changeReason')?.value||'修订需求',
     fields:{...needValues(needFields),refs:Object.fromEntries([...document.querySelectorAll('[data-ref]:checked')].map(el=>[el.dataset.ref,el.value])),scope:[...document.querySelectorAll('[data-scope]:checked')].map(el=>el.dataset.scope)}}))
 }
 if(!item){
   openNeedPage('工作','<div class="workGoal"><label for="workGoal">希望完成什么？</label><textarea id="workGoal" rows="2" maxlength="6000" placeholder="描述希望得到的结果…"></textarea><div class="workLine"><small>从已有工作卡片继续，或在这里开始新工作</small><button class="primary" id="needNew">新建工作 →</button></div></div><div id="workProgress"></div>',nav)
   selectedRefs={}
   paintWork()
   on('needNew',()=>edit(null))
   on('needMemo',()=>{
     modal('项目记忆', '<p>仅供此工作区使用，随新需求计划传给执行和复核平台。请勿保存凭据。</p>'+needInputs(memoryFields,state.memory)+'<div class="actions"><button id="saveMemo" class="primary">保存记忆</button><button id="memoBack">返回</button></div>')
     on('memoBack',back)
     on('saveMemo',()=>needAction('needMemory',{memory:needValues(memoryFields),memoryVersion:state.memoryVersion}))
   })

   return
 }
 const v=item.versions.at(-1),f=v.fields
 const context={id,revision:v.revision,memoryVersion:state.memoryVersion}
 const plan=item.plans.at(-1)
 const active=plan?.revision===v.revision?plan:null
 const reuse=item.delta?.kind==='reuse'
 const planning=item.questions.length||reuse?'':item.delta?.rows?'<div class="planActions"><button id="needGen" class="primary">'+(item.delta.kind==='increment'?'查看增量草案':'查看整合草案')+'</button><button id="needManual">手动编排</button><small>已生成本地草案，确认后创建计划</small></div>':'<div class="planActions"><button id="needGen" class="primary">生成计划草案</button><button id="needManual">手动编排</button><small>自动生成会调用模型 1 或 3 次</small></div>'
 const sign=item.status==='待验收'?'<button id="needSign">确认业务验收通过</button>':''
 const focus=active?.tasks.find(t=>['blocked','failed','needs_verification','interrupted','stopped'].includes(t.state))||active?.tasks.find(t=>['running','reviewing','external','review_pending'].includes(t.state))
 const next=item.status==='已交付'?'已完成业务验收。':item.delta?.summary||item.questions[0]||(!active?'确认目标后，生成执行计划。':({'待验收':'技术检查已通过，请查看成果并确认是否符合要求。','已交付':'已完成业务验收。','待复验':'成果需要重新核验，请检查执行记录。','待处理':'请检查未完成的任务。'})[item.status]||focus?.title||'可在执行看板查看计划进度。')
 const history=item.plans.filter(p=>p!==active).reverse()
 const planView=(p,old=false)=>'<div class="planView"><div class="workLine"><strong>'+(old?'第 '+p.revision+' 版 · '+esc(p.status):'执行进度')+'</strong><span>'+p.done+' / '+p.total+' 项</span></div><progress aria-label="已完成任务" value="'+p.done+'" max="'+p.total+'"></progress>'+
   (p.done===p.total?'<details><summary>已完成的任务</summary>':'')+'<div class="stepList">'+p.tasks.map(t=>'<button class="planStep" title="'+esc(t.id+' · '+t.title)+'" data-step="'+esc(t.id)+'" data-state="'+esc(t.state)+'"><span>'+esc(t.title)+(t.outputs.length?' · '+esc(t.outputs.join('、')):'')+'</span><small>'+esc(states[t.state]?.[1]||t.state)+'</small></button>').join('')+'</div>'+
   (p.done===p.total?'</details>':'')+'<div class="workLine planTools"><button data-runplan="'+esc(p.plan)+'" title="'+esc(p.plan)+'">执行看板 ↗</button>'+(old?'<button data-viewoutputs="'+esc(p.plan)+'">查看成果</button>':'')+'</div></div>'
 const firstLine=f.goal.trim().split(/[，。；！？\n]/)[0]
 const heading=(firstLine.length>=10?firstLine:f.goal).replace(/^(?:我(?:目前)?正在做(?:针对)?|请?帮我)(?=.{10})/,'')
 const intro='<div class="detailTrail"><button id="needBack">‹ 全部工作</button><span>第 '+v.revision+' 版</span><button hidden id="workUpdate">进度已更新</button></div>'+
   '<h1 title="'+esc(f.goal)+'">'+esc(heading.length>58?heading.slice(0,58)+'…':heading)+'</h1>'+
   '<div class="detailState"><span class="workStatus" id="workStage" data-status="'+esc(item.status)+'">'+esc(item.status)+'</span><span class="nextAdvice">'+esc(next)+'</span></div>'
 const main='<div class="detailMain">'+(!active?planning:'')+'<div id="currentResults" aria-live="polite">正在核对成果…</div>'+
   (sign?'<div class="signLine">'+sign+'</div>':'')+
   '<section class="sheet replyBox"><h2>'+(item.questions.length?'回答问题':'补充要求')+'</h2><button hidden id="replyTarget"></button><textarea id="needReply" aria-label="补充信息" rows="2" placeholder="补充背景、调整目标或提出修改意见…"></textarea><div class="workLine"><small>发送后将更新工作要求</small><button id="needSend" class="'+(item.questions.length?'primary':'')+'">发送</button></div></section>'+
   '<details class="detailHistory"><summary>沟通记录 · '+item.dialog.length+'</summary>'+item.dialog.map(x=>'<p>'+esc(x.user)+'</p><aside>'+esc(x.reply)+'</aside>').join('')+'</details></div>'
 const side='<aside class="detailSide"><section class="sheet">'+(active?planView(active):'')+
   '<details><summary>目标与验收要求</summary>'+(item.source?'<small>来自版本 '+esc(item.source.version)+' 的反馈</small>':'')+'<p>'+esc(f.goal)+'</p>'+
   Object.keys(needFields).slice(1).filter(k=>f[k]).map(k=>'<p><b>'+needFields[k]+'</b>　'+esc(f[k])+'</p>').join('')+
   (Object.keys(f.refs||{}).length?'<p>固定引用　'+esc(Object.entries(f.refs).map(([k,h])=>(catalog[k]?.name||k)+' · '+h.slice(0,8)).join('、'))+'</p>':'')+
   '<p>本轮范围　'+esc(f.scope.join('、')||'按任务标准')+'</p><p>沿用　'+esc(v.impact.reuse.join('、')||'无')+'</p>'+
   (item.impacted.length?'<p>关联任务　'+esc(item.impacted.join('、'))+'</p>':'')+
   (v.impact.dependent.length?'<p>需同步核对　'+esc(v.impact.dependent.join('、'))+'</p>':'')+
   '</details><details><summary>原始目标与修订记录</summary>'+item.versions.slice().reverse().map(x=>'<p>第 '+x.revision+' 版 · '+esc(x.at)+'　'+esc(x.message)+'</p><small>'+esc(x.impact.changed.map(k=>needFields[k]).join('、')+'　新增 '+x.impact.added.join('、')+'　移出 '+x.impact.removed.join('、'))+'</small><pre>'+esc(Object.keys(needFields).map(k=>needFields[k]+'　'+(x.fields[k]||'')).join('\n'))+'</pre>').join('')+'</details>'+
   (history.length?'<details><summary>历史计划 · '+history.length+'</summary>'+history.map(p=>planView(p,true)).join('')+'</details>':'')+
   (item.signoffs.length?'<details><summary>验收记录</summary>'+item.signoffs.map(x=>'<p>'+esc(x.at+'　'+x.plan+'　'+x.version+' 已签收')+'</p>').join('')+'</details>':'')+
   '<details><summary>调整工作</summary><div class="planActions"><button id="needRevise">修订范围</button><button id="needAnalyze">分析建议</button><small>分析会调用 Codex 只读 1 次</small></div>'+(active&&planning?'<h3>重新规划</h3>'+planning:'')+'</details></section></aside>'
 openNeedPage('',intro+'<div class="workSplit">'+main+side+'</div>')
 for(const e of needsPage.querySelectorAll('[data-step]'))e.onclick=needSafe(async()=>{await refresh(true);if(find(e.dataset.step))detail(e.dataset.step)})
 if(pendingTargets.has(id)){
   const [key,hash]=Object.entries(pendingTargets.get(id))[0]
   markTarget(id,{id:key,name:catalog[key]?.name||key},{hash})
 }
 if(replyDrafts.has(id)){$('needReply').value=replyDrafts.get(id);replyDrafts.delete(id)}
 workResults(item).catch(e=>{if($('currentResults')&&needsPage.dataset.current===id)$('currentResults').textContent='成果暂时无法加载，请刷新重试。';notice(e.message,true)})
 on('workUpdate',()=>{const msg=$('needReply').value;return showNeeds(id).then(()=>{$('needReply').value=msg})})
 on('needBack',back)
 on('needRevise',()=>edit(item))
 on('needAnalyze',async()=>{
   const node=$('needAnalyze')
   const result=await api('needAnalyze',context)
   if(node.isConnected&&!needsPage.hidden)await edit(item,result.fields)
 })
 on('needSend',async()=>{
   const r=await api('needSay',{...context,target:pendingTargets.get(id),message:$('needReply').value})
   pendingTargets.delete(id)
   replyDrafts.delete(id)
   await showNeeds(r.id)
 })
 if($('needSign'))on('needSign',()=>needAction('needSign',{...context,plan:plan.plan,version:plan.version,page:item.page}))
 for(const e of document.querySelectorAll('[data-runplan]'))e.onclick=needSafe(async()=>{await refresh(true);$('dialog').close();selectPlan(e.dataset.runplan)})
 for(const e of document.querySelectorAll('[data-viewoutputs]'))e.onclick=needSafe(()=>showDeliveries(e.dataset.viewoutputs))
 async function planDraft(auto){
   const dialog=$('needReply')
   const local=auto&&item.delta?.rows
   const res=await api(auto&&!local?'needPlan':'needPrepare',context)
   if(!dialog.isConnected||needsPage.hidden)return
   needDraft={...context,stamp:res.stamp}
   planningReport=auto&&!local?res:{requirements:res.requirements,calls:[],reasons:[]}
   draft=local?structuredClone(local):auto?res.rows:[{title:f.goal.slice(0,3000),accept:f.accept,depends:[],outputs:f.scope,agent:'codex',write:false}]
   editDraft()
 }
 if($('needGen')){on('needGen',()=>planDraft(true));on('needManual',()=>planDraft(false))}
}

$('needAll').onclick=needSafe(async()=>{
     const all=await api('needOverview')
     modal('跨项目工作','<button id="allBack">返回</button>'+(all.items.map((x,i)=>'<p>'+esc(x.name+' · 第 '+x.revision+' 版')+'</p><p>'+esc(x.goal)+'</p><button data-jump="'+i+'">进入工作区</button>').join('')||'<p>暂无需求</p>'))
     $('allBack').onclick=()=>$('dialog').close()
     for(const el of document.querySelectorAll('[data-jump]'))el.onclick=needSafe(()=>{
       const x=all.items[+el.dataset.jump]
       if(x.workspace===workspace)return showNeeds(x.id)
       pendingNeed={workspace:x.workspace,id:x.id}
       switchTo(x.workspace)
     })
   })
