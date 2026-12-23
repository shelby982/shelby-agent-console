const {chromium}=require('playwright-core')
const fs=require('node:fs'),path=require('node:path')
const config=JSON.parse(process.argv[2])
const url='https://shelby.invalid/'
async function run(){
  const browser=await chromium.launch({channel:'chrome',headless:true,timeout:12000})
  const cases=[],issues=[],replays=[],scenarios=[],buttons=new Set()
  const depth=config.depth??4, limit=config.budget??24
  async function exercise(steps,expectation){
    const ctx=await browser.newContext({serviceWorkers:'block',acceptDownloads:false})
    const page=await ctx.newPage()
    const result={steps,errors:[],next:[],executed:0}
    const errors=result.errors
    let work
    if(config.backend){
      result.api=[]
      work=fs.mkdtempSync(process.cwd()+'-api-')
      fs.cpSync(process.cwd(),work,{recursive:true})
    }
    page.setDefaultTimeout(1400)
    page.on('pageerror',e=>errors.push(e.message.slice(0,500)))
    let expectedDialog=null
    page.on('dialog',async d=>{
      const expected=expectedDialog
      expectedDialog=null
      const matched=expected&&d.type()==='confirm'&&d.message()===expected.message
      if(!matched&&expectation)errors.push('未预期的弹窗或提示不符')
      try{
        if(matched&&expected.op==='confirm')await d.accept()
        else await d.dismiss()
      }catch{errors.push('弹窗操作失败')}
    })
    await ctx.route('**/*',r=>{
      try {
        const target=new URL(r.request().url())
        if(target.origin+'/'!==url){
          if(config.reportScope)errors.push('独立报告引用外部资源')
          return r.abort()
        }
        if(config.reportScope && decodeURIComponent(target.pathname.slice(1))!==config.entry){
          errors.push('独立报告引用其他文件')
          return r.abort()
        }
        if(work && target.pathname.startsWith('/api/')){
          const req=r.request(), method=req.method(), body=req.postData()||''
          try{
            if(!['GET','POST'].includes(method)||result.api.length>=12||Buffer.byteLength(body)>65536)throw Error()
            const proc=require('node:child_process').spawnSync('/usr/bin/sandbox-exec',
              ['-p',process.argv[4].replaceAll('"__CASE_ROOT__"',()=>JSON.stringify(work)),process.argv[3],'-I','-B','-c',
               fs.readFileSync(path.join(__dirname,'wsgi_case.py'),'utf8')],
              {cwd:work,timeout:3000,killSignal:'SIGKILL',maxBuffer:262144,encoding:'utf8',
               env:{HOME:work,TMPDIR:work,PATH:'/usr/bin:/bin',LANG:'en_US.UTF-8'},
               input:JSON.stringify({method,url:target.href,body,type:req.headers()['content-type']||''})})
            if(proc.status!==0)throw Error()
            const {status,data}=JSON.parse(proc.stdout)
            if(!Number.isInteger(status)||status<200||status>=500||data===undefined)throw Error()
            result.api.push(method+' '+target.pathname+' '+status)
            return r.fulfill({status,json:data})
          }catch{
            errors.push('隔离接口执行失败')
            return r.abort()
          }
        }
        const file=path.resolve(decodeURIComponent(target.pathname.slice(1)))
        if(!file.startsWith(process.cwd()+'/')||!fs.existsSync(file)||!fs.statSync(file).isFile())return r.fulfill({status:404})
        const types={'.html':'text/html','.css':'text/css','.js':'text/javascript','.mjs':'text/javascript','.json':'application/json'}
        const mime=types[path.extname(file).toLowerCase()]
        return r.fulfill({path:file,...(mime?{contentType:mime+'; charset=utf-8'}:{})})
      } catch {return r.abort()}
    })
    try{
      const response=await page.goto(url+(config.entry||'index.html'),{timeout:4500})
      if(!response.ok())errors.push('HTTP '+response.status())
      if(!steps.length)for(const item of config.checks||[]){
        if(!(await page.locator(item.selector).first().innerText()).includes(item.text))errors.push('文本不符 '+item.selector)
      }
      for(const input of steps){
        const step=typeof input==='string'?{op:'click',name:input}:input
        const field=['fill','select'].includes(step.op)
        const control=field?page.locator(step.selector):
          page.getByRole(step.op==='link'?'link':'button',{name:step.name,exact:true})
        try{await control.first().waitFor({state:'visible',timeout:600})}catch{result.skip=true;return result}
        if(await control.count()!==1||!await control.isEnabled()){result.skip=true;return result}
        if(step.op==='fill'){
          if(await control.evaluate(n=>n.matches('input[type=password],input[type=file]'))){
            errors.push('禁止自动填写密码或文件');break
          }
          await control.fill(step.value)
        }else if(step.op==='select'){
          await control.selectOption({value:step.value})
        }else{
          if(step.op==='link'){
            const valid=await control.evaluate((n,origin)=>n.href?.startsWith(origin)&&(!n.target||n.target==='_self'),url)
            if(!valid){errors.push('仅允许本地同窗口链接');break}
          }
          if(['confirm','dismiss'].includes(step.op))expectedDialog=step
          await control.click()
        }
        result.executed++
        await page.waitForTimeout(65)
        if(expectedDialog){errors.push('预期弹窗未出现');expectedDialog=null}
        if(!page.url().startsWith(url))errors.push('页面已离开测试副本')
        if(errors.length)break
      }
      result.path=new URL(page.url()).pathname
      await page.waitForTimeout(90)
      if(expectation&&!errors.length){
        const node=page.locator(expectation.selector)
        result.expected=expectation.equals
        try{await node.first().waitFor({state:'visible',timeout:800})}catch{}
        if(await node.count()!==1||!await node.isVisible())errors.push('结果元素不可见或不唯一')
        else{
          if(work)await page.waitForFunction(([sel,value])=>document.querySelector(sel)?.innerText.trim()===value,
            [expectation.selector,expectation.equals],{timeout:1800}).catch(()=>{})
          result.actual=(await node.innerText()).trim().slice(0,500)
          if(result.actual!==result.expected)errors.push('业务结果不符')
        }
      }
      if(!await page.locator('body').evaluate(b=>Boolean(b.innerText.trim()||b.querySelector('canvas,img,svg,input'))))errors.push('空白页面')
      result.next=await page.locator('button:visible,[role=button]:visible').evaluateAll(nodes=>{
        const names=nodes.filter(n=>!n.disabled&&n.getAttribute('aria-disabled')!=='true')
          .map(n=>(n.getAttribute('aria-label')||n.innerText).trim().replace(/\s+/g,' '))
        return names.filter(n=>n&&n.length<=120&&names.indexOf(n)===names.lastIndexOf(n)).slice(0,6)
      })
    }catch(e){errors.push(e.message.split('\n')[0].slice(0,500))}
    finally{
      await ctx.close()
      if(work){
        fs.rmSync(work,{recursive:true,force:true})
        if(expectation&&JSON.stringify(result.api)!==JSON.stringify(expectation.api))errors.push('接口序列或状态码不符')
      }
    }
    return result
  }
  try{
    const seed=await exercise([])
    cases.push(seed)
    for(const [index,item] of (config.scenarios||[]).entries()){
      const r=await exercise(item.steps,item)
      scenarios.push({...r,id:'AC'+(index+1),status:r.errors.length?'FAIL':r.skip?'BLOCKED':'PASS'})
    }
    for(const item of config.regressions||[]){
      const r=await exercise(item.steps)
      replays.push({...r,id:item.id,status:r.errors.length?'FAIL':r.skip?'BLOCKED':'PASS'})
    }
    const agenda=[],seen=new Set()
    function expand(r){
      if(r.skip||r.errors.length||r.steps.length>=depth)return
      for(const name of r.next){
        buttons.add(name)
        const steps=r.steps.concat(name),key=JSON.stringify(steps)
        if(seen.has(key))continue
        seen.add(key)
        if(r.steps.length&&!r.steps.includes(name)&&!seed.next.includes(name))agenda.unshift(steps)
        else agenda.push(steps)
      }
    }
    if(config.explore!==false)expand(seed)
    let reductions=12
    while(agenda.length&&cases.length<=limit){
      const steps=agenda.shift(),r=await exercise(steps)
      cases.push(r)
      expand(r)
      for(const error of r.errors){
        if(issues.length>=4||issues.some(i=>i.error===error))continue
        let minimal=steps.slice(0,r.executed||steps.length)
        for(let i=0;i<minimal.length&&minimal.length>1&&reductions>0;){
          const proposal=minimal.filter((_,j)=>j!==i)
          reductions--
          const trial=await exercise(proposal)
          if(!trial.skip&&trial.errors.includes(error)){minimal=proposal;i=0}
          else i++
        }
        const confirm=await exercise(minimal)
        issues.push({error,steps:minimal,reproduced:!confirm.skip&&confirm.errors.includes(error)})
      }
    }
    const coverage={executed:cases.filter(c=>!c.skip).length,skipped:cases.filter(c=>c.skip).length,pending:agenda.length,depth,limit}
    const briefing=config.offlineReport ? await require("./offline-report.cjs")(browser,config.entry||"index.html") : config.reportScope?.purpose==='briefing-release'
      ? await require('./briefing.cjs')(browser,config.entry) : undefined
    console.log(JSON.stringify({briefing,ok:(!briefing||briefing.ok)&&cases.every(c=>!c.errors.length)&&replays.concat(scenarios).every(r=>r.status==='PASS'),
      cases,issues,buttons:[...buttons],replays,scenarios,coverage}))
  }finally{await browser.close()}
}
run().catch(e=>{console.error(e);process.exitCode=1})
