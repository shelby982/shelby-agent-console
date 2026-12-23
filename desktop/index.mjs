import {execFile} from 'node:child_process'
import {fileURLToPath} from 'node:url'
import {homedir} from 'node:os'
import {existsSync,readFileSync} from 'node:fs'
import * as tools from '../dsh-plugin/index.mjs'

export const inject = ['connection', ...tools.inject]
const root = fileURLToPath(new URL('../', import.meta.url))
const script = fileURLToPath(new URL('./bridge.py', import.meta.url))
const python = process.env.AGENTCTL_PYTHON || readFileSync(new URL('./python-path',import.meta.url),'utf8').trim() ||
  ['/Library/Frameworks/Python.framework/Versions/3.13/bin/python3','/opt/homebrew/bin/python3'].find(p=>existsSync(p)) || 'python3'

export async function dispatch(request) {
  if (request.headers.get('x-poteto-client') !== 'desktop-v1' ||
      request.headers.get('content-type') !== 'application/json')
    return new Response(null,{status:403})
  const data = await request.text()
  if (Buffer.byteLength(data)>524288) return new Response(null,{status:413})
  return new Promise(resolve=>{
    const child=execFile(python,['-I',script],{
      cwd:root,signal:request.signal,maxBuffer:16*1024*1024,
      env:{...process.env,PATH:homedir()+'/bin:'+homedir()+'/.local/bin:/opt/homebrew/bin:/usr/local/bin:'+process.env.PATH+':/Applications/DeepSeek Harness.app/Contents/Resources/runtime/cli/bin:/Applications/ChatGPT.app/Contents/Resources/codex-cli/bin'}
    },(error,out)=>{
      if(error) return resolve(Response.json({error:'本地调度服务未完成，请检查 Python 环境及项目状态。'},{status:500}))
      resolve(new Response(out,{headers:{'content-type':'application/json','cache-control':'no-store'}}))
    })
    child.stdin.on('error',()=>{})
    child.stdin.end(data)
  })
}

export function apply(ctx) {
  tools.apply(ctx)
  ctx.effect(()=>ctx.connection.fetch.register({
    path:'/api/poteto.agentctl',methods:['POST'],requestBody:'buffered',fetch:dispatch
  }),'poteto desktop queue')
}
