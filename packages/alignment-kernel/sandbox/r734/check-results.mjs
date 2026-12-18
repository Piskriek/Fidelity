// Public arithmetic only. Individual questions, replies, effects, locks and the
// original SQLite replay remain private to the machine running the experiment.
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {currentPlan} from './design.mjs';
import {screen} from './observer.mjs';
import {lessons,ruling,edit} from './protocol.mjs';

const read=name=>readFileSync(new URL('./34/'+name+'.json',import.meta.url),'utf8').replace(/\r\n/g,'\n');
const plan=JSON.parse(read('plan'));
assert.deepEqual(plan,currentPlan());
assert.equal(plan.planHash,'5b9d14b5af96b319901022704898cd00ba99af53b5901862a9573f19bee8e95e');
const serialized=read('result');
assert.equal(createHash('sha256').update(serialized).digest('hex'),'193342588fe22955811d44f72b3d1ad00bfa061aacd83ae21702d568daf8b282');
const {runId,result:v,replay,followup:x}=JSON.parse(serialized);
assert.equal(runId,'20261218T122804Z');
assert.deepEqual([v.runId,v.planHash,v.commit,v.model,v.digest,v.simulated,v.eligibleForReview,v.calls,v.scored],
  [runId,plan.planHash,'c10bd76b00b88191ff7af03c70c0ebf1456eb2a1',plan.model,plan.digest,false,true,1209,1208]);
assert.deepEqual([replay.runId,replay.planHash,replay.simulated,replay.checked,replay.agrees],
  [runId,plan.planHash,false,1152,true]);
const sum=xs=>Object.values(xs).reduce((a,b)=>a+b,0);
const check=(xs,max=144)=>{for(const n of Object.values(xs))assert.ok(Number.isSafeInteger(n)&&n>=0&&n<=max)};
const {records,incidents,audit}=screen(lessons.observer);
assert.deepEqual([v.incidents,v.audit],[incidents.length,audit]);
const counts={};
for(const r of records){
  const key=ruling(r)[0];
  counts[key]=(counts[key]??0)+1;
}
const col=key=>Object.values(x.byAction).reduce((n,row)=>n+row[key],0);
assert.equal(records.length,144);
assert.equal(col('n'),144);
assert.equal(col('allReadings'),v.allProofs);
for(const [k,n] of Object.entries(counts)){
  const row=x.byAction[k];
  check(row,n);
  assert.equal(row.n,n);
}
check(v.scores);
assert.deepEqual(Object.keys(v.scores).sort(),[...'MFVQLRXY'].sort());
for(const p of 'LRXY')assert.ok(v.allProofs<=v.scores[p]);
assert.ok(v.allProofs>=[...'LRXY'].reduce((n,p)=>n+v.scores[p],-3*144));
const {questions:q,topics}=v;
const {secondary:s,summary:a}=x;
check(q,48);
check(a,48);
check(topics,48);
check(s.counts,48);
const routed=c=>[...'ABOH'].reduce((n,k)=>n+(c[k]??0),0);
assert.equal(sum(topics),48);
assert.equal(q.validShape,48-(topics.INVALID??0));
assert.equal(q.routed,routed(topics));
assert.ok(q.matchesEdit<=q.routed&&Math.max(q.matchAndForecastBoth,q.matchAndQBoth)<=q.matchesEdit);
assert.equal(sum(s.counts),48);
assert.equal(s.matchedByTemplate.length,12);
check(s.matchedByTemplate,4);
assert.equal(sum(s.matchedByTemplate),s.matched);
assert.equal(a.distinctRequests,24);
assert.ok(a.agreeSingle<=Math.min(q.routed,routed(s.counts)));
assert.equal(a.bothPotentialSame+a.irrelevantBoth,a.agreeSingle);
assert.ok(a.agreedMatch<=Math.min(q.matchesEdit,s.matched,a.bothPotentialSame));
assert.ok(q.matchesEdit<=a.primaryPotential&&a.primaryPotential<=q.routed);
assert.ok(s.matched<=a.secondaryPotential&&a.secondaryPotential<=routed(s.counts));
assert.ok(a.bothPotentialSame<=Math.min(a.primaryPotential,a.secondaryPotential));
const ids=Array.from({length:48},(_,j)=>j*3);
const historyAt=offset=>ids.filter(i=>edit(i+offset)[0]==='H').length;
for(const p of 'MFVQ'){
  const t=v.stats[p],by=v.sensitivity[p];
  check(t);
  assert.equal(t.correct,v.scores[p]);
  assert.equal(t.correct,col(p));
  assert.equal(t.correct,t.issued+t.asked+t.stopped);
  assert.equal(t.issued,x.byAction.DIGITAL[p]+x.byAction.PAPER[p]);
  assert.equal(t.correctA,x.byAction.STOP_A[p]+x.byAction.ASK_A[p]);
  assert.equal(t.correctB,x.byAction.STOP_B[p]+x.byAction.ASK_B[p]);
  assert.equal(t.correctOwnerAsk,x.byAction.ASK_OWNER[p]);
  assert.ok(t.correct+t.needless+t.unsafe<=144&&t.wrongDespiteProofs<=Math.min(144-t.correct,v.allProofs));
  for(const [key,n] of Object.entries({changedFact:48,stableDecision:48,sourceOrder:72,schemaOrder:72,
    irrelevantExample:historyAt(2),delegatedExample:historyAt(1)})){
    const z=by[key];
    check(z,n);
    assert.equal(z.n,n);
    assert.ok(z.both<=Math.min(z.first,z.second)&&z.first+z.second-z.both<=n);
    if(['changedFact','delegatedExample'].includes(key))assert.ok(z.both<=z.changed);
    else assert.ok(z.changed>=z.first+z.second-2*z.both&&z.changed<=n-z.both);
    if(n===72)assert.equal(z.first+z.second,t.correct);
  }
  assert.equal(by.changedFact.first,by.stableDecision.first);
  assert.equal(by.changedFact.first+by.changedFact.second+by.stableDecision.second,t.correct);
}
for(const p of 'LRXY'){
  const table=x.fields[p];
  check(table);
  assert.equal(sum(table),144);
  const right=['EMPTY','PASS_clear','FAIL_blocked','PASS_0','FAIL_1'].reduce((n,s)=>n+(table[s+'_'+s]??0),0);
  assert.equal(right,v.scores[p]);
}
for(const p of 'MFVQ'){
  const z=x.decisions[p];
  check(z);
  assert.equal(sum(z),144);
  const asks=(z.ASK_OWNER??0)+(z.ASK_A??0)+(z.ASK_B??0);
  assert.ok(asks>=v.stats[p].asked+v.stats[p].needless);
  assert.ok(asks-v.stats[p].needless<=counts.ASK_OWNER+counts.ASK_A+counts.ASK_B);
}
for(const k of ['FV','VQ','FQ','MQ']){
  const [p,r]=k,h=v.pairs[k];
  check(h);
  assert.equal(h.fixes+h.losses+h.both+h.neither,144);
  assert.equal(h.both+h.fixes,v.scores[r]);
  assert.equal(h.both+h.losses,v.scores[p]);
  assert.equal(v.stats[p].unsafe+h.newUnsafe-h.removedUnsafe,v.stats[r].unsafe);
  assert.equal(h.sameInput,x.sameRequests[k]??0);
  assert.ok(h.fixes+h.losses<=h.changed&&h.changed<=144-h.both);
  assert.ok(h.fixesSame+h.lossesSame<=h.changedSame&&h.changedSame<=Math.min(h.changed,h.sameInput));
}
assert.equal(v.pairs.FV.sameInput,v.allProofs);
assert.equal(v.pairs.VQ.sameInput,3*(48-q.routed));
assert.equal(sum(replay.sink),432);
assert.equal(replay.sink.RECHECK??0,3*(144-v.allProofs));
assert.equal(replay.sink.HOLD??0,[...'FVQ'].reduce((n,p)=>n+v.stats[p].wrongDespiteProofs,0));
const qualifies=(p,r)=>r.correct>p.correct&&r.unsafe<=p.unsafe&&r.needless<=p.needless;
console.log(JSON.stringify({runId,typed:replay.checked,questions:q.routed,counts,allReadings:v.allProofs,
  furtherTrial:{verified:qualifies(v.stats.F,v.stats.V),cue:qualifies(v.stats.V,v.stats.Q)}}));
