import test from 'node:test'
import assert from 'node:assert/strict'
import {subjects,codes,measure,render,rmse} from './field.mjs'
import {restore,encode,observe,limit} from './memory.mjs'
import {demo,record,replay} from './replay.mjs'
import {evaluate} from './transfer.mjs'

test('reject a compact receipt that would grow past the cap on replay',()=>{
  const x=restore(demo())
  x.node='n'.repeat(28)
  for(const v of Object.values(x.profiles))Object.assign(v,{palette:Array(6).fill(1.2345678901234567e-6),seed:2147483647,response:100,halfLife:365,memory:100})
  x.originMM=Array(3).fill(-1e8)
  x.events=Array.from({length:32},(_,i)=>['e'+String(i).padStart(27,'0'),100000,'leaves','exposure',100])
  const wire=JSON.stringify(x).replaceAll('0.0000012345678901234567','1.2345678901234567e-6')
  assert.ok(wire.length<=limit && JSON.stringify(x).length>limit)
  assert.throws(()=>restore(wire))
  assert.throws(()=>codes.push('119'))
})
test('a practice plan cannot substitute a model choice',()=>{
  const q=record.picks.grass,p=record.practice.grass
  assert.throws(()=>evaluate('grass',{...p,feedback:q.alone},{},q,{}),/unexpected selection data/)
})

test('one seed and recipe for each subject survive a compact round trip',()=>{
  const text=demo()
  assert.ok(Buffer.byteLength(text)<limit)
  assert.equal(encode(restore(text)),text)
  for(const k of subjects){
    const a=record.practice[k]
    const pixels=render(k,a.seed,a.numeric,a.palette)
    assert.deepEqual(observe(text,k,0).rgb,pixels)
    assert.ok(measure(pixels).palette[3]>0)
  }
})
test('history is ordered by day and identity. Equal repeats merge, conflicts fail',()=>{
  const n=restore(demo())
  n.events.reverse()
  n.events.push([...n.events[1]])
  assert.equal(encode(n),demo())
  n.events[2][4]++
  assert.throws(()=>encode(n))
})
test('short memory decays, long memory persists and future events stay isolated',()=>{
  const text=demo(),s=(k,d,season)=>observe(text,k,d,season,128).state
  assert.equal(s('grass',0),0)
  assert.equal(s('grass',1),.6)
  assert.equal(s('grass',3),.3)
  assert.ok(s('grass',5,'cool')>s('grass',5,'warm'))
  assert.equal(s('bark',2),0)
  assert.equal(s('bark',365),.2)
  assert.equal(s('water',365),0)
})
test('observer resolution neither writes state nor changes exposure',()=>{
  const text=demo()
  for(const size of [128,256,512]){
    const {rgb,state}=observe(text,'grass',1,'normal',size)
    assert.equal(rgb.length,size*size*3)
    assert.equal(state,.6)
  }
  assert.equal(text,demo())
})
test('reject unbounded and unexpected data',()=>{
  for(const change of [x=>x.extra=1,x=>x.events.push(['skip',2,'outside','scar',8]),
    x=>x.events.push(['skip',1,'grass','scar',101]),x=>x.profiles.grass.halfLife=0,
    x=>x.profiles.soil.source='?',x=>x.profiles.water.code='999',x=>x.profiles.light.seed=2**32,
    x=>x.events=Array(33).fill(x.events[0]),x=>x.originMM=[0,0,0,0],x=>delete x.profiles.grass]){
    const obj=restore(demo());change(obj);assert.throws(()=>encode(obj))
  }
  assert.throws(()=>restore(' '.repeat(limit)+demo()))
  assert.throws(()=>restore(demo().replace('{','{"__proto__":{},')))
  assert.throws(()=>observe(demo(),'grass',0,'cool',2048))
  assert.throws(()=>observe(demo(),'grass',-1))
  assert.throws(()=>rmse([NaN],[1]))
})
test('a directional match can hide wrong stripe widths. Reserve lag three',()=>{
  const stripes=bits=>measure(Uint8Array.from({length:256*256*3},(_,i)=>255*Number(bits[Math.floor(i/3)%8])))
  const a=stripes('00110011'),b=stripes('00010111')
  assert.deepEqual(a.palette,b.palette)
  assert.ok(rmse(a.d,b.d)<1e-10)
  assert.ok(rmse(a.extra,b.extra)>1)
})
test('six fitted tables and reserved outcomes reproduce the frozen report',async()=>{
  assert.equal(new Set(codes).size,64)
  const {rows}=await replay()
  assert.deepEqual(subjects.filter(k=>rows[k].feedback.primary<rows[k].alone.primary),['leaves'])
})
