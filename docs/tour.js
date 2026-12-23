;(()=>{
const reduce=matchMedia('(prefers-reduced-motion: reduce)').matches
let elapsed=0,run=!reduce,visible=false,last=0,frame=0,active=-1
const starts=[0,8,18,26,36]
const buttons=['任务拆解','三端协作','验收退回','修正复验'].map((name,i)=>{
 const b=document.createElement('button')
 b.innerHTML='<i>0'+(i+1)+'</i>'+name
 b.onclick=()=>seek(i)
 $('#chapters').append(b)
 return b
})
const cues=[
 [0,'目标','把订单表变成一页周报','先约定验收标准，再把工作分成撰稿、拟题和复核。'],
 [3.8,'依赖','撰稿与拟题可并行','标题建议可选。即使豆包没有返回，也能用默认标题继续。'],
 [8,'并行','DSH 读取订单表 · 豆包只看主题','DSH 核对两周订单数。豆包只收到公开主题，不需要原始表格。'],
 [12,'合稿','采用备选标题，保留原始数字','DSH 把两周数据写入初稿，随后交给 Codex 独立复核。'],
 [15,'初稿','初稿写成了增长 16.7%','这份初稿看起来完整，但增长率的分母用错了。'],
 [18,'复核','Codex 比对来源，重新计算','120 减去 100，新增 20 单。增长率应该以上周的 100 单为基数。'],
 [22,'退回','只退回增长率这一项','初稿除以了本周的 120。把错误公式和正确基数一起退回 DSH。'],
 [26,'返工','保留标题和原始数字','DSH 把分母从 120 改为 100，生成第二版。标题无需重写。'],
 [30,'复验','Codex 重新核算第二版','重新检查修订后的公式、两周数据和正文结论是否一致。'],
 [33,'通过','技术复核通过 · 待人工验收','本周 120 单，比上周增长 20%。最后由使用者确认这份周报能否交付。']
]
const rows=[
 ['DSH','D','核数与撰稿','#14634e','#dcf2e8'],
 ['豆包','豆','拟题 · 可选','#6753a1','#ede9fb'],
 ['Codex','>_','独立复核','#2258a6','#e3eeff']
].map(([name,logo,task,color,bg],i)=>{
 const el=document.createElement('div')
 el.className='unit'
 el.style.cssText='--ink:'+color+';--shade:'+bg
 el.innerHTML='<div class="badge">'+logo+'</div><div><strong>'+name+'</strong><span>'+task+'</span></div><em></em><div class="meter"></div>'
 $('#agents').append(el)
 $('#routes').insertAdjacentHTML('beforeend','<g><path fill="none" stroke-width="2"/><circle r="5"/><path fill="none" stroke-width="2"/></g>')
 return {el,color,g:$('#routes').lastElementChild}
})
function layout(){
 const box=$('#network').getBoundingClientRect(),paper=$('#paper').getBoundingClientRect()
 for(const [i,{el,g}] of rows.entries()){
  const a=el.getBoundingClientRect(),x=a.right-box.left,y=a.top+a.height/2-box.top,u=paper.left-box.left,v=paper.top+paper.height*(.25+i*.25)-box.top
  const [line,dot,arrow]=g.children
  line.setAttribute('d','M'+x+' '+y+' C'+(x+(u-x)*.5)+' '+y+' '+(u-(u-x)*.5)+' '+v+' '+u+' '+v)
  g.ends=[x,y,u,v]
 }
}
new ResizeObserver(layout).observe($('#network'))
layout()
const clamp=x=>Math.max(0,Math.min(1,x))
function textAt(id,value){const node=$(id);if(node.textContent!==value)node.textContent=value}
function draw(ms){
 const t=ms/1000
 active=t<8?0:t<18?1:t<26?2:3
 const [,phase,action,caption]=cues.filter(c=>c[0]<=t).pop()
 textAt('#phase',phase);textAt('#actionNote',action);textAt('#caption span',caption)
 textAt('#caption b','0'+(active+1)+' / 04')
 const states=[
 t<8?'待撰稿':t<12?'核对中':t<15?'撰稿中':t<22?'初稿完成':t<26?'待修正':t<29?'修正中':'已修正',
 t<8?'待拟题':t<11?'拟题中':t<26?'已采用':'沿用标题',
 t<15?'等待初稿':t<18?'接收初稿':t<22?'复核中':t<26?'退回 1 项':t<30?'等待修订':t<33?'复验中':'复验通过']
 const progress=[t<22?(t-8)/7:(t-26)/3,(t-8)/3,t<26?(t-15)/7:(t-30)/3]
 for(const [i,{el,g,color}] of rows.entries()){
  const entry=reduce?1:clamp((t-i*1.35)/.65)
  el.style.transform='translateX('+(-14*(1-entry))+'px)'
  el.style.opacity=.24+.76*entry
  el.querySelector('em').textContent=states[i]
  el.querySelector('.meter').style.transform='scaleX('+clamp(progress[i])+')'
  const [line,dot,arrow]=g.children
  const [x,y,u,v]=g.ends
  const reverse=i===2&&(t<21||t>=29&&t<32)
  const rejected=t>=22&&t<26
  const sending=rejected?i!==1:i===0?t>=9&&t<15||t>=27&&t<30:i===1?t>=8&&t<12:t>=15&&t<22||t>=29
  const ink=!sending?'#b9cbc4':rejected?'#cf4a22':color
  const backwards=reverse||rejected&&i===0
  line.setAttribute('stroke',ink)
  line.setAttribute('stroke-dasharray',sending?'none':'4 4')
  arrow.setAttribute('stroke',ink)
  arrow.setAttribute('d',backwards?'M'+(x+8)+' '+(y-5)+'l-6 5 6 5':'M'+(u-8)+' '+(v-5)+'l6 5 -6 5')
  dot.style.display=sending&&!reduce&&t<33&&(!rejected||(t<24?i===2:i===0))?'':'none'
  if(dot.style.display!=='none'){
   const d=rejected?t%2/2:(t*.7)%1
   const p=line.getPointAtLength(line.getTotalLength()*(backwards?1-d:d))
   dot.setAttribute('cx',p.x);dot.setAttribute('cy',p.y);dot.setAttribute('fill',ink)
  }
 }
 textAt('#revision',t<15?'工作草案':t<29?'V1 · '+(t<22?'待复核':'需修订'):'V2 · '+(t<33?'复验中':'复验通过 ✓'))
 textAt('#headline',t<11?'订单周报':'本周订单回顾')
 textAt('#oldN',t<9?'—':'100')
 textAt('#newN',t<10?'—':'120')
 textAt('#metric',t<15?'增长率　—':t<29?'增长 16.7%':'增长 20%')
 $('#metric').className=t>=22&&t<29?'bad':t>=29?'good':''
 textAt('#why',t<8?'等待读取两周订单表':t<15?'来源：两周订单汇总表':t<18?'初稿：20 ÷ 120':t<22?'新增 20 单，基数应为上周订单量。':t<26?'分母用错：120 应改为 100。':t<29?'修正分母：120 → 100':t<33?'(120 − 100) ÷ 100 = 20%':'✓ 来源一致　✓ 公式正确')
 buttons.forEach((el,k)=>{el.setAttribute('aria-current',String(active===k));el.style.setProperty('--p',clamp((t-starts[k])/(starts[k+1]-starts[k])))})
 $('#timeline').value=t
 textAt('#clock','00:'+String(Math.floor(t)).padStart(2,'0')+' / 00:36')
 textAt('#play',t>=36?'↻ 重播':run?'Ⅱ 暂停':'▶ 播放')
}
$('#timeline').oninput=e=>{run=false;elapsed=Number(e.target.value)*1000;sync()}
function tick(now){
 frame=0
 if(!visible||!run||document.hidden)return
 if(last)elapsed=Math.min(36000,elapsed+Math.min(100,now-last))
 last=now
 if(elapsed>=36000)run=false
 draw(elapsed)
 if(run)frame=requestAnimationFrame(tick)
}
function sync(){
 cancelAnimationFrame(frame);last=0;draw(elapsed)
 if(visible&&run)frame=requestAnimationFrame(tick)
}
function seek(i){elapsed=starts[Math.max(0,Math.min(3,i))]*1000+850;sync()}
$('#play').onclick=()=>{if(elapsed===36000)elapsed=0;run=!run;sync()}
$('#restart').onclick=()=>{elapsed=0;run=true;sync()}
$('#backStep').onclick=()=>seek(active-1)
$('#nextStep').onclick=()=>seek(active+1)
$('#original').onclick=()=>{run=false;sync();showShot(0)}
new IntersectionObserver(([e])=>{visible=e.isIntersecting&&e.intersectionRatio>=.35;sync()},{threshold:.35}).observe($('#player'))
document.addEventListener('visibilitychange',sync)
window.addEventListener('resize',sync)
draw(0)
})()
