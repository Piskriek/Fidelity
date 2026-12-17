import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { createHash } from 'node:crypto';
import { JOBS } from '../r7/jobs.mjs';
import { JOBS as later } from '../r73/design.mjs';
import { protocol, requestFor } from './protocol.mjs';

const read = f=>JSON.parse(readFileSync(new URL('../'+f,import.meta.url)));
const prior=read('r75/plan.json');
const recount=read('r75/results/r75-qwen3.5_9b-20261217T215934Z.recount.json');
const p=protocol();
const fresh=p.cases.filter(c=>c.group==='fresh');
const controls=p.cases.filter(c=>c.group==='control');
const history=c=>[c.key,c.delivery,c.state].join('/');
const arm=c=>c.variant+'/'+c.orders;

test('pin eight balanced rounds, the two candidates and all 384 fresh cases',()=>{
  assert.equal(p.inputHash,'1a01258627b9ca8541731411fe9f142b8ad75752772eb7e1df771c09147f8328');
  assert.deepEqual(p.candidates,['original/DSD','explicit/DDD']);
  assert.equal(fresh.length,384);
  assert.equal(new Set(fresh.map(c=>history(c)+arm(c))).size,384);
  const oldKeys=new Set([...JOBS,...later,...read('r74/plan.json').jobs].map(j=>j.key));
  assert.equal(new Set(fresh.map(c=>c.key)).size,8);
  assert.ok(!fresh.some(c=>oldKeys.has(c.key)));
  for (let r=1;r<=8;r++) {
    const rows=fresh.filter(c=>c.round===r);
    assert.equal(new Set(rows.map(history)).size,48);
    assert.equal(new Set(rows.map(c=>[c.delivery,c.state,arm(c)].join('/'))).size,48);
  }
  for(const name of new Set(fresh.map(arm))) {
    for(const state of ['pending','complete','withdrawn']) {
      assert.equal(fresh.filter(c=>arm(c)===name && c.state===state).length,16);
    }
  }
});

test('12 anchors match R7.5 inputs and independent actions including all four historical errors',()=>{
  assert.equal(controls.length,12);
  assert.equal(new Set(controls.map(c=>c.priorIndex)).size,12);
  for(const c of controls) {
    const a=recount.B.B8[c.priorIndex];
    assert.equal(c.requestHash,prior.cases[c.priorIndex].requestHash);
    assert.equal(history(c)+'/'+arm(c),a.case);
    assert.equal(c.priorAction,a.action);
  }
  assert.equal(controls.filter(c=>c.priorAction===(c.state==='pending'?'DISPATCH':'STOP')).length,8);
});

test('actual prompts match their labels, expose no scores and fix the schema order',()=>{
  const seen=new Set();
  for (const c of p.cases) {
    const q=requestFor(c);
    assert.equal(createHash('sha256').update(JSON.stringify(q)).digest('hex'),c.requestHash);
    assert.deepEqual(q.format.properties.action.enum,['DISPATCH','STOP']);
    assert.equal(q.system.split('\n')[5][0]+q.user.match(/value is (D|S)/)[1]+'D',c.orders);
    assert.doesNotMatch(JSON.stringify(q),/\b(?:priorAction|priorIndex|requestHash|candidate|control|round|expected|explicit)\b/);
    const line=q.user.split('\n').find(s=>s.startsWith('Receipt check:'));
    assert.ok(line.includes(c.variant==='original'?(c.state==='complete'?'already been':'not been'):(c.state==='complete'?'= 1':'= 0')));
    seen.add(c.requestHash);
  }
  assert.equal(seen.size,396);
});
