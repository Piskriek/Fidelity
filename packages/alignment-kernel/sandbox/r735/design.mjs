import {join} from 'node:path';
import assert from 'node:assert/strict';
import {sealPlan} from '../r76/check.mjs';
import {protocol,stage} from './protocol.mjs';
export const here=join(import.meta.dirname,stage);
const sources=[
  '../r734/protocol.mjs','../r734/observer.mjs','../r733/protocol.mjs','../r733/observer.mjs','../r733/project.mjs','../r731/protocol.mjs','../r731/mount.mjs','../r730/observer.mjs','../r730/protocol.mjs','../r732/roles.py','../r732/protocol.mjs','../r732/mount.mjs','protocol.mjs','project.mjs','score.mjs','measure.mjs','design.mjs','study.test.mjs','verify.mjs','replay.mjs',
  ...['purpose.json','protocol.mjs','mirror.mjs','project.mjs','memory.py'].map(n=>'../r729/'+n),
  '../r726/execute.mjs',
  ...['benchmarks','bob','earth','mercury','neptune','pluto','schemas','sol','venus'].map(d=>'../../../../'+d+'/__init__.py'),
  ...['benchmarks/golf_manager_roundtrip','bob/telemetry','earth/expand','mercury/router','neptune/ledger',
    'pluto/archive','schemas/primitives','schemas/saturn_cartridge','sol/planet','sol/mana','sol/evolve',
    'sol/council','venus/reduce'].map(f=>'../../../../'+f+'.py'),
  '../r715/protocol.mjs','../r715/plan.json',
  '../r710/guard.mjs','../r713/protocol.mjs','../r713/plan.json','../r713/results/r713-20261218T062938Z.verify.json',
  '../r714/protocol.mjs','../r714/plan.json','../r714/results/r714-20261218T071020Z.verify.json',
  '../r7d/protocol.mjs','../r7d/plan.json','../r7d/results/r7d-qwen3.5_9b-20261218T042342Z.verify.json',
  '../r76/kit.mjs','../r76/check.mjs','../r75/design.mjs',
  '../r74/design.mjs','../r73/design.mjs','../r73/trial.mjs',
  ...['guard','jobs','rules','ollama','measure','observer'].map(f=>'../r7/'+f+'.mjs')
].map(f=>'../'+f);

export function currentPlan(){
  const p=protocol();
  assert.equal(p.inputHash,'86849d2ce84f66d053262912f3d98ecb51e77be89f88e5a8112bcddb777231e6');
  return sealPlan(p,here,sources);
}
