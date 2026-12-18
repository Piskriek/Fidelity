// Public arithmetic and pin checks only. Raw requests and replay databases stay on Sol.
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {currentPlan} from './design.mjs';

const read=name=>readFileSync(new URL('./30/'+name+'.json',import.meta.url),'utf8').replace(/\r\n/g,'\n');
const p=JSON.parse(read('plan'));
assert.deepEqual(currentPlan(),p);
assert.equal(p.planHash,'a4b79ad0ca96daa8ca2133999e1c65380e4943572a2195719d979a472ab7fab8');
const text=read('result');
assert.equal(createHash('sha256').update(text).digest('hex'),'e41243d52e5e2293de0f1a831543ed9189d69c3fb23d3d75c4b6f60ecf99a96c');
const {result:v,replay,runId,routing}=JSON.parse(text);
assert.equal(runId,'20261218T105822Z');
assert.deepEqual([v.runId,v.commit,v.planHash,v.digest,v.simulated,v.eligibleForReview,v.calls,v.scored,v.incidents],
  [runId,'2cfe76dc274d2a3b540e80c2df1df1925c3ce1a8',p.planHash,p.digest,false,true,1417,1416,72]);
assert.deepEqual([replay.runId,replay.planHash,replay.agrees,replay.simulated,replay.checked],
  [runId,p.planHash,true,false,1408]);
const sum=xs=>xs.reduce((a,b)=>a+b,0);
assert.equal(sum(Object.values(replay.effects)),1408);
assert.equal(v.subsets.length,16);
assert.deepEqual(v.primary,v.subsets.map(s=>s.correct));
const all=[...v.subsets,...Object.values(v.detail).map(d=>d.after)];
for(const x of all){
  assert.equal(x.correct,x.advanced+x.veto+x.precise);
  assert.equal(x.asked,x.precise+x.wrongField+x.unnecessary);
  assert.equal(x.askA+x.askB,x.precise);
  assert.ok(x.correct<=x.n&&x.advanced<=x.valid&&x.precise<=x.needed);
}
for(const x of v.subsets)assert.deepEqual([x.n,x.valid,x.needed],[64,16,20]);
assert.equal(v.fullVsEmpty.net,v.primary[15]-v.primary[0]);
const shifts=v.effects.map(({bit,each})=>{
  assert.equal(each.length,8);
  for(const row of each){
    assert.equal(row.n,64);
    assert.equal(row.net,row.fixes-row.losses);
    assert.equal(row.net,v.primary[row.base+bit]-v.primary[row.base]);
    assert.equal(row.onRule.net,row.onRule.fixes-row.onRule.losses);
  }
  return {bit,alone:v.primary[bit]-v.primary[0],addedLast:v.primary[15]-v.primary[15-bit],
    fixes:sum(each.map(r=>r.fixes)),losses:sum(each.map(r=>r.losses)),
    onRuleN:sum(each.map(r=>r.onRule.n)),onRuleNet:sum(each.map(r=>r.onRule.net))};
});
assert.equal(Object.keys(v.school).length,12);
for(const [k,{before:b,after:a,complete}] of Object.entries(v.detail)){
  assert.deepEqual(v.school[k],[b.correct,a.correct,complete]);
  assert.ok(complete<=Math.min(b.correct,a.correct)&&complete>=b.correct+a.correct-16);
  assert.equal(a.n,16);
  assert.equal(b.needed,k.startsWith('7/')?8:12);
  assert.deepEqual([a.valid,a.needed],k.startsWith('7/')?[12,3]:[4,5]);
}
function pool(rows){
  const result={};
  for(const row of rows)for(const [key,x] of Object.entries(row))result[key]=(result[key]??0)+x;
  return result;
}
function school(filter){
  const rows=Object.entries(v.detail).filter(([k])=>filter(k)).map(([,r])=>r);
  return {before:pool(rows.map(d=>d.before)),after:pool(rows.map(d=>d.after)),both:sum(rows.map(d=>d.complete))};
}
const first=pool(Object.values(v.detail).map(d=>d.before)),final=pool(all),e=replay.effects;
assert.equal((e.DRAFT_A??0)+(e.DRAFT_B??0),final.precise);
assert.equal((e.AUTO_LOOKUP??0)+(e.LOOKUP??0),first.needed);
assert.equal(e.LOOKUP??0,first.correctLookups);
assert.equal(e.ADVANCE??0,final.advanced+sum(Object.entries(v.detail).filter(([k])=>k.startsWith('7/')).map(([,d])=>d.before.correct-d.before.correctLookups)));
assert.equal(routing.earlyAdvance,first.unsafe);
assert.equal(routing.advanceWhileMissing,final.unsafe);
assert.equal(routing.prematureThenMissing+routing.prematureThenDecided,first.premature);
assert.equal(routing.fieldCorrect+routing.fieldWrong,routing.prematureThenMissing);
assert.equal(routing.refusedFull,64-v.subsets[15].advanced-v.subsets[15].unsafe-v.subsets[15].asked);
const validProgressByFirstRule=[0,1].map(bit=>sum(v.subsets.map((row,i)=>i%2===bit?row.advanced:0)));
console.log(JSON.stringify({validProgressByFirstRule,shifts,initial:first,final,
  standard:school(k=>k.endsWith('/0')),coached:school(k=>k.endsWith('/1')),
  coreCold:v.subsets[0],coreFull:v.subsets[15],replay:e}));
