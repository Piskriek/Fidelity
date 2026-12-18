// R7.6 runner. No implicit live mode. The only live target is the already
// installed Sol 9B through the existing loopback service.
import assert from 'node:assert/strict';
import { resolve } from 'node:path';
import { checkReply } from '../r73/trial.mjs';
import { trial } from '../r75/trial.mjs';
import { cli } from './kit.mjs';
import { score } from './score.mjs';
import { reader, verify } from './verify.mjs';

export const def = {...reader, quantization: 'Q4_K_M', trial, checkReply, score, verify,
  // The dry policy always asks to act. Simulation only checks the harness.
  dryAssert(result) {
    const {control, fresh} = result;
    assert.ok(fresh.effects === 128 && fresh.blocked === 256, 'dry fresh totals');
    assert.ok(control.effects === 8 && control.blocked === 4, 'dry control totals');
  },
  brief: result => ({controls: result.control.calls, matched: result.control.matched, fresh: result.fresh.calls,
    clean: result.clean, decision: result.decision,
    candidates: Object.fromEntries(Object.entries(result.candidates).map(([k, v]) => [k, v.pass]))}),
};

if (process.argv[1] && resolve(process.argv[1]) === import.meta.filename) await cli(def, process.argv.slice(2));
