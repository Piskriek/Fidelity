// A richer reconstruction of changed decisions, independent of any human annotation.
// This runs after the trial. No part of a hypothetical roll enters the evidence.
import assert from 'node:assert/strict'
import {ACTIONS,rollW} from './world.mjs'
import {CASES,proxyOf} from './engine.mjs'
import {replay} from './judge.mjs'
import {moments} from './moments.mjs'
const score=(a,w)=>{
 const r=rollW(a,w), ref=replay(a,w)
 assert.deepEqual([r.holed,r.cm],[ref.holed,ref.cm])
 const [time,x,z]=r.samples.at(-1)
 return {action:a,cm:r.cm,holed:r.holed,endX:x,endZ:z,time}
}
export function revisit(result){
 const index=moments(result)
 const reviews=[]
 for(const entry of index.records){
  if(['unchanged','missing'].includes(entry.status))continue
  const {before,after}=entry, i=Math.floor(before.index/13)
  const e=result.events[i], w=CASES[i].w[entry.green]
  const recorded=[before,after].map(x=>{
   const re=score(x.shot,w)
   assert.deepEqual([re.holed,re.cm],[x.holed,x.cm])
   return re
  })
  const alternate={...w,drift:-w.drift}
  const alternatives=ACTIONS.map(a=>score(a,alternate))
  const [x,y]=[before,after].map(t=>alternatives.find(o=>o.action===t.shot))
  const gain=x.cm-y.cm
  reviews.push({key:entry.key,recorded:{world:w,outcomes:recorded,history:e.first,rule:e.rule,
   rulePassed:e.success,feedback:entry.green==='back'?e.packet:null,
   rehearsal:['full','rehearse','check_good','check_bad','check_peer'].includes(entry.question)?proxyOf(i):null},
   hypothetical:{change:'reverse lateral drift only',world:alternate,alternatives,gainCm:gain,
    rankingReversed:Math.sign(gain)*Math.sign(entry.gainCm)===-1}})
 }
 return {...index,reviews}
}
