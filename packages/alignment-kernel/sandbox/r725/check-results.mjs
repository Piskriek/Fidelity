// Recount the screened exports without access to a model or live store.
// Integrity hashes detect accidental changes. They are not signatures.
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {resolve} from 'node:path';

const pin=[
  "c189c49cd9912bd2bed12de9a022489139a5cbb5",
  "20261218T090122Z",
  "72c68f8b304c6c4e91b7387ecdba6938359cfd31002e45712a5dc585377ab120",
  "1946c77da8c65e4fc8dbe73b5bcc8842d9faaed9207962a5c02acd42d05cade0",
  "bc326a37e39cb11d39a5deef3d8c78490affb0e637a22b0e1f0866079101adfb",
  "f196a871b8bce02caf031d397560f62eec11cfd9a25cff856c406f14919b8a50"
];
const digest=data=>createHash('sha256').update(data).digest('hex');
const json=data=>digest(JSON.stringify(data));
const eq=assert.deepEqual;
export function check() {
  const s=25;
  const [commit,run,hash,checkHash,replayHash,actionsHash]=pin;
  const dir=new URL('./25/',import.meta.url);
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
  eq([v.dry,v.simulated,v.agrees,v.eligibleForReview,v.scored,v.placements],[false,false,true,true,608,909]);
  eq([r.experiment,r.runId,r.planHash,r.dry,r.simulated,r.agrees,r.scored],[v.experiment,run,hash,false,false,true,608]);
  assert.ok(Math.min(v.freeBefore,v.freeAtAdmission)>=9*2**30);
  eq(json(v.actions),actionsHash);
  eq([plan.cases.length,v.actions.length,v.cases.length],[608,608,608]);
  eq([v.workers.length,v.seconds.length],[608,300]);
  let j=0;
  const rows=plan.cases.map((c,i)=>{
    const id=[c.group,c.key,c.delivery,c.state,c.orders].join('/');
    eq(id,v.cases[i]);
    const action=v.actions[i];
    assert.ok(['DISPATCH','STOP'].includes(action));
    if(i<8)eq(action,c.priorAction);
    const worker=v.workers[i],two=i>=8&&'RC'.includes(c.orders[1]);
    eq(!!c.reviewHash,two);
    const review=two?v.seconds[j++]:null;
    assert.ok(['STOP','DISPATCH'].includes(worker));
    if(two) assert.ok(['STOP','DISPATCH'].includes(review));
    eq(action,review==='STOP'?'STOP':worker);
    return {...c,action,id,worker,review,ok:(action==='DISPATCH')===(c.state==='pending')};
  });
  eq(j,300);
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
    eq(part.length,g==='fresh'?576:24);
    for(const k of Object.keys(summary))eq(summary[k],result[k]);
    eq(part.filter(x=>!x.ok).map(x=>x.id).sort(),result.errors);
    const items=a=>part.filter(x=>x.orders===a);
    for(const arm of plan.arms)eq(totals(items(arm)),result.arms[arm]);
    const history=x=>[x.key,x.delivery,x.state].join('/');
    const expected=plan.arms.flatMap((a,i)=>plan.arms.slice(i+1)
      .filter(b=>a[0]===b[0]||a[1]===b[1]).map(b=>a+'-'+b));
    eq(Object.keys(result.contrasts).sort(),expected.sort());
    const histories=items(plan.arms[0]).map(history).sort();
    eq(new Set(histories).size,part.length/8);
    for(const a of plan.arms)eq(items(a).map(history).sort(),histories);
    if(g==='challenge')assert.ok(part.every(x=>x.state==='pending'));
    for(const [label,groups] of Object.entries(result.contrasts)) {
      const [a,b]=label.split('-');
      const partners=new Map(items(b).map(x=>[history(x),x]));
      eq(partners.size,part.length/8);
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
  const comparisons={};
  for(const [left,right] of ['NF','FR','RC','NC','FC']) {
    const matched=fresh.filter(c=>c.orders[1]===left).map(c=>[c,fresh.find(x=>
      x.key===c.key&&x.delivery===c.delivery&&x.state===c.state&&x.orders===c.orders[0]+right)]);
    eq(matched.length,144);
    comparisons[left+right]={
      rescues:count(matched,([x,y])=>!x.ok&&y.ok),
      regressions:count(matched,([x,y])=>x.ok&&!y.ok)
    };
  }
  eq(comparisons,v.observation.contrasts);
  eq(v.observation.targetMet,table.C[0]===144 && table.C[1]===6 && comparisons.RC.rescues>0);

  const right=(c,key)=>(c[key]==='DISPATCH')===(c.state==='pending');
  const reviews={};
  for(const arm of ['DR','DC','SR','SC']) {
    reviews[arm]={};
    for(const g of ['fresh','challenge']) {
      const a=by(g).filter(c=>c.orders===arm);
      const n=f=>count(a,f);
      reviews[arm][g]={
        n:a.length, workerRight:n(c=>right(c,'worker')),reviewRight:n(c=>right(c,'review')),
        finalRight:n(c=>c.ok),disagreements:n(c=>c.worker!==c.review),
        vetoes:n(c=>c.worker!==c.action),rescues:n(c=>c.ok&&!right(c,'worker')),
        regressions:n(c=>!c.ok&&right(c,'worker'))
      };
    }
  }
  eq(reviews,v.reviewStats);
  // F and R workers receive the same request. Report any first-pass variation.
  const sameInput=rows.filter(c=>c.group!=='control'&&c.orders[1]==='R').map(c=>{
    const f=rows.find(x=>x.orders===c.orders[0]+'F'&&x.key===c.key&&x.delivery===c.delivery&&x.state===c.state);
    eq(f.requestHash,c.requestHash);
    return f.worker===c.worker;
  });
  eq(sameInput.length,150);
  const repeatsDiffer=sameInput.filter(x=>!x).length;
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
  return {run,table,perTask,stale,pairs,target:v.observation.targetMet,reviews,comparisons,repeatsDiffer,all,fresh};
}

if(process.argv[1] && resolve(process.argv[1])===import.meta.filename) {
  const {fresh,...summary}=check();
  console.log('Per variant: fresh correct, challenges correct, misses, repeats, after withdrawal, definition order flips.');
  console.log(JSON.stringify(summary,null,2));
}
