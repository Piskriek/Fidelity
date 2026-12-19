// No network, model or private operator needed. Pass an optional folder to check the 10 source files.
import assert from 'node:assert/strict'
import fs from 'node:fs'
import {pathToFileURL} from 'node:url'
import {resolve} from 'node:path'
import {subjects,candidates,rmse} from './field.mjs'
import {sample,refs} from './practice.mjs'
import {aggregate,evaluate,arms} from './transfer.mjs'
import {encode} from './memory.mjs'

export const record=JSON.parse(fs.readFileSync(new URL('./observations.json',import.meta.url)))
export function demo(){
  const profiles={}
  for(const [i,k] of subjects.entries()){
    const {seed,palette,numeric}=record.practice[k]
    profiles[k]={seed,palette,code:numeric,source:refs[k][0].sha,
      response:[80,40,50,85,90,75][i],halfLife:[2,30,4,5,1,1][i],memory:0}
  }
  return encode({version:1,node:'plot-one',originMM:[0,0,0],profiles,
    events:[['step',1,'grass','exposure',75],['groove',3,'bark','scar',50]]})
}
export async function replay(folder){
  const rows={}
  for(const k of subjects){
    const a=record.practice[k],b=record.reserved[k]
    if(folder){
      for(const [i,expected] of [[0,{...a,d:a.target}],[1,b]]){
        const measured=await sample(folder,refs[k][i])
        for(const v of ['palette','d','extra'])assert.ok(rmse(measured[v],expected[v])<1e-7,k+' '+i+' '+v)
      }
    }
    const set={target:a.target,table:candidates(k,a.seed,a.palette)}
    rows[k]=evaluate(k,a,set,record.picks[k],b)
  }
  const mean=aggregate(rows)
  for(const arm of arms)for(const [k,n] of Object.entries(mean[arm]))
    assert.ok(Math.abs(record.mean[arm][k]-n)<1e-7,arm+' '+k)
  return {rows,mean}
}
if(process.argv[1]&&import.meta.url===pathToFileURL(resolve(process.argv[1])).href){
  const {mean,rows}=await replay(process.argv[2])
  console.table(mean)
  console.table(Object.fromEntries(subjects.map(k=>[k,Object.fromEntries(arms.map(a=>[a,rows[k][a].primary]))])))
  console.log('Node bytes',Buffer.byteLength(demo()),process.argv[2]?'reference windows verified':'aggregate replay only')
}
