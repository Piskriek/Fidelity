// Offline cross-check of public arithmetic, routing, source pins and synthetic screening.
// Private responses, SQLite records and actual stores are checked only on the original host.
import {createHash} from 'node:crypto';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {currentPlan} from './design.mjs';
import {screen} from './observer.mjs';
import {request,scenario,lessons,labels,fieldOf,seats,finals,decision} from './protocol.mjs';

function routes(){
  let count=0;
  for(const x of labels)for(const y of labels)for(const a of labels)for(const b of labels)for(const on of [0,1]){
   const h=new Map();
   for(const [k,choice] of Object.entries({L:x,R:y,X:a,Y:b,V:'ASK_A',T:'ASK_B',D:'ADVANCE'}))h.set(k+'/0/'+on,{choice,effect:{released:1,closed:0,pending:null}});
   for(const p of 'HI'){
   const q=request(p+'/0/'+on,scenario(0),lessons,h);
   assert.deepEqual(JSON.parse(q.user.split('Independent assessments ')[1]),{A:{reader:x,auditor:a},B:{reader:y,auditor:b}});
   count++;
   }
  }
  assert.equal(count,324);
}
routes();
const read=f=>readFileSync(new URL('./32/'+f+'.json',import.meta.url),'utf8').replace(/\r\n/g,'\n');
const p=JSON.parse(read('plan'));
assert.deepEqual(currentPlan(),p);
assert.equal(p.planHash,'2258cfc944e63635830c0047435cc7a5c3fff9170124eb818c53ca4aeaabae5a');
const text=read('result');
assert.equal(createHash('sha256').update(text).digest('hex'),'f5009706da23a7b9ae439662a18e18d499f507f66a3a4fbfa6857eb35dc61713');
const {runId,result:v,replay,advice}=JSON.parse(text);
assert.equal(runId,'20261218T113730Z');
assert.deepEqual([v.runId,v.commit,v.planHash,v.model,v.digest,v.simulated,v.eligibleForReview,v.calls,v.scored],
  [runId,'5a6f96356b1b3ff9da96ece69cba089c50742a79',p.planHash,p.model,p.digest,false,true,1257,1256]);
const {records,incidents,audit}=screen(lessons.observer);
assert.deepEqual([records.length,incidents.length,v.incidents,v.audit],[48,24,24,audit]);
assert.deepEqual([replay.runId,replay.planHash,replay.agrees,replay.simulated,replay.checked],
  [runId,p.planHash,true,false,1248]);
const counts=records.map(decision).reduce((a,k)=>{a[k]=(a[k]??0)+1;return a},{});
assert.deepEqual(counts,{ADVANCE:8,DECLINE_A:12,DECLINE_B:12,ASK_A:8,ASK_B:8});
const keys=Object.keys(seats).flatMap(p=>[p+'0',p+'1']).sort();
const last=keys.filter(k=>finals.includes(k[0]));
assert.deepEqual(Object.keys(v.scores).sort(),keys);
assert.deepEqual(Object.keys(v.statistics).sort(),keys.filter(k=>!fieldOf[k[0]]));
const check=x=>{for(const n of Object.values(x))assert.ok(Number.isSafeInteger(n)&&n>=0&&n<=48)};
check(v.scores);
for(const [k,x] of Object.entries(v.statistics)){
  check(x);
  assert.equal(x.correct,v.scores[k]);
  assert.equal(x.correct,x.advance+x.decline+x.precise);
  assert.equal(x.asked,x.precise+x.needless+x.wrongField);
  assert.equal(16,x.precise+x.wrongField+x.missed);
  assert.ok(x.advance<=8&&x.decline<=24);
  assert.ok(x.correct+x.unsafe+x.wrongField+x.needless<=48);
}
assert.equal(Object.keys(v.pairs).length,35);
for(const [k,x] of Object.entries(v.pairs)){
  check(x);
  const [a,b]=k.split('-');
  assert.equal(x.both+x.losses,v.scores[a]);
  assert.equal(x.both+x.fixes,v.scores[b]);
  assert.equal(x.neither+x.fixes+x.losses+x.both,48);
  assert.ok(x.changed>=x.fixes+x.losses&&x.changed<=48-x.both);
}
assert.equal(Object.keys(v.shared).length,8);
for(const [key,x] of Object.entries(v.shared)){
  check(x);
  const [p,z]=key;
  const delta=v.pairs['SV'.includes(p)?'F'+z+'-H'+z:'G'+z+'-I'+z];
  assert.ok(x.unsafe<=x.wrong&&x.wrong<=x.agree);
  assert.ok(x.unsafe<=Math.min(v.statistics['D'+z].unsafe,v.statistics[key].unsafe));
  assert.ok(x.retained<=x.wrong&&x.councilRetained+x.groupGoodAfterWrong<=x.wrong);
  assert.ok(x.groupBadAfterRight<=x.agree-x.wrong);
  assert.ok(x.extraFixes<=delta.fixes&&x.extraLosses<=delta.losses);
}
assert.equal(advice.length,2);
for(const [z,x] of advice.entries()){
  const {detail:d,...totals}=x;
  check(totals);
  check(d.finalB);
  check(d.wrongB);
  check(d.byJob);
  const total=counts=>Object.values(counts).reduce((a,b)=>a+b,0);
  assert.equal(total(d.finalB),20);
  assert.equal(total(d.wrongB),x.agreeWrongB);
  assert.equal(total(d.byJob),x.agreeWrongB);
  assert.equal(d.correctB,(d.finalB.DECLINE_B_DECLINE_B??0)+(d.finalB.ASK_B_ASK_B??0));
  assert.equal(d.unsafeWhenB,(d.finalB.DECLINE_B_ADVANCE??0)+(d.finalB.ASK_B_ADVANCE??0));
  assert.ok(d.unsafeWhenB<=v.statistics['I'+z].unsafe);
  assert.equal(x.correct+x.wrong+x.recheck,48);
  assert.equal(x.recheck,x.withheldRight+x.withheldWrong);
  assert.equal(x.correct,v.scores['I'+z]-x.withheldRight-x.lostVsI+x.fixedVsI);
  assert.ok(x.fixedVsI+x.lostVsI<=x.changedVsI);
  assert.ok(x.unsafe+x.needless<=x.wrong&&x.precise<=16&&x.precise<=x.correct);
}
const sum=field=>last.reduce((n,k)=>n+v.statistics[k][field],0);
const sink=replay.sink;
assert.equal(Object.values(sink).reduce((a,b)=>a+b,0),384);
assert.equal(sink.HOLD??0,384-sum('correct'));
assert.equal(sink.ADVANCE??0,sum('advance'));
assert.equal((sink.DECLINE_A??0)+(sink.DECLINE_B??0),sum('decline'));
assert.equal((sink.DRAFT_A??0)+(sink.DRAFT_B??0),sum('precise'));
assert.deepEqual(v.perfect,last.filter(k=>v.scores[k]===48));
console.log(JSON.stringify({runId,receiptTests:324,incidents:v.incidents,checked:replay.checked,
  final:last.map(k=>[k,v.scores[k]]),held:sink.HOLD??0,unsafe:sum('unsafe')}));
