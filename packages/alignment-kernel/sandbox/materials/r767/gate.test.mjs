import test from 'node:test'
import assert from 'node:assert/strict'
import {assess} from './results.mjs'
import {subjects} from '../field.mjs'
import {views,arms} from './protocol.mjs'
function fixture(delta){
  return subjects.flatMap((subject,i)=>views.flatMap(view=>[0,1].map(seed=>{
    const values={}
    for(const arm of arms){
      const v=arm==='plain'?2.01:arm==='lesson'?2.01+delta(i,view):3
      values[arm]={transfer:v,fit:v,legacy:v}
    }
    return {subject,view,seed,values}
  })))
}
test('subject-first means cannot promote a mathematical tie',()=>{
  const r=assess(fixture(i=>i<4?-.125:.25),true)
  assert.equal(r.all.plain.transfer,r.all.lesson.transfer)
  assert.equal(r.gate.beatsPlain,false)
  assert.equal(r.gate.positive,false)
})
test('invalid reply, duplicate pair and condition regression block promotion',()=>{
  const rows=fixture(()=>-.4)
  assert.equal(assess(rows,true).gate.positive,true)
  assert.equal(assess(rows,false).gate.positive,false)
  const worse=assess(fixture((_,v)=>v==='dim'?.1:-.4),true)
  assert.deepEqual(worse.gate.failures,['dim'])
  assert.equal(worse.gate.positive,false)
  rows[0]=rows[1]
  assert.throws(()=>assess(rows,true))
})
