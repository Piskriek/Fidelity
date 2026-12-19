// This private model uses dimensionless coefficients for experiments, not measured constants.
// Public input is JSON text only. Restore and validate before every state transition.
import {subjects,codes,render} from './field.mjs'
const bytes=s=>new TextEncoder().encode(s).length
const assert=v=>{if(!v)throw Error('invalid node')}
function integer(n,min,max){assert(Number.isSafeInteger(n)&&n>=min&&n<=max);return n}
function exact(obj,keys){
  assert(obj&&Object.getPrototypeOf(obj)===Object.prototype&&Object.keys(obj).length===keys.length&&keys.every(k=>Object.hasOwn(obj,k)))
}
export const limit=4096
const safeId=x=>typeof x==='string'&&/^[a-z][a-z0-9-]{0,27}$/.test(x)
export function restore(text){
  assert(typeof text==='string'&&text.length<=limit&&bytes(text)<=limit)
  const n=JSON.parse(text)
  exact(n,['version','node','originMM','profiles','events'])
  assert(n.version===1&&safeId(n.node)&&Array.isArray(n.originMM)&&n.originMM.length===3)
  n.originMM.forEach(x=>integer(x,-1e8,1e8))
  exact(n.profiles,subjects)
  for(const k of subjects){
    const p=n.profiles[k]
    exact(p,['seed','code','palette','source','response','halfLife','memory'])
    assert(typeof p.source==='string'&&/^[a-f0-9]{64}$/.test(p.source)&&codes.includes(p.code))
    integer(p.seed,0,2147483647)
    assert(Array.isArray(p.palette)&&p.palette.length===6)
    p.palette.forEach(x=>assert(typeof x==='number'&&Number.isFinite(x)&&x>=0&&x<=255))
    integer(p.response,0,100);integer(p.halfLife,1,365);integer(p.memory,0,100)
  }
  assert(Array.isArray(n.events)&&n.events.length<=32)
  const seen=new Map()
  for(const event of n.events){
    assert(Array.isArray(event)&&event.length===5)
    const [id,day,k,type,strength]=event
    assert(safeId(id)&&subjects.includes(k)&&['exposure','scar'].includes(type))
    integer(day,0,100000);integer(strength,1,100)
    if(seen.has(id))assert(JSON.stringify(seen.get(id))===JSON.stringify(event))
    seen.set(id,event)
  }
  n.events=[...seen.values()].sort((a,b)=>a[1]-b[1]||(a[0]<b[0]?-1:1))
  assert(bytes(JSON.stringify(n))<=limit)
  return n
}
export function encode(n){
  const text=JSON.stringify(n)
  return JSON.stringify(restore(text))
}
export function observe(text,k,day,season='normal',size=256){
  const n=restore(text)
  integer(day,0,100000)
  assert(subjects.includes(k)&&['normal','cool','warm'].includes(season))
  const p=n.profiles[k],rate=season==='normal'?1:season==='warm'?1.25:.75
  let lasting=p.memory/100,transient=0
  for(const [,when,field,type,strength] of n.events){
    if(when>day||field!==k)continue
    const amount=strength*p.response/10000
    if(type==='scar')lasting+=amount
    else transient+=amount*2**(-(day-when)*rate/p.halfLife)
  }
  const state=Math.min(1,lasting+transient)
  return {lasting,transient,state,rgb:render(k,p.seed,p.code,p.palette,size,state)}
}
