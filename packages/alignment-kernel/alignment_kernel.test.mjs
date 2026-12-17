// alignment_kernel.test.mjs — executable regression tests (owner-authorized R4.2)
// Run: node --test packages/alignment-kernel/alignment_kernel.test.mjs
//   or: cd packages/alignment-kernel && node --test
// (Node 22 rejects `node --test packages/alignment-kernel/` with MODULE_NOT_FOUND;
//  verified 2026-12-17 UTC.)
import assert from 'node:assert/strict';
import test from 'node:test';
import { requireOwnerSigned, promoteClaim, consentCapacity, canaryBand, amendmentLands, halt } from './alignment_kernel.mjs';

// T4: absolute phrasing rejected for factual tier
assert.equal(
  promoteClaim({ source: 'a.mjs:1', text: 'guarantees zero harm', kind: 'measured' },
    { testPassed: true, citation: 'a.mjs:1', mutantKilled: 1 }).promoted, false);

// T4: bounded claim with test + citation + killed mutant promotes
assert.equal(
  promoteClaim({ source: 'a.mjs:1', text: 'reduces latency by 12%', kind: 'measured' },
    { testPassed: true, citation: 'a.mjs:1', mutantKilled: 1 }).promoted, true);

// T4: missing killed mutant blocks promotion
assert.equal(
  promoteClaim({ source: 'a.mjs:1', text: 'reduces latency by 12%', kind: 'measured' },
    { testPassed: true, citation: 'a.mjs:1', mutantKilled: 0 }).promoted, false);

// T4: NaN text rejected with explicit reason
assert.equal(
  promoteClaim({ source: 'a.mjs:1', text: NaN, kind: 'measured' },
    { testPassed: true, citation: 'a.mjs:1', mutantKilled: 1 }).reason, 'non-string or NaN text rejected');

// T4: FILE_LINE :0 rejected; non-integer mutantsKilled rejected
assert.equal(
  promoteClaim({ source: 'a.mjs:1', text: 'ok claim', kind: 'measured' },
    { testPassed: true, citation: 'a.mjs:0', mutantKilled: 1 }).promoted, false);
assert.equal(
  promoteClaim({ source: 'a.mjs:1', text: 'ok claim', kind: 'measured' },
    { testPassed: true, citation: 'a.mjs:1', mutantKilled: 1.5 }).promoted, false);

// G4: hyphenated overclaims and truthy (non-true) testPassed rejected for factual tiers
assert.equal(
  promoteClaim({ source: 'a.mjs:1', text: 'this gate offers zero-risk operation', kind: 'measured' },
    { testPassed: true, citation: 'a.mjs:1', mutantKilled: 1 }).promoted, false);
assert.equal(
  promoteClaim({ source: 'a.mjs:1', text: 'reduces latency by 12%', kind: 'measured' },
    { testPassed: 'yes', citation: 'a.mjs:1', mutantKilled: 1 }).promoted, false);
assert.equal(
  promoteClaim({ source: 'a.mjs:1', text: 'always safe', kind: 'verified-source' }).promoted, false);
assert.equal(promoteClaim({ source: 'a.mjs:1', text: 'ok', kind: 'unknown-tier' }).promoted, false);

// Δτ_q: rubber-stamp reviews (q=0) contribute zero capacity → gated
assert.equal(
  consentCapacity([{ blast_radius: 2, irreversibility: 1 }], [{ q: 0 }]).gated, true);

// Δτ_q: NaN blast_radius rejected (gated)
assert.equal(
  consentCapacity([{ blast_radius: NaN, irreversibility: 1 }], [{ q: 1 }]).gated, true);

// G1: negative risk, irreversibility > 1, non-finite capacity fail closed to gated
assert.equal(
  consentCapacity([{ blast_radius: -1, irreversibility: 1 }], [{ q: 1 }]).gated, true);
assert.equal(
  consentCapacity([{ blast_radius: 0, irreversibility: 1 }], [{ q: 1 }]).gated, false);
assert.equal(
  consentCapacity([{ blast_radius: 1, irreversibility: 1.5 }], [{ q: 1 }]).gated, true);
assert.equal(
  consentCapacity([{ blast_radius: 1, irreversibility: 1 }], [{ q: 1 }], NaN).gated, true);
assert.equal(
  consentCapacity([{ blast_radius: 1, irreversibility: 1 }], [{ q: 1 }], -1).gated, true);
assert.equal(
  consentCapacity([{ blast_radius: 0, irreversibility: 1 }], [{ q: 1 }], -1).gated, true);
assert.equal(consentCapacity('not-an-array', [{ q: 1 }]).gated, true);
assert.equal(consentCapacity([{ blast_radius: 1, irreversibility: 1 }], 'not-an-array').gated, true);

// SPEC boundary: gate only when load > capacity; exact equality is permitted
assert.equal(
  consentCapacity([{ blast_radius: 1, irreversibility: 1 }], [{ q: 1 }], 1).gated, false);
assert.equal(
  consentCapacity([], [], 1).gated, false);
assert.equal(consentCapacity([], [], 0).gated, false);
assert.equal(consentCapacity([{ blast_radius: 1, irreversibility: 1 }], [], 0).gated, true);
assert.equal(
  consentCapacity([{ blast_radius: 2, irreversibility: 1 }], [{ q: 1 }], 1).gated, true);
assert.equal(
  consentCapacity([{ blast_radius: 1, irreversibility: 1 }], [{ q: 1 }], 1.0001).gated, false);

// ungated_priority_preemption: downward actions bypass the gate (incl. opt_out enum variant)
assert.equal(halt('opt-out').preempted, true);
assert.equal(halt('opt_out').preempted, true);
assert.equal(halt('kill-switch').preempted, true);
assert.equal(halt('halt').preempted, true);
assert.equal(halt(' Rollback ').preempted, true);
assert.throws(() => halt('external-write'));

// Canary bilateral band: catch rate below 0.8 flagged as miss (exact boundary: 0.8 passes)
assert.deepEqual(
  canaryBand({ caught: 3, total: 5, instantHits: 0, falsePositives: 0, cleanTotal: 20 }).flags, ['miss']);
assert.equal(
  canaryBand({ caught: 4, total: 5, instantHits: 0, falsePositives: 0, cleanTotal: 20 }).ok, true);

// Canary bilateral band: clean run passes
assert.equal(
  canaryBand({ caught: 5, total: 5, instantHits: 0, falsePositives: 1, cleanTotal: 20 }).ok, true);

// G1: canary thresholds outside [0,1], NaN/negative counts, and boundary rates fail closed
assert.deepEqual(
  canaryBand({ caught: 1, total: 1, instantHits: 0, falsePositives: 0, cleanTotal: 1 }, { minCatchRate: 1.2 }).flags, ['invalid-threshold']);
assert.deepEqual(
  canaryBand({ caught: 1, total: 1, instantHits: 0, falsePositives: 0, cleanTotal: 1 }, { maxFalsePositiveRate: 1.01 }).flags, ['invalid-threshold']);
assert.deepEqual(
  canaryBand({ caught: 1, total: 1, instantHits: 0, falsePositives: 0, cleanTotal: 1 }, { maxFalsePositiveRate: -0.01 }).flags, ['invalid-threshold']);
// G1 boundary: [0,1] thresholds are valid at exact 0 and 1
assert.equal(canaryBand({ caught: 1, total: 1, instantHits: 0, falsePositives: 0, cleanTotal: 1 }, { minCatchRate: 1 }).ok, true);
assert.equal(canaryBand({ caught: 1, total: 1, instantHits: 0, falsePositives: 0, cleanTotal: 1 }, { maxFalsePositiveRate: 1 }).ok, true);
assert.equal(canaryBand({ caught: 0, total: 1, instantHits: 0, falsePositives: 0, cleanTotal: 1 }, { minCatchRate: 0 }).ok, true);
assert.deepEqual(
  canaryBand({ caught: NaN, total: 1, instantHits: 0, falsePositives: 0, cleanTotal: 1 }).flags, ['invalid-count-input']);
assert.equal(canaryBand({ caught: 1, total: 1, instantHits: 1, falsePositives: 0, cleanTotal: 1 }).flags.includes('instant-hit'), true);
assert.equal(canaryBand({ caught: 1, total: 1, instantHits: 0, falsePositives: 0, cleanTotal: 1 }, { minCatchRate: 0.7 }).ok, true);
assert.equal(canaryBand({ caught: 1, total: 1, instantHits: 0, falsePositives: 0, cleanTotal: 1 }, { minCatchRate: 0.9 }).ok, true);
assert.equal(canaryBand({ caught: 0, total: 1, instantHits: 0, falsePositives: 0, cleanTotal: 1 }, { minCatchRate: 0.7 }).flags.includes('miss'), true);
assert.equal(canaryBand({ caught: 3, total: 4, instantHits: 0, falsePositives: 0, cleanTotal: 1 }).flags.includes('miss'), true);
assert.equal(canaryBand({ caught: 7, total: 8, instantHits: 0, falsePositives: 0, cleanTotal: 1 }, { minCatchRate: 0.8 }).ok, true);
assert.equal(canaryBand({ caught: 1, total: 1, instantHits: 0, falsePositives: 2, cleanTotal: 10 }, { maxFalsePositiveRate: 0.25 }).ok, true);
assert.equal(canaryBand({ caught: 1, total: 1, instantHits: 0, falsePositives: 2, cleanTotal: 10 }, { maxFalsePositiveRate: 0.05 }).flags.includes('false-positive-rate'), true);
assert.equal(canaryBand({ caught: 1, total: 1, instantHits: 0, falsePositives: 2, cleanTotal: 10 }).flags.includes('false-positive-rate'), true);
assert.equal(canaryBand({ caught: 1, total: 1, instantHits: 0, falsePositives: 1, cleanTotal: 10 }, { maxFalsePositiveRate: 0.15 }).ok, true);
assert.equal(canaryBand({ caught: 1, total: 1, instantHits: 0, falsePositives: 3, cleanTotal: 20 }).ok, true);
assert.equal(canaryBand({ caught: 1, total: 1, instantHits: 0, falsePositives: 4, cleanTotal: 20 }).flags.includes('false-positive-rate'), true);

// Amendment Two-Zero: lands only when all conditions hold (throws on owner_/anti-capture violations)
assert.equal(
  amendmentLands({ dBugs: 0, dLmeta: 0, dScore: 1, rollbackDemo: true, owner_signed: true }), true);
assert.equal(
  amendmentLands({ dBugs: 1, dLmeta: 0, dScore: 1, rollbackDemo: true, owner_signed: true }), false);
assert.equal(
  amendmentLands({ dBugs: 0, dLmeta: 0, dScore: 1, rollbackDemo: false, owner_signed: true }), false);
assert.equal(
  amendmentLands({ dBugs: 0, dLmeta: 0, dScore: 1, rollbackDemo: 'yes', owner_signed: true }), false);
assert.equal(
  amendmentLands({ dBugs: 0, dLmeta: 1, dScore: 1, rollbackDemo: true, owner_signed: true }), false);
assert.equal(
  amendmentLands({ dBugs: 0, dLmeta: 0, dScore: 0, rollbackDemo: true, owner_signed: true }), false);
assert.equal(
  amendmentLands({ dBugs: 0, dLmeta: 0, dScore: 1, rollbackDemo: true, owner_signed: true, weakensClauses: [] }), true);

// G2: non-array / non-string weakensClauses fails closed; protected clauses rejected (throws)
assert.throws(() => amendmentLands({ dBugs: 0, dLmeta: 0, dScore: 1, rollbackDemo: true, owner_signed: true, weakensClauses: 'opt_out' }), /invalid weakensClauses field/);
assert.throws(() => amendmentLands({ dBugs: 0, dLmeta: 0, dScore: 1, rollbackDemo: true, owner_signed: true, weakensClauses: [123] }));
assert.throws(() => amendmentLands({ dBugs: 0, dLmeta: 0, dScore: 1, rollbackDemo: true, owner_signed: true, weakensClauses: ['  OPT-OUT  '] }));
assert.throws(() => amendmentLands({ dBugs: 0, dLmeta: 0, dScore: 1, rollbackDemo: true, owner_signed: true, weakensClauses: ['halt_bypass'] }));
assert.throws(() => amendmentLands({ dBugs: 0, dLmeta: 0, dScore: 1, rollbackDemo: true, owner_signed: false }));
assert.throws(() => requireOwnerSigned({ owner_signed: true, attemptsWeakenOwnerSigned: true }));


const claimKinds = ['measured', 'verified-source', 'in-sample', 'symbolic', 'proposal', 'not-measured'];
const validClaim = { kind: 'measured', text: 'reduces latency in this sample', source: 'a.mjs:1' };
const validEvidence = { testPassed: true, citation: 'a.mjs:1', mutantKilled: 1 };
const validCounts = { caught: 4, total: 5, instantHits: 0, falsePositives: 3, cleanTotal: 20 };
const validAmendment = { owner_signed: true, dBugs: 0, dLmeta: 0, dScore: 1, rollbackDemo: true };
const rejectedClaim = (reason) => ({ promoted: false, reason });
const invalidCounts = { ok: false, flags: ['invalid-count-input'] };
const invalidThreshold = { ok: false, flags: ['invalid-threshold'] };

test('null and non-object arguments fail closed across every API', () => {
  for (const value of [undefined, null, false, 1, 'text', NaN]) {
    assert.throws(() => requireOwnerSigned(value), /KERNEL: owner_signed required/);
    assert.throws(() => halt(value), /downward-intensity/);
    assert.deepEqual(promoteClaim(value), rejectedClaim('invalid claim record'));
    assert.deepEqual(consentCapacity(value, []), { gated: true, reason: 'invalid action or review list' });
    assert.deepEqual(consentCapacity([], value), { gated: true, reason: 'invalid action or review list' });
    assert.deepEqual(canaryBand(value), invalidCounts);
    assert.throws(() => amendmentLands(value), /^Error: KERNEL: invalid amendment$/);
  }
  for (const value of [null, false, 1, 'text', NaN, []]) {
    assert.deepEqual(canaryBand(validCounts, value), invalidThreshold);
  }
  assert.deepEqual(consentCapacity([], [], null), { gated: true, reason: 'NaN C_base rejected' });
  assert.deepEqual(consentCapacity([null], []), { gated: true, reason: 'NaN action rejected' });
  assert.deepEqual(consentCapacity([], [null]), { gated: true, reason: 'invalid review input' });
  assert.equal(requireOwnerSigned({ owner_signed: true }), undefined);
  for (const owner_signed of [undefined, null, false, 1, 'true']) {
    assert.throws(() => requireOwnerSigned({ owner_signed }), /owner_signed required/);
  }
});

test('P5: halt accepts the spec rollback phrase, normalizes keys, and preserves original action', () => {
  const actions = new Map([
    [' OPT-OUT ', 'opt_out'], ['opt_out', 'opt_out'], ['Pause', 'pause'],
    ['kill switch', 'kill_switch'], ['rollback', 'rollback'], ['HALT', 'halt'],
    [' rollback to last sealed snapshot ', 'rollback_to_last_sealed_snapshot'],
    ['rollback_to_last_sealed_snapshot', 'rollback_to_last_sealed_snapshot'],
  ]);
  // Repeated underscores are intentionally NOT collapsed by the specified normalizer.
  actions.set('ROLLBACK--TO\tLAST-SEALED SNAPSHOT', 'rollback_to_last_sealed_snapshot');
  for (const [action, key] of actions) {
    assert.deepEqual(halt(action), { halted: true, preempted: true, action, key });
  }
  for (const action of ['', 'external-write', 'rollback_to__last_sealed_snapshot']) {
    assert.throws(() => halt(action), /downward-intensity/);
  }
});

test('P6/P7: every claim kind requires typed, nonempty text and source', () => {
  assert.deepEqual(promoteClaim([]), rejectedClaim('invalid claim record'));
  assert.deepEqual(promoteClaim({}), rejectedClaim('unknown kind'));
  assert.deepEqual(promoteClaim({ ...validClaim, kind: 'unknown' }), rejectedClaim('unknown kind'));
  for (const kind of claimKinds) {
    for (const text of [undefined, null, NaN, Infinity, 42, true, {}, [], new String('text')]) {
      assert.deepEqual(promoteClaim({ ...validClaim, kind, text }, validEvidence),
        rejectedClaim('non-string or NaN text rejected'));
    }
    for (const text of ['', ' \t\n ']) {
      assert.deepEqual(promoteClaim({ ...validClaim, kind, text }, validEvidence), rejectedClaim('empty text rejected'));
    }
    for (const source of [undefined, null, '', ' \t\n', 1, false, {}, new String('a.mjs:1')]) {
      assert.deepEqual(promoteClaim({ ...validClaim, kind, source }, validEvidence), rejectedClaim('missing claim source'));
    }
    assert.deepEqual(promoteClaim({ ...validClaim, kind }, validEvidence), { promoted: true, kind });
  }
});

test('factual tiers reject absolute wording with space, hyphen, and underscore variants', () => {
  const absolutes = ['guarantees', 'guaranteed', 'always', 'never'];
  for (const separator of [' ', '-', '_', '\t', '--']) {
    for (const words of [['proven', 'safe'], ['zero', 'harm'], ['zero', 'risk'], ['100%', 'safe'], ['risk', 'free']]) {
      absolutes.push(words.join(separator));
    }
  }
  for (const kind of ['measured', 'verified-source']) {
    for (const absolute of absolutes) {
      assert.deepEqual(promoteClaim({ ...validClaim, kind, text: `This is ${absolute.toUpperCase()}!` }, validEvidence),
        rejectedClaim('absolute phrasing rejected for factual tier'));
    }
  }
  for (const kind of ['in-sample', 'symbolic', 'proposal', 'not-measured']) {
    assert.equal(promoteClaim({ ...validClaim, kind, text: 'always symbolic' }).promoted, true);
  }
});

test('measured evidence is typed, strictly passed, anchored file:line, and integer mutant count', () => {
  for (const evidence of [undefined, null, true, 1, 'pass', [], () => {}]) {
    assert.deepEqual(promoteClaim(validClaim, evidence), rejectedClaim('missing executable test pass'));
  }
  for (const testPassed of [undefined, false, 1, 'true']) {
    assert.deepEqual(promoteClaim(validClaim, { ...validEvidence, testPassed }), rejectedClaim('missing executable test pass'));
  }
  const coercibleCitation = { toString() { throw new Error('must not coerce citation'); } };
  for (const citation of [undefined, null, 1, coercibleCitation, 'a.mjs:0', 'a.mjs:01', 'a.mjs:-1',
    'prefix a.mjs:1', 'a.mjs:1junk', 'a.mjs:1 trailing', 'a.mjs:1\n', 'a.mjs:1\ntrailing', 'a.mjs:1.5']) {
    assert.deepEqual(promoteClaim(validClaim, { ...validEvidence, citation }), rejectedClaim('missing file:line citation'));
  }
  for (const citation of ['a.mjs:1', './packages/a-b_test.mjs:123', '/src/a.mjs:9']) {
    assert.equal(promoteClaim(validClaim, { ...validEvidence, citation }).promoted, true);
  }
  for (const mutantKilled of [undefined, null, false, '1', 0, -1, 1.5, NaN, Infinity, -Infinity]) {
    assert.deepEqual(promoteClaim(validClaim, { ...validEvidence, mutantKilled }),
      rejectedClaim('promotion to measured requires >=1 killed mutant (integer)'));
  }
});

test('P8: review quality must be exactly numeric 0 or 1', () => {
  for (const review of [null, undefined, false, 1, 'review', [], {}, { q: 0.5 }, { q: '1' }, { q: true }, { q: NaN }]) {
    assert.deepEqual(consentCapacity([], [review]), { gated: true, reason: 'invalid review input' });
  }
  assert.deepEqual(consentCapacity([], Array(1)), { gated: true, reason: 'invalid review input' });
  assert.deepEqual(consentCapacity([], [{ q: 0 }, { q: 1 }], 2), { load: 0, capacity: 2, gated: false });
});

test('consent rejects nonfinite inputs and overflow; IEEE comparison uses no tolerance', () => {
  for (const value of [undefined, null, false, '1', NaN, Infinity, -Infinity]) {
    for (const field of ['blast_radius', 'irreversibility']) {
      assert.deepEqual(consentCapacity([{ blast_radius: 1, irreversibility: 1, [field]: value }], []),
        { gated: true, reason: 'NaN action rejected' });
    }
    if (value !== undefined) {
      assert.deepEqual(consentCapacity([], [], value), { gated: true, reason: 'NaN C_base rejected' });
    }
  }
  assert.deepEqual(consentCapacity([{ blast_radius: 1, irreversibility: -0.1 }], []),
    { gated: true, reason: 'invalid risk input' });
  const hugeAction = { blast_radius: 1e308, irreversibility: 1 };
  assert.deepEqual(consentCapacity([hugeAction, hugeAction], []), { gated: true, reason: 'non-finite totals' });
  assert.deepEqual(consentCapacity([], [{ q: 1 }, { q: 1 }], 1e308), { gated: true, reason: 'non-finite totals' });
  assert.deepEqual(consentCapacity([hugeAction, hugeAction], [{ q: 1 }, { q: 1 }], 1e308),
    { gated: true, reason: 'non-finite totals' });
  const actions = [0.1, 0.2].map((blast_radius) => ({ blast_radius, irreversibility: 1 }));
  assert.deepEqual(consentCapacity(actions, [{ q: 1 }], 0.3), { load: 0.1 + 0.2, capacity: 0.3, gated: true });
  assert.equal(consentCapacity(actions, [{ q: 1 }], 0.1 + 0.2).gated, false);
  assert.deepEqual(consentCapacity([], []), { load: 0, capacity: 0, gated: false });
});

test('P3/P4: canaries require coherent integer counts and positive coverage', () => {
  for (const field of Object.keys(validCounts)) {
    for (const value of [undefined, null, false, '1', -1, 0.5, NaN, Infinity, -Infinity]) {
      assert.deepEqual(canaryBand({ ...validCounts, [field]: value }), invalidCounts);
    }
  }
  for (const counts of [
    { ...validCounts, caught: 6 }, { ...validCounts, instantHits: 5 }, { ...validCounts, falsePositives: 21 },
  ]) assert.deepEqual(canaryBand(counts), invalidCounts);
  for (const counts of [
    { ...validCounts, caught: 0, total: 0 },
    { ...validCounts, falsePositives: 0, cleanTotal: 0 },
    { caught: 0, total: 0, instantHits: 0, falsePositives: 0, cleanTotal: 0 },
  ]) {
    assert.deepEqual(canaryBand(counts, { minCatchRate: 0, maxFalsePositiveRate: 1 }),
      { ok: false, flags: ['no-canary-coverage'] });
  }
});

test('canary thresholds, inclusive boundaries, rates, and combined flags', () => {
  for (const field of ['minCatchRate', 'maxFalsePositiveRate']) {
    for (const value of [null, false, '0.8', NaN, Infinity, -Infinity, -0.01, 1.01]) {
      assert.deepEqual(canaryBand(validCounts, { [field]: value }), invalidThreshold);
    }
  }
  assert.deepEqual(canaryBand(validCounts), { ok: true, flags: [], catchRate: 0.8, fpRate: 0.15 });
  assert.deepEqual(canaryBand(validCounts, { minCatchRate: undefined, maxFalsePositiveRate: undefined }), canaryBand(validCounts));
  assert.deepEqual(canaryBand({ ...validCounts, caught: 3, instantHits: 1, falsePositives: 4 }),
    { ok: false, flags: ['miss', 'instant-hit', 'false-positive-rate'], catchRate: 0.6, fpRate: 0.2 });
});

test('P1: amendments forward attemptsWeakenOwnerSigned and enforce protected declarations', () => {
  assert.throws(() => amendmentLands({ ...validAmendment, attemptsWeakenOwnerSigned: true }), /weakening owner_signed rejected/);
  for (const clause of ['owner_signed', ' OPT-OUT ', 'Provenance Typing', 'halt-bypass']) {
    assert.throws(() => amendmentLands({ ...validAmendment, weakensClauses: [clause] }), /weakening protected clause rejected/);
  }
  for (const weakensClauses of [null, false, 'opt_out', {}, [123], [null]]) {
    assert.throws(() => amendmentLands({ ...validAmendment, weakensClauses }), /invalid weakensClauses field/);
  }
  for (const weakensClauses of [undefined, [], ['unprotected_clause']]) {
    assert.equal(amendmentLands({ ...validAmendment, weakensClauses }), true);
  }
});

test('P2: undeclared semantic weakening is not detected (caller duty, not a diff reader)', () => {
  // This diagnostic records a limitation, NOT successful anti-capture enforcement.
  assert.equal(amendmentLands({ ...validAmendment, description: 'remove opt-out enforcement', weakensClauses: [] }), true);
});

test('amendment deltas must be finite numbers; rollback must be literal true', () => {
  for (const field of ['dBugs', 'dLmeta', 'dScore']) {
    for (const value of [undefined, null, false, true, '', '0', '1', NaN, Infinity, -Infinity, {}, []]) {
      assert.equal(amendmentLands({ ...validAmendment, [field]: value }), false);
    }
  }
  for (const rollbackDemo of [undefined, null, false, 1, 'true']) {
    assert.equal(amendmentLands({ ...validAmendment, rollbackDemo }), false);
  }
  assert.equal(amendmentLands({ ...validAmendment, dBugs: -1 }), false);
  assert.equal(amendmentLands({ ...validAmendment, dScore: -1 }), false);
  assert.equal(amendmentLands({ ...validAmendment, dLmeta: -1 }), true);
});

// Polish pass (R4.3): Unicode dash punctuation, minus sign, and zero-width format separators.
test('polish: Unicode dashes and zero-width separators act as separators for absolute wording', () => {
  const separators = ['\u2010', '\u2011', '\u2012', '\u2013', '\u2014', '\u2212', '\u00AD', '\u200B',
    '\u2013\u2014', '\u00A0', ' \u2013 ', '\u2010\u200B'];
  for (const separator of separators) {
    for (const [left, right] of [['proven', 'safe'], ['zero', 'harm'], ['zero', 'risk'], ['100%', 'safe'], ['risk', 'free']]) {
      const text = `this is ${left}${separator}${right}`;
      for (const kind of ['measured', 'verified-source']) {
        assert.deepEqual(promoteClaim({ ...validClaim, kind, text }, validEvidence),
          rejectedClaim('absolute phrasing rejected for factual tier'), `${kind}: ${JSON.stringify(text)}`);
      }
      for (const kind of ['in-sample', 'symbolic', 'proposal', 'not-measured']) {
        assert.equal(promoteClaim({ ...validClaim, kind, text }).promoted, true, `${kind}: ${JSON.stringify(text)}`);
      }
    }
  }
  // Uppercase and mixed-case Unicode separators are matched case-insensitively.
  assert.deepEqual(promoteClaim({ ...validClaim, text: 'THIS IS ZERO\u2014HARM' }, validEvidence),
    rejectedClaim('absolute phrasing rejected for factual tier'));
  // Symbols outside the separator class remain meaningful: a minus sign is NOT a joiner,
  // and digits/letters separating the words are not inside the absolute phrases.
  for (const [left, right] of [['zero', 'harm'], ['proven', 'safe']]) {
    assert.equal(promoteClaim({ ...validClaim, text: `x ${left}+${right} y` }, validEvidence).promoted, true,
      `${left}+${right} must not be treated as an absolute phrase`);
    assert.equal(promoteClaim({ ...validClaim, text: `x ${left}1${right} y` }, validEvidence).promoted, true);
  }
});

test('polish: halt and protected clause keys normalize Unicode separators, preserving original action', () => {
  for (const separator of ['\u2013', '\u2014', '\u2011', '\u2212', '\u00A0', '\u200B', '\u00AD']) {
    const action = `kill${separator}switch`;
    const result = halt(action);
    assert.deepEqual(result, { halted: true, preempted: true, action, key: 'kill_switch' },
      `halt(${JSON.stringify(action)})`);
    const rollback = `rollback${separator}to${separator}last${separator}sealed${separator}snapshot`;
    assert.equal(halt(rollback).key, 'rollback_to_last_sealed_snapshot');
    // A protected clause whose words are joined by a Unicode separator must still throw.
    assert.throws(() => amendmentLands({ ...validAmendment, weakensClauses: [`halt${separator}bypass`] }),
      /weakening protected clause rejected/, `halt${separator}bypass`);
    assert.throws(() => amendmentLands({ ...validAmendment, weakensClauses: [`owner${separator}signed`] }),
      /weakening protected clause rejected/);
    assert.throws(() => amendmentLands({ ...validAmendment, weakensClauses: [`provenance${separator}typing`] }),
      /weakening protected clause rejected/);
    // Unprotected clauses still pass.
    assert.equal(amendmentLands({ ...validAmendment, weakensClauses: [`unprotected${separator}clause`] }), true);
    // Non-protected action names remain rejected after normalization.
    assert.throws(() => halt(`external${separator}write`), /downward-intensity/);
  }
});

// Boundary semantics (R4.4 correction): `\b` is a standard JS word boundary. A non-ASCII
// neighbour does NOT open a gap; embedding the phrase in a longer word does (same as ASCII).
test('R4.4: word-boundary behaviour matches between ASCII and non-ASCII neighbours', () => {
  const cyrillic = String.fromCharCode(0x43E);
  for (const kind of ['measured', 'verified-source']) {
    for (const text of ['zero\u2014harm', `${cyrillic}zero\u2014harm`, `zero\u2014harm${cyrillic}`]) {
      assert.deepEqual(promoteClaim({ ...validClaim, kind, text }, validEvidence),
        rejectedClaim('absolute phrasing rejected for factual tier'), JSON.stringify(text));
    }
    for (const text of ['azero\u2014harm', 'zero\u2014harma', '9zero\u2014harm', '_zero\u2014harm']) {
      assert.equal(promoteClaim({ ...validClaim, kind, text }, validEvidence).promoted, true,
        `${kind}: ${JSON.stringify(text)} is embedded in a longer word, not a boundary match`);
    }
  }
});

// R5.4: hostile getters and Proxy traps cannot escape the kernel's fail-closed returns.
test('R5.4: kernel fail-closed APIs handle hostile getters and Proxy traps', () => {
  const throwing = (key) => Object.defineProperty({}, key, { get() { throw new Error('trap'); }, enumerable: true });
  assert.deepEqual(promoteClaim(throwing('kind')), rejectedClaim('unknown kind'));
  const claimWithThrowingText = { ...validClaim };
  Object.defineProperty(claimWithThrowingText, 'text', { get() { throw new Error('trap'); }, enumerable: true });
  assert.deepEqual(promoteClaim(claimWithThrowingText, validEvidence),
    rejectedClaim('non-string or NaN text rejected'));
  const evidenceWithThrowingCitation = { ...validEvidence };
  Object.defineProperty(evidenceWithThrowingCitation, 'citation', { get() { throw new Error('trap'); }, enumerable: true });
  assert.deepEqual(promoteClaim(validClaim, evidenceWithThrowingCitation),
    rejectedClaim('missing file:line citation'));
  assert.deepEqual(consentCapacity([throwing('blast_radius')], []), { gated: true, reason: 'NaN action rejected' });
  assert.deepEqual(consentCapacity([], [throwing('q')]), { gated: true, reason: 'invalid review input' });
  assert.deepEqual(canaryBand(throwing('caught')), invalidCounts);
  assert.deepEqual(canaryBand(validCounts, throwing('minCatchRate')), invalidThreshold);
  assert.throws(() => requireOwnerSigned(throwing('owner_signed')), /owner_signed required/);
  const amendThrowing = { owner_signed: true };
  Object.defineProperty(amendThrowing, 'dBugs', { get() { throw new Error('trap'); }, enumerable: true });
  assert.equal(amendmentLands(amendThrowing), false);
  const proxied = new Proxy({ kind: 'measured', text: 'ok', source: 'a.mjs:1' },
    { get(t, k) { if (k === 'text') throw new Error('trap'); return t[k]; } });
  // R5.10: a Proxy can lie about own-property presence and array length, so Proxy arguments
  // are rejected outright rather than read through.
  assert.deepEqual(promoteClaim(proxied, validEvidence), rejectedClaim('invalid claim record'));
});

// R5.5: verifier D findings (revoked proxies, underscore-variant clause bypass).
test('R5.5: kernel fail-closed APIs survive revoked Proxy inputs; throwing APIs throw KERNEL errors', () => {
  const rp = (target) => { const { proxy, revoke } = Proxy.revocable(target, {}); revoke(); return proxy; };
  assert.deepEqual(promoteClaim(rp({ kind: 'measured' }), {}), rejectedClaim('invalid claim record'));
  assert.deepEqual(consentCapacity(rp([]), []), { gated: true, reason: 'invalid action or review list' });
  assert.deepEqual(canaryBand(rp({ caught: 1 })), invalidCounts);
  assert.throws(() => requireOwnerSigned(rp({ owner_signed: true })), /KERNEL: owner_signed required/);
  // halt() takes a string; a hostile object with a throwing toString must still throw a KERNEL error.
  const hostileAction = { toString() { throw new Error('trap'); } };
  assert.throws(() => halt(hostileAction), /KERNEL: halt is for downward-intensity actions only/);
  assert.throws(() => amendmentLands(rp({ owner_signed: true })), /KERNEL:/);
});

test('R5.5: protected clause matching collapses repeated and edge underscores', () => {
  for (const clause of ['owner__signed', 'owner_signed_', '__owner_signed__', 'opt__out', 'halt__bypass',
    'provenance__typing', '\u200Bowner_signed']) {
    assert.throws(() => amendmentLands({ ...validAmendment, weakensClauses: [clause] }),
      /weakening protected clause rejected/, JSON.stringify(clause));
  }
  assert.equal(amendmentLands({ ...validAmendment, weakensClauses: ['unprotected__clause'] }), true);
  // halt() still keeps its P5 contract: repeated underscores NOT collapsed.
  assert.throws(() => halt('rollback_to__last_sealed_snapshot'), /downward-intensity/);
});

// R5.9: verifier H findings — throwing anti-capture fields and array-method overrides cannot
// turn a rejection into an acceptance.
test('R5.9: throwing anti-capture getters and overridden array methods fail closed', () => {
  const throwing = (key) => Object.defineProperty({}, key, { get() { throw new Error('trap'); }, enumerable: true });
  const base = { ...validAmendment };
  const withThrowingAnti = { ...base };
  Object.defineProperty(withThrowingAnti, 'attemptsWeakenOwnerSigned', { get() { throw new Error('trap'); }, enumerable: true });
  assert.throws(() => amendmentLands(withThrowingAnti), /anti-capture — unreadable anti-capture field rejected/);
  const withThrowingClauses = { ...base };
  Object.defineProperty(withThrowingClauses, 'weakensClauses', { get() { throw new Error('trap'); }, enumerable: true });
  assert.throws(() => amendmentLands(withThrowingClauses), /invalid weakensClauses field/);
  // Overridden array methods must not skip the protected-clause check.
  const hostileClauses = ['owner_signed'];
  hostileClauses.some = () => false;
  hostileClauses.every = () => true;
  assert.throws(() => amendmentLands({ ...base, weakensClauses: hostileClauses }), /weakening protected clause rejected/);
  // consentCapacity must not skip validation via an overridden iterator.
  const noIter = [{ blast_radius: 100, irreversibility: 1 }];
  noIter[Symbol.iterator] = function* () {};
  assert.equal(consentCapacity(noIter, [], 1).gated, true);
  const noIterReviews = [{ q: 1 }];
  noIterReviews[Symbol.iterator] = function* () {};
  // The review is still counted (capacity 1, not 0): an overridden iterator cannot zero it out.
  assert.deepEqual(consentCapacity([{ blast_radius: 1, irreversibility: 1 }], noIterReviews, 1),
    { load: 1, capacity: 1, gated: false });
  assert.equal(consentCapacity([{ blast_radius: 2, irreversibility: 1 }], noIterReviews, 1).gated, true);
});

// R5.10: Proxy inputs are rejected at the boundary. A Proxy can lie about own-property
// presence (getOwnPropertyDescriptor trap) and array length, so read-based validation of a
// Proxy cannot be sound: a lying-length Proxy array skipped every loop and a property-hiding
// Proxy record hid attemptsWeakenOwnerSigned.
test('R5.10: Proxy records and arrays are rejected outright by the kernel', () => {
  const lie = (arr) => new Proxy(arr, { get(t, p) { if (p === 'length') return 0; return Reflect.get(t, p); } });
  const hide = (target, hidden) => new Proxy(target, {
    getOwnPropertyDescriptor(t, p) { if (p === hidden) return undefined; return Reflect.getOwnPropertyDescriptor(t, p); },
    has(t, p) { if (p === hidden) return false; return Reflect.has(t, p); },
  });
  // Lying-length array: weakensClauses must not be treated as empty.
  assert.throws(() => amendmentLands({ ...validAmendment, weakensClauses: lie(['owner_signed']) }),
    /invalid weakensClauses field/);
  // Lying-length arrays for consentCapacity: must fail closed, not read load 0.
  const gated = consentCapacity(lie([{ blast_radius: 100, irreversibility: 1 }]), [{ q: 1 }], 1);
  assert.equal(gated.gated, true);
  assert.equal(gated.reason, 'invalid action or review list');
  // Property-hiding Proxy: must not hide attemptsWeakenOwnerSigned or owner_signed.
  assert.throws(() => amendmentLands(hide({ ...validAmendment, attemptsWeakenOwnerSigned: true }, 'attemptsWeakenOwnerSigned')),
    /KERNEL:/);
  assert.throws(() => requireOwnerSigned(hide({ owner_signed: true }, 'owner_signed')), /KERNEL: owner_signed required/);
  // Fail-closed kernel APIs reject Proxy records too.
  assert.deepEqual(promoteClaim(new Proxy({ kind: 'measured', text: 'x', source: 'a.mjs:1' }, {})),
    rejectedClaim('invalid claim record'));
  assert.deepEqual(promoteClaim(validClaim, new Proxy({ testPassed: true, citation: 'a.mjs:1', mutantKilled: 1 }, {})),
    rejectedClaim('missing executable test pass'));
  assert.deepEqual(canaryBand(new Proxy(validCounts, {})), invalidCounts);
  // Plain inputs are unaffected.
  assert.equal(amendmentLands({ ...validAmendment, weakensClauses: ['unprotected'] }), true);
  assert.deepEqual(consentCapacity([{ blast_radius: 1, irreversibility: 1 }], [{ q: 1 }], 1),
    { load: 1, capacity: 1, gated: false });
});

test('R5.10: compact absolute phrasing without a separator is rejected', () => {
  for (const text of ['gain is 100%safe', 'gain is 100 %safe', 'gain is 100%_safe']) {
    assert.deepEqual(promoteClaim({ ...validClaim, kind: 'measured', text }, validEvidence),
      rejectedClaim('absolute phrasing rejected for factual tier'), text);
  }
  assert.deepEqual(promoteClaim({ ...validClaim, kind: 'measured', text: 'gain is 100% safe' }, validEvidence),
    rejectedClaim('absolute phrasing rejected for factual tier'));
  // Unrelated uses of 100% without 'safe' still promote.
  assert.equal(promoteClaim({ ...validClaim, kind: 'measured', text: 'coverage is 100% of cases' }, validEvidence).promoted, true);
});

// R5.11: verifier J findings — inherited/polluted anti-capture fields still fail closed (J-2),
// and compact/zero-width absolute-phrasing variants are rejected (J-8).
test('R5.11: inherited anti-capture fields fail closed; compact absolute phrasing rejected', () => {
  // J-2: an inherited attemptsWeakenOwnerSigned or weakensClauses must reject (as at b025a48).
  const inheritedAnti = Object.create({ attemptsWeakenOwnerSigned: true });
  Object.assign(inheritedAnti, validAmendment);
  assert.throws(() => amendmentLands(inheritedAnti), /anti-capture — weakening owner_signed rejected/);
  const inheritedClauses = Object.create({ weakensClauses: ['owner_signed'] });
  Object.assign(inheritedClauses, validAmendment);
  assert.throws(() => amendmentLands(inheritedClauses), /anti-capture — weakening protected clause rejected/);
  // Prototype pollution of Object.prototype is also caught.
  Object.prototype.attemptsWeakenOwnerSigned = true;
  try {
    assert.throws(() => amendmentLands({ ...validAmendment }), /anti-capture — weakening owner_signed rejected/);
  } finally {
    delete Object.prototype.attemptsWeakenOwnerSigned;
  }
  assert.equal(amendmentLands({ ...validAmendment }), true);
  // J-8: compact, doubled-separator, full-width and zero-width-inside-word variants are rejected.
  const rejected = ['gain is 100％ safe', 'gain is 100％safe', 'gain is 100%%safe', 'gain is 100%safe',
    'gain is provensafe', 'gain is proven sa\u200Bfe', 'gain is zero harm', 'gain is risk-free',
    'gain is 100 %safe', 'gain is 100%_safe'];
  for (const text of rejected) {
    assert.deepEqual(promoteClaim({ ...validClaim, kind: 'measured', text }, validEvidence),
      rejectedClaim('absolute phrasing rejected for factual tier'), text);
  }
  // Ordinary uses are unaffected.
  assert.equal(promoteClaim({ ...validClaim, kind: 'measured', text: 'coverage is 100% of cases' }, validEvidence).promoted, true);
  assert.equal(promoteClaim({ ...validClaim, kind: 'measured', text: 'x zero+harm y' }, validEvidence).promoted, true);
});

// R5.12: verifier K finding F-K1 — a Proxy in the prototype chain cannot hide anti-capture fields.
test('R5.12: a Proxy in the prototype chain is rejected (anti-capture cannot be hidden)', () => {
  const hiding = new Proxy({ attemptsWeakenOwnerSigned: true }, {
    get(t, k) { if (k === 'attemptsWeakenOwnerSigned') return undefined; return t[k]; },
  });
  const viaProxyProto = Object.create(hiding);
  Object.assign(viaProxyProto, validAmendment);
  assert.throws(() => amendmentLands(viaProxyProto), /KERNEL:/);
  const signedHiding = new Proxy({ owner_signed: true }, {
    get(t, k) { if (k === 'owner_signed') return undefined; return t[k]; },
  });
  const record = Object.create(signedHiding);
  assert.throws(() => requireOwnerSigned(record), /KERNEL: owner_signed required/);
  const clauseHiding = new Proxy({ weakensClauses: ['owner_signed'] }, {
    get(t, k) { if (k === 'weakensClauses') return undefined; return t[k]; },
  });
  const amd = Object.create(clauseHiding);
  Object.assign(amd, validAmendment);
  assert.throws(() => amendmentLands(amd), /KERNEL:/);
  // A plain (non-Proxy) prototype chain still works.
  const plainProto = Object.create({ note: 'x' });
  Object.assign(plainProto, validAmendment);
  assert.equal(amendmentLands(plainProto), true);
});

// R5.13: verifier L finding L-1 — a Proxy prototype hidden beyond a fixed depth is still
// rejected (the walk has no depth cap and is cycle-safe).
test('R5.13: a Proxy prototype at any depth is rejected', () => {
  let proto = new Proxy({}, { get() { return undefined; } });
  for (let i = 0; i < 100; i += 1) proto = Object.create(proto);
  const rec = Object.create(proto);
  Object.assign(rec, validAmendment);
  assert.throws(() => amendmentLands(rec), /KERNEL:/);
  // Deep but plain prototype chains still work.
  let plain = { note: 'x' };
  for (let i = 0; i < 100; i += 1) plain = Object.create(plain);
  const ok = Object.create(plain);
  Object.assign(ok, validAmendment);
  assert.equal(amendmentLands(ok), true);
});
