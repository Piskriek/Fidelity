// Bind existing records by case and comparison, without merging roles or imputing a sense.
// Synchronization here means an offline join by logical turn. The two trials did not
// happen simultaneously. The reader can request more context for a changed action.
import {CASES,ARMS,proxyOf,next} from './engine.mjs'
import {rollW} from './world.mjs'
import {homeCard} from './r778engine.mjs'
import {revisit} from './revisit.mjs'
import {json,evaluate,restore} from './audit.mjs'
import {deepStrictEqual,ok} from 'node:assert/strict'

function sample(shot,world){
 const r=rollW(shot,world)
 return {shot,cm:r.cm,holed:r.holed,side:r.side,long:r.long}
}
export function synchronize(result){
 const truth=evaluate(restore(next,json('seed.json'),json('receipt.json').proof))
 deepStrictEqual(result,truth)
 const {reviews,records}=revisit(truth)
 return reviews.map(({key,recorded,hypothetical})=>{
  const m=records.find(r=>r.key===key), ci=Math.floor(m.after.index/13)
  const e=truth.events[ci], c=CASES[ci], owner=m.role==='owner'
  const memory=homeCard(owner?c.o:c.p)
  ok(memory && memory.name===m.actor && m.case===c.kase)
  const compare=[m.before,m.after].map(t=>({
   index:t.index,arm:ARMS[t.index%13],outcome:sample(t.shot,recorded.world)
  }))
  const checks=recorded.rehearsal
    ? Array.from(new Set(owner?[e.first,e.candidate]:[e.actions[4],m.source]))
       .map(a=>sample(a,proxyOf(ci))) : null
  return {key,actor:m.actor,role:m.role,world:recorded.world,condition:e.condition,
   available:{
    // History is an archive link. The partner did not get a home card in the prompt.
    history:{reference:'cards.json#'+memory.name,shownInPrompt:owner},
    ownerRule:owner?{rule:e.rule,passedPractice:e.success}:null,
    proposal:owner?(m.green==='back'?null:e.first):e.actions[4],
    incomingAdvice:owner?null:{offer:m.source,channel:m.question==='check_peer'?'partner':'control'},
    rehearsal:checks?{world:recorded.rehearsal,checks}:null,
    peerReturn:recorded.feedback,
    compare},
   unavailable:['subjective experience','biological signals','raw vision','raw audio'],
   trigger:'changed action across prompts', intervention:'none', promotion:'none',
   otherContext:m.sameActorOtherCondition,counterexample:m.counterexample,
   hypotheticalOnly:{reverseDrift:hypothetical.world.drift,
     signedGainCm:hypothetical.gainCm,rankingReversed:hypothetical.rankingReversed}}
 })
}
