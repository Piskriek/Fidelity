// Offline verification of the two screened decision sequences.
import {createHash} from 'node:crypto'
import {readFileSync} from 'node:fs'
import assert from 'node:assert/strict'
import {verifyBundle} from './gate.mjs'
import {CASES, TOTAL, ARMS, priorOf, proxyOf, packetString, adviceOf, next, frame, summary} from './engine.mjs'
import {next as previous} from './r778engine.mjs'
import {NAMES, ACTIONS, applyRule, rollW} from './world.mjs'
import {decodePacket} from './lesson.mjs'
import {judge, replay} from './judge.mjs'

export const read = f => readFileSync(new URL(f,import.meta.url))
export const json = f => JSON.parse(read(f))
export const sha = x => createHash('sha256').update(x).digest('hex')
const eq = assert.deepEqual
export function restore(step,seed,proof){
  eq([seed.log,seed.positions.length],[proof.log,156])
  const answers=[], seen=new Set()
  const menu=seed.positions.map(pos=>{
    const {key,choices,prompt}=step(answers)
    assert(!seen.has(key) && prompt.length < 1600 && choices.length === 9 && new Set(choices).size === 9)
    seen.add(key)
    assert(Number.isInteger(pos) && pos>=-1 && pos<9)
    answers.push(choices[pos]??null)
    return [key,choices,pos]
  })
  eq(step(answers),null)
  eq(sha(JSON.stringify(menu)),proof.projection)
  return answers
}
export function checkInputs(){
  verifyBundle()
  const priors=json('priors.json')
  const old=restore(previous,json('previous.json'),priors.source)
  eq([CASES.length, TOTAL, priors.cases.length],[12,156,12])
  return CASES.map(({ci,o,p,kase,cond,w})=>{
    const rule=old[ci*13],first=old[ci*13+4], candidate=applyRule(rule,w.away)
    const r=priors.cases[ci]
    eq([r.owner,r.partner,r.kase,r.cond,priorOf(ci)],[NAMES[o],NAMES[p],kase,cond,{rule,shot:first}])
    const test=proxyOf(ci)
    assert(w.away.dist!==test.dist && w.away.drift!==test.drift)
    const scores=[w.away,test,w.back].map(world=>ACTIONS.map(a=>{
      const v=rollW(a,world), ref=replay(a,world)
      eq([v.cm,v.holed],[ref.cm,ref.holed])
      return v.cm
    }))
    for(const scoresHere of scores) eq(scoresHere.filter(x=>x===0).length,1)
    const [a,b]=scores
    let rankings=0
    for(let i=0;i<9;i++) for(let j=0;j<i;j++)
      rankings+=Number(Math.sign(a[i]-a[j])===Math.sign(b[i]-b[j]))
    return {owner:o,condition:cond,first,rule,candidate,rankings,sameWinner:a.indexOf(0)===b.indexOf(0)}
  })
}
export function evaluate(answers){
  eq(answers.length,156)
  const cases=checkInputs().map((c,i)=>({...c,actions:answers.slice(i*13,i*13+13)}))
  const {rows,conditions,pairs,allPairs,copy,invalid,conflict}=judge(cases)
  const s=summary(answers)
  eq(invalid,s.invalid)
  for(const row of rows){
    const f=frame(answers,row.index,1)
    eq([f.arm,f.action,f.player,f.world,f.miss,!!f.holed],
       [row.group,row.action,row.player,row.world,row.miss,row.holed])
    f.ball.forEach((v,i)=>assert(Math.abs(v-row.ball[i])<1e-8))
  }
  for(const arm of ARMS){
    const a=conditions[arm], b=s.turns[arm]
    eq([a.played,a.holed,a.meanCm===null?null:Math.round(a.meanCm)],[b.played,b.holed,b.meanMissCm])
  }
  // The display summary is endpoint-only. Only pairs with an intact chain
  // are admissible for inference. Reconcile like with like.
  const displays={...s.primary,...s.returnExchange}
  for(const arm of ['GOOD','BAD','PEER'])
    displays[arm+'_CHECKvs'+arm]=s.advice.checkVsPlain[arm]
  for(const [k,display] of Object.entries(displays)){
    if(!k.includes('vs'))continue
    const key=k.replace('vs','_'), p=allPairs[key], d=pairs[key]
    eq([display.help,display.tie,display.harm,display.missing,display.holesX,display.holesY],
       [p.win,p.tie,p.loss,p.missing,p.holesAfter,p.holesBefore])
    eq(d.paired+d.missingEvidence,p.paired)
  }
  const flow={both:0,one:0,unchanged:0,harm:0,missing:0}
  const usable=r=>r.action!==null && r.missingUpstream.length===0
  const events=cases.map((c,ci)=>{
    const r=rows.slice(13*ci,13*ci+13)
    const {kase,o,p,w}=CASES[ci],owner=NAMES[o],partner=NAMES[p]
    const gain=(x,y)=>usable(r[x])&&usable(r[y])?r[y].cm-r[x].cm:null
    const out=gain(10,4), back=gain(12,11)
    const change=out===null||back===null?'missing':Math.min(out,back)<0?'harm':
      out&&back?'both':out||back?'one':'unchanged'
    flow[change]++
    const packet=packetString(answers.slice(0,13*ci+11),ci)
    if(r[10].action){
      const q=decodePacket(packet,{kase,from:partner,to:owner,away:w.away})
      eq([q.action,q.holed,q.cm],[r[10].action,r[10].holed,r[10].cm])
    }else eq(packet,null)
    const advice=[5,7,9].map(t=>{
      const offer=adviceOf(answers,ci,t)
      if(t===9)eq(offer,c.actions[3])
      const category=i=>!usable(r[i])?'missing':offer===c.actions[4]?'already':
        c.actions[i]===offer?'adopt':c.actions[i]===c.actions[4]?'retain':'other'
      return {arm:ARMS[t],offer,before:category(t),after:category(t+1)}
    })
    const success=w.practice.every(z=>replay(applyRule(c.rule,z),z).holed)
    return {...c,owner,partner,kase,success,cm:r.map(x=>x.cm),holes:r.map(x=>x.holed),
      advice,packet,out,back,change}
  })
  const solvedBoth=NAMES.filter(n=>events.filter(e=>e.owner===n && e.holes[2]).length===2)
  const owner=Object.fromEntries(['all','A','B','passed','failed'].map(k=>{
    const group=events.filter(e=>k==='all'||e.condition===k||(e.success?'passed':'failed')===k)
    return [k,[0,1,2].map(i=>({played:group.filter(e=>e.actions[i]).length,
      kept:group.filter(e=>e.actions[i]===e.first).length,
      candidate:group.filter(e=>e.actions[i]===e.candidate).length,
      holes:group.filter(e=>e.holes[i]).length}))]
  }))
  return {invalid,conditions,pairs,conflict,copy,flow,owner,solvedBoth,events}
}
