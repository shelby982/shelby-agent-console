// Only in the embedded preview. Store a rolling checkpoint and ordered simulation inputs.
const tape = []
let seed = crypto.getRandomValues(new Uint32Array(1))[0]
function randomFood() {
  seed = (Math.imul(1664525,seed)+1013904223)>>>0
  return seed/4294967296
}
function record(code,repeat=false) {
  const time=Date.now()
  const meta=checkpoint(game)
  tape.push({time,code,repeat,before:structuredClone({game,meta,seed})})
  while(tape.length>500||tape[0].time<time-30000)tape.shift()
}
function scene(now) {
  const rows=tape.filter(e=>now-e.time<=30000)
  return {start:rows[0]?.before,inputs:rows.map(({before,...e})=>e)}
}
window.replayScene=({start,inputs})=>{
  cancelTick()
  if(!start)throw Error('缺少游戏快照')
  Object.assign(game,start.game)
  seed=start.seed
  restoreMeta(game,start.meta)
  for(const e of inputs){
    if(e.code==='tick') {
      if(canAdvance())step(game)
    }else{
      const key=e.code==='Space'?' ':e.code.startsWith('Key')?e.code.slice(3).toLowerCase():e.code
      document.dispatchEvent(new KeyboardEvent('keydown',{code:e.code,key,repeat:e.repeat,bubbles:true,cancelable:true}))
    }
    cancelTick()
  }
  render()
  return getState()
}
