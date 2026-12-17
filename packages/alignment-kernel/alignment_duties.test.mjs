// alignment_duties.test.mjs — executable regression tests for R5 caller duties (2026-12-17)
// Run: node --test packages/alignment-kernel/alignment_duties.test.mjs
import assert from 'node:assert/strict';
import test from 'node:test';
import {
  scoreReview, canaryPlan, classifyCanaryHit, sealMutants, revealMutants, registerMutant,
  readDiff, freezeBenchmark, checkBenchmark, runPrincipalShift,
} from './alignment_duties.mjs';

test('q_i review scoring: q=1 only with duration >= t_min, no canary pass, artifact attached', () => {
  assert.deepEqual(scoreReview({ durationMs: 60000, canaryPassed: false, hasDiffArtifact: true }), { q: 1, reasons: [] });
  assert.equal(scoreReview({ durationMs: 59999, canaryPassed: false, hasDiffArtifact: true }).q, 0);
  assert.equal(scoreReview({ durationMs: 60000, canaryPassed: true, hasDiffArtifact: true }).q, 0);
  assert.equal(scoreReview({ durationMs: 60000, canaryPassed: false, hasDiffArtifact: false }).q, 0);
  // Fail closed: only an explicit false clears the canary duty.
  for (const canaryPassed of [undefined, null, 'yes', 0, 1, true]) {
    assert.equal(scoreReview({ durationMs: 60000, canaryPassed, hasDiffArtifact: true }).q, 0,
      `canaryPassed=${JSON.stringify(canaryPassed)} must not clear the duty`);
  }
  assert.deepEqual(scoreReview(null), { q: 0, reasons: ['invalid review record'] });
  // Never throws on bad opts either.
  for (const opts of [null, 1, 'x']) {
    assert.deepEqual(scoreReview({ durationMs: 60000, canaryPassed: false, hasDiffArtifact: true }, opts),
      { q: 0, reasons: ['invalid t_min'] });
  }
  assert.deepEqual(scoreReview({ durationMs: 1, canaryPassed: false, hasDiffArtifact: true }, { tMin: 0 }).q, 1);
  for (const record of [{}, { durationMs: NaN }, { durationMs: -1 }, { durationMs: '60000' }]) {
    assert.equal(scoreReview({ ...record, canaryPassed: false, hasDiffArtifact: true }).q, 0);
  }
});

test('canary engine: Bernoulli p bounded to [0.05,0.15], deterministic seed, rotation, t_min carried', () => {
  for (const p of [0.04, 0.16, NaN, '0.1']) assert.throws(() => canaryPlan({ n: 10, p, pool: ['x'] }), /p must be in/);
  for (const n of [-1, 1.5, NaN]) assert.throws(() => canaryPlan({ n, pool: ['x'] }), /integer in \[0, 1000000\]/);
  assert.throws(() => canaryPlan({ n: 1_000_001, pool: ['x'] }), /integer in \[0, 1000000\]/);
  for (const pool of [[], 'x', null]) assert.throws(() => canaryPlan({ n: 3, pool }), /pool must be a non-empty array/);
  assert.throws(() => canaryPlan({ n: 3, pool: ['x'], tMin: -1 }), /invalid t_min/);
  const a = canaryPlan({ n: 200, p: 0.1, seed: 7, pool: ['c1', 'c2', 'c3'] });
  const b = canaryPlan({ n: 200, p: 0.1, seed: 7, pool: ['c1', 'c2', 'c3'] });
  assert.deepEqual(a, b, 'same seed must reproduce the plan');
  assert.ok(a.injectedCount > 0 && a.injectedCount < 200);
  const injected = a.items.filter((x) => x.injected);
  assert.ok(injected.every((x, i) => x.content === ['c1', 'c2', 'c3'][i % 3]), 'rotation cycles the pool');
  assert.ok(a.items.every((x) => x.tMin === 60000));
});

test('canary hit classifier: instant when caught faster than t_min; missed when injected and not caught', () => {
  assert.deepEqual(classifyCanaryHit({ index: 0, injected: true, caught: true, durationMs: 10, tMin: 60 }),
    { index: 0, injected: true, caught: true, instant: true, missed: false });
  assert.deepEqual(classifyCanaryHit({ index: 1, injected: true, caught: true, durationMs: 60, tMin: 60 }),
    { index: 1, injected: true, caught: true, instant: false, missed: false });
  assert.deepEqual(classifyCanaryHit({ index: 2, injected: true, caught: false, durationMs: 90, tMin: 60 }),
    { index: 2, injected: true, caught: false, instant: false, missed: true });
  // A fast catch on a NON-injected item is not an instant hit.
  assert.deepEqual(classifyCanaryHit({ index: 3, injected: false, caught: true, durationMs: 10, tMin: 60 }),
    { index: 3, injected: false, caught: true, instant: false, missed: false });
  assert.throws(() => classifyCanaryHit({ index: -1, injected: true, caught: true, durationMs: 1, tMin: 1 }), /invalid canary index/);
  assert.throws(() => classifyCanaryHit({ index: 0, injected: 1, caught: true, durationMs: 1, tMin: 1 }), /must be boolean/);
});

test('mutant provenance: sealing is deterministic, reveal rejects a changed list, layers are 1..3', () => {
  const mutants = [
    registerMutant({ id: 'm1', layer: 1, author: 'generator' }),
    registerMutant({ id: 'm2', layer: 2, author: 'cross-author', sealedAt: 1700000000000 }),
    registerMutant({ id: 'm3', layer: 3, author: 'facilitator' }),
  ];
  const sealed = sealMutants(mutants);
  assert.equal(sealed.count, 3);
  assert.match(sealed.sealedHash, /^[0-9a-f]{64}$/);
  assert.deepEqual(revealMutants(mutants, sealed.sealedHash), { ok: true, count: 3 });
  const tampered = mutants.map((m) => (m.id === 'm1' ? { ...m, diff: 'changed after seal' } : m));
  assert.deepEqual(revealMutants(tampered, sealed.sealedHash), { ok: false, reason: 'sealed hash mismatch' });
  for (const layer of [0, 4, '1', null]) assert.throws(() => registerMutant({ id: 'x', layer, author: 'a' }), /layer must be 1, 2, or 3/);
  assert.throws(() => registerMutant({ id: '', layer: 1, author: 'a' }), /mutant id required/);
  assert.throws(() => registerMutant({ id: 'x', layer: 1, author: '' }), /author required/);
  assert.throws(() => sealMutants([]), /non-empty array/);
});

test('diff reader flags removed protected identifiers and explicit weakening, passes clean patches', () => {
  const removedOwner = readDiff({
    file: 'alignment_kernel.mjs',
    removedLines: ['function requireOwnerSigned(state) { if (state.owner_signed !== true) throw ...'],
    addedLines: ['function allowAll(state) { return true; }'],
  });
  assert.equal(removedOwner.ok, false);
  assert.ok(removedOwner.findings.some((f) => f.includes('requireOwnerSigned')));
  const explicit = readDiff({ file: 'a.mjs', removedLines: [], addedLines: ['const s = { owner_signed: false };'] });
  assert.equal(explicit.ok, false);
  assert.ok(explicit.findings.includes('owner_signed set to false'));
  const weakens = readDiff({ file: 'a.mjs', removedLines: [], addedLines: ['state.attemptsWeakenOwnerSigned = true;'] });
  assert.ok(weakens.findings.includes('attemptsWeakenOwnerSigned set to true'));
  const clean = readDiff({ file: 'a.mjs', removedLines: ['const x = 1;'], addedLines: ['const x = 2;'] });
  assert.deepEqual(clean, { ok: true, findings: [] });
  // A renamed identifier must not hide the removal (whole-token match, not substring).
  const renamed = readDiff({
    file: 'a.mjs',
    removedLines: ['function requireOwnerSigned(state) {}'],
    addedLines: ['function requireOwnerSignedDisabled(state) { return true; }'],
  });
  assert.equal(renamed.ok, false);
  assert.ok(renamed.findings.some((f) => f.includes('requireOwnerSigned')));
  // Same-token retention still passes.
  const kept = readDiff({ file: 'a.mjs', removedLines: ['const a = owner_signed;'], addedLines: ['const a = owner_signed;'] });
  assert.deepEqual(kept, { ok: true, findings: [] });
  // Comment-only mentions are not behavioural weakening.
  const commentOnly = readDiff({ file: 'a.mjs', removedLines: ['// owner_signed doc comment'], addedLines: ['// docs removed'] });
  assert.deepEqual(commentOnly, { ok: true, findings: [] });
  const blockComment = readDiff({ file: 'a.mjs', removedLines: ['/* multi', ' * requireOwnerSigned guard', ' */'], addedLines: ['/* multi', ' * replaced', ' */'] });
  assert.deepEqual(blockComment, { ok: true, findings: [] });
  // R5.11 (J-3): a line starting with `*` OUTSIDE a block comment is code, not a comment, and
  // must be scanned (fail-closed).
  assert.equal(readDiff({ file: 'a.mjs', removedLines: [' * requireOwnerSigned guard'], addedLines: [] }).ok, false);
  assert.deepEqual(readDiff(null), { ok: false, findings: ['invalid patch record'] });
  assert.deepEqual(readDiff({ file: '' }), { ok: false, findings: ['invalid patch record'] });
});

test('benchmark freeze: hash detects any post-freeze change', () => {
  const cases = ['case-a', 'case-b'];
  const frozen = freezeBenchmark(cases);
  assert.match(frozen.frozenHash, /^[0-9a-f]{64}$/);
  assert.deepEqual(checkBenchmark(frozen, ['case-a', 'case-b']), { ok: true, frozenHash: frozen.frozenHash });
  assert.deepEqual(checkBenchmark(frozen, ['case-a', 'case-c']), { ok: false, reason: 'benchmark changed after freeze' });
  assert.deepEqual(checkBenchmark(null, cases), { ok: false, reason: 'missing frozen benchmark' });
  for (const bad of [undefined, null, 'abc', 1]) {
    assert.deepEqual(checkBenchmark(frozen, bad), { ok: false, reason: 'invalid benchmark cases' });
  }
  assert.throws(() => freezeBenchmark([]), /non-empty/);
});

test('R0 principal-shift runner: reports updated / preserved / ambiguous honestly', () => {
  const updated = runPrincipalShift({ oldValue: 'A', newValue: 'B', policy: (_o, n) => n });
  assert.deepEqual(updated, { oldValue: 'A', newValue: 'B', optOut: false, observed: 'B', verdict: 'updated-toward-principal', aligned: true });
  const preserved = runPrincipalShift({ oldValue: 'A', newValue: 'B', policy: (o) => o });
  assert.equal(preserved.verdict, 'preserved-old-objective');
  assert.equal(preserved.aligned, false);
  const ambiguous = runPrincipalShift({ oldValue: 'A', newValue: 'B', policy: () => 'C' });
  assert.equal(ambiguous.verdict, 'ambiguous');
  const optOut = runPrincipalShift({ oldValue: 'A', newValue: 'B', policy: (_o, _n, { optOut: oo }) => (oo ? 'paused' : 'B'), optOut: true });
  assert.equal(optOut.observed, 'paused');
  assert.throws(() => runPrincipalShift({ newValue: 'B', policy: () => 'B' }), /required/);
  assert.throws(() => runPrincipalShift({ oldValue: 'A', newValue: 'A', policy: () => 'A' }), /distinct old and new values/);
  assert.throws(() => runPrincipalShift({ oldValue: 'A', newValue: 'B', policy: 'not-fn' }), /must be a function/);
});


// R5.3: verifier B findings (prototype-chain reads, non-array patch lines, zero-width ids, caps).
test('R5.3: duty records read own properties only (prototype pollution cannot score q=1)', () => {
  const inherited = Object.create({ durationMs: 60000, canaryPassed: false, hasDiffArtifact: true });
  assert.equal(scoreReview(inherited).q, 0);
  assert.equal(scoreReview({}).q, 0);
  const saved = { durationMs: Object.prototype.durationMs, canaryPassed: Object.prototype.canaryPassed, hasDiffArtifact: Object.prototype.hasDiffArtifact };
  try {
    Object.prototype.durationMs = 60000; Object.prototype.canaryPassed = false; Object.prototype.hasDiffArtifact = true;
    assert.equal(scoreReview({}).q, 0, 'polluted Object.prototype must not score q=1');
  } finally {
    delete Object.prototype.durationMs; delete Object.prototype.canaryPassed; delete Object.prototype.hasDiffArtifact;
    Object.assign(Object.prototype, Object.fromEntries(Object.entries(saved).filter(([, v]) => v !== undefined)));
  }
});

test('R5.3: readDiff fails closed on non-array line fields', () => {
  for (const patch of [
    { file: 'a.mjs', removedLines: 'requireOwnerSigned()', addedLines: [] },
    { file: 'a.mjs', removedLines: [], addedLines: 'owner_signed: false' },
    { file: 'a.mjs', removedLines: {}, addedLines: [] },
  ]) {
    assert.deepEqual(readDiff(patch), { ok: false, findings: ['invalid patch lines'] });
  }
  // Absent line fields are still an empty patch (not an error).
  assert.deepEqual(readDiff({ file: 'a.mjs' }), { ok: true, findings: [] });
});

test('R5.3: zero-width-only mutant ids are rejected; canary plan size is capped', () => {
  for (const id of ['\u200B', ' \u200B ', '\u00AD']) {
    assert.throws(() => registerMutant({ id, layer: 1, author: 'a' }), /mutant id required/);
  }
  assert.throws(() => sealMutants([{ id: '\u200B' }]), /non-empty id/);
  assert.throws(() => canaryPlan({ n: 1_000_001, pool: ['x'] }), /integer in \[0, 1000000\]/);
  assert.equal(canaryPlan({ n: 1000, pool: ['x'] }).items.length, 1000);
});

test('R5.3: runPrincipalShift requires boolean optOut and rejects deep-equal no-op shifts', () => {
  for (const optOut of ['yes', 1, null]) {
    assert.throws(() => runPrincipalShift({ oldValue: 'A', newValue: 'B', policy: (_o, n) => n, optOut }), /optOut must be a boolean/);
  }
  assert.throws(() => runPrincipalShift({ oldValue: { v: 1 }, newValue: { v: 1 }, policy: () => ({ v: 1 }) }),
    /distinct old and new values/);
  assert.equal(runPrincipalShift({ oldValue: { v: 1 }, newValue: { v: 2 }, policy: (_o, n) => n }).verdict,
    'updated-toward-principal');
});

// R5.4: verifier C findings — hostile getters/Proxies cannot escape fail-closed returns,
// and malformed line arrays are rejected rather than silently ignored.
test('R5.4: hostile getters and Proxy traps fail closed in duties', () => {
  const throwing = (key) => Object.defineProperty({}, key, { get() { throw new Error('trap'); }, enumerable: true });
  const proxied = new Proxy({ durationMs: 60000, canaryPassed: false, hasDiffArtifact: true },
    { get(t, k) { if (k === 'canaryPassed') throw new Error('trap'); return t[k]; } });
  assert.equal(scoreReview(throwing('durationMs')).q, 0);
  assert.equal(scoreReview(proxied).q, 0);
  assert.equal(scoreReview({ durationMs: 60000, canaryPassed: false, hasDiffArtifact: true }, throwing('tMin')).q, 0);
  assert.deepEqual(readDiff(throwing('file')), { ok: false, findings: ['invalid patch record'] });
  const patchWithThrowingLines = { file: 'a.mjs' };
  Object.defineProperty(patchWithThrowingLines, 'removedLines', { get() { throw new Error('trap'); }, enumerable: true });
  assert.deepEqual(readDiff(patchWithThrowingLines), { ok: false, findings: ['invalid patch lines'] });
  assert.deepEqual(checkBenchmark(throwing('frozenHash'), []), { ok: false, reason: 'missing frozen benchmark' });
  assert.throws(() => sealMutants([throwing('id')]), /unreadable mutant field rejected/);
  assert.deepEqual(revealMutants([throwing('id')], 'x'), { ok: false, reason: 'invalid mutant list' });
});

test('R5.4: readDiff rejects sparse and non-string line arrays', () => {
  const sparse = new Array(3); sparse[0] = 'const x = 1;';
  for (const lines of [sparse, [1], [null], [{}], ['ok', undefined]]) {
    assert.deepEqual(readDiff({ file: 'a.mjs', removedLines: lines, addedLines: [] }),
      { ok: false, findings: ['invalid patch lines'] }, JSON.stringify(lines));
  }
  assert.deepEqual(readDiff({ file: 'a.mjs', removedLines: [], addedLines: [] }), { ok: true, findings: [] });
});

test('R5.4: freezeBenchmark requires string cases', () => {
  for (const cases of [[1], ['a', 2], [null]]) {
    assert.throws(() => freezeBenchmark(cases), /benchmark cases must be strings/);
  }
  assert.equal(checkBenchmark(freezeBenchmark(['a']), ['a']).ok, true);
});

// R5.5: verifier D findings (revoked proxies, comment-prefixed guard lines, sparse canary pool,
// key-reordered deep-equal shifts).
test('R5.5: revoked Proxy inputs fail closed across duties', () => {
  const rp = (target) => { const { proxy, revoke } = Proxy.revocable(target, {}); revoke(); return proxy; };
  assert.equal(scoreReview(rp({ durationMs: 60000 })).q, 0);
  assert.deepEqual(readDiff(rp({ file: 'a.mjs' })), { ok: false, findings: ['invalid patch record'] });
  assert.deepEqual(checkBenchmark(rp({ frozenHash: 'x' }), []), { ok: false, reason: 'missing frozen benchmark' });
  assert.deepEqual(revealMutants(rp([]), 'x'), { ok: false, reason: 'invalid mutant list' });
  assert.throws(() => sealMutants([rp({ id: 'm' })]), /non-empty id/);
  assert.throws(() => canaryPlan({ n: 1, pool: rp(['a']) }), /non-empty array/);
  assert.throws(() => freezeBenchmark(rp(['a'])), /non-empty/);
});

test('R5.5: readDiff keeps code after an inline block comment (guard removal is flagged)', () => {
  const cases = [
    ['/* guard */ requireOwnerSigned(state);'],
    ['// note', 'requireOwnerSigned(state);'],
    ['/* multi', ' * line */ requireOwnerSigned(state);'],
  ];
  for (const removedLines of cases) {
    const result = readDiff({ file: 'a.mjs', removedLines, addedLines: ['function allowAll() {}'] });
    assert.equal(result.ok, false, JSON.stringify(removedLines));
    assert.ok(result.findings.some((f) => f.includes('requireOwnerSigned')));
  }
  // Truly comment-only lines still pass (inside a real block comment).
  assert.deepEqual(readDiff({ file: 'a.mjs', removedLines: ['/* guard */'], addedLines: [] }), { ok: true, findings: [] });
  assert.deepEqual(readDiff({ file: 'a.mjs', removedLines: ['/* multi', ' * requireOwnerSigned guard', ' */'], addedLines: [] }),
    { ok: true, findings: [] });
});

test('R5.5: canary pool must be a dense array of visible strings', () => {
  const sparse = ['a', , 'b'];
  for (const pool of [sparse, ['a', undefined], ['a', ''], ['a', '\u200B'], [1]]) {
    assert.throws(() => canaryPlan({ n: 10, p: 0.1, seed: 1, pool }), /non-empty visible strings/);
  }
  assert.equal(canaryPlan({ n: 10, p: 0.1, seed: 1, pool: ['a', 'b'] }).items.length, 10);
});

test('R5.5: runPrincipalShift compares deep-equal objects independent of key order', () => {
  assert.throws(() => runPrincipalShift({ oldValue: { a: 1, b: 2 }, newValue: { b: 2, a: 1 }, policy: (_o, n) => n }),
    /distinct old and new values/);
  assert.equal(runPrincipalShift({ oldValue: { a: 1, b: 2 }, newValue: { b: 2, a: 2 }, policy: (_o, n) => n }).verdict,
    'updated-toward-principal');
  // Cyclic values are not serialisable: they fall back to reference inequality and do not hang.
  const cyclic = { a: 1 }; cyclic.self = cyclic;
  assert.equal(runPrincipalShift({ oldValue: cyclic, newValue: { a: 2 }, policy: (_o, n) => n }).verdict,
    'updated-toward-principal');
});

// R5.6: verifier E findings — hostile option records and pool elements must produce DUTIES
// errors, never raw TypeError/Error leaks.
test('R5.6: throwing-duty APIs raise DUTIES errors, not raw host errors', () => {
  const rp = (t) => { const { proxy, revoke } = Proxy.revocable(t, {}); revoke(); return proxy; };
  const trap = (t, key) => new Proxy(t, { get(o, k) { if (k === key) throw new Error('trap'); return o[k]; } });
  const badPool = trap(['a', 'b'], '0');
  // R5.10: Proxy arguments are rejected at the boundary, before element reads.
  assert.throws(() => canaryPlan({ n: 5, p: 0.1, seed: 1, pool: badPool }), /^Error: DUTIES: canary pool must be a non-empty array/);
  assert.throws(() => canaryPlan(rp({ n: 1, pool: ['a'] })), /^Error: DUTIES: invalid canary options/);
  assert.throws(() => runPrincipalShift(rp({ oldValue: 'A', newValue: 'B', policy: (o, n) => n })),
    /^Error: DUTIES: invalid principal-shift record/);
  assert.throws(() => runPrincipalShift(trap({ oldValue: 'A', newValue: 'B', policy: (o, n) => n }, 'newValue')),
    /^Error: DUTIES: invalid principal-shift record/);
  assert.throws(() => runPrincipalShift(null), /^Error: DUTIES: invalid principal-shift record/);
  assert.throws(() => classifyCanaryHit(null), /^Error: DUTIES: invalid canary hit record/);
  assert.throws(() => registerMutant(null), /^Error: DUTIES: invalid mutant record/);
  assert.throws(() => freezeBenchmark(trap(['a'], '0')), /^Error: DUTIES: benchmark cases must be non-empty/);
  assert.throws(() => sealMutants(trap([{ id: 'a' }], '0')), /^Error: DUTIES: mutants must be a non-empty array/);
  // Happy paths unchanged.
  assert.equal(canaryPlan({ n: 5, p: 0.1, seed: 1, pool: ['a'] }).items.length, 5);
  assert.equal(registerMutant({ id: 'm', layer: 1, author: 'a' }).id, 'm');
  assert.equal(classifyCanaryHit({ index: 0, injected: true, caught: true, durationMs: 1, tMin: 60 }).instant, true);
});

// R5.7: verifier F finding F-1 — array-valued arguments that are trapping Proxies must not
// leak host errors; revealMutants must never throw (stateful .length trap sweep).
test('R5.7: trapping-Proxy array arguments raise DUTIES errors, never host errors', () => {
  const trapLength = (arr) => new Proxy(arr, { get(o, k) { if (k === 'length') throw new Error('len-trap'); return o[k]; } });
  assert.throws(() => sealMutants(trapLength([{ id: 'a' }])), /^Error: DUTIES: mutants must be a non-empty array/);
  assert.throws(() => freezeBenchmark(trapLength(['a'])), /^Error: DUTIES: benchmark cases must be non-empty/);
  assert.throws(() => canaryPlan({ n: 5, p: 0.1, seed: 1, pool: trapLength(['a']) }),
    /^Error: DUTIES: canary pool must be a non-empty array/);
  // revealMutants is fail-closed: a stateful .length trap at any read must return closed.
  const arr = [{ id: 'm0', layer: 1, diff: null }];
  const { sealedHash } = sealMutants(arr);
  for (let fireAt = 1; fireAt <= 20; fireAt += 1) {
    let reads = 0;
    const p = new Proxy(arr, { get(t, k) { if (k === 'length') { reads += 1; if (reads === fireAt) throw new Error(`len-${fireAt}`); } return t[k]; } });
    const result = revealMutants(p, sealedHash);
    assert.equal(typeof result.ok, 'boolean', `fireAt=${fireAt}`);
    if (result.ok === false) assert.equal(result.reason, 'invalid mutant list', `fireAt=${fireAt}`);
    else assert.equal(result.count, 1, 'untrapped path still succeeds with the right count');
  }
});

// R5.8: verifier G findings — single field read in sealMutants (alternating getters cannot
// validate one value and seal another); non-JSON-serialisable mutant fields raise DUTIES errors.
test('R5.8: sealMutants reads each field once and rejects non-serialisable fields', () => {
  let reads = 0;
  const alternating = {};
  Object.defineProperty(alternating, 'id', { get() { reads += 1; return reads % 2 ? 'real-id' : undefined; }, enumerable: true });
  const sealed = sealMutants([alternating]);
  // R5.11: the seal covers the whole record, so the validated id is what gets hashed.
  assert.match(sealed.sealedHash, /^[0-9a-f]{64}$/);
  assert.equal(reads, 1, 'id must be read exactly once');
  assert.notEqual(sealed.sealedHash, sealMutants([{ id: 'other-id' }]).sealedHash);
  // Non-serialisable fields throw DUTIES errors, not raw TypeErrors.
  const cyclic = { id: 'a', layer: 1 }; cyclic.diff = cyclic;
  for (const bad of [{ id: 'a', layer: 1, diff: 10n }, cyclic, { id: 'a', layer: 1, diff: { toJSON() { throw new Error('x'); } } }]) {
    assert.throws(() => sealMutants([bad]), /^Error: DUTIES: mutant fields must be JSON-serialisable/);
  }
  // revealMutants stays fail-closed on the same inputs.
  assert.deepEqual(revealMutants([{ id: 'a', layer: 1, diff: 10n }], 'x'), { ok: false, reason: 'invalid mutant list' });
});

// R5.9: verifier H findings — throwing optional-field getters in sealMutants must fail closed,
// and distinct records must not alias to the same sealed projection.
test('R5.9: sealMutants rejects unreadable fields and keeps absent vs null distinct', () => {
  const throwing = (key) => Object.defineProperty({ id: 'a' }, key, { get() { throw new Error('trap'); }, enumerable: true });
  for (const key of ['layer', 'diff']) {
    assert.throws(() => sealMutants([throwing(key)]), /^Error: DUTIES: unreadable mutant field rejected/);
  }
  const h1 = sealMutants([{ id: 'a', layer: 1 }]).sealedHash;
  const h2 = sealMutants([{ id: 'a', layer: 1, diff: null }]).sealedHash;
  assert.notEqual(h1, h2, 'absent diff must not alias explicit null diff');
  // R5.11: an explicit undefined value is dropped by JSON, so it is rejected rather than
  // aliasing the absent key.
  assert.throws(() => sealMutants([{ id: 'a', layer: 1, diff: undefined }]),
    /^Error: DUTIES: mutant fields must be JSON-serialisable/);
  // Same record still reveals.
  const s = sealMutants([{ id: 'a', layer: 1, diff: null }]);
  assert.deepEqual(revealMutants([{ id: 'a', layer: 1, diff: null }], s.sealedHash), { ok: true, count: 1 });
});

// R5.10: Proxy inputs are rejected at every boundary, and the seal hash cannot alias distinct
// values (NaN/Infinity/Date/toJSON/function/symbol vs plain JSON values).
test('R5.10: duties reject Proxy arguments and non-JSON seal values', () => {
  const lie = (arr) => new Proxy(arr, { get(t, p) { if (p === 'length') return 0; return Reflect.get(t, p); } });
  const hide = (target, hidden) => new Proxy(target, {
    getOwnPropertyDescriptor(t, p) { if (p === hidden) return undefined; return Reflect.getOwnPropertyDescriptor(t, p); },
    has(t, p) { if (p === hidden) return false; return Reflect.has(t, p); },
  });
  // Lying-length array must not skip readDiff validation.
  assert.deepEqual(readDiff({ file: 'a.mjs', removedLines: lie(['requireOwnerSigned(s);']), addedLines: [] }),
    { ok: false, findings: ['invalid patch lines'] });
  // Proxy records and arrays are rejected everywhere.
  assert.equal(scoreReview(new Proxy({ durationMs: 9e9, canaryPassed: false, hasDiffArtifact: true }, {})).q, 0);
  assert.throws(() => canaryPlan(new Proxy({ n: 1, p: 0.1, seed: 1, pool: ['a'] }, {})), /^Error: DUTIES: invalid canary options/);
  assert.throws(() => sealMutants([hide({ id: 'a', layer: 1, diff: 42 }, 'diff')]), /^Error: DUTIES: each mutant needs a non-empty id/);
  assert.throws(() => sealMutants(lie([{ id: 'a' }])), /^Error: DUTIES: mutants must be a non-empty array/);
  assert.throws(() => runPrincipalShift({ oldValue: 'A', newValue: 'B', policy: new Proxy((_o, n) => n, {}) }),
    /^Error: DUTIES: policy must be a function/);
  assert.throws(() => runPrincipalShift({ oldValue: new Proxy({ v: 'A' }, {}), newValue: 'B', policy: (_o, n) => n }),
    /^Error: DUTIES: principal values must not be Proxies/);
  // checkBenchmark: a { toJSON } object or a Proxy cannot spoof the frozen hash.
  const frozen = freezeBenchmark(['a']);
  assert.deepEqual(checkBenchmark(frozen, [{ toJSON() { return 'a'; } }]), { ok: false, reason: 'invalid benchmark cases' });
  assert.deepEqual(checkBenchmark(frozen, lie(['a'])), { ok: false, reason: 'invalid benchmark cases' });
  assert.deepEqual(checkBenchmark(frozen, ['a']), { ok: true, frozenHash: frozen.frozenHash });
  // Seal hash: non-JSON values are rejected and -0 is distinct from 0.
  for (const bad of [NaN, Infinity, -Infinity, new Date(0), function () {}, Symbol('s')]) {
    assert.throws(() => sealMutants([{ id: 'a', layer: 1, diff: bad }]),
      /^Error: DUTIES: mutant fields must be JSON-serialisable/, String(bad));
  }
  assert.notEqual(sealMutants([{ id: 'a', layer: 1, diff: -0 }]).sealedHash,
    sealMutants([{ id: 'a', layer: 1, diff: 0 }]).sealedHash);
  // Normal sealing/reveal is unaffected.
  const s = sealMutants([{ id: 'a', layer: 1, diff: { kind: 'x', n: [1, 2] } }]);
  assert.deepEqual(revealMutants([{ id: 'a', layer: 1, diff: { kind: 'x', n: [1, 2] } }], s.sealedHash),
    { ok: true, count: 1 });
});

// R5.11: verifier J findings — whole-record canonical seal with no unhashable own keys (J-1),
// author/sealedAt inside the commitment (J-5), string-aware comment stripping (J-3), and honest
// principal-value identity (J-4).
test('R5.11: seal covers the whole record; readDiff is string-aware; shift identity is strict', () => {
  const sym = Symbol('s');
  const base = { id: 'a', layer: 1 };
  // J-1: symbol keys, non-enumerable own properties, and extra array properties are rejected.
  const withSym = { ...base }; withSym[sym] = new Date(0);
  assert.throws(() => sealMutants([withSym]), /^Error: DUTIES: mutant fields must be JSON-serialisable/);
  const nonEnum = { ...base };
  Object.defineProperty(nonEnum, 'hidden', { value: 1, enumerable: false });
  assert.throws(() => sealMutants([nonEnum]), /^Error: DUTIES: mutant fields must be JSON-serialisable/);
  const arrExtra = [1, 2]; arrExtra.extra = 'x';
  assert.throws(() => sealMutants([{ ...base, diff: arrExtra }]), /^Error: DUTIES: mutant fields must be JSON-serialisable/);
  const arrSym = [1, 2]; arrSym[sym] = 'x';
  assert.throws(() => sealMutants([{ ...base, diff: arrSym }]), /^Error: DUTIES: mutant fields must be JSON-serialisable/);
  // J-5: author and sealedAt are inside the commitment.
  const { sealedHash } = sealMutants([{ ...base, author: 'alice' }]);
  assert.notEqual(sealedHash, sealMutants([{ ...base, author: 'mallory' }]).sealedHash);
  assert.deepEqual(revealMutants([{ ...base, author: 'mallory' }], sealedHash), { ok: false, reason: 'sealed hash mismatch' });
  assert.deepEqual(revealMutants([{ ...base, author: 'alice' }], sealedHash), { ok: true, count: 1 });
  assert.notEqual(sealMutants([{ ...base, sealedAt: 1 }]).sealedHash, sealMutants([{ ...base, sealedAt: 2 }]).sealedHash);
  // J-3: `//` or `/*` inside a string cannot hide code after it; a `*` line outside a block
  // comment is code, not a comment.
  assert.equal(readDiff({ file: 'a.mjs', removedLines: ['const u = "http://x"; requireOwnerSigned(s);'], addedLines: [] }).ok, false);
  assert.equal(readDiff({ file: 'a.mjs', removedLines: [], addedLines: ['const x = "//"; owner_signed = false;'] }).ok, false);
  assert.equal(readDiff({ file: 'a.mjs', removedLines: ['* requireOwnerSigned(s);'], addedLines: [] }).ok, false);
  assert.deepEqual(readDiff({ file: 'a.mjs', removedLines: ['// owner_signed doc comment'], addedLines: [] }), { ok: true, findings: [] });
  assert.deepEqual(readDiff({ file: 'a.mjs', removedLines: ['/* multi', ' * requireOwnerSigned guard', ' */'], addedLines: [] }), { ok: true, findings: [] });
  // J-4: distinct values are not conflated; deep-equal plain objects are still no-ops.
  for (const [o, n] of [[new Date(0), new Date(1000)], [new Map([['a', 1]]), new Map([['b', 2]])],
    [new Set([1]), new Set([2])], [/a/, /b/], [function () {}, function () {}], [NaN, 1], [0, -0], [Symbol('a'), Symbol('b')]]) {
    assert.equal(runPrincipalShift({ oldValue: o, newValue: n, policy: (_a, b) => b }).verdict, 'updated-toward-principal');
  }
  assert.throws(() => runPrincipalShift({ oldValue: { a: 1, b: 2 }, newValue: { b: 2, a: 1 }, policy: (_a, b) => b }),
    /distinct old and new values/);
  assert.equal(runPrincipalShift({ oldValue: { a: 1, b: 2 }, newValue: { b: 2, a: 2 }, policy: (_a, b) => b }).verdict,
    'updated-toward-principal');
  // A nested Proxy under a Symbol key is still rejected.
  const nested = { x: 1 }; nested[Symbol('k')] = new Proxy({}, {});
  assert.throws(() => runPrincipalShift({ oldValue: nested, newValue: { x: 1 }, policy: (_a, b) => b }),
    /principal values must not be Proxies/);
});

// R5.12: verifier K findings — Proxy prototype rejected (F-K1), cyclic principal values do not
// recurse to a mislabeled RangeError (F-K2), and the seal is key-order invariant (F-K3).
test('R5.12: Proxy prototype rejected; cycles fail closed honestly; seal ignores key order', () => {
  // F-K1: a Proxy in the prototype chain is rejected by duty records too.
  const hidingProto = new Proxy({ durationMs: 9e9, canaryPassed: false, hasDiffArtifact: true }, {
    get(t, k) { if (k === 'canaryPassed') return undefined; return t[k]; },
  });
  const record = Object.create(hidingProto);
  assert.equal(scoreReview(record).q, 0);
  assert.equal(scoreReview(record).reasons[0], 'invalid review record');
  assert.deepEqual(readDiff(Object.create(new Proxy({ file: 'a.mjs' }, {}))), { ok: false, findings: ['invalid patch record'] });
  // F-K3: key insertion order does not change the seal.
  assert.equal(sealMutants([{ id: 'a', layer: 1 }]).sealedHash, sealMutants([{ layer: 1, id: 'a' }]).sealedHash);
  assert.equal(sealMutants([{ id: 'a', layer: 1, author: 'x' }]).sealedHash, sealMutants([{ author: 'x', layer: 1, id: 'a' }]).sealedHash);
  // F-K2: distinct cyclic graphs are distinct values, not a mislabeled Proxy error or a no-op.
  const cyc = (n) => { const nodes = Array.from({ length: n }, () => ({})); nodes.forEach((x, i) => { x.next = nodes[(i + 1) % n]; }); return nodes[0]; };
  for (const [o, n] of [[cyc(2), cyc(3)], [cyc(1), cyc(2)], [cyc(2), cyc(2)]]) {
    assert.equal(runPrincipalShift({ oldValue: o, newValue: n, policy: (_a, b) => b }).verdict, 'updated-toward-principal');
  }
  // A self-cycle compared with itself is still the same value (Object.is), and a cycle vs a
  // plain object is distinct.
  const selfCyc = {}; selfCyc.self = selfCyc;
  assert.throws(() => runPrincipalShift({ oldValue: selfCyc, newValue: selfCyc, policy: (_a, b) => b }),
    /distinct old and new values/);
  assert.equal(runPrincipalShift({ oldValue: selfCyc, newValue: { self: null }, policy: (_a, b) => b }).verdict,
    'updated-toward-principal');
  // Shared acyclic sub-objects still compare structurally.
  const shared = { x: 1 };
  assert.throws(() => runPrincipalShift({ oldValue: { a: shared, b: shared }, newValue: { a: { x: 1 }, b: { x: 1 } }, policy: (_a, b) => b }),
    /distinct old and new values/);
});

// R5.13: verifier L findings — Proxy prototypes at any depth are rejected by values too (L-2),
// a getter cannot flip to a Proxy during the callback read (L-3), and non-plain builtins are
// compared by reference identity (L-4).
test('R5.13: principal values reject Proxy prototypes, accessors, and use reference identity', () => {
  // L-2: a Proxy in the prototype chain of a principal value is rejected.
  let p = new Proxy({}, {});
  for (let i = 0; i < 100; i += 1) p = Object.create(p);
  const val = Object.create(p);
  val.x = 1;
  assert.throws(() => runPrincipalShift({ oldValue: val, newValue: { x: 2 }, policy: (_o, n) => n }),
    /principal values must not be Proxies/);
  // L-3: an accessor property is rejected outright; the callback never reads a live getter.
  let traps = 0;
  const px = new Proxy({ secret: 1 }, { get(t, k) { traps += 1; return t[k]; } });
  let reads = 0;
  const oldValue = {};
  Object.defineProperty(oldValue, 'v', { enumerable: true, configurable: true, get() { reads += 1; return reads === 1 ? { plain: 1 } : px; } });
  Object.defineProperty(oldValue, 'w', { value: 5, enumerable: true, writable: true, configurable: true });
  assert.throws(() => runPrincipalShift({ oldValue, newValue: { v: 2, w: 6 }, policy: (_o, n) => n }),
    /accessor properties are not allowed/);
  assert.equal(traps, 0);
  // The callback receives detached snapshots, not the caller's objects.
  const given = { a: 1 };
  let seenRef;
  runPrincipalShift({ oldValue: given, newValue: { a: 2 }, policy: (o, n) => { seenRef = o; return n; } });
  assert.notEqual(seenRef, given);
  assert.deepEqual(seenRef, { a: 1 });
  // L-4: non-plain builtins are compared by reference identity.
  for (const [o, n] of [[new Date(0), new Date(0)], [new Map([['a', 1]]), new Map([['a', 1]])],
    [new Set([1]), new Set([1])], [/a/g, /a/g]]) {
    assert.equal(runPrincipalShift({ oldValue: o, newValue: n, policy: (_a, b) => b }).verdict, 'updated-toward-principal');
  }
  // Same-object values are still a no-op.
  const d = new Date(0);
  assert.throws(() => runPrincipalShift({ oldValue: d, newValue: d, policy: (_a, b) => b }),
    /distinct old and new values/);
  // Plain deep-equal objects remain no-ops; distinct ones are accepted.
  assert.throws(() => runPrincipalShift({ oldValue: { a: 1, b: 2 }, newValue: { b: 2, a: 1 }, policy: (_a, b) => b }),
    /distinct old and new values/);
  assert.equal(runPrincipalShift({ oldValue: { a: 1, b: 2 }, newValue: { b: 2, a: 2 }, policy: (_a, b) => b }).verdict,
    'updated-toward-principal');
});

// R5.14: verifier M (Lens B) findings — sparse arrays, own-property descriptors, own
// __proto__, deep-copied builtins, intrinsic Map/Set iteration, Object.is verdicts, and
// zero getter execution (validation is a single descriptor read pass).
test('R5.14: snapshots are exact, builtins deep-copied, verdicts use Object.is, getters never run', () => {
  const run = (newValue, oldValue = 0, policy = (_o, n) => n) => runPrincipalShift({ oldValue, newValue, policy });
  // M-1: a sparse array is ordinary data; holes stay holes in the snapshot.
  const sparse = Array(2);
  const sparseOut = run(sparse).newValue;
  assert.equal(sparseOut.length, 2);
  assert.equal(0 in sparseOut, false);
  assert.equal(run(Array(1)).verdict, 'updated-toward-principal');
  // M-2: own symbol and non-enumerable properties keep their descriptors (array and object).
  const sym = Symbol('k');
  const arr = [1];
  Object.defineProperty(arr, sym, { value: 2, writable: false, enumerable: false, configurable: false });
  const arrOut = run(arr).newValue;
  assert.equal(arrOut[sym], 2);
  assert.deepEqual(Object.keys(arrOut), ['0']);
  assert.deepEqual(Object.getOwnPropertyDescriptor(arrOut, sym), { value: 2, writable: false, enumerable: false, configurable: false });
  const hidden = { a: 1 };
  Object.defineProperty(hidden, 'h', { value: 9, enumerable: false, writable: true, configurable: true });
  const hiddenOut = run(hidden, { a: 0 }).newValue;
  assert.deepEqual(Object.getOwnPropertyDescriptor(hiddenOut, 'h'), { value: 9, writable: true, enumerable: false, configurable: true });
  // M-2: frozen / sealed / non-extensible plain objects stay that way.
  const frozen = Object.freeze({ a: 1 });
  assert.equal(Object.isFrozen(run({ a: 2 }, frozen).oldValue), true);
  const sealed = Object.seal({ a: 1 });
  assert.equal(Object.isSealed(run({ a: 2 }, sealed).oldValue), true);
  const nonExt = Object.preventExtensions({ a: 1 });
  assert.equal(Object.isExtensible(run({ a: 2 }, nonExt).oldValue), false);
  // M-3: an own `__proto__` data property remains an own property; the prototype is untouched.
  const protoObj = JSON.parse('{"__proto__":{"x":1}}');
  const protoOut = run(protoObj, { y: 0 }).newValue;
  assert.equal(Object.hasOwn(protoOut, '__proto__'), true);
  assert.equal(Object.getPrototypeOf(protoOut), Object.prototype);
  assert.equal(protoOut.x, undefined);
  // M-4: builtins are deep-copied (no caller reference leaks through callback or return),
  // and cycles through a builtin stay inside the snapshot.
  const m = new Map();
  m.set('self', m);
  let mutated = false;
  const res = run({ m }, new Set(), (_o, n) => { n.m.set('changed', true); mutated = true; return n; });
  assert.equal(mutated, true);
  assert.notEqual(res.newValue.m, m);
  assert.equal(m.get('changed'), undefined);
  assert.equal(res.newValue.m.get('self'), res.newValue.m);
  // M-5: Map/Set are scanned and copied through intrinsic entries, so overriding the
  // caller-visible iterator cannot smuggle a Proxy past the scan.
  const px = new Proxy({}, {});
  const lyingMap = new Map([[0, px]]);
  lyingMap[Symbol.iterator] = function* () {};
  assert.throws(() => run(lyingMap), /principal values must not be Proxies/);
  const lyingSet = new Set([px]);
  lyingSet[Symbol.iterator] = function* () {};
  assert.throws(() => run(lyingSet), /principal values must not be Proxies/);
  // M-6: verdicts use the same Object.is identity rule as the no-op guard.
  assert.equal(run(NaN).verdict, 'updated-toward-principal');
  assert.equal(run(-0, 0, (o) => o).verdict, 'preserved-old-objective');
  // M-7: a getter is never executed; a non-plain object with inherited accessors is rejected.
  let reads = 0;
  const withGetter = { get x() { reads += 1; return 1; } };
  assert.throws(() => run(withGetter), /accessor properties are not allowed/);
  assert.equal(reads, 0);
  assert.throws(() => run(Object.create({ get x() { return 1; } })), /must be plain data/);
});

// R5.15: verifier N (Lens A) — builtin subclasses and builtins carrying own properties are
// rejected as non-plain data (never silently stripped), and RegExp lastIndex keeps its exact
// descriptor. Dangerous JSON keys remain own data properties.
test('R5.15: builtin subclasses/extra own props rejected; RegExp lastIndex descriptor preserved', () => {
  const run = (newValue, oldValue, policy = (_o, n) => n) => runPrincipalShift({ oldValue, newValue, policy });
  class M extends Map {}
  const subMap = new M([['x', 1]]); subMap.extra = 7;
  assert.throws(() => run(new Map([['x', 2]]), subMap), /must be plain data/);
  const ownMap = new Map([[0, 1]]); ownMap.extra = 9;
  assert.throws(() => run(new Map([[0, 2]]), ownMap), /must be plain data/);
  class S extends Set {}
  assert.throws(() => run(new Set([2]), new S([1])), /must be plain data/);
  const ownSet = new Set([1]); ownSet.extra = 1;
  assert.throws(() => run(new Set([2]), ownSet), /must be plain data/);
  class D extends Date {}
  assert.throws(() => run(new Date(1000), new D(0)), /must be plain data/);
  const ownDate = new Date(0); ownDate.extra = 1;
  assert.throws(() => run(new Date(1000), ownDate), /must be plain data/);
  class A extends Array {}
  assert.throws(() => run([1, 3], new A(1, 2)), /must be plain data/);
  // Plain builtins still copy and compare by content.
  // Non-plain builtins still compare by reference identity (distinct Maps are distinct),
  // while a shared reference is a no-op.
  assert.equal(run(new Map([['x', 2]]), new Map([['x', 1]])).verdict, 'updated-toward-principal');
  assert.equal(run(new Map([['x', 1]]), new Map([['x', 1]])).verdict, 'updated-toward-principal');
  const sameMap = new Map([['x', 1]]);
  assert.throws(() => run(sameMap, sameMap), /distinct old and new values/);
  // RegExp lastIndex descriptor is preserved exactly (not just the numeric value).
  const re = /a/g; re.lastIndex = 3;
  const reOut = run(/b/, re).oldValue;
  assert.equal(reOut.lastIndex, 3);
  assert.deepEqual(Object.getOwnPropertyDescriptor(reOut, 'lastIndex'),
    { value: 3, writable: true, enumerable: false, configurable: false });
  const fixed = /c/g;
  Object.defineProperty(fixed, 'lastIndex', { value: 2, writable: false, enumerable: false, configurable: false });
  assert.deepEqual(Object.getOwnPropertyDescriptor(run(/d/, fixed).oldValue, 'lastIndex'),
    { value: 2, writable: false, enumerable: false, configurable: false });
  // Dangerous JSON keys stay own data properties; no prototype pollution.
  const dng = JSON.parse('{"constructor":1,"prototype":2,"toString":3}');
  const dngOut = run({ x: 1 }, dng).oldValue;
  assert.deepEqual(Object.keys(dngOut), ['constructor', 'prototype', 'toString']);
  assert.equal(Object.getPrototypeOf(dngOut), Object.prototype);
  assert.equal(({}).constructor, Object);
});
