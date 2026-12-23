const background=window.document.createElement('button')
background.textContent='后台调度'
$('refresh').before(background)
background.onclick=()=>showSchedules()

async function showSchedules(action='schedules',params={}){
  try{
    const result=await api(action,params)
    const list=result.jobs.map(j=>{
      const active=j.remaining>0
      const next=active && j.enabled?new Date(j.due*1000).toLocaleString('zh-CN'):'—'
      return '<article style="padding:14px 0;border-bottom:1px solid var(--border);overflow-wrap:anywhere">'+
        '<strong>'+esc(j.title)+'</strong> · '+name(j.agent)+'<div class="muted">'+esc(j.root)+'</div>'+
        '<div>'+(!j.enabled&&active?'已暂停 · ':'')+esc(j.status)+' '+esc(j.task)+' · '+esc(j.last)+'</div>'+
        '<small>'+(j.period?'间隔 '+j.period/60+' 分钟':'单次')+' · 剩余 '+j.remaining+' 次 · 每轮 '+j.timeout+' 秒 · 已重试 '+j.failures+' / '+j.retries+'</small>'+
        '<div class="row">下次检查 '+esc(next)+(active?'<button data-job="'+esc(j.id)+'" data-enable="'+Number(!j.enabled)+'">'+(j.enabled?'暂停调度':'恢复调度')+'</button>':'')+'</div></article>'
    }).join('')
    modal('后台调度 · 全部项目','<div class="row"><strong>'+(result.online?'服务在线':'未检测到服务心跳')+'</strong><button id="syncJobs">刷新</button><button id="limits">当前项目策略</button><button class="primary" id="addJob">＋ 定时任务</button></div>'+
      '<p class="muted">暂停会阻止下一轮。正在执行的任务可在对应项目的任务详情中停止。</p>'+
      (list||'<p>暂无后台任务</p>'))
    $('limits').onclick=()=>editLimits().catch(e=>notice(e.message,true))
    $('syncJobs').onclick=()=>showSchedules()
    $('addJob').disabled=!result.online||$('create').disabled
    $('addJob').onclick=editSchedule
    for(const btn of document.querySelectorAll('[data-job]'))btn.onclick=()=>{
      btn.disabled=true
      showSchedules('toggle',{id:btn.dataset.job,enable:btn.dataset.enable==='1'}).finally(()=>btn.disabled=false)
    }
  }catch(e){notice(e.message,true)}
}
function editSchedule(){
  modal('新建只读后台任务','<form id="scheduleForm"><p class="muted">'+esc($('root').textContent)+'</p>'+
    '<label>任务目标<textarea name="title" required maxlength="3000" rows="3"></textarea></label>'+
    '<label>执行者<select name="agent"><option value="dsh">DSH</option><option value="codex">Codex</option></select></label>'+
    '<label>首次执行（本地时间，留空立即执行）<input type="datetime-local" name="due"></label>'+
    '<div class="row"><label>间隔分钟（0 为单次）<input type="number" name="period" min="0" max="525600" value="0" required></label>'+
    '<label>总次数<input type="number" name="remaining" min="1" max="365" value="1" required></label></div>'+
    '<div class="row"><label>每次最多重试<input type="number" name="retries" min="0" max="5" value="1" required></label>'+
    '<label>每轮超时秒数<input type="number" name="timeout" min="10" max="3600" value="600" required></label></div>'+
    '<p id="budget"></p><p>另一平台自动验收。调用可能计费，关闭客户端后仍会执行。</p>'+
    '<button class="primary" type="submit">确认并启用</button></form>')
  const form=$('scheduleForm')
  form.oninput=()=>{
    const f=form.elements
    const calls=(2+Number(f.retries.value))*Number(f.remaining.value)
    $('budget').textContent='最多 '+calls+' 轮调用，累计超时上限 '+calls*Number(f.timeout.value)+' 秒'
  }
  form.oninput()
  form.onsubmit=async e=>{
    e.preventDefault()
    const data=Object.fromEntries(new FormData(form))
    data.due=Math.floor((data.due?Date.parse(data.due):Date.now())/1000)
    for(const k of ['period','remaining','retries','timeout'])data[k]=Number(data[k])
    const submit=form.querySelector('button')
    submit.disabled=true
    await showSchedules('schedule',data)
    submit.disabled=false
  }
}

async function editLimits(){
  const {settings:s,used:u}=await api('policy')
  modal('当前项目策略','<p>'+esc($('root').textContent)+'</p><p>今日项目已调用 '+u.calls+' 轮，已上报 '+fmt(u.tokens)+' Token，缺失 '+u.unknown+' 轮。</p>'+
    '<form id="limitsForm"><label>每日项目模型轮数上限<input required name="calls" type="number" min="0" max="10000" value="'+s.calls+'"></label>'+
    '<label>每日 Token 停派阈值<input required name="tokens" type="number" min="0" max="1000000000" value="'+s.tokens+'"></label>'+
    '<label>用户空闲多少秒后允许派发<input required name="idle" type="number" min="0" max="3600" value="'+s.idle+'"></label>'+
    '<label>本机日报通知时间<input name="daily" type="time" value="'+esc(s.daily)+'"></label>'+
    '<p>数字填 0、时间留空表示关闭。预算覆盖受管规划、执行与验收。单轮可能超过阈值，缺失用量时也暂停下一轮。空闲要求适用于后台计划、定时任务和自动回归。</p>'+
    '<small>'+esc(s.error|| (s.last?'上次生成日报 '+s.last:''))+'</small><div class="actions"><button type="submit" class="primary">保存策略</button></div></form>')
  const form=$('limitsForm')
  form.onsubmit=async e=>{
    e.preventDefault()
    const data=Object.fromEntries(new FormData(form))
    for(const k of ['idle','tokens','calls'])data[k]=Number(data[k])
    try{await api('setPolicy',data);await showSchedules();notice('已保存当前项目策略')}
    catch(err){notice(err.message,true)}
  }
}
