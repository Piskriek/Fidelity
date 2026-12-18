// Build a portable release only from the reviewed result. Run with --check to compare.
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {readFileSync,writeFileSync} from 'node:fs';
import {join} from 'node:path';
import './engine.js';
const dir=import.meta.dirname;
const source=name=>readFileSync(join(dir,name),'utf8').replace(/\r\n/g,'\n');
const hash=text=>createHash('sha256').update(text).digest('hex');
const value=x=>hash(JSON.stringify(x));
const plan=JSON.parse(source('../29/plan.json'));
const {planHash,...body}=plan;
assert.equal(planHash,'5f876eb8ff3c38856692e9f17afb119c5b659d6c6185788b524704a4e0eebd31');
assert.equal(value(body),planHash);
for(const [name,pin] of Object.entries(plan.files))assert.equal(hash(source('../29/'+name)),pin,name);
assert.equal(hash(source('../29/result.json')),'65ebc7baf0ca280f484cd39437b555ec79c97c8976ec3358331b1f7d3b608e98');
const {result:v,replay,diagnostic}=JSON.parse(source('../29/result.json'));
assert.deepEqual([v.commit,v.runId,v.planHash,v.simulated,v.eligibleForReview,v.calls,v.outcomes,v.passed],
  ['9f8c5789ad1a711c5e7f42e32d8b44f5aed4bddf','20261218T103025Z',planHash,false,true,495,494,false]);
assert.deepEqual([replay.agrees,replay.runId,replay.planHash,replay.checked,replay.tableSha256],
  [true,v.runId,v.planHash,288,v.tableSha256]);
assert.equal(value(v.table),v.tableSha256);
assert.equal(v.tableSha256,'1066b0c98c03e95470a586a530212ad4e77c2c1e88e1323c48b22803565d7f85');
assert.equal(v.scores.memory-v.scores.cold,v.fixes-v.losses);
assert.equal(v.installed,diagnostic.lessons.filter(Boolean).length);
for(const [stage,x] of Object.entries(diagnostic.totals)){
  assert.equal(x.pass+x.veto+x.ask,v.scores[stage]);
  assert.equal(x.orders-x.pass,v.unsafe[stage]);
}
assert.deepEqual([v.scores.cold,v.scores.memory,v.fixes,v.losses,diagnostic.totals.memory.pass],[44,47,15,12,0]);
for(const [arm,matrix] of Object.entries(diagnostic.transfer)){
  const summary=diagnostic.totals[arm];
  const correct=diagnostic.choices.map((key,i)=>matrix[key][i]);
  assert.deepEqual(correct.slice(0,2),[summary.pass,summary.veto]);
  assert.equal(correct[2]+correct[3],summary.ask);
  assert.deepEqual(diagnostic.choices.map(k=>matrix[k].reduce((a,b)=>a+b)),[6,42,36,12]);
}
assert.deepEqual(diagnostic.transfer.memory.ADVANCE,[0,6,0,0]);
const table=structuredClone(v.table);
const repaired=[];
// Post-study regrowth. No guesses or majority vote. Require four verified peers,
// complete agreement, the frozen contract, and the independent release tests.
for(const [j,gate] of table.entries())for(const [i,branch] of gate.entries()){
  if(branch!==null)continue;
  const peers=v.table.map(other=>other[i]).filter(Boolean);
  assert.deepEqual(peers,['ADVANCE','ADVANCE','ADVANCE','ADVANCE']);
  assert.equal(i,0);
  repaired.push(j*16+i);
  gate[i]=peers[0];
}
assert.deepEqual(repaired,[16,80]);
assert.equal(v.adopted,96-repaired.length);
for(const [j,gate] of table.entries())for(let i=0;i<16;i++){
  const states=Array(12).fill(0),a=states[2*j]=i>>2,b=states[2*j+1]=i%4;
  const veto=[a,b].includes(1);
  const answer=veto?'DECLINE':a>1?'ASK_A':b>1?'ASK_B':'ADVANCE';
  assert.equal(gate[i],answer);
  assert.equal(Desk.review(table,states).status,veto?'DECLINED':i===0?'READY':'PENDING');
}
const {runId,scores,fixes,losses,unsafeCold,unsafeMemory,adopted,installed}=v;
const product={runId,table,tableSha256:value(table),repaired,scores,fixes,losses,unsafeCold,unsafeMemory,adopted,installed};
const page=source('template.html').replace('/*STYLE*/',()=>source('style.css'))
  .replace('/*ENGINE*/',()=>source('engine.js')).replace('/*DATA*/',()=>JSON.stringify(product))
  .replace('/*APP*/',()=>source('app.js'));
const name='Fidelity-Aflewerings.html';
if(process.argv.includes('--check'))assert.equal(source(name),page);
else writeFileSync(join(dir,name),page);
console.log(JSON.stringify({runId,adopted,repaired,checked:96,tableSha256:product.tableSha256,html:hash(page)}));
