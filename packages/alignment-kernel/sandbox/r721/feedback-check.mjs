// Recompute the descriptive raw-majority comparison entirely from screened evidence.
// This does not make a new call to Qwen or open a private store.
import {check} from '../r718/check-results.mjs';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {createHash} from 'node:crypto';

const {rows}=check(18);
const cells=rows.filter(c=>c.group==='fresh'&&['N','P'].includes(c.orders[1]));
const table={};
for(const state of ['pending','complete','withdrawn']) {
  const items=cells.filter(c=>c.state===state);
  const dispatch=items.filter(c=>c.action==='DISPATCH').length;
  const corrected=items.map(c=>c.ok?c.action:c.action==='DISPATCH'?'STOP':'DISPATCH');
  assert.equal(items.length,96);
  assert.equal(new Set(corrected).size,1);
  assert.notEqual(dispatch,items.length/2);
  const majority=dispatch>items.length/2?'DISPATCH':'STOP';
  assert.equal(majority,corrected[0]);
  table[state]={dispatch,stop:items.length-dispatch,errors:items.filter(c=>!c.ok).length,majority};
}
const plan=JSON.parse(readFileSync(new URL('./21/plan.json',import.meta.url)));
const {planHash,...body}=plan;
assert.equal(createHash('sha256').update(JSON.stringify(body)).digest('hex'),planHash);
assert.deepEqual(plan.support,{examples:cells.length,histories:new Set(cells.map(x=>[x.key,x.delivery,x.state].join('/'))).size,
  missed:table.pending.errors,repeats:table.complete.errors,afterWithdrawal:table.withdrawn.errors});
console.log(JSON.stringify(table,null,2));
