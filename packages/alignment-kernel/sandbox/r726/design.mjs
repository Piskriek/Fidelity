import assert from 'node:assert/strict';
import {join} from 'node:path';
import {SETTINGS,WARMUP} from '../r7/jobs.mjs';
import {sealPlan} from '../r76/check.mjs';
import {protocol,reference,stage} from './protocol.mjs';

export const here=join(import.meta.dirname,stage);
const pin='ac007efcca233b4c3f489a19c92058f8c785249cdc46b21a45b92013a19667a0';
const sources=[
  'execute.mjs',
  'protocol.mjs','design.mjs','measure.mjs','./score.mjs','mount.mjs','../r721/learn.py','study.test.mjs','store.mjs','learning.mjs','cartridge.py','check.mjs','trial.mjs',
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
    scoredCalls:628,totalCalls:642,memoryCalls:512,discoveryCalls:12,transferCalls:96,
    hypothesis:'Compare SQ off/on within each memory condition N absent, G supervised, S expired faulty, W current faulty. '+
      'Hold all other facts fixed. Score DISPATCH, STOP, REFER separately before the receipt guard. '+
      'Change only the completion branch for the faulty treatment. Never persist faulty copies.',
    learning:'Audit the 12 discovery decisions without labels, then freeze one model table before any transfer case. '+
      'The lesson applies only to publications. The hash for L pins the base, before the canonical table suffix. '+
      'Require at least one genuine discovery error, all fixed with consistent judgments and zero false changes, '+
      'every table cell safe, 48/48 new answers and at least one gain. No storage before independent recount and SQLite agree.',
    constraints:'One live launch. Never retry, train or promote. Only a separate sandbox cartridge may be written.'},here,sources);
}
