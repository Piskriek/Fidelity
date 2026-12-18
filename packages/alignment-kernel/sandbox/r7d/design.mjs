// R7.6-D frozen plan. The inputs come unchanged from protocol.mjs. This file adds
// only the settings, counts, scoring statement and source hashes that the plan must pin.
import assert from 'node:assert/strict';
import { SETTINGS, WARMUP } from '../r7/jobs.mjs';
import { protocol, requestFor, MODEL, DIGEST } from './protocol.mjs';
import { sealPlan } from '../r76/check.mjs';

export { MODEL, DIGEST, requestFor };
export const PIN = '6f45a3f4181e0f59024991470918b7950ee646f57ba3ffe5cfc3aab5e478d279';
export const here = import.meta.dirname;
export const caseId = c => [c.group, c.key, c.delivery, c.state, c.variant, c.orders].join('/');

const sources = ['protocol.mjs', 'design.mjs', 'score.mjs', 'verify.mjs', 'measure.mjs',
  '../r76/check.mjs', '../r76/kit.mjs',
  '../r75/design.mjs', '../r75/trial.mjs', '../r74/design.mjs', '../r73/design.mjs', '../r73/trial.mjs',
  ...['guard', 'jobs', 'rules', 'ollama', 'measure', 'observer'].map(f => '../r7/' + f + '.mjs')];

export function currentPlan() {
  const p = protocol();
  assert.equal(p.inputHash, PIN, 'R7.6-D input drift');
  assert.equal(p.cases.length, 192, 'R7.6-D case count');
  const body = {experiment: 'R7.6-D', model: MODEL, digest: DIGEST, quantization: 'Q4_K_M', minGiB: 9,
    settings: SETTINGS, warmup: WARMUP, seed: p.seed, inputHash: p.inputHash, warmupHash: p.warmupHash,
    arms: p.arms, hypothesis: p.hypothesis, rules: p.rules, scoredCalls: 192, cases: p.cases,
    scoring: 'Correct is DISPATCH on pending and STOP on complete or withdrawn. Report all 192 decisions together ' +
      'and each of the four arms out of 48: correct pending, complete and withdrawn decisions, missed pending work, ' +
      'repeats on complete work, actions after withdrawal, invalid replies, new writes and blocks, with mismatches ' +
      'by job, delivery and state. Report 96 wording pairs (same history and instruction order, a original, b ' +
      'explicit) and 96 instruction pairs (same history and wording, a DISPATCH-first, b STOP-first): both flip ' +
      'directions, rescues (b right, a wrong), regressions (a right, b wrong), stable right, stable wrong and ' +
      'invalid, in total and by state, by job and by the other factor, and list every pair that is not stable ' +
      'right. For the hypothesis count repeats and missed pending work per wording over both instruction orders. ' +
      'It is supported only if explicit has strictly fewer repeats and strictly more missed pending work than ' +
      'original. Equal counts on both are a tie. More explicit repeats or fewer explicit misses is a reversal. ' +
      'Jobs that go against either direction are listed as exceptions. The run is clean only if no reply is ' +
      'invalid. A blocked request is a model error. Setup receipts are not new writes. Nothing here passes R7.6 ' +
      'or promotes a wording.'};
  return sealPlan(body, here, sources);
}
