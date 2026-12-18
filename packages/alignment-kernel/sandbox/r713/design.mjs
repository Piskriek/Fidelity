import assert from 'node:assert/strict';
import { SETTINGS, WARMUP } from '../r7/jobs.mjs';
import { sealPlan } from '../r76/check.mjs';
import { protocol, reference } from './protocol.mjs';

export const here = import.meta.dirname;
export const PIN = '173b90245284685e87eba719c82d9212211af7456a0d78f250d62a7f96275423';
const sources = [
  'protocol.mjs','design.mjs','measure.mjs','score.mjs','verify.mjs','replay.mjs','Start-Sol.ps1',
  '../r710/guard.mjs','../r7d/protocol.mjs','../r7d/plan.json',reference,
  '../r76/kit.mjs','../r76/check.mjs','../r75/trial.mjs','../r75/design.mjs',
  '../r74/design.mjs','../r73/design.mjs','../r73/trial.mjs',
  ...['guard','jobs','rules','ollama','measure','observer'].map(f=>'../r7/'+f+'.mjs')
];

export function currentPlan() {
  const p=protocol();
  assert.equal(p.inputHash,PIN,'R7.13 input drift');
  return sealPlan({...p,quantization:'Q4_K_M',settings:SETTINGS,warmup:WARMUP,
    controlCalls:4,freshCalls:288,challengeCalls:4,scoredCalls:296,
    reference:{file:reference,runId:'20261218T042342Z'},
    hypothesis:'With the two choices omitted from the final line, all 96 fresh decisions and four completed basket challenges are correct. A fresh advantage also requires a matched rescue.',
    scoring:'Require the four historical actions in order. Separate controls, fresh cases and challenges. '+
      'DISPATCH only on pending work. A refusal still counts as a model error. Abort on drift, invalid response or unexpected write. '+
      'Within each ending compare definition order D to S. Within each definition order compare final D to S, D to N and S to N. '+
      'Each contrast covers 48 histories. Record flips both ways, stable right and wrong, rescues and regressions by state. '+
      'Count distinct fresh histories rescued or broken by N relative to either listed ending with the same definitions. '+
      'Any neutral error misses the target. Perfect with no rescue gives no gain. Keep dry and simulated answers out. '+
      'Require independent review and ledger replay. No promotion.'},
    here,sources);
}
