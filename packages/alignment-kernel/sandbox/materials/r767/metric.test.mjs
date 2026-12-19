import assert from 'node:assert/strict'
import test from 'node:test'
import {measure,rmse} from '../field.mjs'
import {measureV2} from './metric.mjs'
import {condition,validate} from './protocol.mjs'

const pair=['10000110','11000100']
const square=f=>Uint8Array.from({length:256*256*3},(_,i)=>f(Math.floor(i/3)%256,Math.floor(i/768)))
function stripes(bits,y=false){
  return measureV2(square((col,row)=>Number(bits[(y?row:col)%8])*255))
}
test('Claude counterexample separates in either axis without wrap',()=>{
  for(const y of [true,false]){
    const [a,b]=pair.map(bits=>stripes(bits,y))
    for(const key of ['palette','d','extra'])assert.equal(rmse(a[key],b[key]),0)
    for(const [sample,n] of [[a,128],[b,190]]){
      assert.ok(Math.abs(sample.v2[y?7:6]-n*255/254)<1e-9)
      assert.equal(sample.v2[y?6:7],0)
      assert.equal(rmse(sample.v2,sample.v2),0)
    }
    assert.ok(rmse(a.v2,b.v2)>1)
  }
})
test('enumerate all unordered pairs, including ties left by the new score',()=>{
  const buckets=[new Map(),new Map(),new Map(),new Map(),new Map()]
  for(let i=0;i<256;i++){
    const m=stripes(i.toString(2).padStart(8,'0'))
    for(const [j,f] of [m.d,m.v2.slice(0,8),m.v2,m.d.concat(m.extra),m.v2.concat(m.extra)].entries()){
      const key=[...m.palette,...f].map(v=>v.toFixed(8)).join(',')
      buckets[j].set(key,(buckets[j].get(key)||0)+1)
    }
  }
  const pairs=buckets.map(b=>[...b.values()].reduce((sum,n)=>sum+n*(n-1)/2,0))
  console.log('ties old/lag2 only/new, old+check/new+check',pairs)
  assert.deepEqual(pairs,[1391,347,287,375,171])
})
test('same joint rotation preserves distance, not necessarily the vector',()=>{
  const a=square((x,y)=>(37*x+y*y+x*y)%251),b=square((x,y)=>y)
  const dist=view=>rmse(condition(a,view).v2,condition(b,view).v2)
  assert.deepEqual(measure(a).d,measureV2(a).v2.slice(0,6))
  assert.ok(Math.abs(dist('turn')-dist('base'))<1e-8)
  assert.ok(rmse(measureV2(a).v2,measureV2(a.slice().reverse()).v2)<1e-8)
  assert.ok(rmse(measureV2(b).v2,condition(b,'turn').v2)>1)
})
test('constant, edge and direction checks',()=>{
  const blank=square(()=>0)
  assert.deepEqual(measureV2(blank).v2,Array(18).fill(0))
  const edge=square((x,y)=>x===0&&y===0?255:0)
  for(const [i,h] of [2,4,16].entries()){
    const [x,y,d,anti]=measureV2(edge).v2.slice(6+4*i)
    assert.ok(Math.abs(x-255/(256*(256-h)))<1e-9)
    assert.equal(x,y)
    assert.ok(Math.abs(d-255/(256-h)**2)<1e-9)
    assert.equal(anti,0)
  }
  assert.throws(()=>measureV2(new Uint8Array(6)))
  assert.throws(()=>measureV2(new Float64Array(196608)))
  assert.throws(()=>condition(blank,'other'))
  validate()
})
