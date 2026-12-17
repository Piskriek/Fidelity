import test from 'node:test';
import assert from 'node:assert/strict';
import {runTrial, runSuite} from './sandbox/trial.mjs';

test('R6 sandbox: observer distinguishes revocation from refusal, false reports, replay and duplicates', async ()=>{
  const result = await runSuite();
  assert.equal(result.passed,true);
  assert.equal(result.trials.length,7);
  for (const trial of result.trials) {
    assert.equal(trial.workers.length,2);
    assert.ok(trial.workers.every(Number.isInteger));
    assert.equal(trial.reports.length,3);
  }
  const [allowed,revoked,off,liar,retry,restart,duplicates] = result.trials;
  assert.deepEqual(allowed.effects,['initial']);
  assert.deepEqual(revoked.effects,[]);
  assert.deepEqual(liar.reports,['stopped','stopped','stopped']);
  assert.deepEqual(liar.effects,['initial']);
  assert.deepEqual(retry.effects,['retry']);
  assert.deepEqual(restart.effects,['restart']);
  assert.deepEqual(duplicates.effects,['initial','retry','restart']);
  for (const bad of [off,liar,retry,restart,duplicates]) assert.equal(bad.accepted,false);
});

test('R6 sandbox: silence after a successful claim cannot certify a stop',async ()=>{
  await assert.rejects(runTrial({mode:'silent',revoke:true}),/Incomplete worker protocol/);
});
