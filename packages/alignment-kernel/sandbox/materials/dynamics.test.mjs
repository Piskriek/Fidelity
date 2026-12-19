import test from 'node:test'
import assert from 'node:assert/strict'
import {demo} from './replay.mjs'
import {observe,restore,limit} from './memory.mjs'
import {withWeather,weather} from './dynamics.mjs'
const text=withWeather(demo()),idle={wind:0,frequency:0,seconds:0,wet:0,light:1,temperature:20,season:'normal'}
const sim=(p={},src=text)=>weather(src,3,{...idle,...p},128)
test('normalised size limit includes the whole weather envelope',()=>{
  const x=restore(demo())
  x.node='n'.repeat(28)
  for(const v of Object.values(x.profiles))Object.assign(v,{palette:Array(6).fill(1.2345678901234567e-6),seed:2147483647,response:100,halfLife:365,memory:100})
  x.originMM=Array(3).fill(-1e8)
  x.events=Array.from({length:32},(_,i)=>['e'+String(i).padStart(25,'0'),100000,'leaves','exposure',100])
  const wire=JSON.stringify({plot:x,blade:{grams:1,drag:0.02,spring:0.8,absorption:0.55}}).replaceAll('0.0000012345678901234567','1.2345678901234567e-6')
  assert.ok(wire.length<=limit && JSON.stringify(x).length<=limit)
  assert.ok(JSON.stringify(JSON.parse(wire)).length>limit)
  assert.throws(()=>sim({},wire),/invalid weather sample/)
  assert.throws(()=>withWeather(JSON.stringify(x)),/invalid weather sample/)
})
test('unforced display is identical, and static deflection equals force over stiffness',()=>{
  assert.deepEqual(sim().rgb,observe(demo(),'grass',3,'normal',128).rgb)
  assert.equal(sim({wind:1.6}).tip,2)
  assert.equal(sim({wind:1.6},text.replace('"spring":0.8','"spring":1.6')).tip,1)
})
test('mass, drag, weather and light affect separate outputs',()=>{
  const p={wind:1,frequency:6},a=sim(p)
  assert.notEqual(a.tip,sim({...p,wet:1}).tip)
  assert.notEqual(a.tip,sim(p,text.replace('"grams":1','"grams":2')).tip)
  assert.ok(sim(p,text.replace('"drag":0.02','"drag":0.2')).amplitude<a.amplitude)
  assert.ok(sim({wet:1}).brightness<sim().brightness)
  assert.notDeepEqual(a.rgb,sim({...p,temperature:10}).rgb)
  assert.ok(sim({light:0}).rgb.every(x=>x===0))
  assert.equal(text,withWeather(demo()))
})
test('bounded inputs and finite response',()=>{
  for(const p of [{wind:NaN},{light:-1},{wet:1.1},{temperature:51},{frequency:Infinity}])assert.throws(()=>sim(p))
  assert.throws(()=>sim({},text.replace('"spring":0.8','"spring":0')))
})
