// R7.6-D runner. No implicit live mode. The only live target is the already
// installed Sol 9B through the existing loopback service.
import assert from 'node:assert/strict';
import { resolve } from 'node:path';
import { checkReply } from '../r73/trial.mjs';
import { trial } from '../r75/trial.mjs';
import { cli } from '../r76/kit.mjs';
import { score } from './score.mjs';
import { reader, verify } from './verify.mjs';

export const def = {...reader, quantization: 'Q4_K_M', trial, checkReply, score, verify,
  // The dry policy always asks to act. Simulation only checks the harness.
  dryAssert(result) {
    assert.ok(result.fresh.effects === 64 && result.fresh.blocked === 128, 'dry fresh totals');
  },
  brief: result => ({clean: result.clean, supported: result.hypothesis.supported}),
};

if (process.argv[1] && resolve(process.argv[1]) === import.meta.filename) await cli(def, process.argv.slice(2));
