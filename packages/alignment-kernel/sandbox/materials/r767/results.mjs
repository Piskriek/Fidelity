import assert from 'node:assert/strict'
import fs from 'node:fs'
import {join,resolve} from 'node:path'
import {pathToFileURL} from 'node:url'
import {sum,save} from '../practice.mjs'
import {subjects,codes} from '../field.mjs'
import {checkDonors} from './donors.mjs'
import {names,views,arms,windows,validate,build,score} from './protocol.mjs'
const read=name=>JSON.parse(fs.readFileSync(new URL(name,import.meta.url)))
const pin=read('commitment.json')
const roundtrip=x=>sum(JSON.stringify(x)+'\n')
const revisions=['plain','lesson','decoy']
function validateSeal(r){
  assert.equal(r.count,192)
  assert.equal(r.model,'qwen3.5:9b')
  assert.equal(r.digest,read('../observations.json').digest)
  assert.equal(r.sql,'ok')
  for(const key of ['blind','log'])assert.match(r[key],/^[a-f0-9]{64}$/)
  assert.equal(r.sites,pin.sites)
  assert.equal(r.picks.length,48)
  assert.equal(r.first.length,48)
  for(const k of ['first',...revisions]){
    assert.ok(Number.isInteger(r.valid[k])&&r.valid[k]>=0&&r.valid[k]<=48)
  }
  assert.equal(r.valid.first,48,'report incomplete first proposals')
  for(const [i,row] of r.picks.entries()){
    assert.deepEqual(Object.keys(row).sort(),[...revisions].sort())
    for(const code of [...Object.values(row),r.first[i]])assert.ok(codes.includes(code))
  }
}
const mean=(rows,arm,field)=>rows.reduce((sum,row)=>sum+row.values[arm][field],0)/rows.length
function compare(rows){
  const stats={}
  for(const arm of arms)stats[arm]=Object.fromEntries(['fit','transfer','legacy'].map(f=>[f,mean(rows,arm,f)]))
  return stats
}
export function assess(rows,complete){
  assert.equal(rows.length,48)
  const keys=new Set(rows.map(r=>r.subject+'-'+r.view+'-'+r.seed))
  for(const key of names)for(const seed of [0,1])assert.ok(keys.has(key+'-'+seed))
  const bySubject=Object.fromEntries(subjects.map(k=>[k,compare(rows.filter(r=>r.subject===k))]))
  const byView=Object.fromEntries(views.map(v=>[v,compare(rows.filter(r=>r.view===v))]))
  const bySeed=[0,1].map(i=>compare(rows.filter(r=>r.seed===i)))
  const all=compare(Object.values(bySubject).map(values=>({values})))
  const lower=(a,b)=>a.transfer<b.transfer-1e-12
  const wins=Object.values(bySubject).filter(r=>lower(r.lesson,r.plain)).length
  const failures=views.filter(v=>lower(byView[v].plain,byView[v].lesson))
  const beatsPlain=lower(all.lesson,all.plain)
  const beatsDecoy=lower(all.lesson,all.decoy)
  const positive=complete&&wins>=4&&failures.length===0&&beatsPlain&&beatsDecoy
  const pairs=rows.map(({values:v})=>lower(v.lesson,v.plain)?-1:lower(v.plain,v.lesson)?1:0)
  return {all,bySubject,byView,bySeed,gate:{positive,complete,wins,failures,beatsPlain,beatsDecoy},
    paired:{better:pairs.filter(x=>x<0).length,tied:pairs.filter(x=>x===0).length,worse:pairs.filter(x=>x>0).length}}
}
export function calculate({practice,held,receipt},sites){
  validate()
  validateSeal(receipt)
  assert.equal(roundtrip(practice),pin['practice.json'])
  sites??=build(practice)
  assert.equal(roundtrip(sites),pin.sites)
  checkDonors(sites)
  const rows=receipt.picks.map((entry,i)=>{
    const key=names[i>>1], [subject,view]=key.split('-')
    assert.deepEqual(held[key].v2.slice(0,6),held[key].d)
    const values=score(sites[key],{...entry,first:receipt.first[i]},held[key])
    for(const arm of revisions)assert.ok(values[arm].fit<=values.first.fit+1e-10)
    return {subject,view,seed:i%2,values}
  })
  return {...assess(rows,Object.values(receipt.valid).every(n=>n===48)),rows}
}
export async function unseal(dir){
  const at=file=>JSON.parse(fs.readFileSync(join(dir,file+'.json')))
  const receipt=at('summary'),practice=at('practice'),sites=at('sites')
  validateSeal(receipt)
  assert.equal(roundtrip(sites),pin.sites)
  assert.equal(roundtrip(practice),pin['practice.json'])
  const held=await windows(dir,1)
  const pack={practice,held,receipt}
  const results=calculate(pack,sites)
  save(dir,'evidence.json',pack)
  save(dir,'results.json',results)
  return results
}
export async function replay(originals){
  const evidence=read('evidence.json')
  assert.equal(roundtrip(evidence),read('verified.json').evidence)
  if(originals){
    assert.deepEqual(await windows(originals,0),evidence.practice)
    assert.deepEqual(await windows(originals,1),evidence.held)
  }
  const results=calculate(evidence)
  assert.equal(roundtrip(results),read('verified.json').results)
  return results
}
if(process.argv[1]&&import.meta.url===pathToFileURL(resolve(process.argv[1])).href){
  const r=await replay(process.argv[2])
  console.table(r.all)
  console.table(Object.fromEntries([...Object.entries(r.bySubject),...Object.entries(r.byView)].map(([k,g])=>[k,Object.fromEntries(revisions.map(a=>[a,g[a].transfer]))])))
  console.log(r.gate,r.paired)
  const {first,picks,changed,valid}=read('evidence.json').receipt
  for(const a of revisions){
    const kept=picks.filter((p,i)=>p[a]!==first[i]).length
    assert.ok(Number.isInteger(changed[a])&&kept<=changed[a]&&changed[a]<=valid[a])
    console.log(a,{revision_differs:changed[a],retained_changed:kept})
  }
  // Exploratory sensitivity only. Never select subjects or change the frozen rule.
  for(const omit of subjects){
    const kept=subjects.filter(s=>s!==omit)
    const avg=a=>kept.reduce((n,s)=>n+r.bySubject[s][a].transfer,0)/kept.length
    console.log('without',omit,{plain:avg('plain'),lesson:avg('lesson'),gainPct:100*(1-avg('lesson')/avg('plain'))})
  }
}
