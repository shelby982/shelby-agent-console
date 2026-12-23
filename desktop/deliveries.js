const deliveryButton=window.document.createElement('button')
deliveryButton.textContent='成果中心'
deliveryButton.id='deliveries'
$('refresh').before(deliveryButton)
deliveryButton.onclick=()=>showDeliveries($('plan').value)
async function showDeliveries(plan,action='deliveryList',params={}){
  try{
    const r=await api(action,{plan,...params})
    if(!r.configured||!r.plans.length){
      const completed=tasks.filter(t=>(!plan||t.plan===plan)&&t.state==='completed'&&t.delivery)
      modal('成果中心','<p>'+(!r.configured?'当前工作区尚未配置知识站交付清单。':'暂无计划')+'</p><h3>已完成任务的交付记录</h3>'+
        (completed.reverse().map(t=>'<p>'+button(t.id,'detail',t.id,'link')+' '+esc(t.title)+'</p>').join('')||'<p>暂无交付记录</p>')); return
    }
    const labels={'index.html':'成果总览','synthesis.html':'综合研究报告','knowledge.html':'客户知识库','assets.html':'资产目录','templates.html':'复用模板','materials-index.html':'依据索引'}
    const row=Object.entries(r.requirements).map(([id,x])=>'<p><strong>'+esc(id+' · '+x.name)+'</strong>　'+esc(r.mapping[id]?.join('、')||(r.need?'沿用已有成果':'历史计划未绑定'))+'<br><small>'+esc(x.accept)+'</small></p>').join('')
    modal('成果中心','<div class="row"><select id="packagePlan" aria-label="交付计划">'+r.plans.map(k=>'<option '+(k===r.plan?'selected':'')+'>'+esc(k)+'</option>').join('')+'</select><button id="verifyDelivery">重新检查</button></div>'+
      '<h3>任务 '+r.done+' / '+r.total+'　·　交付 '+esc(r.status)+'</h3><p>'+esc(r.reason||r.checked||'等待首次检查')+'</p>'+
      (r.blockers.length?'<p>待处理　'+esc(r.blockers.join('、'))+'</p>':'')+
      r.recovery.map(x=>'<p>'+esc(x.task+' · '+x.strategy)+'</p>').join('')+
      '<div class="actions">'+r.files.map((n,i)=>'<button data-artifact="'+i+'" class="'+(!i?'primary':'')+'">'+esc(labels[n]||n)+'</button>').join('')+'</div>'+
      (r.files.length?'<h3>当前版本 '+esc(r.version)+'</h3><textarea id="deliveryNote" rows="2" maxlength="2000" placeholder="记录本版本的使用反馈"></textarea><button id="saveDeliveryNote">保存反馈</button>'+r.feedback.slice(-5).reverse().map((f,i)=>'<p>'+esc(f.at+'　'+f.message)+' <button data-convert="'+(r.feedback.length-1-i)+'">转为需求</button></p>').join(''):'')+
      '<details><summary>交付要求及任务对应关系</summary>'+row+'</details><details><summary>已核验版本 · '+r.versions.length+'</summary>'+r.versions.map(v=>'<p>'+esc(v.checked+'　'+v.version)+'　'+esc(v.names.join('、'))+'</p>').join('')+'</details>')
    $('packagePlan').onchange=e=>showDeliveries(e.target.value)
    $('verifyDelivery').onclick=e=>{e.target.disabled=true;showDeliveries(r.plan,'deliveryCheck').finally(()=>e.target.disabled=false)}
    for(const el of document.querySelectorAll('[data-artifact]'))el.onclick=()=>api('deliveryOpen',{plan:r.plan,version:r.version,file:r.files[+el.dataset.artifact]}).catch(e=>notice(e.message,true))
    for(const el of document.querySelectorAll('[data-convert]'))el.onclick=()=>needAction('needFeedback',{plan:r.plan,version:r.version,index:+el.dataset.convert})
    if($('saveDeliveryNote'))$('saveDeliveryNote').onclick=()=>showDeliveries(r.plan,'deliveryFeedback',{version:r.version,message:$('deliveryNote').value})
  }catch(e){notice(e.message,true)}
}
