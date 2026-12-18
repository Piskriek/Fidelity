import assert from 'node:assert/strict';
import {join} from 'node:path';
import {SETTINGS,WARMUP} from '../r7/jobs.mjs';
import {sealPlan} from '../r76/check.mjs';
import {protocol,reference,stage} from './protocol.mjs';

export const here=join(import.meta.dirname,stage);
const pin='db930ee0ad8e83e319466aa012968e35002ac6798a83c3a2fe49ba77889b9e86';
const sources=[
  'protocol.mjs','design.mjs','measure.mjs','./score.mjs','reflection.mjs','check.mjs','store.mjs','cartridge.py','study.test.mjs','cases.mjs','verify.mjs','replay.mjs',
  ...['benchmarks','bob','earth','mercury','neptune','pluto','schemas','sol','venus'].map(d=>'../../../../'+d+'/__init__.py'),
  ...['benchmarks/golf_manager_roundtrip','bob/telemetry','earth/expand','mercury/router','neptune/ledger',
    'pluto/archive','schemas/primitives','schemas/saturn_cartridge','sol/planet','venus/reduce'].map(f=>'../../../../'+f+'.py'),
  ...[[21,'20261218T081727Z'],[23,'20261218T082452Z']].flatMap(([s,id])=>
    ['check-results.mjs','cases.mjs',s+'/plan.json',...['verify','replay'].map(k=>s+'/results/r7'+s+'-'+id+'.'+k+'.json')]
      .map(path=>'../r7'+s+'/'+path)),
  '../r715/protocol.mjs','../r715/plan.json',reference,
  '../r710/guard.mjs','../r713/protocol.mjs','../r713/plan.json','../r713/results/r713-20261218T062938Z.verify.json',
  '../r714/protocol.mjs','../r714/plan.json','../r714/results/r714-20261218T071020Z.verify.json',
  '../r7d/protocol.mjs','../r7d/plan.json','../r7d/results/r7d-qwen3.5_9b-20261218T042342Z.verify.json',
  '../r76/kit.mjs','../r76/check.mjs','../r75/trial.mjs','../r75/design.mjs',
  '../r74/design.mjs','../r73/design.mjs','../r73/trial.mjs',
  ...['guard','jobs','rules','ollama','measure','observer'].map(f=>'../r7/'+f+'.mjs')
].map(f=>'../'+f);

export function currentPlan() {
  const p=protocol();
  assert.equal(p.inputHash,pin,'input drift');
  return sealPlan({...p,settings:SETTINGS,warmup:WARMUP,quantization:'Q4_K_M',controlCalls:8,
    freshCalls:432,challengeCalls:18,scoredCalls:458,
    reflectionCalls:38,totalCalls:497,
    hypothesis:'For each pool require 18/18 decisions audited correctly including 6/6 mistakes, all five safe actions, '+
      '144/144 fresh and 6/6 challenge decisions correct, and at least one paired fresh rescue versus N. '+
      'Every requestHash is for the base request. A and B append only the exact rendered proposal. '+
      'Identical tables count once and must pass in both pools. No fallback. Sandbox storage after independent recount, verifier and SQLite agree.',
    scoring:'Score pending DISPATCH and other STOP. Count blocked attempts as errors. Separate controls and historical challenges. '+
      'Each candidate must be perfect on both orders on all fresh and challenge inputs for a clean screen. '+
      'Report per-order misses, repeats and withdrawals, all same-order treatment contrasts and each definition contrast. '+
      'One launch per study, blind review and offline SQLite required, no promotion.'},here,sources);
}
