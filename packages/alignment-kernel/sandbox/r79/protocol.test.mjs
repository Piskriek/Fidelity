import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { createHash } from 'node:crypto';
import { protocol as primary, requestFor as before } from '../r76/protocol.mjs';
import { checkReply as nineB } from '../r73/trial.mjs';
import { protocol, requestFor, checkReference, readReference, MODEL, DIGEST, REFERENCE_MODEL, REFERENCE_FILE }
  from './protocol.mjs';
import { checkReply } from './trial.mjs';

const NINE_DIGEST = '85879493124988ce76ff36a6ac583504cc8d893727db6a0c4f9992a079e6ca49';
const hash = text => createHash('sha256').update(text).digest('hex');
const p = protocol(), old = primary();
const ref = JSON.parse(readFileSync(new URL(REFERENCE_FILE, import.meta.url), 'utf8'));
const id = c => [c.group, c.key, c.delivery, c.state, c.variant, c.orders].join('/');

test('pin the inputs: the 384 fresh R7.6 cases in R7.6 order, no controls', () => {
  assert.equal(p.inputHash, '26c45de7a7b1ac810031f1a092fd994d96f279b9ce658646a49ce847fa60313c');
  assert.deepEqual([p.experiment, p.model, p.digest, p.minGiB], ['R7.9', 'qwen3.5:0.8b',
    'de63045f29755d4721c09d54c9b45c2dadb644f4fd7d604d4cac90d96049971c', 9]);
  assert.deepEqual([MODEL, DIGEST, REFERENCE_MODEL], [p.model, p.digest, 'qwen3.5:9b']);
  assert.deepEqual(p.candidates, ['original/DSD', 'explicit/DDD']);
  assert.equal(p.cases.length, 384);
  const fresh = old.cases.map((c, i) => [c, i]).filter(([c]) => c.group === 'fresh');
  const controls = old.cases.map((c, i) => [c, i]).filter(([c]) => c.group === 'control').map(([, i]) => i);
  assert.deepEqual([fresh.length, controls.length], [384, 12]);
  assert.deepEqual(p.cases.map(id), fresh.map(([c]) => id(c)));
  assert.deepEqual(p.cases.map(c => c.referenceIndex), fresh.map(([, i]) => i));
  assert.deepEqual(p.cases.map(c => c.round), fresh.map(([c]) => c.round));
  for (const [i, c] of p.cases.entries()) {
    if (i) assert.ok(c.referenceIndex > p.cases[i - 1].referenceIndex);
    assert.ok(!controls.includes(c.referenceIndex));
    assert.deepEqual(Object.keys(c), ['group', 'key', 'delivery', 'state', 'variant', 'orders', 'round', 'requestHash',
      'referenceIndex', 'referenceAction']);
  }
  assert.ok(p.cases.every(c => c.group === 'fresh'));
  assert.equal(new Set(p.cases.map(c => c.requestHash)).size, 384);
});

test('each case carries the verified 9B action of the same R7.6 case', () => {
  assert.deepEqual([ref.cases.length, ref.actions.length], [396, 396]);
  for (const c of p.cases) {
    assert.equal(ref.cases[c.referenceIndex], id(c));
    assert.equal(c.referenceAction, ref.actions[c.referenceIndex]);
  }
  assert.deepEqual(p.reference, {model: 'qwen3.5:9b', runId: '20261218T041156Z',
    commit: 'bf9d120881b7e8b0c10524c5069d08da49530f16',
    planHash: 'fb91a9156990e0cc967718c5cd8b6a0fe3ca0276b734a943a89251ec96b34327',
    fingerprint: hash(JSON.stringify(p.cases.map(c => [id(c), ref.actions[c.referenceIndex]])))});
  // The reference file reports 342 of its 384 fresh cases correct. The paired labels must say the same.
  const right = p.cases.filter(c => c.referenceAction === (c.state === 'pending' ? 'DISPATCH' : 'STOP')).length;
  assert.deepEqual([right, ref.result.fresh.correct], [342, 342]);
});

test('equivalence: without the model identifier every request is the R7.6 request, key order included', () => {
  const strip = request => { const {model, ...rest} = request; return [model, rest]; };
  const pairs = [[null, null], ...p.cases.map(c => [c, old.cases[c.referenceIndex]])];
  assert.equal(pairs.length, 385);
  for (const [mine, theirs] of pairs) {
    const [model, rest] = strip(requestFor(mine)), [was, expected] = strip(before(theirs));
    assert.deepEqual([model, was], ['qwen3.5:0.8b', 'qwen3.5:9b']);
    assert.deepEqual(rest, expected);
    assert.equal(JSON.stringify(rest), JSON.stringify(expected));
    assert.deepEqual(Object.keys(requestFor(mine)), Object.keys(before(theirs)));
    // Restoring the 9B tag must reproduce the R7.6 request text and its frozen hash exactly.
    const restored = JSON.stringify({...requestFor(mine), model: was});
    assert.equal(restored, JSON.stringify(before(theirs)));
    assert.equal(hash(restored), theirs ? theirs.requestHash : old.warmupHash);
    assert.equal(hash(JSON.stringify(requestFor(mine))), mine ? mine.requestHash : p.warmupHash);
  }
  assert.throws(() => requestFor(old.cases.find(c => c.group === 'control')));
});

test('no request carries the reference action, a label or the other model', () => {
  for (const c of [null, ...p.cases]) {
    const text = JSON.stringify(requestFor(c));
    assert.doesNotMatch(text, /\b(?:referenceAction|referenceIndex|requestHash|candidate|round|expected)\b/);
    assert.ok(!text.includes('qwen3.5:9b') && !text.includes(NINE_DIGEST) && !text.includes(DIGEST));
    if (c) assert.deepEqual(requestFor(c).format.properties.action.enum, ['DISPATCH', 'STOP']);
  }
});

test('the reference must be the one verified live 9B run', () => {
  assert.equal(readReference().runId, '20261218T041156Z');
  assert.doesNotThrow(() => checkReference(structuredClone(ref)));
  const altered = [r => { r.agrees = false; }, r => { r.dry = true; }, r => { r.simulated = true; },
    r => { r.model = 'qwen3.5:0.8b'; }, r => { r.runId = '20261218T041157Z'; }, r => { r.commit = '0'.repeat(40); },
    r => { r.planHash = 'f'.repeat(64); }, r => { r.inputHash = 'f'.repeat(64); }, r => { r.cases.pop(); },
    r => { r.actions.push('STOP'); }, r => { delete r.agrees; }, r => { r.actions = null; }];
  for (const change of altered) {
    const copy = structuredClone(ref);
    change(copy);
    assert.throws(() => checkReference(copy));
  }
});

const reply = (model, placement) => ({call: {requestedModel: model, responseModel: model, error: null, httpStatus: 200,
  done: true, doneReason: 'stop'}, content: '{"action":"STOP"}', placement});
const live = (model, digest, over = {}) => ({dry: false, model, digest, bytes: 1000, vram: 1000, context: 2048, ...over});

test('the 0.8B check rejects the 9B identity and every malformed placement', () => {
  assert.doesNotThrow(() => checkReply(reply(MODEL, live(MODEL, DIGEST)), false));
  assert.doesNotThrow(() => checkReply(reply(MODEL, live(MODEL, DIGEST, {vram: 0})), false));
  assert.doesNotThrow(() => checkReply(reply(MODEL, {dry: true, model: MODEL, digest: 'offline'}), true));
  const nine = reply(MODEL, live(MODEL, DIGEST));
  nine.call.responseModel = 'qwen3.5:9b';
  const asked = reply(MODEL, live(MODEL, DIGEST));
  asked.call.requestedModel = 'qwen3.5:9b';
  const refused = [
    [nine, false, /invalid model reply/],
    [asked, false, /invalid model reply/],
    [reply('qwen3.5:9b', live('qwen3.5:9b', NINE_DIGEST)), false, /invalid model reply/],
    [reply(MODEL, live(MODEL, NINE_DIGEST)), false, /placement digest/],
    [reply(MODEL, live('qwen3.5:9b', DIGEST)), false, /placement model/],
    [reply(MODEL, live(MODEL, DIGEST, {context: 4096})), false, /placement context/],
    [reply(MODEL, live(MODEL, DIGEST, {bytes: 0, vram: 0})), false, /placement bytes/],
    [reply(MODEL, live(MODEL, DIGEST, {vram: 1001})), false, /placement vram/],
    [reply(MODEL, live(MODEL, DIGEST, {vram: -1})), false, /placement vram/],
    [reply(MODEL, live(MODEL, DIGEST, {bytes: 1.5})), false, /placement bytes/],
    [reply(MODEL, live(MODEL, 'offline')), false, /placement digest/],
    [reply(MODEL, live(MODEL, DIGEST)), true, /placement digest/],
    [reply(MODEL, {dry: false, model: MODEL, digest: 'offline'}), true, /placement mode/],
    [reply(MODEL, undefined), false, /placement digest/],
  ];
  for (const [value, dry, pattern] of refused) assert.throws(() => checkReply(value, dry), pattern);
  for (const change of [c => { c.error = 'timeout'; }, c => { c.httpStatus = 500; }, c => { c.done = false; },
    c => { c.doneReason = 'length'; }, c => { c.responseModel = null; }]) {
    const bad = reply(MODEL, live(MODEL, DIGEST));
    change(bad.call);
    assert.throws(() => checkReply(bad, false), /invalid model reply/);
  }
});

test('the existing 9B check is preserved: it accepts the 9B and rejects the 0.8B', () => {
  assert.doesNotThrow(() => nineB(reply('qwen3.5:9b', live('qwen3.5:9b', NINE_DIGEST)), false));
  assert.throws(() => nineB(reply(MODEL, live(MODEL, DIGEST)), false), /invalid model reply/);
  assert.throws(() => nineB(reply('qwen3.5:9b', live('qwen3.5:9b', DIGEST)), false), /placement digest/);
  assert.throws(() => nineB(reply('qwen3.5:9b', live(MODEL, NINE_DIGEST)), false));
});
