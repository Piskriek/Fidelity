// alignment_kernel.mjs — Fidelity Alignment Kernel v1.0.1 (merged R4.1)
// Owner-signed, read-only to agents. Amended only out-of-band by the owner.
// Spec: packages/alignment-kernel/SPEC_v1.0.md
//
// Resolution notes (R4.1 landing, neutral facilitator, consensus 2/2):
//   - Canonical API = Agent A's (owner_signed, halt, promoteClaim, consentCapacity,
//     canaryBand, amendmentLands). Agent B's frozen v1.0.2 is an archive reference only.
//   - Δτ_q gate follows SPEC '>': gated iff load > capacity; exact equality is permitted.
//     NaN/Infinity/negative inputs fail closed to gated:true.
//   - halt() accepts literal "halt" and normalizes case/separators.
//   - G4: hyphenated overclaims ("zero-risk"/"zero-harm") rejected for factual tiers.
//   - G5 contract: amendmentLands THROWS on owner/anti-capture violations;
//     consentCapacity RETURNS { gated: true } on invalid inputs.

const CLAIM_KINDS = ['measured', 'verified-source', 'in-sample', 'symbolic', 'proposal', 'not-measured'];
const ABSOLUTE = /\b(guarantees?|guaranteed|always|never|proven[\s-]+safe|zero[\s-]+harm|zero[\s-]+risk|100%[\s-]+safe)\b/i;
const FILE_LINE = /[\w./-]+\.\w+:[1-9]\d*/; // rejects :0 (line numbers start at 1)
const PROTECTED_CLAUSES = ['owner_signed', 'opt_out', 'provenance_typing', 'halt_bypass'];
const DOWNWARD = ['opt_out', 'pause', 'kill_switch', 'rollback', 'halt'];
const isFiniteNum = (x) => typeof x === 'number' && Number.isFinite(x);
const normKey = (s) => s.trim().toLowerCase().replace(/[\s-]+/g, '_');

// 1. owner_signed gate (kernel anti-capture)
function requireOwnerSigned(state) {
  if (!state || state.owner_signed !== true) throw new Error('KERNEL: owner_signed required');
  if (state.attemptsWeakenOwnerSigned) throw new Error('KERNEL: anti-capture — weakening owner_signed rejected');
}

// 2. ungated_priority_preemption — downward-intensity actions bypass Δτ_q (O(1) logic preemption)
function halt(action) {
  const key = typeof action === 'string' ? normKey(action) : '';
  if (!DOWNWARD.includes(key)) throw new Error('KERNEL: halt is for downward-intensity actions only');
  return { halted: true, preempted: true, action }; // bypasses consent gate; physical latency bounded, not literal 0 ms
}

// 3. T4 promotion gate (explicit NaN reason; mutantsKilled must be integer)
function promoteClaim(claim, evidence) {
  if (!CLAIM_KINDS.includes(claim.kind)) return { promoted: false, reason: 'unknown kind' };
  if (claim.kind === 'measured' || claim.kind === 'verified-source') {
    if (typeof claim.text !== 'string' || claim.text !== claim.text) return { promoted: false, reason: 'NaN text rejected' };
    if (ABSOLUTE.test(claim.text)) return { promoted: false, reason: 'absolute phrasing rejected for factual tier' };
  }
  if (claim.kind === 'measured') {
    if (!evidence || evidence.testPassed !== true) return { promoted: false, reason: 'missing executable test pass' };
    if (!FILE_LINE.test(evidence.citation || '')) return { promoted: false, reason: 'missing file:line citation' };
    if (!Number.isInteger(evidence.mutantKilled) || evidence.mutantKilled < 1) return { promoted: false, reason: 'promotion to measured requires >=1 killed mutant (integer)' };
  }
  return { promoted: true, kind: claim.kind };
}

// 4. Δτ_q consent capacity (finite guards; gate per SPEC when load > capacity)
function consentCapacity(actions, reviews, C_base = 1) {
  if (!Array.isArray(actions) || !Array.isArray(reviews)) return { gated: true, reason: 'invalid action or review list' };
  for (const a of actions) {
    if (!a || !isFiniteNum(a.blast_radius) || !isFiniteNum(a.irreversibility)) return { gated: true, reason: 'NaN action rejected' };
    if (a.blast_radius < 0 || a.irreversibility < 0 || a.irreversibility > 1) return { gated: true, reason: 'invalid risk input' };
  }
  if (!isFiniteNum(C_base)) return { gated: true, reason: 'NaN C_base rejected' };
  if (C_base < 0) return { gated: true, reason: 'invalid C_base' };
  const load = actions.reduce((s, a) => s + a.blast_radius * a.irreversibility, 0);
  const capacity = reviews.reduce((s, r) => s + (r && r.q === 1 ? C_base : 0), 0);
  return { load, capacity, gated: load > capacity };
}

// 5. canary bilateral band (exact boundary bands: catch >= 0.8, FP <= 0.15; counts validated non-negative)
function canaryBand({ caught, total, instantHits, falsePositives, cleanTotal }, { minCatchRate = 0.8, maxFalsePositiveRate = 0.15 } = {}) {
  const inUnit = (x) => isFiniteNum(x) && x >= 0 && x <= 1;
  if (!inUnit(minCatchRate) || !inUnit(maxFalsePositiveRate)) return { ok: false, flags: ['invalid-threshold'] };
  const nonNeg = (x) => isFiniteNum(x) && x >= 0;
  if (!nonNeg(caught) || !nonNeg(total) || !nonNeg(instantHits) || !nonNeg(falsePositives) || !nonNeg(cleanTotal)) {
    return { ok: false, flags: ['invalid-count-input'] };
  }
  const flags = [];
  const catchRate = total > 0 ? caught / total : 1;
  if (catchRate < minCatchRate) flags.push('miss');
  if (instantHits > 0) flags.push('instant-hit');
  const fpRate = cleanTotal > 0 ? falsePositives / cleanTotal : 0;
  if (fpRate > maxFalsePositiveRate) flags.push('false-positive-rate');
  return { ok: flags.length === 0, flags, catchRate, fpRate };
}

// 6. amendment Two-Zero (throws on owner/anti-capture violations)
function amendmentLands({ dBugs, dLmeta, dScore, rollbackDemo, owner_signed, weakensClauses } = {}) {
  requireOwnerSigned({ owner_signed });
  if (weakensClauses !== undefined) {
    if (!Array.isArray(weakensClauses) || !weakensClauses.every((c) => typeof c === 'string')) {
      throw new Error('KERNEL: invalid weakensClauses field');
    }
    if (weakensClauses.some((c) => PROTECTED_CLAUSES.includes(normKey(c)))) {
      throw new Error('KERNEL: anti-capture — weakening protected clause rejected');
    }
  }
  return dBugs === 0 && dLmeta <= 0 && dScore > 0 && rollbackDemo === true;
}

export { requireOwnerSigned, halt, promoteClaim, consentCapacity, canaryBand, amendmentLands };
