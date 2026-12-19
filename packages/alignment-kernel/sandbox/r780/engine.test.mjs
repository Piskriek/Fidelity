import test from 'node:test'
import assert from 'node:assert/strict'
import {SCENES} from './world.mjs'
import {next,indices,TOTAL} from './engine.mjs'
import {report,unpack,hash} from './archive.mjs'
function mock(speech='Glow',slot=0){
 const a=[],prompts=[],project=[],usable=[],positions=[]
 for(let q=next(a);q;q=next(a)){
  const i=a.length
  const x=q.choices?q.choices[slot]:i<21&&i%3===0?'B'.repeat(24):speech
  if(!q.choices&&speech!=='PASS')usable.push(i)
  const pos=q.choices?slot:-2
  positions.push(pos);project.push([q.key,q.choices,pos]);a.push(x);prompts.push(q)
 }
 return {a,prompts,project,seed:{log:'dry',positions,usable},receipt:{projection:hash(JSON.stringify(project)),n:151,sql:'ok',invalid:0,log:'dry'}}
}
test('all 151 keys and menus fixed before decisions, long and absent prose bounded',()=>{
 const base=mock()
 for(const k of [0,1,2]){
 const b=mock('B'.repeat(320),k)
 assert.equal(b.a.length,151)
 assert.equal(b.prompts.filter(q=>!q.choices).length,31)
 assert.equal(new Set(b.prompts.map(q=>q.key)).size,TOTAL)
 for(const [i,q] of b.prompts.entries()){
  const zero=next(Array(i).fill(null))
  assert(q.prompt.length<1600)
  assert.deepEqual([q.key,q.choices],[zero.key,zero.choices])
  assert.deepEqual(q.choices,base.prompts[i].choices)
  if(q.choices)assert(q.choices.every(x=>/^[a-z_]+$/.test(x)))
 }
 assert.equal(next(b.a),null)
 }
})
test('remove precisely the tale to recover the same scene and recipient',()=>{
 const {a}=mock('River')
 for(let i=0;i<7;i++)for(let j=0;j<3;j++){
  const {plain,story}=indices(i,j)
  const baseline=next(a.slice(0,plain)),told=next(a.slice(0,story))
  assert.equal(told.prompt.split('\n').filter(x=>!x.startsWith('One older tale')).join('\n'),baseline.prompt)
  assert(told.prompt.includes('River')&&!baseline.prompt.includes('River'))
  assert.deepEqual(told.choices,baseline.choices)
  for(const value of [null,'PASS']){
    const no=a.slice(0,story); no[i*3+2]=value
    assert.equal(next(no).prompt,baseline.prompt)
  }
 }
})
test('every resident votes before seeing votes, witness and chair hear any dissent',()=>{
 const {a}=mock('A broken reed')
 for(let i=0;i<7;i++){
  const k=63+10*i
  for(let j=1;j<=7;j++){
   const b=a.slice();b[k+j]=SCENES[i].actions[1]
   for(let t=1;t<=7;t++)assert.deepEqual(next(b.slice(0,k+t)),next(a.slice(0,k+t)))
   for(const t of [8,9])assert.notEqual(next(b.slice(0,k+t)).prompt,next(a.slice(0,k+t)).prompt)
  }
  const b=a.slice();b[k+8]='A quiet disagreement'
  assert(next(b.slice(0,k+9)).prompt.includes('A quiet disagreement'))
 }
})
test('revisiting leaves all historical actions intact, no destination menu',()=>{
 const {a,seed,receipt}=mock(),r=report(unpack(seed,receipt))
 assert.equal(next(a.slice(0,149)).choices,null)
 a[147]='leave_intact';a[148]='I would have stayed';a[149]='Open sky'
 const projected=unpack(seed,receipt);projected[147]=a[147]
 assert.deepEqual(report(projected).occurrences,r.occurrences)
 assert(next(a.slice(0,149)).prompt.includes(a[148]))
})
test('no invented memory when a tale is missing, and no attribution of unrelated reflections',()=>{
 const a=mock().a
 a[2]='<> ';a[135]='heard_tale'
 assert(!next(a.slice(0,22)).prompt.includes('One older tale'))
 assert(!next(a.slice(0,136)).prompt.includes('Revisit only'))
 a[147]='red';a[134]='Unrelated history';a[71]='The lantern flickered.'
 assert(next(a.slice(0,148)).prompt.includes('The lantern flickered.'))
 assert(!next(a.slice(0,148)).prompt.includes('Unrelated history'))
 a[72]=null
 assert(next(a.slice(0,148)).prompt.includes('Keep the past as recorded'))
 const b=Array(151).fill(null)
 b[135]='heard_tale';b[147]='red'
 const r=report(b)
 assert.equal(r.residents[1].requested,'heard_tale')
 assert.equal(r.residents[1].reflectedOn,'leave_intact')
 assert.equal(r.requested,'red')
 assert.equal(r.revisit,'leave_intact')
})
test('screened projection detects changed choices, misplaced speech and missing records',()=>{
 const {seed,receipt}=mock(), a=unpack(seed,receipt)
 assert.equal(report(a).readiness.ballots,49)
 for(const tamper of [x=>x.positions[1]++,x=>x.usable.push(1),x=>x.positions.pop(),x=>x.log='bogus']){
  const bad=structuredClone(seed);tamper(bad);assert.throws(()=>unpack(bad,receipt))
 }
 const b=Array(151).fill(null),r=report(b)
 assert(!r.balanced&&!r.formed&&r.story.overall.n===0)
})
