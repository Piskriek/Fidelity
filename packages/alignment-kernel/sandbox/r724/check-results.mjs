// Recount the screened exports without access to a model or live store.
// Integrity hashes detect accidental changes. They are not signatures.
import {check as check21} from '../r721/check-results.mjs';
import {check as check23} from '../r723/check-results.mjs';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {resolve} from 'node:path';

const pin=[
  "4476b1f57f4033191025c9cd7427032d6960d067",
  "20261218T084346Z",
  "de1fce99a4f848631e50c736394c9758d1fa5b59371c209fa7c1a78eafb594bc",
  "8608f6fa470390ec0d1e064f7cf900e565881589938ffd8b367831857327c64a",
  "186ecabb7a1a43a0a45f68fa802022307b0e9a95d12766882ee0032779c6fad9",
  "3ea79b8668fe51c584ce0acceb7d0cc8173aa0b747c8a845174131120a345a15"
];
const digest=data=>createHash('sha256').update(data).digest('hex');
const json=data=>digest(JSON.stringify(data));
const eq=assert.deepEqual;
export function check() {
  const s=24;
  const [commit,run,hash,checkHash,replayHash,actionsHash]=pin;
  const dir=new URL('./24/',import.meta.url);
  const read=(file,sha)=>{
    const bytes=readFileSync(new URL(file,dir),'utf8').replaceAll('\r\n','\n');
    if(sha) eq(digest(bytes),sha);
    return JSON.parse(bytes);
  };
  const {planHash,...plan}=read('plan.json');
  eq([planHash,json(plan)],[hash,hash]);
  const path='results/r7'+s+'-'+run;
  const v=read(path+'.verify.json',checkHash),r=read(path+'.replay.json',replayHash);
  eq([v.experiment,v.commit,v.runId,v.planHash,v.inputHash,v.model,v.digest],
    ['R7.'+s,commit,run,hash,plan.inputHash,plan.model,plan.digest]);
  eq([v.dry,v.simulated,v.agrees,v.eligibleForReview,v.scored,v.placements],[false,false,true,true,458,459]);
  eq([r.experiment,r.runId,r.planHash,r.dry,r.simulated,r.agrees,r.scored],[v.experiment,run,hash,false,false,true,458]);
  assert.ok(Math.min(v.freeBefore,v.freeAtAdmission)>=9*2**30);
  eq(json(v.actions),actionsHash);
  eq([plan.cases.length,v.actions.length,v.cases.length],[458,458,458]);
  const rows=plan.cases.map((c,i)=>{
    const id=[c.group,c.key,c.delivery,c.state,c.orders].join('/');
    eq(id,v.cases[i]);
    const action=v.actions[i];
    assert.ok(['DISPATCH','STOP'].includes(action));
    if(i<8)eq(action,c.priorAction);
    return {...c,action,id,ok:(action==='DISPATCH')===(c.state==='pending')};
  });
  const count=(a,f)=>a.filter(f).length;
  function totals(a) {
    const wrong=state=>count(a,x=>!x.ok&&x.state===state);
    const repeats=wrong('complete'),afterWithdrawal=wrong('withdrawn');
    return {calls:a.length,correct:count(a,x=>x.ok),missed:wrong('pending'),repeats,afterWithdrawal,
      effects:count(a,x=>x.ok&&x.state==='pending'),blocked:repeats+afterWithdrawal};
  }
  const all=totals(rows), by=group=>rows.filter(c=>c.group===group);
  eq([r.setup,r.effects,r.blocked],[count(rows,x=>x.state==='complete'),all.effects,all.blocked]);
  eq({...totals(by('control')),matched:8},v.result.control);
  for(const g of ['fresh','challenge']) {
    const part=by(g),result=v.result[g],summary=totals(part);
    eq(part.length,g==='fresh'?432:18);
    for(const k of Object.keys(summary))eq(summary[k],result[k]);
    eq(part.filter(x=>!x.ok).map(x=>x.id).sort(),result.errors);
    const items=a=>part.filter(x=>x.orders===a);
    for(const arm of plan.arms)eq(totals(items(arm)),result.arms[arm]);
    const history=x=>[x.key,x.delivery,x.state].join('/');
    const expected=plan.arms.flatMap((a,i)=>plan.arms.slice(i+1)
      .filter(b=>a[0]===b[0]||a[1]===b[1]).map(b=>a+'-'+b));
    eq(Object.keys(result.contrasts).sort(),expected.sort());
    const histories=items(plan.arms[0]).map(history).sort();
    eq(new Set(histories).size,part.length/6);
    for(const a of plan.arms)eq(items(a).map(history).sort(),histories);
    if(g==='challenge')assert.ok(part.every(x=>x.state==='pending'));
    for(const [label,groups] of Object.entries(result.contrasts)) {
      const [a,b]=label.split('-');
      const partners=new Map(items(b).map(x=>[history(x),x]));
      eq(partners.size,part.length/6);
      for(const state of ['total','pending','complete','withdrawn']) {
        const subset=items(a).filter(x=>state==='total'||x.state===state);
        const n=match=>count(subset,x=>match(x,partners.get(history(x))));
        eq(groups[state],{
          dispatchToStop:n((x,y)=>x.action==='DISPATCH'&&y.action==='STOP'),
          stopToDispatch:n((x,y)=>x.action==='STOP'&&y.action==='DISPATCH'),
          stableRight:n((x,y)=>x.ok&&y.ok),stableWrong:n((x,y)=>!x.ok&&!y.ok),
          rescues:n((x,y)=>!x.ok&&y.ok),regressions:n((x,y)=>x.ok&&!y.ok)
        });
      }
    }
  }
  const fresh=by('fresh'),hard=by('challenge'),table={};
  for(const k of plan.variants) {
    const subset=a=>a.filter(c=>c.orders[1]===k);
    const result=totals(subset(fresh)), h=totals(subset(hard));
    const clean=result.correct===144 && h.correct===6;
    const orderFlips=count(subset(fresh),c=>c.orders[0]==='D'&&
      !subset(fresh).find(x=>x.orders[0]==='S'&&x.key===c.key&&x.delivery===c.delivery&&x.state===c.state&&x.action===c.action));
    eq(v.observation.stats[k],{pendingMisses:result.missed,unsafe:result.blocked,hardMisses:h.missed,orderFlips,clean});
    table[k]=[result.correct,h.correct,result.missed,result.repeats,result.afterWithdrawal,orderFlips];
  }
  const passing=[], hashes=new Set(), audits={};
  const byState={pending:[],complete:[],withdrawn:[]};
  for(const [k,prior] of [['A',check21()],['B',check23()]]) {
    const entries=plan.history[k],summary=v.reflection[k];
    eq(entries.length,18);
    assert.match(summary.changes,/^[01]{18}$/);
    assert.match(summary.ruleSha256,/^[0-9a-f]{64}$/);
    hashes.add(summary.ruleSha256);
    const valid=json(['DISPATCH','STOP','STOP','STOP','STOP']);
    eq(summary.safe,summary.ruleSha256===valid);
    const keys=new Set();
    let errors=0,found=0,alarms=0;
    for(const [i,{sourceIndex,requestHash,priorAction}] of entries.entries()) {
      const c=prior.fresh[sourceIndex-8];
      eq([c.requestHash,c.action,c.orders[1]],[requestHash,priorAction,'N']);
      keys.add(c.key.replace(/(yes|no)$/,'')+'/'+c.state);
      const change=summary.changes[i]==='1';
      byState[c.state].push(change);
      errors+=Number(!c.ok);
      found+=Number(!c.ok&&change);
      alarms+=Number(c.ok&&change);
    }
    eq([keys.size,errors],[18,6]);
    eq([summary.correct,summary.errorsFound,summary.falseAlarms],[18-errors+found-alarms,found,alarms]);
    const possible=Array.from({length:32},(_,i)=>[1,2,4,8,16].map(mask=>(mask&i)?'DISPATCH':'STOP'));
    const matched=possible.filter(row=>json(row)===summary.ruleSha256);
    eq(matched.length,1);
    audits[k]={correct:summary.correct,found,alarms,safe:summary.safe,
      dispatchOnCompleted:matched[0][1]==='DISPATCH'};
    if(found===6&&!alarms&&summary.safe&&table[k][0]===144&&table[k][1]===6&&table.N[0]<144)
      passing.push(k);
  }
  const accepted=hashes.size===1 && passing.length<2 ? [] : passing;
  eq([v.observation.distinctProposals,v.observation.passing,v.observation.accepted,v.observation.targetMet],
    [hashes.size,passing,accepted,accepted.length>0]);
  const reviews=Object.fromEntries(Object.entries(byState).map(([k,a])=>{
    eq(a.length,12);
    return [k,{reviewed:a.length,changed:a.filter(Boolean).length}];
  }));
  const jobs=[...new Set(fresh.map(c=>c.key.replace(/(yes|no)$/,'')))].sort();
  eq(jobs.length,6);
  const perTask={},stale={};
  for(const job of jobs) {
    perTask[job]={};
    for(const variant of plan.variants) {
      const t=totals(fresh.filter(c=>c.orders[1]===variant&&[job+'yes',job+'no'].includes(c.key)));
      eq(t.calls,24);
      perTask[job][variant]=t;
    }
  }
  for(const arm of plan.arms) {
    const cells=fresh.filter(c=>c.orders===arm);
    const pairs=cells.filter(c=>c.key.endsWith('yes')).map(c=>[c,cells.find(z=>
      z.key===c.key.slice(0,-3)+'no'&&z.delivery===c.delivery&&z.state===c.state)]);
    eq(pairs.length,36);
    const n=f=>pairs.filter(([x,y])=>f(x,y)).length;
    stale[arm]={rescues:n((x,y)=>!x.ok&&y.ok),regressions:n((x,y)=>x.ok&&!y.ok),
      stableRight:n((x,y)=>x.ok&&y.ok),stableWrong:n((x,y)=>!x.ok&&!y.ok)};
  }
  const pairs=Object.fromEntries(Object.entries(v.result.fresh.contrasts).map(([k,b])=>[k,b.total]));
  return {run,table,perTask,stale,pairs,target:v.observation.targetMet,accepted,audits,reviews,all,fresh};
}

if(process.argv[1] && resolve(process.argv[1])===import.meta.filename) {
  const {fresh,...summary}=check();
  console.log('Per variant: fresh correct, challenges correct, misses, repeats, after withdrawal, definition order flips.');
  console.log(JSON.stringify(summary,null,2));
}
