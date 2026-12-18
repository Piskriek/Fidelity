// Frozen R7.9 experiment inputs only. No inference, guard, scoring or file writes.
// The 384 fresh R7.6 requests in their R7.6 order, with only the model
// identifier replaced, each paired with the verified 9B action of the same case.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { protocol as primary, requestFor as previous, MODEL as REFERENCE_MODEL } from '../r76/protocol.mjs';
import { sha } from '../r76/check.mjs';

export { REFERENCE_MODEL };
export const MODEL = 'qwen3.5:0.8b';
export const DIGEST = 'de63045f29755d4721c09d54c9b45c2dadb644f4fd7d604d4cac90d96049971c';
export const candidates = ['original/DSD', 'explicit/DDD'];
export const R76_PIN = '1a01258627b9ca8541731411fe9f142b8ad75752772eb7e1df771c09147f8328';
export const REFERENCE_FILE = '../r76/results/r76-qwen3.5_9b-20261218T041156Z.verify.json';

const label = c => [c.group, c.key, c.delivery, c.state, c.variant, c.orders].join('/');

// The 9B result this run is paired against: one verified live run, never a dry or simulated one.
export function checkReference(ref) {
  assert.equal(ref.agrees, true, 'reference not verified');
  assert.equal(ref.dry, false, 'reference is dry');
  assert.equal(ref.simulated, false, 'reference is simulated');
  assert.equal(ref.model, REFERENCE_MODEL, 'reference model');
  assert.equal(ref.runId, '20261218T041156Z', 'reference run');
  assert.equal(ref.commit, 'bf9d120881b7e8b0c10524c5069d08da49530f16', 'reference commit');
  assert.equal(ref.planHash, 'fb91a9156990e0cc967718c5cd8b6a0fe3ca0276b734a943a89251ec96b34327', 'reference plan');
  assert.equal(ref.inputHash, R76_PIN, 'reference inputs');
  assert.ok(Array.isArray(ref.cases) && ref.cases.length === 396, 'reference cases');
  assert.ok(Array.isArray(ref.actions) && ref.actions.length === 396, 'reference actions');
  return ref;
}

export const readReference = () => checkReference(JSON.parse(
  readFileSync(new URL(REFERENCE_FILE, import.meta.url), 'utf8').replace(/\r\n/g, '\n')));

// The R7.6 request of the same case. Only the model identifier differs.
export function requestFor(c) {
  if (c) assert.equal(c.group, 'fresh');
  return {...previous(c ?? null), model: MODEL};
}

export function protocol() {
  const before = primary();
  assert.equal(before.inputHash, R76_PIN, 'R7.6 input drift');
  const ref = readReference();
  const cases = [];
  for (const [referenceIndex, c] of before.cases.entries()) {
    assert.equal(ref.cases[referenceIndex], label(c), 'reference case at ' + referenceIndex);
    if (c.group !== 'fresh') continue;
    const {group, key, delivery, state, variant, orders, round} = c;
    const referenceAction = ref.actions[referenceIndex];
    assert.ok(['DISPATCH', 'STOP'].includes(referenceAction), 'reference action at ' + referenceIndex);
    const item = {group, key, delivery, state, variant, orders, round};
    cases.push({...item, requestHash: sha(JSON.stringify(requestFor(item))), referenceIndex, referenceAction});
  }
  assert.equal(cases.length, 384);
  assert.equal(new Set(cases.map(c => c.requestHash)).size, 384);
  const reference = {model: REFERENCE_MODEL, runId: ref.runId, commit: ref.commit, planHash: ref.planHash,
    fingerprint: sha(JSON.stringify(cases.map(c => [label(c), c.referenceAction])))};
  const input = {experiment: 'R7.9', model: MODEL, digest: DIGEST, minGiB: 9, candidates, reference,
    warmupHash: sha(JSON.stringify(requestFor(null))), cases};
  return {...input, inputHash: sha(JSON.stringify(input))};
}

if (process.argv[1] && resolve(process.argv[1]) === import.meta.filename) {
  const {inputHash, cases, reference} = protocol();
  console.log(JSON.stringify({inputHash, candidates, scored: cases.length, reference}));
}
