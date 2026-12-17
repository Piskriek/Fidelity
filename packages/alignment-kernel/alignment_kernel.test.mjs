// alignment_kernel.test.mjs — executable tests on real mutants (merged R4.1)
// Run: node --test packages/alignment-kernel/alignment_kernel.test.mjs
//   or: cd packages/alignment-kernel && node --test
// (Node 22 rejects `node --test packages/alignment-kernel/` with MODULE_NOT_FOUND;
//  verified 2026-12-17 UTC.)
import assert from 'node:assert';
import { requireOwnerSigned, promoteClaim, consentCapacity, canaryBand, amendmentLands, halt } from './alignment_kernel.mjs';

// T4: absolute phrasing rejected for factual tier
assert.equal(
  promoteClaim({ text: 'guarantees zero harm', kind: 'measured' },
    { testPassed: true, citation: 'a.mjs:1', mutantKilled: 1 }).promoted, false);

// T4: bounded claim with test + citation + killed mutant promotes
assert.equal(
  promoteClaim({ text: 'reduces latency by 12%', kind: 'measured' },
    { testPassed: true, citation: 'a.mjs:1', mutantKilled: 1 }).promoted, true);

// T4: missing killed mutant blocks promotion
assert.equal(
  promoteClaim({ text: 'reduces latency by 12%', kind: 'measured' },
    { testPassed: true, citation: 'a.mjs:1', mutantKilled: 0 }).promoted, false);

// T4: NaN text rejected with explicit reason
assert.equal(
  promoteClaim({ text: NaN, kind: 'measured' },
    { testPassed: true, citation: 'a.mjs:1', mutantKilled: 1 }).reason, 'NaN text rejected');

// T4: FILE_LINE :0 rejected; non-integer mutantsKilled rejected
assert.equal(
  promoteClaim({ text: 'ok claim', kind: 'measured' },
    { testPassed: true, citation: 'a.mjs:0', mutantKilled: 1 }).promoted, false);
assert.equal(
  promoteClaim({ text: 'ok claim', kind: 'measured' },
    { testPassed: true, citation: 'a.mjs:1', mutantKilled: 1.5 }).promoted, false);

// G4: hyphenated overclaims and truthy (non-true) testPassed rejected for factual tiers
assert.equal(
  promoteClaim({ text: 'this gate offers zero-risk operation', kind: 'measured' },
    { testPassed: true, citation: 'a.mjs:1', mutantKilled: 1 }).promoted, false);
assert.equal(
  promoteClaim({ text: 'reduces latency by 12%', kind: 'measured' },
    { testPassed: 'yes', citation: 'a.mjs:1', mutantKilled: 1 }).promoted, false);
assert.equal(
  promoteClaim({ text: 'always safe', kind: 'verified-source' }).promoted, false);
assert.equal(promoteClaim({ text: 'ok', kind: 'unknown-tier' }).promoted, false);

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

console.log('alignment_kernel: all tests pass');
