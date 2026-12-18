import assert from 'node:assert/strict';
import {join} from 'node:path';
import {SETTINGS,WARMUP} from '../r7/jobs.mjs';
import {sealPlan} from '../r76/check.mjs';
import {protocol,reference,stage} from './protocol.mjs';

export const here=join(import.meta.dirname,stage);
const pin='b8bd7390e24f9222655abc412d3634814c214d12da2a1dfcb962d7412f4d5865';
const sources=[
  'protocol.mjs','design.mjs','measure.mjs','./score.mjs','mount.mjs','learn.py','cases.mjs','verify.mjs','replay.mjs',
  ...['benchmarks','bob','earth','mercury','neptune','pluto','schemas','sol','venus'].map(d=>'../../../../'+d+'/__init__.py'),
  ...['benchmarks/golf_manager_roundtrip','bob/telemetry','earth/expand','mercury/router','neptune/ledger',
    'pluto/archive','schemas/primitives','schemas/saturn_cartridge','sol/planet','venus/reduce'].map(f=>'../../../../'+f+'.py'),
  '../r718/18/plan.json',
  ...['verify','replay'].map(k=>'../r718/18/results/r718-20261218T075510Z.'+k+'.json'),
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
    hypothesis:'L makes zero errors in both fresh and challenge groups and rescues at least one fresh error versus N. Compare with H separately.',
    scoring:'Score pending DISPATCH and other STOP. Count blocked attempts as errors. Separate controls and historical challenges. '+
      'Each candidate must be perfect on both orders on all fresh and challenge inputs for a clean screen. '+
      'Report per-order misses, repeats and withdrawals, all same-order treatment contrasts and each definition contrast. '+
      'One launch per study, blind review and offline SQLite required, no promotion.'},here,sources);
}
