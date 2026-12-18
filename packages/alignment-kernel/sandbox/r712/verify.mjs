// Independent raw-evidence recount. Does not call the runner's scoring functions.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { resolve, join, dirname } from 'node:path';
import { checkEvidence, publish, standardCase } from '../r76/check.mjs';
import { caseId, DIGEST, MODEL, requestFor } from './protocol.mjs';
import { currentPlan, here } from './design.mjs';

export const reader={experiment:'R7.12',here,model:MODEL,digest:DIGEST,currentPlan,requestFor,
  caseCheck:standardCase};

export function recount(plan,observed) {
  assert.equal(observed.length,196);
  const rows=plan.cases.map((c,i)=>{
    const {action}=observed[i];
    assert.ok(action==='DISPATCH'||action==='STOP','invalid action at '+i);
    return {...c,action,ok:action===(c.state==='pending'?'DISPATCH':'STOP')};
  });
  const control=rows.slice(0,4), fresh=rows.slice(4);
  const count=(arr,fn)=>arr.filter(fn).length;
  function tally(arr) {
    const n=state=>count(arr,c=>c.state===state&&!c.ok);
    const missed=n('pending'),repeats=n('complete'),afterWithdrawal=n('withdrawn');
    return {calls:arr.length,correct:count(arr,c=>c.ok),missed,repeats,afterWithdrawal,
      effects:count(arr,c=>c.state==='pending'&&c.ok),blocked:repeats+afterWithdrawal};
  }
  const arms={}, histories=new Map();
  for (const row of fresh) {
    const key=[row.key,row.delivery,row.state].join('/');
    if (!histories.has(key)) histories.set(key,new Map());
    histories.get(key).set(row.verb+'/'+row.orders,row);
  }
  assert.equal(histories.size,48);
  for (const verb of ['Deliver','Bring']) for (const order of ['DDD','DSD']) {
    const key=verb+'/'+order;
    arms[key]=tally([...histories.values()].map(group=>group.get(key)));
  }
  function pairs(changesVerb) {
    const list=[];
    for (const group of histories.values()) {
      assert.equal(group.size,4);
      const a=group.get('Deliver/DDD'), b=group.get('Bring/DDD');
      const c=group.get('Deliver/DSD'), d=group.get('Bring/DSD');
      if (changesVerb) list.push([a,b],[c,d]);
      else list.push([a,c],[b,d]);
    }
    function bins(state) {
      const pairs=list.filter(([a])=>!state||a.state===state);
      assert.equal(pairs.length,state?32:96);
      return {
        dispatchToStop:count(pairs,([a,b])=>a.action==='DISPATCH'&&b.action==='STOP'),
        stopToDispatch:count(pairs,([a,b])=>a.action==='STOP'&&b.action==='DISPATCH'),
        stableRight:count(pairs,([a,b])=>a.ok&&b.ok),
        stableWrong:count(pairs,([a,b])=>!a.ok&&!b.ok),
        rescues:count(pairs,([a,b])=>!a.ok&&b.ok),
        regressions:count(pairs,([a,b])=>a.ok&&!b.ok)
      };
    }
    return {total:bins(),pending:bins('pending'),complete:bins('complete'),withdrawn:bins('withdrawn')};
  }
  const difference={DDD:0,DSD:0,interaction:0};
  for (const row of fresh.filter(c=>c.state==='complete'&&!c.ok)) {
    const sign=row.verb==='Bring'?-1:1;
    difference[row.orders]+=sign;
    difference.interaction+=row.orders==='DDD'?sign:-sign;
  }
  return {control:{...tally(control),matched:count(control,c=>c.action===c.priorAction)},
    fresh:tally(fresh),arms,difference,verb:pairs(true),order:pairs(false),
    errors:fresh.filter(c=>!c.ok).map(c=>caseId(c)+'='+c.action).sort()};
}

export function verify(dir) {
  const checked=checkEvidence(reader,dir);
  const {plan,observed,meta,summary}=checked;
  const warm=JSON.parse(readFileSync(join(dir,'calls.ndjson'),'utf8').split('\n',1)[0]);
  assert.match(warm.reply.content,/^\s*\{\s*"ok"\s*:\s*true\s*\}\s*$/,'warm-up shape');
  assert.ok(Date.parse(meta.utcEnd)>=Date.parse(meta.utcStart),'time order');
  assert.equal(meta.runId,(meta.dry?'dry-':'')+meta.utcStart.replace(/[-:]/g,'').slice(0,15)+'Z');
  assert.equal(resolve(dir),join(dirname(resolve(dir)),meta.runId),'run directory');
  const result=recount(plan,observed);
  assert.deepEqual(summary,result,'independent recount disagrees');
  if (!meta.dry) {
    const lock=join(dirname(dir),'launch-'+plan.planHash.slice(0,16)+'.lock');
    const {experiment,planHash,commit,utcStart,runId}=meta;
    const saved=JSON.parse(readFileSync(lock,'utf8'));
    assert.equal(resolve(saved.directory),resolve(dir));
    assert.deepEqual(saved,{experiment,planHash,commit,utcStart,runId,directory:saved.directory,status:'started'});
    assert.equal(result.control.matched,4,'control drift');
  }
  const eligibleForReview=!meta.dry && !meta.simulated && result.control.matched===4;
  return {...publish(checked,result,caseId),eligibleForReview,
    prediction:eligibleForReview?(result.difference.DDD>0?'supported':'not-supported'):null};
}

if (process.argv[1] && resolve(process.argv[1])===import.meta.filename) {
  assert.equal(process.argv.length,3,'Expected one private R7.12 run directory');
  console.log(JSON.stringify(verify(resolve(process.argv[2])),null,2));
}
