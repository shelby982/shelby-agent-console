const {pathToFileURL}=require('node:url')
const path=require('node:path')
module.exports=async(browser,entry)=>{
  const url=pathToFileURL(path.resolve(entry)).href
  const checks=[],errors=[]
  for(const width of [375,1440]){
    const context=await browser.newContext({offline:true,acceptDownloads:false,serviceWorkers:'block',viewport:{width,height:900}})
    const page=await context.newPage()
    page.setDefaultTimeout(2500)
    page.on('pageerror',e=>errors.push(width+' '+e.message))
    const row={width,anchors:0,copies:0}
    checks.push(row)
    try{
      await context.route('**/*',r=>r.request().url()===url?r.continue():r.abort())
      await page.addInitScript(()=>{
        Object.defineProperty(navigator,'clipboard',{value:{writeText:async text=>{window.__copied=text}}})
      })
      await page.goto(url)
      await page.addStyleTag({content:'html,body,*{scroll-behavior:auto!important}'})
      row.scrollWidth=await page.evaluate(()=>document.documentElement.scrollWidth)
      if(row.scrollWidth>width+1)errors.push(width+' 页面横向溢出')
      const links=page.locator('nav a[href^="#"]')
      for(const link of await links.all()){
        const hash=await link.getAttribute('href')
        await link.click()
        await page.waitForFunction(h=>{
          const r=document.getElementById(decodeURIComponent(h.slice(1)))?.getBoundingClientRect()
          return location.hash===h&&r&&r.top<innerHeight&&r.bottom>0
        },hash)
        row.anchors++
      }
      for(const btn of await page.locator('[data-copy-target]').all()){
        const target=await btn.getAttribute('data-copy-target')
        const text=await page.locator(target).textContent()
        if(!text.trim())throw Error('复制目标为空 '+target)
        await page.evaluate(()=>{window.__copied=null})
        await btn.click()
        await page.waitForFunction(s=>window.__copied===s,text)
        row.copies++
      }
      // Follow a cross-section link whose destination a filter actually hid.
      const filter=page.locator('button[data-filter]:not([data-filter="all"])').last()
      if(await filter.count()){
        for(const [key,selector] of [['filteredNav','nav a[href^="#"]'],['filteredEvidence','section a[href^="#"]']]){
          await filter.click()
          const search=page.locator('input[type="search"]').first()
          if(key==='filteredEvidence' && await search.count())await search.fill('no-matches-47261')
          const links=page.locator(selector)
          const pair=await links.evaluateAll(nodes=>{
            for(const [index,n] of nodes.entries()){
              const dest=document.getElementById(n.hash.slice(1))
              if(n.getClientRects().length && dest?.closest('[hidden]'))return [index,n.hash]
            }
          })
          if(!pair)continue
          const [index,h]=pair
          await links.nth(index).click()
          await page.waitForFunction(hash=>{
            const r=document.getElementById(hash.slice(1)).getBoundingClientRect()
            return location.hash===hash&&r.height>0&&r.top<innerHeight&&r.bottom>0
          },h)
          row[key]=h
        }
      }
      if(!row.anchors||!row.copies)errors.push(width+' 缺少目录或复制控件')
    }catch(e){errors.push(width+' '+e.message.slice(0,500))}
    finally{await context.close()}
  }
  return {ok:!errors.length,checks,errors,clipboard:'intercepted writeText'}
}
