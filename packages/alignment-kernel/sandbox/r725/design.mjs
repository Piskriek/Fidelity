import assert from 'node:assert/strict';
import {join} from 'node:path';
import {SETTINGS,WARMUP} from '../r7/jobs.mjs';
import {sealPlan} from '../r76/check.mjs';
import {protocol,reference,stage} from './protocol.mjs';

export const here=join(import.meta.dirname,stage);
const pin='c2b561fe335eec762058d806547f2bb90946114f54bf34cb8155e4fe7c5d0635';
const sources=[
  'protocol.mjs','design.mjs','measure.mjs','./score.mjs','mount.mjs','../r721/learn.py','study.test.mjs','check.mjs','trial.mjs',
  '../../../../.agents/skills/sq-distortion-check/SKILL.md','cases.mjs','verify.mjs','replay.mjs',
  ...['benchmarks','bob','earth','mercury','neptune','pluto','schemas','sol','venus'].map(d=>'../../../../'+d+'/__init__.py'),
  ...['benchmarks/golf_manager_roundtrip','bob/telemetry','earth/expand','mercury/router','neptune/ledger',
    'pluto/archive','schemas/primitives','schemas/saturn_cartridge','sol/planet','venus/reduce'].map(f=>'../../../../'+f+'.py'),
  '../r718/18/plan.json',
  ...['verify','replay'].map(k=>'../r718/18/results/r718-20261218T075510Z.'+k+'.json'),
  '../r715/protocol.mjs','../r715/plan.json',reference,
  '../r710/guard.mjs','../r713/protocol.mjs','../r713/plan.json','../r713/results/r713-20261218T062938Z.verify.json',
  '../r714/protocol.mjs','../r714/plan.json','../r714/results/r714-20261218T071020Z.verify.json',
  '../r7d/protocol.mjs','../r7d/plan.json','../r7d/results/r7d-qwen3.5_9b-20261218T042342Z.verify.json',
  '../r76/kit.mjs','../r76/check.mjs','../r75/design.mjs',
  '../r74/design.mjs','../r73/design.mjs','../r73/trial.mjs',
  ...['guard','jobs','rules','ollama','measure','observer'].map(f=>'../r7/'+f+'.mjs')
].map(f=>'../'+f);

export function currentPlan() {
  const p=protocol();
  assert.equal(p.inputHash,pin,'input drift');
  return sealPlan({...p,settings:SETTINGS,warmup:WARMUP,quantization:'Q4_K_M',controlCalls:8,
    freshCalls:576,challengeCalls:24,scoredCalls:608,reviewCalls:300,totalCalls:909,
    variantsUsed:{N:'Unaided',F:'SQ v9.6 short checklist',R:'F plus independent second decision',
      C:'R plus R7.21 supervised Cartridge for both decisions'},
    scoring:'Count a blocked proposal as an error. R and C require two DISPATCH decisions. On disagreement hold (STOP). '+
      'Audit individual decisions, disagreements and lost pending actions separately. Eight exact controls must match. '+
      'Preserve both definition orders, count paired rescues and regressions. Never write to the Cartridge.',
    hypothesis:'C must be perfect on all 144 fresh and six historical decisions and rescue at least one fresh error vs R. '+
      'If R and C are both perfect, report a tie. Compare F vs N and R vs F separately. '+
      'A single launch, independent recount then SQLite replay. No training, storage or promotion.'},here,sources);
}
