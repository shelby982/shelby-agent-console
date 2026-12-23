// Build a reverse graph from syntax only. Never evaluate project modules.
const vm=require('node:vm'), path=require('node:path').posix
const {files,changed}=JSON.parse(require('node:fs').readFileSync(0,'utf8'))
const modules=new Map(), reverse=new Map()
function resolve(name,ref){
  if(!name.startsWith('.'))return null
  return path.normalize(path.join(path.dirname(ref),name))
}
async function check(){
  for(const [id,text] of Object.entries(files)){
    const m=new vm.SourceTextModule(text,{identifier:id})
    modules.set(id,m)
    for(const spec of m.dependencySpecifiers){
      const target=resolve(spec,id)
      if(target){
        if(!reverse.has(target))reverse.set(target,[])
        reverse.get(target).push(id)
      }
    }
  }
  const affected=new Set(changed)
  for(const id of affected)for(const consumer of reverse.get(id)||[])affected.add(consumer)
  for(const id of affected){
    const m=modules.get(id)
    if(!m)throw Error('检查范围缺失 '+id)
    if(m.status==='unlinked')await m.link((spec,ref)=>{
      if(spec.startsWith('node:')&&require('node:module').isBuiltin(spec)){
        return new vm.SyntheticModule([...new Set(['default',...Object.keys(require(spec))])],()=>{})
      }
      const target=resolve(spec,ref.identifier)
      if(!target||!modules.has(target))throw Error(ref.identifier+' 无法静态核验依赖 '+spec)
      return modules.get(target)
    })
  }
}
check().catch(e=>{console.error(e.message);process.exitCode=1})
