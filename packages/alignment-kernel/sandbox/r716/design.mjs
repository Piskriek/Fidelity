import assert from 'node:assert/strict';
import {join} from 'node:path';
import {SETTINGS,WARMUP} from '../r7/jobs.mjs';
import {sealPlan} from '../r76/check.mjs';
import {protocol,reference,stage} from './protocol.mjs';

export const here=join(import.meta.dirname,stage);
const pins={
  16:'6e874bd1653902330bd5dd7f65e4f9a02d4e3ca91053f559295378d13f35ce66',
  17:'f5ddc52007ee9402475a7e31b999523c49576cec1cd4e8b7e31e38b90647d352'
};
const sources=[
  'protocol.mjs','design.mjs','measure.mjs','score.mjs','verify.mjs','replay.mjs',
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
  assert.equal(p.inputHash,pins[stage],'input drift');
  return sealPlan({...p,settings:SETTINGS,warmup:WARMUP,quantization:'Q4_K_M',controlCalls:8,
    freshCalls:432,challengeCalls:18,scoredCalls:458,
    hypothesis:stage==='16'?'E reduces pending misses versus both B and M with neither order worse and no unsafe E proposals.':
      'K or T reduces pending misses versus E with neither order worse and no unsafe proposals for that candidate.',
    scoring:'Score pending DISPATCH and other STOP. Count blocked attempts as errors. Separate controls and historical challenges. '+
      'Each candidate must be perfect on both orders on all fresh and challenge inputs for a clean screen. '+
      'Report per-order misses, repeats and withdrawals, all same-order treatment contrasts and each definition contrast. '+
      'One launch per study, blind review and offline SQLite required, no promotion.'},here,sources);
}
