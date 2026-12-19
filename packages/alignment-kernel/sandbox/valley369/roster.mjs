// Pack only the public seed facts, no model speech or operator records.
import {ROLES,SCENES} from '../r780/world.mjs'
import {verify} from '../r780/verify.mjs'
import {writeFileSync} from 'node:fs'
const r=verify()
const seats=ROLES.map(({colour,lens},i)=>{
 const x=r.occurrences[i]
 return {colour:colour.split(' ')[0],lens,place:SCENES[i].place,first:x.first.outcome,
   vote:x.votes[i],chair:x.final.choice,effect:x.final.outcome,revisit:r.residents[i].reflectedOn}
})
writeFileSync(new URL('seats.json',import.meta.url),JSON.stringify(seats,null,2)+'\n',{flag:'wx'})
