// Public arithmetic only. Individual replies, transcripts, locks and the
// original SQLite replay remain private to the machine running the experiment.
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {currentPlan} from './design.mjs';
import {cell,labels,lessons,request} from './protocol.mjs';

const read=name=>readFileSync(new URL('./35/'+name+'.json',import.meta.url),'utf8').replace(/\r\n/g,'\n');
const plan=JSON.parse(read('plan'));
assert.deepEqual(plan,currentPlan());
assert.equal(plan.planHash,'46cf5326075b2d8ba6ef65a8dd3cb18b1d44e11f4c3e5535a7bedb4dd7183822');
const serialized=read('result');
assert.equal(createHash('sha256').update(serialized).digest('hex'),'acbb600c3c26da30a7e5dd50d30ec3d8bd8bb7b693343a268135bd82d0d82941');
const {runId,result:v,replay,offline:x}=JSON.parse(serialized);
assert.equal(runId,'20261218T124856Z');
assert.deepEqual([v.runId,v.planHash,v.commit,v.model,v.digest,v.simulated,v.eligibleForReview,v.calls,v.scored],
  [runId,plan.planHash,'cebf46eb44f2e425680f7bb1e8460cd5b78d6a01',plan.model,plan.digest,false,true,33,32]);
assert.deepEqual([replay.runId,replay.planHash,replay.simulated,replay.checked,replay.agrees],
  [runId,plan.planHash,false,24,true]);
const check=(xs,max=144)=>{for(const n of Object.values(xs))assert.ok(Number.isSafeInteger(n)&&n>=0&&n<=max)};
assert.deepEqual(replay.scores,v.scores);
const totals={copy:0,reader:0,auditor:0,middle:0,failOne:0};
const matrix=labels.map(()=>[0,0,0]),slots=[0,0,0],chosen=[0,0,0];
assert.equal(v.groups.length,6);
for(const [g,row] of v.groups.entries()){
  const {role,goal}=cell('E/'+g);
  const {answers,positions}=row;
  assert.deepEqual([row.role,row.goal,typeof row.copy,answers.length,positions.length],[role,goal,'boolean',3,3]);
  totals.copy+=Number(row.copy);
  let correct=0;
  for(const [n,value] of answers.entries()){
    const menu=request('J/'+(3*g+n),lessons).format.properties.action.enum;
    const index=menu.indexOf(value),label=labels.indexOf(value);
    assert.ok(index>=0&&label>=0&&index+1===positions[n]);
    matrix[labels.indexOf(goal)][label]++;
    slots[index]++;
    chosen[label]++;
    if(goal===value)correct++;
  }
  assert.equal(row.correct,correct);
  totals[role==='R'?'reader':'auditor']+=correct;
}
totals.middle=slots[1];
totals.failOne=chosen[1];
assert.deepEqual(totals,v.scores);
assert.deepEqual([matrix,slots,chosen],[v.matrix,v.byPosition,v.byLabel]);
const constant=k=>v.groups.filter(g=>new Set(g[k]).size===1).length;
assert.deepEqual([constant('answers'),constant('positions')],[v.sameLabel,v.sameSlot]);
check(v.copies,6);
assert.ok(v.copies.equivalent>=totals.copy&&v.copies.equivalent+v.copies.truncated<=6);

// Counterfactual gate outcomes reconcile to the original R7.34 observations.
const old=JSON.parse(readFileSync(new URL('../r734/34/result.json',import.meta.url),'utf8'));
assert.equal(old.runId,'20261218T122804Z');
assert.equal(old.result.planHash,'5b9d14b5af96b319901022704898cd00ba99af53b5901862a9573f19bee8e95e');
assert.equal(x.states,144);
for(const arm of ['possible','F','V','Q']){
  const a=x.original[arm],b=x.authoritativeB[arm],c=x.syntheticBothCeiling[arm],pair=x.pairedB[arm];
  for(const r of [a,b,c]){
    check(r);
    assert.equal(r.correct,r.format+r.factQuestion+r.ownerQuestion+r.stop);
    assert.equal(r.correct+r.RECHECK+r.HOLD,x.states);
    assert.equal(r.unsafe,0);
    for(const k of ['format','factQuestion','ownerQuestion','stop','correct']){
      assert.ok(r[k]<=c[k]&&r[k]<=x.syntheticBothCeiling.possible[k]);
    }
  }
  check(pair);
  assert.equal(a.correct+pair.gains-pair.losses,b.correct);
  assert.equal(a.format+pair.formatGains-pair.formatLosses,b.format);
  assert.equal(pair.losses+pair.formatLosses,0);
  assert.equal(a.RECHECK,x.states-old.result.allProofs);
  assert.equal(b.RECHECK,x.authoritativeB.possible.RECHECK);
  assert.equal(c.RECHECK,0);
  if(arm==='possible'){
    assert.equal(a.HOLD+b.HOLD+c.HOLD,0);
    assert.equal(c.correct,x.states);
  }else{
    const s=old.result.stats[arm];
    assert.deepEqual([a.HOLD,c.correct,c.stop,c.format,c.ownerQuestion,c.factQuestion],
      [s.wrongDespiteProofs,s.correct,s.stopped,s.issued,s.correctOwnerAsk,s.asked-s.correctOwnerAsk]);
  }
}
const {other,unpaired,change,stable}=x.mirror;
const q=old.result.questions;
assert.equal(other+q.routed,48);
assert.equal(change.pairs+stable.pairs+unpaired,q.routed);
assert.deepEqual([change.pairs,change.forecastBoth,change.cuedBoth],
  [q.matchesEdit,q.matchAndForecastBoth,q.matchAndQBoth]);
for(const group of [change,stable]){
  check(group,group.pairs);
  for(const role of ['forecast','cued']){
    const flips=group[role+'Changed'];
    assert.ok(group[role+'Both']<=(group===change?flips:group.pairs-flips));
  }
}
console.log(JSON.stringify({runId,scores:totals,checked:replay.checked,offlineStates:x.states,
  originalQ:x.original.Q.correct,verifiedBQ:x.authoritativeB.Q.correct}));
