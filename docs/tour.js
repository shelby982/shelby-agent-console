;(()=>{
// Each cue describes a focus rectangle in the original screenshot, in percentages.
const steps=[
 ['新建工作',[7,61,86,18,'输入交付目标，明确要做成一个可以直接打开的研究网页。'],[84,81,9,10,'点击「新建工作」，补充验收要求，确认计划后启动。']],
 ['执行看板',[1.6,37,8,10,'进入任务看板，查看各执行端的进度。'],[80.5,67,18,32,'在「已完成」找到 T003，打开短视频研究网页的交付记录。']],
 ['核对成果',[2,27,11,10,'打开网页，对照目标检查内容和交互。'],[13,27,10,10,'核对交付版本，确认适合公开后进入发布面板。']],
 ['发布确认',[11,50,70,27,'检查网站标题、文件版本和固定链接。'],[30.2,77,18.5,10,'确认公开更新。等待网站部署完成，再打开链接验证。']]
]
const scene=$('#scene'),screenEl=$('#screen'),still=$('#still'),pointer=$('#pointer'),ring=$('#ring'),typing=$('#typing')
const reduce=matchMedia('(prefers-reduced-motion: reduce)').matches
let elapsed=0,run=!reduce,visible=false,last=0,frame=0,active=-1
const clamp=x=>Math.max(0,Math.min(1,x)),ease=x=>clamp(x)**2*(3-2*clamp(x)),mix=(a,b,t)=>a+(b-a)*t
const buttons=steps.map(([name],i)=>{
 const b=document.createElement('button')
 b.innerHTML='<i>0'+(i+1)+'</i>'+name
 b.onclick=()=>seek(i)
 $('#chapters').append(b)
 return b
})
function draw(ms){
 const i=Math.min(3,Math.floor(ms/6000)), t=ms-i*6000
 const [name,a,b]=steps[i], cue=t<3000?a:b
 const W=scene.clientWidth,H=scene.clientHeight,img=shots[i].querySelector('img')
 if(active!==i){active=i;still.src=img.src}
 const ratio=[1920/669,1830/552,1602/696,1020/687][i]
 const v=reduce?Number(t>=3000):ease((t-2950)/1060)
 const [x,y,w,h]=a.slice(0,4).map((n,k)=>mix(n,b[k],v)/100)
 const fit=Math.min(W*.94,H*.91*ratio)
 const zoom=reduce?1:ease(t/850)
 const width=mix(fit,Math.max(fit,Math.min(W*.88/w,W<600?810:1190)),zoom)
 const height=width/ratio
 const offset=(size,full,pos)=>full<=size?(size-full)/2:Math.min(0,Math.max(size-full,size*.5-full*pos))
 const left=offset(W,width,x+w/2),top=offset(H,height,y+h/2)
 const cx=left+x*width,cy=top+y*height
 Object.assign(screenEl.style,{width:width+'px',left:left+'px',top:top+'px'})
 Object.assign(ring.style,{left:cx+'px',top:cy+'px',width:w*width+'px',height:h*height+'px',opacity:reduce?1:1-4*v*(1-v)})
 const enter=reduce?1:ease(t/1100)
 const click=reduce?0:Math.max(0,1-Math.abs(t-5050)/230)
 pointer.style.transform='translate('+mix(W*.44,cx+w*width*.69,enter)+'px,'+mix(H*.55,cy+h*height*.68,enter)+'px) scale('+(1-click*.36)+')'
 typing.hidden=i!==0||t<800
 typing.style.fontSize=Math.max(11,width*.0115)+'px'
 typing.textContent='制作一份可以直接打开的短视频玩法研究网页'.slice(0,Math.floor(clamp((t-800)/1700)*21))+'│'
 $('#caption b').textContent='0'+(i+1)+' / 04'
 $('#caption span').textContent=cue[4]
 buttons.forEach((el,k)=>{el.setAttribute('aria-current',String(i===k));el.style.setProperty('--p',clamp((ms-k*6000)/6000))})
 $('#play').textContent=ms>=24000?'↻ 重播':run?'Ⅱ 暂停':'▶ 播放'
}
function tick(now){
 frame=0
 if(!visible||!run||document.hidden)return
 if(last)elapsed=Math.min(24000,elapsed+Math.min(100,now-last))
 last=now
 if(elapsed>=24000)run=false
 draw(elapsed)
 if(run)frame=requestAnimationFrame(tick)
}
function sync(){
 cancelAnimationFrame(frame);last=0;draw(elapsed)
 if(visible&&run)frame=requestAnimationFrame(tick)
}
function seek(i){elapsed=Math.max(0,Math.min(3,i))*6000+1200;sync()}
$('#play').onclick=()=>{if(elapsed===24000)elapsed=0;run=!run;sync()}
$('#restart').onclick=()=>{elapsed=0;run=true;sync()}
$('#backStep').onclick=()=>seek(active-1)
$('#nextStep').onclick=()=>seek(active+1)
$('#original').onclick=()=>{run=false;sync();showShot(active)}
new IntersectionObserver(([e])=>{visible=e.isIntersecting&&e.intersectionRatio>=.35;sync()},{threshold:.35}).observe($('#player'))
document.addEventListener('visibilitychange',sync)
window.addEventListener('resize',sync)
draw(0)
})()
