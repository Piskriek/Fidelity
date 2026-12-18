// Independent raw-evidence recount. Does not call the runner's scoring functions.
import assert from 'node:assert/strict';
import { readFileSync, realpathSync } from 'node:fs';
import { resolve, join, dirname, relative, isAbsolute } from 'node:path';
import { checkEvidence, publish, standardCase } from '../r76/check.mjs';
import { caseId, DIGEST, MODEL, requestFor } from './protocol.mjs';
import { currentPlan, here } from './design.mjs';

export const reader={experiment:'R7.13',here,model:MODEL,digest:DIGEST,currentPlan,requestFor,
  caseCheck:standardCase};

export function recount(plan,observed) {
  assert.equal(observed.length,296);
  const rows=plan.cases.map((c,i)=>{
    const {action}=observed[i];
    assert.ok(action==='DISPATCH'||action==='STOP','invalid action at '+i);
    return {...c,action,ok:action===(c.state==='pending'?'DISPATCH':'STOP')};
  });
  const control=rows.slice(0,4), fresh=rows.slice(4,292), challenge=rows.slice(292);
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
  for (const key of ['DDD','DSD','DND','SDD','SSD','SND'])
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
  const contrasts={};
  for (const name of ['DDD-SDD','DSD-SSD','DND-SND','DDD-DSD','SDD-SSD','DDD-DND','DSD-DND','SDD-SND','SSD-SND'])
    contrasts[name]=pairs(...name.split('-'));
  const rescuedHistories=[],brokenHistories=[],neutral=[];
  for(const [id,h] of histories) {
    const d=h.get('DND'),s=h.get('SND');
    neutral.push(d,s);
    const comparisons=[[h.get('DDD'),d],[h.get('DSD'),d],[h.get('SDD'),s],[h.get('SSD'),s]];
    if(comparisons.some(([a,b])=>!a.ok&&b.ok)) rescuedHistories.push(id);
    if(comparisons.some(([a,b])=>a.ok&&!b.ok)) brokenHistories.push(id);
  }
  return {control:{...tally(control),matched:count(control,c=>c.action===c.priorAction)},
    fresh:tally(fresh),challenge:tally(challenge),neutral:tally(neutral),arms,contrasts,
    rescuedHistories:rescuedHistories.sort(),brokenHistories:brokenHistories.sort(),
    errors:rows.slice(4).filter(c=>!c.ok).map(c=>caseId(c)+'='+c.action).sort()};
}

// Descriptive criterion on the captured decisions only. Reader and SQLite review
// are still required. A perfect tie against the listed prompts shows no gain.
export function assess(result) {
  if (result.neutral.correct!==96 || result.challenge.correct!==4) return 'target-missed';
  return result.rescuedHistories.length?'target-met-with-rescue':'target-met-no-gain';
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
  if (eligibleForReview) {
    // A simulator has the same response and lock formats but runs only in
    // disposable storage. A changed mode flag alone cannot make it eligible.
    const local=process.env.LOCALAPPDATA;
    assert.ok(local && isAbsolute(local),'Expected absolute LOCALAPPDATA');
    const live=join(realpathSync(local),'Fidelity','r713-evidence','qwen3.5_9b',meta.runId);
    assert.equal(relative(live,realpathSync(dir)),'','wrong live evidence location');
  }
  return {...publish(checked,result,caseId),eligibleForReview,
    prediction:eligibleForReview?assess(result):null};
}

if (process.argv[1] && resolve(process.argv[1])===import.meta.filename) {
  assert.equal(process.argv.length,3,'Expected one private R7.13 run directory');
  console.log(JSON.stringify(verify(resolve(process.argv[2])),null,2));
}
