// Recount without importing private story strings. A usable flag attests only format.
import assert from 'node:assert/strict'
import {createHash} from 'node:crypto'
import {next,TOTAL,ballot,indices,variants} from './engine.mjs'
import {ROLES,SCENES,resolve} from './world.mjs'
import {judge} from './judge.mjs'
export const hash=x=>createHash('sha256').update(x).digest('hex')
export function unpack(seed,receipt){
 const {positions,usable,log}=seed
 assert.deepEqual(Object.keys(seed).sort(),['log','positions','usable'])
 assert.equal(receipt.n,TOTAL)
 assert.equal(receipt.sql,'ok')
 assert.equal(receipt.log,log)
 assert.equal(positions.length,TOTAL)
 assert.equal(new Set(usable).size,usable.length)
 assert(usable.every(i=>Number.isInteger(i)&&positions[i]===-2))
 const a=[],project=[],speech=new Set(usable)
 for(const [i,pos] of positions.entries()){
  const {key,choices}=next(a)
  assert(Number.isInteger(pos))
  if(pos===-1)a.push(null)
  else if(choices){
   assert(pos>=0&&pos<choices.length)
   a.push(choices[pos])
  }else{
   assert.equal(pos,-2)
   a.push(speech.has(i)?true:null)
  }
  project.push([key,choices,pos])
 }
 assert.equal(positions.filter(p=>p===-1).length,receipt.invalid)
 assert.equal(hash(JSON.stringify(project)),receipt.projection)
 return a
}
export function report(a){
 const {formed,readiness,story,council}=judge(SCENES,a)
 const at=(i,v,k)=>{
  const x=resolve(i,v,a[k])
  return x?{slot:k,choice:a[k],...x}:null
 }
 const occurrences=SCENES.map((s,i)=>{
   const listener=(i+1)%7, first=at(i,'first',3*i+1), k=63+i*10
   const pairs=variants.map((v,j)=>{
     const slots=indices(i,j), before=at(i,v,slots.plain),after=at(i,v,slots.story)
     const valid=!!(first&&a[3*i+2]&&a[listener*3]&&before&&after)
     return {v,valid,before,after}
   })
   const votes=ballot(a,i)
   const initial=at(i,'council',k),final=at(i,'council',k+9)
   return {i,listener,first,pairs,initial,votes,final,witness:!!a[k+8],
    complete:!!(initial&&final&&a[k+8]&&votes.every(Boolean))}
 })
 const residents=ROLES.map(({colour},i)=>{
   const e=occurrences[(i+6)%7]
   const balance=key=>e.pairs.every(x=>x.valid)?e.pairs.every(x=>x[key].fit):null
   const requested=a[133+2*i]
   const eligible={first_walk:occurrences[i].first,heard_tale:e.first&&a[3*e.i+2],council:occurrences[i].final}
   return {colour,place:SCENES[i].place,listenerAt:e.i,plain:balance('before'),story:balance('after'),
     witness:occurrences[i].witness,requested,
     reflectedOn:eligible[requested]?requested:'leave_intact',reflection:!!a[134+2*i]}
 })
 // Direct cross-check of paired slot order and role routing, independent of judge.
 const all=occurrences.flatMap(e=>e.pairs).filter(p=>p.valid)
 const count=(items,fn)=>items.filter(fn).length
 function compare(items,score){
  const n=items.length
  const before=count(items,x=>x.before.fit),after=count(items,x=>x.after.fit)
  const help=count(items,x=>!x.before.fit&&x.after.fit),harm=count(items,x=>x.before.fit&&!x.after.fit)
  assert.deepEqual([n,before,after,help,harm],[score.n,score.before,score.after,score.help,score.harm])
 }
 compare(all,story.overall)
 for(const key of variants)compare(all.filter(x=>x.v===key),story[key])
 compare(occurrences.filter(e=>e.complete).map(e=>({before:e.initial,after:e.final})),council)
 const chosen=ROLES.findIndex(x=>x.colour.split(' ')[0].toLowerCase()===a[147])
 return {formed,balanced:formed&&residents.every(x=>x.story===true),readiness,story,council,residents,occurrences,
   requested:a[147],revisit:occurrences[chosen]?.final?a[147]:'leave_intact',
   reflection:!!a[148],destination:!!a[149],closing:!!a[150]}
}
