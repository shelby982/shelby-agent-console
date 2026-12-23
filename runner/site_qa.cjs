const {chromium}=require('playwright-core'),{pathToFileURL}=require('url'),path=require('path')
const root=path.resolve(process.argv[2]),url=n=>pathToFileURL(path.join(root,n)).href
;(async()=>{
 const b=await chromium.launch({channel:'chrome',headless:true})
 try{
 const p=await b.newPage(),errors=[],checks=[]
 p.on('pageerror',e=>errors.push(e.message))
 await p.route(/^https?:/,route=>route.abort())
 await p.context().setOffline(true)
 for(const [width,height] of [[1366,768],[1920,1080],[390,844]]){
 await p.setViewportSize({width,height})
 for(const target of ['index','knowledge','synthesis','assets','templates','materials-index','stakeholders','opportunities','operations','systems','painpoints']){
 await p.goto(url(target+'.html'))
 const size=await p.evaluate(()=>[document.documentElement.scrollWidth,document.body.innerText.length])
 checks.push([target,width,height,...size])
 if(size[0]>width+1||size[1]<80)errors.push([target,width,size])
 if(target==='index'){
 const hrefs=await p.locator('section.card a').evaluateAll(nodes=>nodes.map(a=>a.href))
 if(hrefs.length<9)errors.push('role links')
 for(let i=0;i<hrefs.length;i++){
 await p.locator('section.card a').nth(i).click({timeout:4000})
 await p.waitForURL(hrefs[i],{timeout:4000})
 await p.goto(url('index.html'))
 }
 }
 }
 }
 for(const [name,n] of [['aa',2],['da',1],['ta',4]]){
 await p.goto(url('arch-'+name+'.html'))
 const first=await p.locator('body').innerText()
 await p.evaluate(n=>location.hash='page='+n,n)
 await p.waitForFunction(t=>document.body.innerText!==t,first,{timeout:4000})
 checks.push([name,n,'hashchange'])
 }
 console.log(JSON.stringify({checks,errors})); if(errors.length)process.exitCode=1
 }finally{await b.close()}
})()
