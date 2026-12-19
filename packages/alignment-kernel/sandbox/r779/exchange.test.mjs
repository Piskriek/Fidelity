import test from 'node:test'
import assert from 'node:assert/strict'
import {offer,receive} from './exchange.mjs'
import {CASES,summary} from './engine.mjs'
import {ACTIONS} from './world.mjs'
import {replay} from './judge.mjs'
import {evaluate,checkInputs} from './audit.mjs'

test('all 216 suggestions independently rescored against the intended game and green',()=>{
 for(const {ci,w} of CASES)for(const green of ['away','back'])for(const shot of ACTIONS){
  const p=receive(offer(ci,green,shot)), r=replay(shot,w[green])
  assert.deepEqual([p.id,p.green,p.action,p.cm,p.holed,p.source],[ci,green,shot,r.cm,r.holed,'unverified'])
 }
})
test('refuse forged results, new properties, duplicates, invalid IDs, invalid actions and long payloads',()=>{
 const x=offer(0,'away','mid_soft')
 for(const t of [null,'',x+' ',x.repeat(4),x.replace('0','0,"cm":0'),x.replace('0','0,"id":0'),
  x.replace('0','12'),x.replace('0','-1'),x.replace('0','1.5'),x.replace('0','"0"'),
  x.replace('away','other'),x.replace('mid_soft','run'),x.replace('0','0,"__proto__":{}')])
    assert.throws(()=>receive(t))
})
test('count overlapping winners and rankings before testing',()=>{
 const c=checkInputs()
 assert.equal(c.filter(x=>x.sameWinner).length,12)
 assert.equal(c.reduce((s,x)=>s+x.rankings,0),402)
})
test('exclude all incomplete return chains even with both endpoint answers',()=>{
 const a=Array(156).fill('mid_soft')
 for(const i of [2,16,30,49])a[i]=null
 const v=evaluate(a)
 assert.equal(v.pairs.BACK_IMPORT_BACK_NONE.paired,8)
 assert.equal(v.flow.missing,4)
})
test('no shot is not a hole, including sparse inputs',()=>{
 for(const a of [Array(156),Array(156).fill(null)]){
  const s=summary(a)
  assert.equal(s.invalid,156)
  for(const x of [...Object.values(s.turns),...Object.values(s.advice.arms)]){
   assert.deepEqual([x.played,x.meanMissCm],[0,null])
  }
 }
})
