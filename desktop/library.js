const libraryPage=window.document.createElement('main')
libraryPage.id='libraryPage'
libraryPage.hidden=true
needsPage.after(libraryPage)
let selectedRefs={}
const trusted=x=>['已验证','已确认'].includes(x.status)
function partialCard(x){
 const reports=x.reports.map(r=>'<h3>'+esc(r.title)+'</h3><p style="white-space:pre-wrap;user-select:text;overflow-wrap:anywhere">'+esc(r.text.replace(/^## .+\n+/,'').replaceAll('**',''))+'</p>').join('')
 const files=x.images.map((img,i)=>'<div><button data-image="'+i+'">'+esc(img.file.split('/').pop())+' ↗</button><p>'+esc(img.caption)+'</p></div>').join('')
 return '<article class="workItem tier1" data-entry="'+esc(x.id)+'"><div class="workLine"><strong>部分成果可用</strong><span class="workStatus warn">待补素材</span></div><p class="workWarning">'+esc(x.accept)+'。整体验收尚未通过。</p>'+reports+
   (files?'<h3>已核验图片 · '+x.images.length+'</h3><div class="partialImages">'+files+'</div>':'')+'</article>'
}
function outcomeCard(x){
 if(x.partial)return partialCard(x)
 if(x.page){
   const source=x.page.sourceRevision
   return '<article class="workItem tier1" data-entry="'+esc(x.id)+'"><div class="workLine"><small>离线网页 · index.html</small><span class="workStatus">'+esc(x.status)+' · 第 '+x.page.revision+' 版</span></div>'+
     '<h3>'+esc(x.name)+'</h3><p>'+esc(x.accept)+'</p>'+
     (source?'<p>沿用第 '+source+' 版已核验网页</p>':'')+
     '<div class="actions"><button class="primary" data-open>打开网页 ↗</button><button data-publish>发布成果</button><button data-work-detail>查看工作</button><button data-records>交付记录</button></div></article>'
 }
 const v=x.versions[x.current]
 const open=trusted(x)&&v
 return '<article class="workItem tier'+x.level+'" data-entry="'+esc(x.id)+'"><div class="workLine"><small>'+['','主要成果','专题成果','支撑依据'][x.level]+'</small><span class="workStatus '+(open?'':'warn')+'">'+esc(x.status)+(v?' · V'+(x.current+1):'')+'</span></div>'+
 '<h3>'+esc(x.name)+'</h3><p>'+esc(x.accept)+'</p>'+
 (x.stale.length?'<p class="workWarning">上游成果已变化 · '+esc(x.stale.join('、'))+'</p>':'')+
 '<div class="actions">'+(open?'<button class="primary" data-open>打开成果</button>':'')+
 (trusted(x)&&x.versions[x.current]&&/\.(html?|md|rst|txt)$/i.test(x.file)?'<button data-publish>发布成果</button>':'')+(x.versions.length?'<button data-preview>预览与版本</button>':'')+
 (open?'<button data-base>基于此创建</button>'+(v.work?'<button data-extend>继续完善</button>':''):'')+'</div></article>'
}
async function showLibrary(){
 const token=++needRequest
 if($('needReply')?.value)replyDrafts.set(needsPage.dataset.current,$('needReply').value)
 const data=await api('needLibrary')
 if(token!==needRequest)return
 needsPage.hidden=boardPage.hidden=true
 libraryPage.hidden=false
 for(const el of [needButton,$('boardHome')])el.removeAttribute('aria-current')
 deliveryButton.setAttribute('aria-current','page')
 document.host.scrollTop=0
 libraryPage.innerHTML='<div class="workLine"><h1>成果</h1><button id="receipts">交付检查与反馈</button></div>'+
 (data.items.length?'<input type="search" id="outcomeQuery" placeholder="搜索成果名称、文件或验收要求" aria-label="搜索成果"><div class="outcomeGrid">'+data.items.map(outcomeCard).join('')+'</div><p id="emptyQuery" hidden>没有匹配的成果</p>':'<p>尚无登记的正式成果。可查看任务交付记录。</p>')
 $('receipts').onclick=()=>showDeliveries(data.latest||'')
 if($('outcomeQuery'))$('outcomeQuery').oninput=e=>{
   let count=0
   for(const card of libraryPage.querySelectorAll('[data-entry]')){
      const x=data.items.find(v=>v.id===card.dataset.entry)
      card.hidden=![x.name,x.file,x.accept,x.id].join(' ').toLowerCase().includes(e.target.value.trim().toLowerCase())
      if(!card.hidden)count++
   }
   $('emptyQuery').hidden=count!==0
 }
 wireOutcomes(libraryPage,data)
}
function wireOutcomes(host,data){
 for(const card of host.querySelectorAll('[data-entry]')){
   const x=data.items.find(v=>v.id===card.dataset.entry),v=x.versions[x.current]
   const bind=(key,fn)=>{const b=card.querySelector('[data-'+key+']');if(b)b.onclick=needSafe(fn)}
   if(x.partial){
     for(const b of card.querySelectorAll('[data-image]')){
       b.onclick=needSafe(()=>api('needPartialOpen',{task:x.task,image:x.images[Number(b.dataset.image)]}))
     }
     continue
   }
   bind('publish',()=>manageSite(x))
   if(x.page){
     bind('open',()=>api('needOpenPage',{id:x.work,page:x.page}))
     bind('work-detail',()=>showNeeds(x.work))
     bind('records',()=>showDeliveries(x.page.plan))
     continue
   }
   bind('open',()=>api('deliveryOpen',{plan:v.plan,file:x.file,version:v.bundle}))
   bind('preview',()=>previewOutcome(x,data))
   bind('base',async()=>{
     await showNeeds()
     selectedRefs={[x.id]:v.hash}
     $('workGoal').value='基于《'+x.name+'》'
     $('needNew').click()
   })
   bind('extend',async()=>{
     await showNeeds(v.work)
     if($('needReply')){
       markTarget(v.work,x,v)
       $('needReply').value+=($('needReply').value?'\n':'')+'补充：请完善《'+x.name+'》第 '+(x.current+1)+' 版，'
       $('needReply').focus()
     }
   })
 }
}
async function previewOutcome(x,data){
 const index=x.current??x.versions.length-1
 modal(x.name,'<select id="outcomeVersion" aria-label="成果版本">'+x.versions.map((v,i)=>'<option value="'+i+'" '+(i===index?'selected':'')+'>V'+(i+1)+' · '+esc(v.at)+(v.current?' · 当前':' · 已归档')+'</option>').reverse().join('')+'</select><div id="outcomeBody"></div>')
 const selector=$('outcomeVersion'),body=$('outcomeBody')
 async function load(){
   const i=+selector.value,v=x.versions[i]
   body.textContent='正在核对版本…'
   const r=await api('needPreview',{id:x.id,index:i,hash:v.hash})
   if(i!==+selector.value||!body.isConnected)return
   const downstream=data.items.filter(y=>y.versions[y.current]?.inputs.some(a=>a.id===x.id&&a.hash===v.hash))
   body.innerHTML='<p>来源 · '+esc(v.plan)+'　内容摘要 '+esc(v.hash.slice(0,12))+'</p>'+
     (downstream.length?'<p>使用此版本的成果 · '+esc(downstream.map(y=>y.name).join('、'))+'</p>':'')+
     (v.inputs.length?'<p>引用 '+esc(v.inputs.map(a=>a.name+' · '+a.hash.slice(0,8)).join('、'))+'</p>':'')+
     '<details><summary>与上一版比较 · 摘录</summary><pre>'+esc(r.diff)+'</pre></details><h3>正文预览</h3><pre id="previewText">'+esc(r.text)+'</pre>'+
     (v.current&&v.work?'<button id="commentSelection">针对选中内容补充要求</button>':'')
   if($('commentSelection'))$('commentSelection').onmousedown=e=>e.preventDefault()
   if($('commentSelection'))$('commentSelection').onclick=needSafe(async()=>{
      const quote=window.getSelection().toString().trim()
      if(!quote||quote.length>600||!r.text.includes(quote))throw Error('请在预览中选中 1 至 600 字')
      await showNeeds(v.work)
      if(!$('needReply'))throw Error('原工作不可用')
      markTarget(v.work,x,v)
      $('needReply').value+=($('needReply').value?'\n':'')+'补充：关于《'+x.name+'》V'+(i+1)+'（'+v.hash.slice(0,8)+'）中“'+quote+'”，'
      $('needReply').focus()
   })
 }
 selector.onchange=needSafe(load)
 await load()
}
async function workResults(item){
 const host=$('currentResults')
 if(!host)return
 if(item.page){
   const old=item.page.revision!==item.versions.at(-1).revision
   host.innerHTML='<section class="sheet resultBox"><h2>'+(old?'上版成果 · 第 '+item.page.revision+' 版':'工作成果')+'</h2><article class="resultRow"><div><small>离线网页 · index.html</small><h3>'+esc(item.plans.find(p=>p.plan===item.page.plan)?.tasks.find(t=>t.id===item.page.task)?.title||'网页')+'</h3></div><div class="actions"><button id="openWorkPage" class="'+(old?'':'primary')+'">打开网页 ↗</button><button id="publishWork">发布成果</button><button id="workRecords">交付记录</button></div></article></section>'
   $('openWorkPage').onclick=needSafe(()=>api('needOpenPage',{id:item.id,page:item.page}))
   $('publishWork').onclick=needSafe(()=>manageSite({id:'page-'+item.id,page:item.page,name:host.querySelector('h3').textContent}))
   $('workRecords').onclick=needSafe(()=>showDeliveries(item.page.plan))
   return
 }
 const data=await api('needLibrary')
 if(!host.isConnected)return
 const ids=item.versions.at(-1).fields.scope
 const parts=data.items.filter(x=>x.partial&&x.work===item.id)
 const visible=data.items.filter(x=>!x.partial&&(ids.includes(x.id)||x.versions.some(v=>v.work===item.id)))
 const plan=item.plans.at(-1)
 const current=plan?.revision===item.versions.at(-1).revision
 const featured=visible.find(x=>trusted(x)&&x.level===1)||visible.find(trusted)
 const rest=visible.filter(x=>x!==featured)
 const card=x=>'<article data-entry="'+esc(x.id)+'" class="resultRow"><div><small>'+esc(x.status)+(x.current!=null?' · 第 '+(x.current+1)+' 版':'')+'</small><h3>'+esc(x.name)+'</h3></div><div class="actions">'+(trusted(x)&&x.versions[x.current]?'<button data-open class="primary">打开成果 ↗</button>':'')+(trusted(x)&&x.versions[x.current]&&/\.(html?|md|rst|txt)$/i.test(x.file)?'<button data-publish>发布成果</button>':'')+(x.versions.length?'<button data-preview>预览与版本</button>':'')+'</div><details><summary>成果说明与操作</summary><p>'+esc(x.accept)+'</p>'+(x.stale.length?'<p class="workWarning">上游已变化 · '+esc(x.stale.join('、'))+'</p>':'')+(trusted(x)&&x.versions[x.current]?'<div class="actions"><button data-base>基于此创建</button>'+(x.versions[x.current].work?'<button data-extend>继续完善</button>':'')+'</div>':'')+'</details></article>'
 host.innerHTML=visible.length?'<section class="sheet resultBox"><h2>工作成果</h2>'+(!current||!['待验收','已交付'].includes(item.status)?'<small>本轮通过核验前，显示上次仍有效的版本。</small>':'')+(featured?card(featured):'')+(rest.length?'<details class="moreResults" '+(!featured?'open':'')+'><summary>'+(featured?'其他成果':'成果清单')+' · '+rest.length+'</summary>'+rest.map(card).join('')+'</details>':'')+'</section>':current?'<section class="sheet resultBox"><h2>交付记录</h2><p>'+plan.done+' 项任务已完成</p><button id="workRecords">查看交付记录 ↗</button></section>':''
 if(parts.length)host.insertAdjacentHTML('afterbegin',parts.map(partialCard).join(''))
 if($('workRecords'))$('workRecords').onclick=needSafe(()=>showDeliveries(plan.plan))
 wireOutcomes(host,data)
}

$('refresh').onclick=async()=>{
 await refresh(true)
 if(!libraryPage.hidden)return needLibraryClick()
 syncWork(true).catch(e=>notice(e.message,true))
}

async function manageSite(x){
 const version=x.page?.hash||x.versions?.[x.current]?.hash
 const id=x.id
 const status=await api('sitePublish',{id,version,op:'status'})
 const draw=({record,url,home,provider,pageTitle=status.pageTitle},message='')=>{
   const same=record&&record.version===version&&(!pageTitle||record.title===pageTitle)
   modal('发布成果','<div class="actions"><label><input style="width:auto" type="checkbox" id="webChoice" checked> 个人网站</label><label><input style="width:auto" type="checkbox" id="wxChoice"> 微信公众号</label></div>'+
     '<div id="webFields"><p>'+esc(message||(record?(same?'当前版本已发布':'网站上有其他版本'):'尚未发布'))+'</p>'+
     (home?'<p><a target="_blank" rel="noopener noreferrer" href="'+esc(home)+'">打开个人网站 ↗</a> '+(home.startsWith('http://')?' · 当前为 HTTP 临时地址，未启用 HTTPS':'')+'</p>':'')+
     (provider==='github-pages'?'<p>发布内容会写入 GitHub 公开仓库。网站更新需要等待部署，撤回后历史链接、缓存和下载副本仍可能保留。</p>':'')+
     '<p>网站首页和报告正文均公开，任何人都可以访问和转发，搜索引擎可能收录。请先检查正文、隐藏数据和引用信息。</p>'+
     '<label>网站标题'+(pageTitle?'（跟随内容页）':'')+'<input id="siteTitle" '+(pageTitle?'readonly':'maxlength="120"')+' value="'+esc(pageTitle||record?.title||x.name)+'"></label>'+
     '<p>当前文件版本 '+esc(version?.slice(0,12)||'不可用')+'</p>'+
     '<label>固定链接<input readonly id="siteURL" value="'+esc(url)+'"></label>'+
     '</div><div id="wxBox" hidden><p id="wxAccount">读取公众号配置…</p><label>微信标题<input id="wxTitle" maxlength="64"></label>'+
     '<label>微信正文<textarea id="wxBody" style="width:100%;min-height:160px"></textarea></label><small>纯文字版，系统生成山海手记封面。图片、交互与原排版不会同步，请核对正文和隐藏内容。</small><p id="wxLink"></p>'+
     '<label><input type="checkbox" style="width:auto" id="formal"> 正式发布（默认只存草稿，不群发）</label></div><p id="channelResult" role="status"></p>'+
     '<div class="actions">'+(record?'<button id="copySite">复制链接</button><button id="unpublish">撤回网站</button>':'')+
     (version?'<button class="primary" id="sendSite">'+(record?'确认公开更新':'确认公开发布')+'</button>':'')+'</div>'+
     '<p>撤回不影响公众号。撤回会删除网站上的当前页面和目录条目，已被下载或缓存的副本可能仍可访问。</p>')
   let wx,waiting=false
   const web=$('webChoice'),chat=$('wxChoice'),btn=$('sendSite'),box=$('wxBox')
   function sync(){
     if(!btn)return
     for(const field of [web,chat,$('formal'),$('siteTitle'),$('wxBody'),$('wxTitle')])field.disabled=waiting
     btn.disabled=waiting||(!web.checked&&!chat.checked)||(chat.checked&&!wx)
     btn.textContent=waiting?'处理中…':(web.checked?'公开到网站':'')+(web.checked&&chat.checked?' + ':'')+(chat.checked?($('formal').checked?'提交公众号发布':'存公众号草稿'):'')||'请选择渠道'
     $('webFields').hidden=!web.checked
     box.hidden=!chat.checked
     $('wxLink').textContent=wx?.locked?(wx.linked?'已有草稿含原文链接':'已有草稿未附原文链接'):web.checked||same?'附网站原文链接，部署完成前可能暂不可用':'不附网站链接'
   }
   function preview(r){
     wx=r
     $('wxTitle').value=r.title||$('siteTitle').value
     $('wxBody').value=r.text
     $('wxTitle').readOnly=$('wxBody').readOnly=r.locked
     $('wxAccount').textContent=r.account+' · '+r.status
     sync()
   }
   web.onchange=$('formal').onchange=sync
   chat.onchange=async()=>{
     sync()
     if(!chat.checked||wx)return
     try{const r=await api('sitePublish',{id,version,op:'wxPreview'});if(box.isConnected)preview(r)}
     catch(e){if(box.isConnected)$('wxAccount').textContent=e.message}
   }
   sync()
   const send=async op=>{
     if(waiting)return
     const withdrawal=op==='withdraw',toWeb=withdrawal||web.checked,toWx=!withdrawal&&chat.checked
     const formal=toWx&&$('formal').checked
     const title=$('siteTitle').value.trim()
     const note=$('channelResult')
     const fields={wxTitle:$('wxTitle').value.trim(),text:$('wxBody').value.trim()}
     if(toWx&&(!fields.wxTitle||fields.wxTitle.length>64||!fields.text||fields.text.length>20000)){note.textContent='请检查微信标题（1–64 字）和正文（1–20000 字）';return}
     if(formal&&!window.confirm('确认向 '+wx.account+' 提交正式发布《'+fields.wxTitle+'》？提交后无法从调度台撤销。'))return
     waiting=true
     sync()
     note.textContent=''
     const active=()=>note.isConnected
     try{
       if(toWeb){
         if(!withdrawal&&record?.version===version&&record.title===title){
           note.textContent='网站已是当前版本，跳过重复发布。'
         }else{
           const res=await api('sitePublish',{id,version,op,previous:record,title,confirm:url})
           record=res.record
           if(!active()&&!toWx)return
           if(!toWx){draw({...res,pageTitle:res.pageTitle||pageTitle},withdrawal?'已提交网站撤回，等待更新':'已提交网站发布，等待更新');return}
           note.textContent='网站已提交，等待部署。'
         }
       }else note.textContent=''
       if(toWx){
         note.textContent+=' 正在处理公众号…'
         const r=await api('sitePublish',{id,version,op:'wxSend',confirm:url,accountKey:wx.accountKey,formal,...fields,linked:wx.locked?!!wx.linked:!!(toWeb||same)})
         if(active()){preview(r);note.textContent=(toWeb?'网站已提交。':'')+'公众号 · '+r.status}
       }
     }catch(e){if(active())note.textContent=(note.textContent.replace(' 正在处理公众号…','')+' '+e.message)}
     finally{waiting=false;if(active())sync()}
   }
   if(version)$('sendSite').onclick=needSafe(()=>send('publish'))
   if(record){
     $('copySite').onclick=needSafe(async()=>{
       try{await window.navigator.clipboard.writeText(url);notice('已复制链接')}
       catch{$('siteURL').select();notice('已选中链接，请按 ⌘C')}
     })
     $('unpublish').onclick=needSafe(async e=>{
       if(!e.currentTarget.dataset.confirm){e.currentTarget.dataset.confirm='yes';e.currentTarget.textContent='确认撤回当前页面';return}
       await send('withdraw')
     })
   }
 }
 draw(status)
}
