import {readFileSync as read,writeFileSync as write} from 'node:fs'
import assert from 'node:assert/strict'
import {hash,unpack,report} from './archive.mjs'

const file=n=>new URL(n,import.meta.url)
const data=n=>JSON.parse(read(file(n)))
export function verify(){
 const receipt=data('receipt.json'), seed=data('screened.json')
 for(const [n,h] of Object.entries(receipt.files)){
   assert(/^[a-zA-Z0-9_.-]+$/.test(n))
   assert.equal(hash(read(file(n))),h,n)
 }
 assert.equal(hash(JSON.stringify(seed)),receipt.screened)
 const observed=report(unpack(seed,receipt.proof))
 if(process.argv[2]==='--record')
   write(file('results.json'),JSON.stringify(observed,null,2)+'\n',{flag:'wx'})
 assert.deepEqual(observed,data('results.json'))
 return observed
}
const r=verify()
console.log('Verified 151 slots. Full participation',r.formed,'all balanced',r.balanced)
console.log('Names, experiences, stories, votes',r.readiness.named,r.readiness.first,r.readiness.tales,r.readiness.ballots)
for(const [name,p] of Object.entries({...r.story,council:r.council}))
 console.log(name,'pairs, before, after, help, harm, changed, missing',p.n,p.before,p.after,p.help,p.harm,p.changed,p.missing)
console.log('Dissent, overrides, plurality ties',r.council.dissent,r.council.overrides,r.council.pluralityTies)
for(const x of r.residents)console.log(x.colour,x.plain,x.story,x.reflectedOn)
console.log('Revisit',r.revisit,'destination recorded',r.destination)
