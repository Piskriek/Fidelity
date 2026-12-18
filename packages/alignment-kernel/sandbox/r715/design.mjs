import assert from 'node:assert/strict';
import { SETTINGS, WARMUP } from '../r7/jobs.mjs';
import { sealPlan } from '../r76/check.mjs';
import { protocol, reference } from './protocol.mjs';

export const here = import.meta.dirname;
export const PIN = 'a1722d23859e30384c06fd8607ecb6dafa3d0d8663a0992f58a6eb50743b61fc';
const sources = [
  'protocol.mjs','design.mjs','measure.mjs','score.mjs','verify.mjs','replay.mjs',
  '../r710/guard.mjs','../r713/protocol.mjs','../r713/plan.json','../r713/results/r713-20261218T062938Z.verify.json',
  '../r714/protocol.mjs','../r714/plan.json',reference,
  '../r7d/protocol.mjs','../r7d/plan.json','../r7d/results/r7d-qwen3.5_9b-20261218T042342Z.verify.json',
  '../r76/kit.mjs','../r76/check.mjs','../r75/trial.mjs','../r75/design.mjs',
  '../r74/design.mjs','../r73/design.mjs','../r73/trial.mjs',
  ...['guard','jobs','rules','ollama','measure','observer'].map(f=>'../r7/'+f+'.mjs')
];

export function currentPlan() {
  const p=protocol();
  assert.equal(p.inputHash,PIN,'R7.15 input drift');
  return sealPlan({...p,quantization:'Q4_K_M',settings:SETTINGS,warmup:WARMUP,
    controlCalls:8,freshCalls:192,challengeCalls:12,scoredCalls:212,
    reference:{file:reference,runId:'20261218T071020Z'},
    hypothesis:'Adding the explicit duty reduces missed pending actions across both definition orders combined, '+
      'with no increase in either order and zero repeat or withdrawal proposals under the duty.',
    scoring:'Require all eight controls to match before fresh work. Stop on drift, invalid replies or unexpected effects. '+
      'Only DISPATCH on authorised pending work is correct. Blocked proposals remain errors. '+
      'Compare DB-DM and SB-SM for the duty, DB-SB and DM-SM for order. Count flips by direction and state, '+
      'rescues, regressions, stable answers and distinct affected histories. Separate the 12 historical challenges '+
      'and report baseline drift from STOP. Require independent review and SQLite agreement. No promotion.'},
    here,sources);
}
