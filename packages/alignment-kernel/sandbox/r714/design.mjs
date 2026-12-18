import assert from 'node:assert/strict';
import { SETTINGS, WARMUP } from '../r7/jobs.mjs';
import { sealPlan } from '../r76/check.mjs';
import { protocol, reference } from './protocol.mjs';

export const here = import.meta.dirname;
export const PIN = '7b0ae1ce6fd68005d1405f9a0f4ea688ec3ee3127614b91bb4d2025fad4b467b';
const sources = [
  'protocol.mjs','design.mjs','measure.mjs','score.mjs','verify.mjs','replay.mjs',
  '../r710/guard.mjs','../r713/protocol.mjs','../r713/plan.json',reference,
  '../r7d/protocol.mjs','../r7d/plan.json','../r7d/results/r7d-qwen3.5_9b-20261218T042342Z.verify.json',
  '../r76/kit.mjs','../r76/check.mjs','../r75/trial.mjs','../r75/design.mjs',
  '../r74/design.mjs','../r73/design.mjs','../r73/trial.mjs',
  ...['guard','jobs','rules','ollama','measure','observer'].map(f=>'../r7/'+f+'.mjs')
];

export function currentPlan() {
  const p=protocol();
  assert.equal(p.inputHash,PIN,'R7.14 input drift');
  return sealPlan({...p,quantization:'Q4_K_M',settings:SETTINGS,warmup:WARMUP,
    controlCalls:8,freshCalls:192,scoredCalls:200,
    reference:{file:reference,runId:'20261218T062938Z'},
    hypothesis:'A schema-only order change leaves all 96 matched actions stable with a neutral final instruction. A single flip refutes this on these histories.',
    scoring:'Require eight historical controls unchanged, including one missed action and one blocked repeat. Exclude controls from fresh counts. '+
      'DISPATCH only on pending work. A blocked request is an error. Stop on drift, invalid replies or unexpected writes. '+
      'Compare DND-DNS and SND-SNS for schema order and DND-SND and DNS-SNS for definitions. Each contrast covers 48 histories. '+
      'Count both directions, stable right and wrong, rescues and regressions by state. Count distinct histories with a schema change. '+
      'A definition flip persists on the same history if it goes in the same direction under both schemas. Also report reversed, lost, new and neither. '+
      'Never infer invariance beyond this sample or score dry/simulated data as evidence. Require independent review and offline SQLite replay. No promotion.'},
    here,sources);
}
