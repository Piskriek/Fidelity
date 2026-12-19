import test from 'node:test'
import assert from 'node:assert/strict'
import {revisit} from './revisit.mjs'
import {json} from './audit.mjs'
test('keep factual and hypothetical contexts separate, leave originals untouched',()=>{
 const r=json('results.json'), original=structuredClone(r)
 const {reviews,records,promotion}=revisit(r)
 assert.deepEqual(r,original)
 assert.equal(promotion,'none')
 assert.equal(reviews.length,records.filter(x=>x.status!=='missing'&&x.status!=='unchanged').length)
 for(const {recorded:a,hypothetical:b} of reviews){
   assert.deepEqual(b.world,{...a.world,drift:-a.world.drift})
   assert.equal(b.alternatives.length,9)
   assert.equal(b.alternatives.filter(x=>x.holed).length,1)
 }
 const damaged=structuredClone(r)
 damaged.events[6].cm[0]+=1
 assert.throws(()=>revisit(damaged))
})
