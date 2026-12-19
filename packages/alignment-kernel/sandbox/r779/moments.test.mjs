import {moments} from './moments.mjs'
import {evaluate} from './audit.mjs'
import test from 'node:test'
import assert from 'node:assert/strict'
test('preserve negative outcomes, own other condition, return provenance and broken links',()=>{
 const a=Array(156).fill('mid_soft')
 a[2]='right_soft'
 a[6*13+1]='left_firm'
 a[13+3]=null
 const m=moments(evaluate(a))
 assert.equal(m.promotion,'none')
 assert.equal(m.records.length,84)
 const get=k=>m.records.find(x=>x.key===k)
 const f=get('c00/rehearse'), g=get('c06/rehearse')
 assert.equal(f.status,'new-hole')
 assert.equal(g.status,'lost-hole')
 assert.equal(f.sameActorOtherCondition,g.key)
 assert.equal(f.counterexample,g.key)
 assert.equal(g.counterexample,f.key)
 assert.equal(get('c01/return').status,'missing')
 assert.equal(get('c01/return').gainCm,null)
 assert.equal(get('c00/return').status,'unchanged')
 assert.ok(get('c00/return').source)
})
