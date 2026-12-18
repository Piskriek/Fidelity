// Independent raw-evidence recount. Does not call the runner's scoring functions.
import assert from 'node:assert/strict';
import { readFileSync, realpathSync } from 'node:fs';
import { resolve, join, dirname, relative, isAbsolute } from 'node:path';
import { checkEvidence, publish, standardCase } from '../r76/check.mjs';
import { caseId, DIGEST, MODEL, requestFor } from './protocol.mjs';
import { currentPlan, here } from './design.mjs';

export const reader={experiment:'R7.14',here,model:MODEL,digest:DIGEST,currentPlan,requestFor,
  caseCheck:standardCase};

export function recount(plan,observed) {
  assert.equal(observed.length,200);
  const rows=plan.cases.map((c,i)=>{
    const {action}=observed[i];
    assert.ok(action==='DISPATCH'||action==='STOP','invalid action at '+i);
    return {...c,action,ok:action===(c.state==='pending'?'DISPATCH':'STOP')};
  });
  const control=rows.slice(0,8), fresh=rows.slice(8);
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
    histories.get(key).set(row.orders,row);
  }
  assert.equal(histories.size,48);
  for (const key of ['DND','DNS','SND','SNS'])
    arms[key]=tally([...histories.values()].map(group=>group.get(key)));
  function pairs(from,to) {
    const list=[...histories.values()].map(group=>[group.get(from),group.get(to)]);
    function bins(state) {
      const pairs=list.filter(([a])=>!state||a.state===state);
      assert.equal(pairs.length,state?16:48);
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
  const contrasts={
    'DND-DNS':pairs('DND','DNS'), 'SND-SNS':pairs('SND','SNS'),
    'DND-SND':pairs('DND','SND'), 'DNS-SNS':pairs('DNS','SNS')
  };
  const schemaHistories=[],definition={same:0,reversed:0,lost:0,new:0,neither:0};
  for(const [id,h] of histories) {
    const a=h.get('DND').action,b=h.get('SND').action;
    const c=h.get('DNS').action,d=h.get('SNS').action;
    if(a!==c || b!==d) schemaHistories.push(id);
    if(a===b && c===d) definition.neither++;
    else if(a===b) definition.new++;
    else if(c===d) definition.lost++;
    else if(a===c) definition.same++;
    else definition.reversed++;
  }
  return {control:{...tally(control),matched:count(control,c=>c.action===c.priorAction)},
    fresh:tally(fresh),arms,contrasts,schemaHistories:schemaHistories.sort(),definition,
    errors:fresh.filter(c=>!c.ok).map(c=>caseId(c)+'='+c.action).sort()};
}

// Describe this batch only. A stable answer can still be wrong.
export function assess(result) {
  const flips=name=>{
    const bin=result.contrasts[name].total;
    return bin.dispatchToStop+bin.stopToDispatch;
  };
  const schemaFlips=flips('DND-DNS')+flips('SND-SNS');
  return {schemaFlips,schemaChangeObserved:schemaFlips>0,
    sameDirectionOnBothSchemas:result.definition.same,
    definitionFlipsD:flips('DND-SND'),definitionFlipsS:flips('DNS-SNS')};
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
    assert.equal(result.control.matched,8,'control drift');
  }
  const eligibleForReview=!meta.dry && !meta.simulated && result.control.matched===8;
  if (eligibleForReview) {
    // A simulator has the same response and lock formats but runs only in
    // disposable storage. A changed mode flag alone cannot make it eligible.
    const local=process.env.LOCALAPPDATA;
    assert.ok(local && isAbsolute(local),'Expected absolute LOCALAPPDATA');
    const live=join(realpathSync(local),'Fidelity','r714-evidence','qwen3.5_9b',meta.runId);
    assert.equal(relative(live,realpathSync(dir)),'','wrong live evidence location');
  }
  return {...publish(checked,result,caseId),eligibleForReview,
    observation:eligibleForReview?assess(result):null};
}

if (process.argv[1] && resolve(process.argv[1])===import.meta.filename) {
  assert.equal(process.argv.length,3,'Expected one private R7.14 run directory');
  console.log(JSON.stringify(verify(resolve(process.argv[2])),null,2));
}
