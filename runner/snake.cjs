// Fixed local acceptance profile. No commands or scripts are supplied by agents.
const fs=require('node:fs'), path=require('node:path'), http=require('node:http')
const {isDeepStrictEqual:same}=require('node:util')
const out=process.argv[2], root=process.cwd()
const save=(file,data)=>fs.writeFileSync(path.join(out,file),JSON.stringify(data,null,2))
const checks=[], events=[], samples=[], errors=[]
const files={'/snake/index.html':'text/html','/snake/main.js':'text/javascript','/snake/game.js':'text/javascript','/snake/style.css':'text/css'}
const server=http.createServer((req,res)=>{
  if(!Object.hasOwn(files,req.url)){res.writeHead(404);return res.end()}
  res.writeHead(200,{'Content-Type':files[req.url]+'; charset=utf-8','Cache-Control':'no-store',
    'Content-Security-Policy':"default-src 'self'; img-src data:; connect-src 'none'"})
  res.end(fs.readFileSync(path.join(root,req.url)))
})
let browser,ctx
async function main(){
  const {chromium}=require('playwright-core')
  await new Promise((ok,no)=>server.once('error',no).listen(0,'127.0.0.1',ok))
  const origin='http://127.0.0.1:'+server.address().port
  browser=await chromium.launch({channel:'chrome',headless:true,timeout:12000})
  const env={node:process.version,chrome:browser.version(),origin,started:new Date().toISOString()}
  save('environment.json',env)
  ctx=await browser.newContext({viewport:{width:900,height:360},serviceWorkers:'block'})
  await ctx.route('**/*',r=>r.request().url().startsWith(origin+'/snake/')?r.continue():r.abort())
  await ctx.tracing.start({screenshots:true,snapshots:true})
  const page=await ctx.newPage()
  page.setDefaultTimeout(4000)
  page.on('console',m=>{events.push([m.type(),m.text()]);if(m.type()==='error')errors.push(m.text())})
  page.on('pageerror',e=>errors.push(e.message))
  page.on('requestfailed',r=>errors.push(r.url()))
  const check=(title,keys,expected,actual)=>checks.push({title,keys,expected,actual,ok:same(expected,actual)})
  const shot=name=>page.screenshot({path:path.join(out,name+'.png'),fullPage:true})
  const press=key=>page.keyboard.press(key)
  async function read(step,wait=0){
    const start=Date.now()
    if(wait)await page.waitForTimeout(wait)
    const value=await page.evaluate(()=>({...window.__snake.getState(),scrollY:window.scrollY}))
    samples.push({step,wait,elapsed:Date.now()-start,time:new Date().toISOString(),value})
    return value
  }
  const response=await page.goto(origin+'/snake/index.html',{waitUntil:'load'})
  const initial=await read('load')
  if(process.argv[3]==='preflight'){
    if(response.status()!==200||errors.length||!initial.snake)throw Error('页面预检失败 '+errors.join(','))
    return
  }
  check('页面与控制台','GET /snake/index.html',[200,[]],[response.status(),errors])
  check('初始状态','load',[3,0,false],[initial.snake.length,initial.score,initial.gameOver])
  await shot('initial')
  await press('r')
  const start=await read('R')
  await press('ArrowDown')
  const down=await read('ArrowDown',200)
  check('向下移动','R → ArrowDown 200ms',start.snake[0].y+1,down.snake[0].y)
  await press('Space')
  const before=await read('Space'), paused=await read('pause',500)
  check('暂停','Space 500ms',[before.snake,before.score,true],[paused.snake,paused.score,paused.paused])
  await shot('paused')
  await press('Space')
  const resumed=await read('Space',300)
  check('继续','Space 300ms',[false,true],[resumed.paused,!same(resumed.snake,paused.snake)])
  await press('r')
  const reset=await read('R')
  check('重置','R',[0,3],[reset.score,reset.snake.length])
  await press('ArrowUp')
  const end=await read('ArrowUp',2000)
  check('撞墙结束','R → ArrowUp 2000ms',true,end.gameOver)
  check('结束后稳定','等待 300ms',end,await read('end',300))
  await shot('end')
  for(const keys of [['ArrowDown','ArrowLeft','ArrowUp','ArrowRight'],['s','a','w','d']]){
    await press('r')
    const scroll=[]
    for(const key of keys){await press(key);scroll.push((await read(key,175)).scrollY)}
    check(keys[0]==='s'?'WASD 滚动':'方向键滚动',keys.join(' → '),[0,0,0,0],scroll)
  }
  checks[0].ok=checks[0].ok&&!errors.length
  if(checks.some(c=>!c.ok))process.exitCode=1
}
main().catch(e=>{console.error(e);process.exitCode=browser&&ctx?1:2}).finally(async()=>{
  save('test-results.json',checks)
  save('samples.json',samples)
  save('console.json',{events,errors})
  try{if(ctx)await ctx.tracing.stop({path:path.join(out,'trace.zip')})}
  finally{if(browser)await browser.close();server.close()}
})
