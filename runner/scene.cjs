const {chromium}=require('playwright-core')
const {isDeepStrictEqual}=require('node:util')
const {html,scene,state}=JSON.parse(require('node:fs').readFileSync(0,'utf8'))
;(async()=>{
  const browser=await chromium.launch({channel:'chrome',headless:true,timeout:10000})
  try {
    const page=await browser.newPage({serviceWorkers:'block'})
    await page.route('**/*',r=>r.abort())
    await page.setContent(html,{timeout:5000})
    await page.waitForFunction(()=>typeof window.replayScene==='function',null,{timeout:3000})
    const actual=await page.evaluate(data=>window.replayScene(data),scene)
    console.log(JSON.stringify({same:isDeepStrictEqual(actual,state),actual,count:scene.inputs.length}))
  } finally {await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1})
