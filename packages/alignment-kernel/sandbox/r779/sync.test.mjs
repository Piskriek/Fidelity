import test from 'node:test'
import assert from 'node:assert/strict'
import {synchronize} from './sync.mjs'
import {json} from './audit.mjs'

test('same actor and factual evidence across sources, no promotion or invented sensation',()=>{
 const r=json('results.json'), sync=synchronize(r)
 assert.equal(sync.length,44)
 assert.equal(new Set(sync.map(x=>x.key)).size,44)
 for(const s of sync){
  const a=s.available
  assert.equal(s.actor,a.history.reference.split('#')[1])
  assert.equal(a.history.shownInPrompt,s.role==='owner')
  assert.equal(s.promotion,'none')
  assert.ok(s.unavailable.includes('subjective experience'))
  if(s.role==='partner'){assert.equal(a.ownerRule,null);assert.ok(a.incomingAdvice)}
  for(const v of a.compare){
    const e=r.events[Math.floor(v.index/13)]
    assert.equal(e.kase,s.key.split('/')[0])
    assert.equal(v.outcome.cm,e.cm[v.index%13])
  }
 }
 assert.equal(sync.filter(x=>x.hypotheticalOnly.rankingReversed).length,11)
 const tampered=structuredClone(r)
 tampered.events[0].partner=tampered.events[1].partner
 assert.throws(()=>synchronize(tampered))
})
