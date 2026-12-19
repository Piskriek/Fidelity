// Public reproduction. Raw model I/O and the private SQLite database are not required.
import assert from 'node:assert/strict'
import {writeFileSync} from 'node:fs'
import {json,read,sha,restore,evaluate} from './audit.mjs'
import {next} from './engine.mjs'
import {moments} from './moments.mjs'
import {revisit} from './revisit.mjs'

export function verify(){
 const {proof,files}=json('receipt.json')
 assert.deepEqual([proof.n,proof.sql],[156,'ok'])
 for(const [name,hash] of Object.entries(files)){
   assert(/^[a-zA-Z0-9._-]+$/.test(name))
   assert.equal(sha(read(name)),hash,name)
 }
 const answers=restore(next,json('seed.json'),proof)
 const result=evaluate(answers)
 assert.equal(result.invalid,proof.invalid)
 return result
}
const result=verify()
if(process.argv[2]==='--write'){
 writeFileSync(new URL('moments.json',import.meta.url),JSON.stringify(moments(result),null,2)+'\n',{flag:'wx'})
 writeFileSync(new URL('results.json',import.meta.url),JSON.stringify(result,null,2)+'\n',{flag:'wx'})
}
assert.deepEqual(result,json('results.json'))
assert.deepEqual(moments(result),json('moments.json'))
const reviews=revisit(result).reviews
console.log('Reconstructed changes',reviews.length,'reversed rankings',reviews.filter(x=>x.hypothetical.rankingReversed).length)
if(process.argv[2]==='--revisit')
 writeFileSync(new URL('revisit.json',import.meta.url),JSON.stringify(reviews,null,2)+'\n')
console.log('Verified 156 recorded decisions, invalid',result.invalid)
for(const [k,f] of Object.entries(result.conditions))
 console.log(k,'played / holes / mean cm',f.played,f.holed,f.meanCm?.toFixed(1))
for(const [k,f] of Object.entries(result.pairs))
 console.log(k,'closer / tie / worse / missing / net cm',f.win,f.tie,f.loss,f.missing,f.gainCm)
console.log('Exchange',result.flow)
