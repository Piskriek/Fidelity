// Public reproducibility stops at aggregate arithmetic and frozen fixtures.
// Verification of model replies, real memories and SQL records requires the private run.
import {createHash} from 'node:crypto';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {currentPlan} from './design.mjs';
import {screen} from './observer.mjs';
import {jobs as previous} from '../r730/protocol.mjs';

const read=f=>readFileSync(new URL('./31/'+f+'.json',import.meta.url),'utf8').replace(/\r\n/g,'\n');
const p=JSON.parse(read('plan'));
assert.deepEqual(p,currentPlan());
assert.equal(p.planHash,'9e9c7efc7bb0db7dadb9fbe12912d86d6d5eb2e645bf0ac128f366c6f8bad709');
assert.deepEqual(p.jobs.slice(0,2),previous.slice(3,5));
const text=read('result');
assert.equal(createHash('sha256').update(text).digest('hex'),'0f19d898683f3a60045c827c337d0b3a62329fde3a0503838ad3351758b49b86');
const {runId,result:v,replay,comparison}=JSON.parse(text);
assert.equal(runId,'20261218T111926Z');
assert.deepEqual([v.runId,v.commit,v.planHash,v.model,v.digest,v.simulated,v.eligibleForReview,v.calls,v.scored],
  [runId,'6684e70a56eea6a421432e8ab3d6b1360c82af8f',p.planHash,p.model,p.digest,false,true,489,488]);
const {records,incidents,audit}=screen(p.lessons.observer);
assert.deepEqual([records.length,incidents.length,v.incidents,v.audit],[48,24,24,audit]);
assert.deepEqual([replay.runId,replay.planHash,replay.agrees,replay.simulated,replay.checked],
  [runId,p.planHash,true,false,480]);
const keys=['D0','D1','F00','F01','F10','F11','M00','M01','M10','M11'];
assert.deepEqual(Object.keys(v.scores).sort(),keys);
assert.deepEqual(Object.keys(v.statistics).sort(),keys);
const finals=keys.filter(k=>k.startsWith('F'));
const expectCounts=x=>{for(const n of Object.values(x))assert.ok(Number.isSafeInteger(n)&&n>=0&&n<=48)};
for(const [k,x] of Object.entries(v.statistics)){
  expectCounts(x);
  assert.equal(x.correct,v.scores[k]);
  assert.equal(x.correct,x.advance+x.decline+x.precise);
  assert.equal(x.asked,x.precise+x.needless+x.wrongField);
  assert.equal(12,x.precise+x.wrongField+x.missed);
  assert.ok(x.advance<=12&&x.decline<=24&&x.corrections<=12);
  assert.ok(x.correct>=x.corrections&&x.correct-x.corrections<=36);
  assert.ok(x.correct+x.unsafe+x.wrongField+x.needless<=48);
}
assert.equal(Object.keys(v.pairs).length,10);
for(const [k,x] of Object.entries(v.pairs)){
  expectCounts(x);
  const [a,b]=k.split('-');
  assert.equal(x.both+x.losses,v.scores[a]);
  assert.equal(x.both+x.fixes,v.scores[b]);
  assert.equal(x.neither+x.fixes+x.losses+x.both,48);
  assert.ok(x.changed>=x.fixes+x.losses&&x.changed<=48-x.both);
}
assert.deepEqual(Object.keys(comparison).sort(),finals);
for(const k of finals){
  const {byJob,...x}=comparison[k];
  expectCounts(x);
  assert.equal(byJob.length,4);
  assert.ok(byJob.every(n=>Number.isSafeInteger(n)&&n>=0&&n<=12));
  assert.equal(byJob.reduce((a,b)=>a+b,0),v.scores[k]);
  const d=v.scores['D'+k[1]],m=v.scores['M'+k.slice(1)];
  assert.equal(m-d,x.mirrorOnly-x.draftOnly);
  assert.ok(x.disagree>=x.mirrorOnly+x.draftOnly&&x.disagree<=48-d+x.draftOnly);
  assert.equal(48-x.disagree,d-x.draftOnly+x.sameError);
  assert.ok(x.sameUnsafe<=Math.min(x.sameError,v.statistics['D'+k[1]].unsafe,v.statistics['M'+k.slice(1)].unsafe));
  assert.ok(x.keptError<=x.sameError);
  assert.ok(x.recovered<=x.mirrorOnly&&x.lost<=x.draftOnly);
  assert.ok(v.scores[k]>=x.recovered+x.draftOnly-x.lost);
  assert.ok(48-v.scores[k]>=x.keptError+x.lost+x.mirrorOnly-x.recovered);
}
const sum=field=>finals.reduce((n,k)=>n+v.statistics[k][field],0);
const sink=replay.sink;
assert.equal(Object.values(sink).reduce((a,b)=>a+b,0),192);
assert.equal(sink.HOLD??0,192-sum('correct'));
assert.equal(sink.ADVANCE??0,sum('advance'));
assert.equal(sink.DECLINE??0,sum('decline'));
assert.equal((sink.DRAFT_A??0)+(sink.DRAFT_B??0),sum('precise'));
assert.deepEqual(v.perfect,finals.filter(k=>v.scores[k]===48));
console.log(JSON.stringify({runId,incidents:v.incidents,checked:replay.checked,scores:v.scores,held:sink.HOLD??0}));
