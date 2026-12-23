const centerButton=window.document.createElement('button')
centerButton.textContent='验收中心'
background.before(centerButton)
centerButton.onclick=()=>centerAction('evidence')
async function centerAction(action,params={}){
  try{
    if(action==='qaRun'||action==='qaRecord'){
      const r=await api(action)
      const web=r.results.web
      const summary=web?'<h3>探索与回放</h3><p>执行 '+web.coverage.executed+' · 跳过 '+web.coverage.skipped+' · 尚未探索 '+web.coverage.pending+'</p>'+
        web.issues.map(i=>'<p><strong>'+esc(i.reproduced?'已复现':'待确认')+'</strong> '+esc(i.steps.map(s=>typeof s==='string'?s:({fill:'填写',select:'选择',link:'链接',confirm:'确认',dismiss:'取消'})[s.op]+' '+(s.selector||s.name)).join(' → '))+'<br>'+esc(i.error)+'</p>').join('')+
        web.scenarios.map(i=>'<p><strong>'+esc(i.id)+' · '+esc(i.status)+'</strong> '+esc(i.steps.map(s=>typeof s==='string'?s:({fill:'填写',select:'选择',link:'链接',confirm:'确认',dismiss:'取消'})[s.op]+' '+(s.selector||s.name)).join(' → '))+'<br>预期 '+esc(i.expected??'未执行')+' · 实际 '+esc(i.actual??'未取得')+'</p>').join('')+
        web.replays.map(i=>'<p><strong>'+esc(({PASS:'复测通过',FAIL:'仍有异常',BLOCKED:'操作不可达'})[i.status])+'</strong> '+esc(i.steps.map(s=>typeof s==='string'?s:({fill:'填写',select:'选择',link:'链接',confirm:'确认',dismiss:'取消'})[s.op]+' '+(s.selector||s.name)).join(' → '))+'</p>').join('')+
        '<p>本轮新增回归路径 '+r.added.length+(r.capacityReached?' · 已达到 16 条上限':'')+'</p>':''
      modal('通用验证 · '+r.status,'<button id="qaBack">返回验收中心</button>'+summary+'<details><summary>详细结果</summary><pre>'+esc(JSON.stringify(r.results,null,2))+'</pre></details><small>'+esc(r.evidence)+'</small>')
      if(r.defect){
        const follow=window.document.createElement('button')
        follow.textContent='跟踪缺陷 '+r.defect
        follow.onclick=()=>showIssues().catch(e=>notice(e.message,true))
        $('qaBack').after(follow)
        await refresh(true)
      }else if(r.status==='FAIL'){
        const record=window.document.createElement('button')
        record.id='qaRecord'
        record.textContent='复测并登记只读缺陷'
        record.onclick=async()=>{record.disabled=true;try{await centerAction('qaRecord')}finally{record.disabled=false}}
        $('qaBack').after(record)
      }
      $('qaBack').onclick=()=>centerAction('evidence')
      return
    }
    if(action==='daily'){
      const r=await api(action)
      modal('交付日报','<button id="proofBack">返回验收中心</button><pre>'+esc(r.text)+'</pre><small>'+esc(r.path)+'</small>')
      $('proofBack').onclick=()=>centerAction('evidence')
      return
    }
    if(action==='proof')return showProof(await api(action,params))
    if(action==='feedback'){
      const result=await api(action,params)
      $('dialog').close()
      await refresh(true)
      notice((result.replay?result.replay.status+' · ':'')+'已建只读待办 '+result.tasks.join('、'))
      return
    }
    if(action==='verify'){
      notice('正在本机隔离副本中验证…')
      const r=await api(action,params)
      await refresh(true)
      return showProof(await api('proof',{task:r.task,id:r.id}))
    }
    if(action!=='evidence')await api(action,params)
    const [data,watch]=await Promise.all([api('evidence'),api('watchStatus')])
    const list=data.items.map(r=>'<button style="display:block;width:100%;text-align:left;margin:8px 0" data-proof="'+esc(r.id)+'" data-key="'+esc(r.task)+'"><b>'+esc(r.status)+(r.current?'':' · 历史或无快照')+'</b> · '+esc(r.task==='regression'?'本地检查':r.task)+' · '+esc(r.started)+'<br><small>'+(r.preflight?'环境预检':'单测通过 '+fmt(r.unitPassed)+' · 浏览器通过 '+fmt(r.passed)+' / 10 · 实际执行 '+(r.executed||0))+'</small></button>').join('')
    const eligible=tasks.filter(t=>!t.write&&!t.schedule&&!t.paused&&!missing(t).length&&(['needs_verification','blocked','failed','pending','review_pending','interrupted'].includes(t.state)||(t.state==='completed'&&t.delivery?.evidence))&&t.accept.includes('snake/index.html')&&t.accept.includes('__snake'))
    modal('验收中心','<p>今日回归与验收 '+data.passed+' / '+data.total+' 轮通过 · 最近 50 轮</p>'+
      '<div class="actions"><button id="focusProject">'+(data.paused?'恢复后台':'用户优先 · 暂停后台派发')+'</button><button id="reloadProof">刷新</button><button id="dailyReport">生成日报</button><button id="issueList">反馈跟踪</button></div>'+
      '<button id="draftCase">新增业务场景</button>'+
      '<p>识别到 '+esc(Object.keys(data.detected||{}).join(' / ')||'未知工程')+'</p>'+
      (data.qa?.profiles?.includes('web')?'<p>探索上限 '+(data.qa.depth??4)+' 步 · '+(data.qa.budget??24)+' 条路径 · 已保存 '+data.qa.regressions.length+' 条回归路径</p>':'')+
      (data.qa?.profiles?.length?'<button id="qaRun">运行通用验证 · '+esc(data.qa.profiles.join(' / ')+(data.qa.backend?' + WSGI':''))+'</button>':'')+
      (data.supported?'<h3>Snake · 本机 Chrome</h3><p>测试隔离副本，不调用模型。自动回归仅监测此项目的指定文件。</p><div class="actions"><button id="previewSnake">试玩 · F2 反馈</button><button id="readyCheck">预检</button><button id="localTest" class="primary">立即回归</button><button id="watchTest">'+(watch.enabled?'停用':'启用')+'自动回归</button></div><small>'+esc(watch.enabled?watch.status:'自动回归已关闭')+'</small>'+
      eligible.map(t=>'<button data-bind="'+esc(t.id)+'">验证 '+esc(t.id)+' 并提交待审</button>').join(''):data.qa?.profiles?.length?'<button id="watchTest">'+(watch.enabled?'停用':'开启')+'空闲回归</button> '+esc(watch.status||''):'<p>请用 agentctl qa --configure 配置可信验证方案。</p>')+list)
    $('draftCase').onclick=()=>{
      modal('新增业务场景','<p>仅使用测试数据，步骤之间用 → 分隔。示例</p><p>填写 #name Shelby → 选择 #type local → 确认 保存 确定保存吗 → 链接 详情 → 预期 #state 等于 已保存</p><p>已配置 WSGI 的项目请在预期前按顺序列出接口，例如 接口 POST /api/orders 201 → 接口 GET /api/orders 200</p><textarea id="qaRequirement" maxlength="3000" rows="4"></textarea><button id="makeDraft">生成草案</button><pre id="draftResult"></pre><button id="saveDraft" hidden>确认追加到 Web 验收</button><button id="cancelDraft">返回</button>')
      const text=$('qaRequirement'),save=$('saveDraft'),preview=$('draftResult')
      $('cancelDraft').onclick=()=>centerAction('evidence')
      text.oninput=()=>{save.hidden=true;preview.textContent=''}
      $('makeDraft').onclick=async()=>{
        const requirement=text.value
        try{
          const draft=await api('qaDraft',{requirement})
          if(requirement!==text.value)return
          preview.textContent=JSON.stringify(draft.scenarios[0],null,2)
          save.hidden=false
          save.onclick=async()=>{
            save.disabled=true
            try{await api('qaAppend',{requirement});await centerAction('evidence')}
            catch(e){notice(e.message,true)}finally{save.disabled=false}
          }
        }catch(e){preview.textContent=e.message}
      }
    }
    if($('qaRun'))$('qaRun').onclick=async e=>{
      const b=e.currentTarget
      b.disabled=true
      b.textContent='正在运行本地验证…'
      try{await centerAction('qaRun')}finally{b.disabled=false;b.textContent='运行通用验证'}
    }
    if(!data.supported&&$('watchTest'))$('watchTest').onclick=()=>centerAction('watch',{enable:!watch.enabled})
    $('issueList').onclick=()=>showIssues().catch(e=>notice(e.message,true))
    $('dailyReport').onclick=()=>centerAction('daily')
    $('focusProject').onclick=()=>centerAction('focus',{paused:!data.paused})
    $('reloadProof').onclick=()=>centerAction('evidence')
    if(data.supported){
      $('previewSnake').onclick=()=>previewGame().catch(e=>notice(e.message,true))
      $('readyCheck').onclick=()=>centerAction('verify',{preflight:true})
      $('localTest').onclick=()=>centerAction('verify')
      $('watchTest').onclick=()=>centerAction('watch',{enable:!watch.enabled})
      for(const b of document.querySelectorAll('[data-bind]')){
        const t=eligible.find(t=>t.id===b.dataset.bind)
        b.onclick=()=>centerAction('verify',{task:t.id,version:t.version})
      }
    }
    for(const b of document.querySelectorAll('[data-proof]'))b.onclick=()=>centerAction('proof',{task:b.dataset.key,id:b.dataset.proof})
  }catch(e){notice(e.message,true)}
}
function showProof({report:r,valid,images,logs,checks,path}){
  const rows=checks.map(c=>'<details '+(c.ok?'':'open')+'><summary>'+(c.ok?'通过':'失败')+' · '+esc(c.title)+' · '+esc(c.keys)+'</summary><pre>'+esc(JSON.stringify({期望:c.expected,实际:c.actual},null,2))+'</pre></details>').join('')
  modal('验收详情 · '+(valid?r.status:'需重新核验'),'<button id="proofBack">返回验收中心</button><p style="overflow-wrap:anywhere">'+esc(path)+'</p><p>'+esc(r.warning||r.error||'')+'</p>'+
    (r.preflight?'环境预检':('<h3>浏览器实测 '+(r.executed||0)+' / 10 · 通过 '+(r.passed||0)+'</h3>'+rows))+
    Object.entries(images).map(([n,b])=>'<details><summary>'+esc(n)+'</summary><img style="width:100%" alt="'+esc(n)+'" src="data:image/png;base64,'+b+'"></details>').join('')+
    Object.entries({...logs,'manifest.json':JSON.stringify(r,null,2)}).filter(([,v])=>v).map(([n,v])=>'<details><summary>'+esc(n)+'</summary><pre>'+esc(v)+'</pre></details>').join('')+
    '<label>体验反馈<textarea id="issue" maxlength="1500" placeholder="输入复现步骤或预期表现"></textarea></label><button id="replayIssue">本地复测并创建待办</button><button id="reportIssue">仅创建只读待办</button>')
  $('proofBack').onclick=()=>centerAction('evidence')
  for(const id of ['reportIssue','replayIssue'])$(id).onclick=async()=>{
    const buttons=[$('replayIssue'),$('reportIssue')]
    buttons.forEach(b=>b.disabled=true)
    if(id==='replayIssue')notice('正在匹配场景并复测…')
    try{await centerAction('feedback',{task:r.task,id:r.id,text:$('issue').value,replay:id==='replayIssue'})}
    finally{buttons.forEach(b=>b.disabled=false)}
  }
}

let previewSources
async function previewGame(){
  const result=await api('previewGame')
  previewSources=result.sources
  modal('本机试玩 · 按 F2 记录现场','<button id="backGame">返回验收中心</button><p>只记录游戏画布、状态与最近 30 秒游戏按键。确认后保存至项目。</p><iframe title="Snake 试玩" name="shelby-preview" id="previewFrame" sandbox="allow-scripts" style="width:100%;height:65vh;border:0"></iframe>')
  $('backGame').onclick=()=>centerAction('evidence')
  const frame=$('previewFrame')
  frame.onload=()=>frame.focus()
  frame.srcdoc=result.html.replace(/<head>/i,'<head><meta http-equiv="Content-Security-Policy" content="default-src \'none\'; script-src data:; style-src data:; img-src data:; connect-src \'none\'">')
}
function gameMessage(event){
  const frame=$('previewFrame')
  if(!frame||event.source!==frame.contentWindow||event.data?.type!=='shelby-feedback'||!$('dialog').open)return
  const {capture}=event.data
  if(typeof capture?.image!=='string'||!capture.image.startsWith('data:image/png;base64,')||!Array.isArray(capture.events))return
  const sources=previewSources
  modal('反馈现场','<p>已截取游戏画布及 '+capture.events.length+' 次游戏操作。取消将丢弃现场。</p><img id="scene" style="width:160px" alt="反馈截图"><textarea id="feedbackText" rows="3" maxlength="1500" placeholder="刚才发生了什么？"></textarea><button id="submitScene" class="primary">保存现场、复测并建立只读任务</button><button id="discardScene">取消</button>')
  $('scene').src=capture.image
  $('feedbackText').focus()
  $('discardScene').onclick=()=>centerAction('evidence')
  $('submitScene').onclick=async e=>{
    const el=e.currentTarget
    el.disabled=true
    await centerAction('feedback',{text:$('feedbackText').value,replay:true,capture,sources})
    el.disabled=false
  }
}
window.addEventListener('message',gameMessage)
async function showIssues(){
  const {items}=await api('issues')
  const rows=items.map(i=>{
    const action=!i.repair?(i.analysisState==='completed'?'repair':''):
      i.repairState!=='completed'||i.status==='已关闭'?'':i.status==='待体验确认'?'resolve':'retest'
    const label={repair:'创建可写修复计划（不启动）',resolve:'已体验通过，确认关单',retest:'重新验证修复'}
    return '<article style="margin:12px 0;border-bottom:1px solid #ddd"><b>'+esc(i.status)+'</b> · '+esc(i.id)+'<p>'+esc(i.text)+'</p><small>定位 '+esc(i.analysis)+' · '+esc(i.analysisState)+' '+(i.repair?'修复 '+esc(i.repair)+' · '+esc(i.repairState):'')+'</small><p style="overflow-wrap:anywhere">'+esc(i.origin)+'</p><p>'+esc([i.replay?.status||'未复测',i.replay?.scene?.status,i.after?.status].filter(Boolean).join(' · '))+' '+esc(i.verification||'')+' '+esc(i.closedBy||'')+'</p>'+(action?'<button data-issue="'+esc(i.id)+'" data-next="'+action+'">'+label[action]+'</button>':'')+'</article>'
  }).join('')
  modal('反馈跟踪','<button id="backIssues">返回验收中心</button><p>请在看板启动定位与修复计划。已复现的断言通过复测后自动关单，其他问题需人工体验确认。</p>'+(rows||'暂无反馈'))
  $('backIssues').onclick=()=>centerAction('evidence')
  for(const b of document.querySelectorAll('[data-issue]'))b.onclick=async()=>{
    b.disabled=true
    try{await api(b.dataset.next,{id:b.dataset.issue});await refresh(true);await showIssues()}
    catch(e){notice(e.message,true)}finally{b.disabled=false}
  }
}
