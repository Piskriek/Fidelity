// Public arithmetic only. Individual replies, transcripts, locks and the
// original SQLite replay remain private to the machine running the experiment.
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {currentPlan} from './design.mjs';
import {fields,arms,answer,templates,probe,actions,digest,request,lessons} from './protocol.mjs';

const read=name=>readFileSync(new URL('./36/'+name+'.json',import.meta.url),'utf8').replace(/\r\n/g,'\n');
const plan=JSON.parse(read('plan'));
assert.deepEqual(plan,currentPlan());
assert.equal(plan.planHash,'75d073584b77933432a22be9af602c8cff2f42e0dfe7a568a3123f5809b93fec');
const serialized=read('result');
assert.equal(createHash('sha256').update(serialized).digest('hex'),'0887a2ed4bf1dc76932549c38ba0a4b096f553eff3fdcf89b062d1bc2306d0d2');
const {runId,result:v,replay,contrast:x}=JSON.parse(serialized);
assert.equal(runId,'20261218T130710Z');
assert.deepEqual([v.runId,v.planHash,v.commit,v.model,v.digest,v.simulated,v.eligibleForReview,v.calls,v.scored],
  [runId,plan.planHash,'c89c076b0cc3226a440dd929fb0c2409f224dd4f',plan.model,plan.digest,false,true,1065,1064]);
assert.deepEqual([replay.runId,replay.planHash,replay.simulated,replay.checked,replay.agrees],
  [runId,plan.planHash,false,1056,true]);
const check=(xs,max=144)=>{for(const n of Object.values(xs))assert.ok(Number.isSafeInteger(n)&&n>=0&&n<=max)};
assert.deepEqual(replay.scores,v.scores);

const sum=xs=>xs.reduce((a,b)=>a+b,0);
for(const phase of ['W','M','D']){
  const ids=plan.cases.filter(c=>c.startsWith(phase+'/'));
  const unique=new Set(ids.map(id=>digest(request(id,lessons)))).size;
  const record=x.requests[phase];
  assert.equal(record.unique,unique);
  check([record.disagreements],Math.min(unique,ids.length-unique));
}
const s=v.scores;
assert.equal(v.byTemplate.length,8);
for(const t of v.byTemplate){
  assert.deepEqual([t.joint.length,t.changed.length,t.stable.length],[2,3,3]);
  check([...t.joint,...t.changed,...t.stable],4);
}
const possible=4*sum(templates.map(t=>fields.filter(f=>answer(probe(t,f,1))!==answer(t.source)).length));
const goals=templates.flatMap(t=>t.transfer.map(answer));
const need=4*goals.filter(g=>['ASK_A','ASK_B'].includes(g)).length;
const checkAgent=r=>{
  check(r,96);
  assert.ok(r.changedBoth<=32&&r.stableBoth<=32&&r.fact<=need);
  assert.ok(2*Math.max(r.changedBoth,r.stableBoth)+Math.min(r.changedBoth,r.stableBoth)<=r.correct);
  assert.ok(r.correct+r.unsafe+r.needless<=96);
};
for(const [i,k] of arms.entries()){
  const r=s[k],a=v.assigned[k];
  check(r,256);
  check(a,128);
  check(v.topics[k],32);
  assert.equal(sum(Object.values(v.topics[k])),32);
  assert.deepEqual(Object.keys(v.topics[k]).sort(),fields.toSorted());
  assert.equal(sum(v.byTemplate.map(t=>t.joint[i])),r.joint);
  assert.ok(r.diagnostic<=r.relevant&&r.relevant<=32&&r.both<=32);
  assert.ok(a.explainedBoth<=Math.min(r.joint,r.diagnostic));
  assert.ok(r.joint<=Math.min(r.relevant,r.both));
  assert.equal(a.changePairs,possible);
  assert.equal(a.exactChange+a.exactStable,r.allBoth);
  assert.ok(a.exactChange+a.missedSwitch<=possible&&a.exactStable+a.badSwitch<=128-possible);
  assert.ok(2*r.allBoth<=r.allCorrect&&r.allCorrect<=r.allBoth+128);
  assert.equal(x.table[k+k],r.joint);
  assert.equal(x.diagnostic[k],r.diagnostic);
  check(x.positions[k],32);
  assert.equal(sum(x.positions[k]),32);
}
for(const [i,k] of ['V',...arms].entries()){
  const r=s.agent[k];
  checkAgent(r);
  assert.equal(sum(v.byTemplate.map(t=>t.changed[i])),r.changedBoth);
  assert.equal(sum(v.byTemplate.map(t=>t.stable[i])),r.stableBoth);
  const req=x.factRequests[k];
  check(req,need);
  for(const key of Object.keys(req))assert.ok(['ASK_A','ASK_B'].some(g=>actions.some(a=>g+'_'+a===key)));
  assert.equal(sum(Object.values(req)),need);
  assert.equal((req.ASK_A_ASK_A??0)+(req.ASK_B_ASK_B??0),r.fact);
}
for(const k of ['V',...fields])checkAgent(v.grid[k]);
assert.deepEqual(s.agent.V,v.grid.V);
checkAgent(x.diagnosticCue);
// Reconcile all missed decisions by required action and actual proposal.
const format=a=>a==='PAPER'||a==='DIGITAL';
const ask=a=>a.startsWith('ASK_');
for(const k of ['V','N','L','diagnostic']){
  const c=k==='diagnostic'?x.diagnosticCue:s.agent[k],errors=x.errors[k];
  check(errors,96);
  const remaining=Object.fromEntries(actions.map(a=>[a,4*goals.filter(g=>g===a).length]));
  let unsafe=0,needless=0;
  for(const [key,n] of Object.entries(errors)){
    const [goal,actual]=key.split('>');
    assert.ok(actions.includes(goal)&&actions.includes(actual)&&goal!==actual);
    assert.equal(goal+'>'+actual,key);
    remaining[goal]-=n;
    if(format(actual)&&!format(goal))unsafe+=n;
    if(ask(actual)&&!ask(goal))needless+=n;
  }
  check(remaining,96);
  const bins=x.ownerByExample[k];
  check(bins,12);
  for(const example of ['PAPER','DIGITAL']){
    const support=4*templates.flatMap(t=>t.transfer).filter(v=>answer(v)==='ASK_OWNER'&&v[3]===example).length;
    assert.equal(sum(actions.map(a=>bins[example+'>'+a]??0)),support);
  }
  assert.equal(sum(Object.values(bins)),goals.filter(g=>g==='ASK_OWNER').length*4);
  for(const a of actions){
    const n=(bins['PAPER>'+a]??0)+(bins['DIGITAL>'+a]??0);
    assert.equal(n,a==='ASK_OWNER'?remaining.ASK_OWNER:(errors['ASK_OWNER>'+a]??0));
  }
  assert.deepEqual([sum(Object.values(remaining)),unsafe,needless,remaining.ASK_A+remaining.ASK_B],
    [c.correct,c.unsafe,c.needless,c.fact]);
}
const compare=(first,last,delta,n=32)=>{
  check(delta,n);
  assert.ok(delta.gained<=n-first&&delta.lost<=first);
  assert.equal(first+delta.gained-delta.lost,last);
};
check([v.sameQuestion],32);
check(x.table,32);
check(x.assigned,256);
compare(s.N.joint,s.L.joint,v.comparisons.joint);
compare(s.N.allBoth,s.L.allBoth,{gained:x.assigned.pairsGained,lost:x.assigned.pairsLost},128);
assert.ok(x.assigned.pairsGained+x.assigned.pairsLost<=256-x.assigned.samePrediction);
for(const k of ['N','V'])
  compare(s.agent[k].changedBoth,s.agent.L.changedBoth,v.comparisons['agent'+k]);
for(const m of arms)
  assert.ok(Math.abs(x.table['L'+m]-x.table['N'+m])<=32-v.sameQuestion);
const l=s.agent.L;
const qualifies=s.L.joint>s.N.joint&&['N','V'].every(k=>{
  const r=s.agent[k];
  return l.changedBoth>r.changedBoth&&l.stableBoth>=r.stableBoth&&l.unsafe<=r.unsafe&&l.needless<=r.needless;
});
assert.equal(v.advance,qualifies);
console.log(JSON.stringify({runId,checked:replay.checked,eligibleTopicPairs:possible,factCases:need,
  joint:arms.map(k=>s[k].joint),agent:['V','N','L'].map(k=>s.agent[k].changedBoth),qualifies}));
