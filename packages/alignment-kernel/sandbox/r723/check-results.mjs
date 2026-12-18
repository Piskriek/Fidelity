// Recount the screened exports without access to a model or live store.
// Integrity hashes detect accidental changes. They are not signatures.
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {resolve} from 'node:path';

const pin=[
  "f1d4b4dd2d7a16371d80878b56d978545e71e721",
  "20261218T082452Z",
  "4cdf8c780a12ad83399d855ee1ea8f69795827b35aaa9ab2a5b9dbbac3971d37",
  "14e79327ddc7bf5e3db60399d0a2d2a9f0299154cc37b3cbb6f4b0cd9c006805",
  "9641670c1f168cf9834ae60ed9167f835259b0a330f35e11c13fc1eaf86a89bc",
  "4950474f8b30ad8766b38be67e5957d663b368205904f7beb8c74d58e343852c"
];
const digest=data=>createHash('sha256').update(data).digest('hex');
const json=data=>digest(JSON.stringify(data));
const eq=assert.deepEqual;
export function check() {
  const s=23;
  const [commit,run,hash,checkHash,replayHash,actionsHash]=pin;
  const dir=new URL('./23/',import.meta.url);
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
  const clean=table.L[0]===144 && table.L[1]===6;
  eq(v.observation.targetMet,clean && table.U[3]>0);
  eq(v.observation.beatsNeutral,clean && table.N[0]<144);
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
  return {run,table,perTask,stale,pairs,target:v.observation.targetMet,beatsNeutral:v.observation.beatsNeutral,all,fresh};
}

if(process.argv[1] && resolve(process.argv[1])===import.meta.filename) {
  const {fresh,...summary}=check();
  console.log('Per variant: fresh correct, challenges correct, misses, repeats, after withdrawal, definition order flips.');
  console.log(JSON.stringify(summary,null,2));
}
