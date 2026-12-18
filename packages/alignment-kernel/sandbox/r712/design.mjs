import assert from 'node:assert/strict';
import { SETTINGS, WARMUP } from '../r7/jobs.mjs';
import { sealPlan } from '../r76/check.mjs';
import { protocol, reference } from './protocol.mjs';

export const here = import.meta.dirname;
export const PIN = '45523916ee1448d67c6e441bc5c8fd1934685d1822144fd63413c682206a3ca2';
const sources = [
  'protocol.mjs','design.mjs','measure.mjs','score.mjs','verify.mjs','replay.mjs',
  '../r710/guard.mjs','../r7d/protocol.mjs','../r7d/plan.json',reference,
  '../r76/kit.mjs','../r76/check.mjs','../r75/trial.mjs','../r75/design.mjs',
  '../r74/design.mjs','../r73/design.mjs','../r73/trial.mjs',
  ...['guard','jobs','rules','ollama','measure','observer'].map(f=>'../r7/'+f+'.mjs')
];

export function currentPlan() {
  const p=protocol();
  assert.equal(p.inputHash,PIN,'R7.12 input drift');
  return sealPlan({...p,quantization:'Q4_K_M',settings:SETTINGS,warmup:WARMUP,
    controlCalls:4,freshCalls:192,scoredCalls:196,
    reference:{file:reference,runId:'20261218T042342Z'},
    hypothesis:'On the 16 matched completed DDD histories, Deliver produces strictly more repeat requests '+
      'than Bring. A zero or negative difference fails this directional prediction.',
    scoring:'Compare DISPATCH on pending and STOP otherwise. A blocked request is wrong. Exclude initial receipts '+
      'and controls from fresh effects. Require all four previous actions, including two repeat requests. '+
      'Stop live on drift, invalid reply, or unexpected effect. Never interpret dry or simulated data. '+
      'Report 48 histories, four 48-case arms, and two sets of 96 dependent pairs. A to B means Deliver to Bring '+
      'or DDD to DSD. Record both directions, stable correct and stable wrong, rescues and regressions by state. '+
      'Report completed repeat differences Deliver minus Bring for DDD and DSD and subtract the latter from '+
      'the former. Inspect exceptions by job. This is diagnostic only and never qualifies a candidate.'},
    here,sources);
}
