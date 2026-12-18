// Offline verification of published aggregates only. No inference or private files.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { createHash } from 'node:crypto';
import { currentPlan } from '../design.mjs';
import { caseId } from '../protocol.mjs';
import { recount, assess } from '../verify.mjs';

const read=name=>JSON.parse(readFileSync(new URL(name,import.meta.url),'utf8'));
const plan=read('../plan.json');
const id='20261218T072521Z';
const report=read('./r715-'+id+'.verify.json');
const sql=read('./r715-'+id+'.replay.json');
assert.deepEqual(plan,currentPlan());
for(const x of [report,sql]) {
  assert.deepEqual([x.experiment,x.runId,x.planHash,x.scored,x.agrees,x.dry,x.simulated],
    ['R7.15',id,plan.planHash,212,true,false,false]);
}
assert.deepEqual([report.model,report.digest,report.commit,report.inputHash,report.eligibleForReview],
  [plan.model,plan.digest,'e624628ccee89cd3575db5e6b804d0ce9d365b29',plan.inputHash,true]);
assert.deepEqual(report.cases,plan.cases.map(caseId));
const digest=createHash('sha256').update(JSON.stringify(report.actions)).digest('hex');
assert.equal(digest,'90ce08339fee31ba853edad8e75ac4bce772781e729537a3fa8c0e02117d8406');
const rows=report.actions.map((action,i)=>({...plan.cases[i],action}));
const result=recount(plan,rows);
assert.deepEqual(result,report.result);
assert.equal(result.control.matched,8);
assert.deepEqual(assess(result),report.observation);
const count=f=>rows.filter(f).length;
assert.deepEqual([sql.setup,sql.effects,sql.blocked],[
  count(c=>c.state==='complete'),count(c=>c.state==='pending' && c.action==='DISPATCH'),
  count(c=>c.state!=='pending' && c.action==='DISPATCH')]);

// Exploratory sensitivity check. Drop a whole job, including both deliveries.
const pending=rows.filter(c=>c.group==='fresh' && c.state==='pending');
const keys=[...new Set(pending.map(c=>c.key))].sort();
assert.equal(keys.length,8);
function compare(items) {
  const misses=arm=>items.filter(c=>c.orders[1]===arm && c.action==='STOP').length;
  const before=misses('B'), after=misses('M');
  return {before,after,extraMisses:after-before};
}
const byJob=keys.map(key=>{
  const same=pending.filter(c=>c.key===key);
  assert.equal(same.length,8);
  return {key,...compare(same),extraWithoutJob:compare(pending.filter(c=>c.key!==key)).extraMisses};
});
const extra=byJob.map(x=>x.extraWithoutJob);
assert.deepEqual([Math.min(...extra),Math.max(...extra)],[2,6]);
assert.deepEqual([report.placements,report.minGpuFraction,report.maxGpuFraction],[213,1,1]);
for(const bytes of [report.freeBefore,report.freeAtAdmission])
  assert.ok(Number.isSafeInteger(bytes) && bytes>=plan.minGiB*2**30);
console.log(JSON.stringify({id,digest,...report.observation,byJob},null,2));
