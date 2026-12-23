// Isolated transport and synthetic report. No requests to a real host.
const {chromium}=require('playwright-core')
const fs=require('fs'),os=require('os'),path=require('path'),assert=require('assert/strict')
const {execFileSync}=require('child_process')
;(async()=>{
 const dir=fs.realpathSync(fs.mkdtempSync(path.join(os.tmpdir(),'site-pub-')))
 const browser=await chromium.launch({channel:'chrome'})
 try{
  const page=await browser.newPage()
  page.setDefaultTimeout(8000)
  const call=(input)=>JSON.parse(execFileSync('python3',['-I','-c',`
import sys,json,runpy,os
from pathlib import Path
from unittest.mock import patch
root=Path.cwd()
tmp=Path(sys.argv[1])
cfg=tmp/'.config/agentctl'
cfg.mkdir(parents=True,exist_ok=True)
(cfg/'publish.json').write_text(json.dumps(dict(base=str(tmp),host='test@example.invalid',url='https://example.invalid/kb/')))
m=runpy.run_path('desktop/publish.py')
apply=runpy.run_path('desktop/site_store.py')['apply']
m['request'].__globals__['remote']=lambda cfg,data:apply(dict(data,base=cfg['base']))
os.chdir(tmp)
(tmp/'index.html').write_text('<title>Example study</title><h1>Example</h1>')
item=json.loads(sys.argv[2])
with patch.dict(os.environ,HOME=str(tmp)):
 print(json.dumps(m['request'](dict(ROOT=tmp,request=lambda *_:dict(items=[item])),json.load(sys.stdin))))
`,dir,JSON.stringify(item)],{input}))
  const item={id:'page-test',name:'示例标题',status:'已交付',page:{hash:require('crypto').createHash('sha256').update('<title>Example study</title><h1>Example</h1>').digest('hex')}}
  const calls=[]
  await page.exposeFunction('bridge',data=>{
    const b=JSON.parse(data)
    calls.push(b)
    if(b.op==='wxPreview'||b.op==='wxSend')return {account:'mock',accountKey:'mock',text:'测试正文',status:b.op==='wxSend'?'已存草稿':'未提交',locked:b.op==='wxSend',linked:b.linked}
    return call(data)
  })
  await page.setContent('<dialog id="dialog"></dialog>')
  const src=fs.readFileSync('desktop/library.js','utf8')
  await page.addScriptTag({content:`const $=id=>document.getElementById(id),esc=x=>x,needSafe=f=>f,api=(action,b)=>bridge(JSON.stringify(b)),modal=(t,html)=>{$('dialog').innerHTML=html;$('dialog').showModal()};`+src.slice(src.indexOf('async function manageSite'))})
  await page.evaluate(x=>manageSite(x),item)
  assert(!fs.existsSync(dir+'/public/index.html'))
  await page.click('#sendSite')
  await page.waitForSelector('#unpublish')
  const url=await page.inputValue('#siteURL')
  const reader=await browser.newPage()
  await reader.goto('file://'+dir+'/public/index.html')
  await reader.click('a')
  assert.equal(await reader.frameLocator('iframe').locator('h1').innerText(),'Example')
  assert.equal(await page.inputValue('#siteTitle'),'Example study')
  assert(await page.locator('#siteTitle').evaluate(el=>el.readOnly))
  assert.equal(await reader.title(),'Example study')
  await page.click('#sendSite')
  assert.equal(await page.inputValue('#siteURL'),url)
  assert(fs.readFileSync(dir+'/public/index.html','utf8').includes('Example study'))
  await page.click('#unpublish');await page.click('#unpublish')
  await page.waitForSelector('#unpublish',{state:'detached'})
  assert(!fs.existsSync(dir+'/public/'+url.split('/').pop()))
  await page.check('#wxChoice')
  await page.click('#sendSite')
  await page.waitForFunction(()=>document.querySelector('#channelResult').textContent.includes('已存草稿'))
  assert.deepEqual(calls.slice(-3).map(x=>x.op),['wxPreview','publish','wxSend'])
  assert.equal(calls.at(-1).linked,true)
  assert.equal(calls.at(-1).formal,false)
  await page.click('#sendSite')
  await page.waitForFunction(()=>!document.querySelector('#sendSite').disabled)
  assert.deepEqual(calls.slice(-2).map(x=>x.op),['wxSend','wxSend'])
  await page.uncheck('#webChoice')
  await page.check('#formal')
  page.once('dialog',d=>d.accept())
  await page.click('#sendSite')
  await page.waitForFunction(()=>!document.querySelector('#sendSite').disabled)
  assert.equal(calls.at(-1).formal,true)
  console.log('PASS publish, read, update with stable URL, withdraw')
 }finally{await browser.close();fs.rmSync(dir,{recursive:true,force:true})}
})()
