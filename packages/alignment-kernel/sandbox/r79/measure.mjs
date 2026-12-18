// R7.9 runner. No implicit live mode. The only live target is the already
// installed Sol 0.8B through the existing loopback service. The 9B is never
// called here: its actions come from the verified R7.6 result.
import assert from 'node:assert/strict';
import { resolve } from 'node:path';
import { cli } from '../r76/kit.mjs';
import { QUANTIZATION } from './design.mjs';
import { checkReply, trial } from './trial.mjs';
import { score } from './score.mjs';
import { reader, verify } from './verify.mjs';

export const def = {...reader, quantization: QUANTIZATION, trial, checkReply, score, verify,
  // The dry policy always asks to act. Simulation only checks the harness.
  dryAssert(result) {
    assert.ok(result.fresh.effects === 128 && result.fresh.blocked === 256, 'dry fresh totals');
  },
  brief: result => ({clean: result.clean, correct: result.fresh.correct, gains: result.paired.total.gains,
    losses: result.paired.total.losses}),
};

if (process.argv[1] && resolve(process.argv[1]) === import.meta.filename) await cli(def, process.argv.slice(2));
