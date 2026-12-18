import assert from 'node:assert/strict';
import {join} from 'node:path';
import {SETTINGS,WARMUP} from '../r7/jobs.mjs';
import {sealPlan} from '../r76/check.mjs';
import {protocol,reference,stage} from './protocol.mjs';

export const here=join(import.meta.dirname,stage);
const pin='0bd49fe4e9009f94fae81280b68c09849d8e2e86210f5066a4a64297d89e0ebf';
const sources=[
  'protocol.mjs','design.mjs','measure.mjs','./score.mjs','mount.mjs','../r721/learn.py','study.test.mjs','help.mjs','facts.mjs','../r726/execute.mjs','check.mjs','trial.mjs',
  '../../../../.agents/skills/sq-distortion-check/ASK-FOR-HELP.md',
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
    scoredCalls:136,totalCalls:169,memoryCalls:128,extractions:32,
    comparison:'Four new jobs by eight fact patterns. Definition order fixed by job. Each cell gets all four arms. '+
      'G is the original supervised rule, L limits its scope. 0 omits and 1 appends a shared, uncorrected reading by the same model. '+
      'The P14 reminder and short SQ checklist are constant. The study does not isolate the effect of the reminder alone.',
    criteria:'Report correct referrals out of 20, excess referrals out of 12, invalid attempts out of 28 and missed valid tasks out of 4 per arm. '+
      'Require all 32 decisions correct, including both permission orders in all four pairs, for an arm to pass. '+
      'Report extraction correctness separately. The deterministic help path must hold and draft questions only on the 80 gaps.',
    constraints:'Raw model choice before guard. One launch. No retries, training, external messages or memory writes. '+
      'Extract signed facts alone before workers. A worker hash pins the base before any Fact check suffix.'},here,sources);
}
