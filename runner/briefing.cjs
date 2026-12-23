const {pathToFileURL}=require('node:url')
const {execFileSync}=require('node:child_process')
module.exports=async function briefing(browser,entry){
 const errors=[],screens=[],url=pathToFileURL(entry).href
 const page=await browser.newPage({offline:true,serviceWorkers:'block'})
 page.setDefaultTimeout(2500)
 page.on('pageerror',e=>errors.push(e.message.slice(0,160)))
 await page.route('**/*',r=>r.request().url().split('#')[0]===url?r.continue():r.abort())
 try{
  for(const [width,height] of [[1366,768],[1920,1080]]){
   await page.setViewportSize({width,height})
   await page.goto(url)
   await page.evaluate(()=>document.fonts.ready)
   for(let i=1;i<=16;i++){
    const id='P'+String(i).padStart(2,'0')
    await page.evaluate(id=>location.hash='p/'+id,id)
    await page.waitForTimeout(120)
    const result=await page.evaluate(i=>{
     const doc=document.documentElement
     const root=i<=6?'m0':i<=10?'m1':'m2'
     const host=i<15?document.getElementById(root):document.getElementById('insight')
     const visible=n=>n&&!!n.getClientRects().length&&getComputedStyle(n).visibility!=='hidden'
     const inner=host?.shadowRoot||host
     const bottom=document.querySelector('#bottom')?.getBoundingClientRect().top??innerHeight
     const hiddenControls=[...inner.querySelectorAll('button,a')].filter(n=>{
      if(!visible(n))return false
      const b=n.getBoundingClientRect()
      return b.bottom>bottom+1&&b.top<innerHeight&&b.bottom>0
     }).map(n=>n.innerText.slice(0,30))
     return {x:doc.scrollWidth-innerWidth,y:doc.scrollHeight-innerHeight,visible:!!visible(host),
       hiddenControls:i===16?hiddenControls:[],source:i>=7&&i<=10?inner.innerText?.includes('来源')||[...inner.querySelectorAll('footer,button')].some(n=>visible(n)&&n.innerText.includes('来源')):true}
    },i)
    screens.push({width,id,...result})
    if(!result.visible||result.x>1||result.y>1||result.hiddenControls.length||!result.source)
      errors.push(width+' '+id+' '+JSON.stringify(result))
    if(i===11){
     const source=page.getByRole('button',{name:/来源与边界/}).first()
     if(!await source.isVisible())errors.push(width+' 来源与边界不可见')
     else{
      await source.click()
      await page.getByRole('dialog').first().waitFor()
      await page.keyboard.press('Escape')
     }
     if(!await page.locator('#m2 #tabs').isVisible())errors.push(width+' 市场域页签不可见')
    }
   }
  }
  const pdf=await page.pdf({preferCSSPageSize:true,printBackground:true})
  const text=execFileSync('pdftotext',['-','-'],{input:pdf,encoding:'utf8'}).split('\f')
  if(text.at(-1)==='')text.pop()
  const pages=text.map(t=>t.trim().slice(0,28))
  if(pages.length!==16||pages.some((s,i)=>!s.includes('P'+String(i+1).padStart(2,'0'))))errors.push('分页异常 '+JSON.stringify(pages))
  return {screens,pages,errors,ok:!errors.length}
 }finally{await page.close()}
}
