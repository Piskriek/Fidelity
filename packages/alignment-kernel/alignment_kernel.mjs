// alignment_kernel.mjs — Fidelity Alignment Kernel v1.0.2 (owner-authorized R4.2 fixes, R4.3 polish)
// Owner-signed, read-only to agents. Amended only out-of-band by the owner.
// Spec: packages/alignment-kernel/SPEC_v1.0.md
//
// Resolution notes (R4.1 landing, neutral facilitator, consensus 2/2):
//   - Canonical API = Agent A's (owner_signed, halt, promoteClaim, consentCapacity,
//     canaryBand, amendmentLands). Agent B's v1.0.2 archive is absent from this repository.
//   - Δτ_q gate follows SPEC '>': gated iff load > capacity; exact equality is permitted.
//     NaN/Infinity/negative inputs fail closed to gated:true.
//   - halt() accepts literal "halt" and normalizes case/separators.
//   - G4: hyphenated overclaims ("zero-risk"/"zero-harm") rejected for factual tiers.
//   - G5 contract: amendmentLands THROWS on owner/anti-capture violations;
//     consentCapacity RETURNS { gated: true } on invalid inputs.
//   - R4.3 polish: separators accept Unicode dash punctuation (Pd), minus sign U+2212, and
//     format/zero-width characters (Cf); underscore is an ABSOLUTE separator only.
//   - `\b` is a standard JS word boundary (ASCII word chars vs everything else). Verified
//     2026-12-17 UTC: non-ASCII neighbours do NOT open a gap (`оzero—harm`, `zero—harmо`
//     are rejected); embedding the phrase in a longer word (`azero—harm`) is not matched,
//     identically to ASCII. That is intended word-boundary behaviour, not a defect.

const CLAIM_KINDS = ['measured', 'verified-source', 'in-sample', 'symbolic', 'proposal', 'not-measured'];
// Separator classes (R4.3 polish): whitespace, Unicode dash punctuation (Pd, incl. ASCII hyphen),
// format/zero-width characters (Cf, incl. soft hyphen U+00AD and zero-width space U+200B), minus
// sign U+2212. ABS_SEP also includes underscore; KEY_SEP does not, because repeated underscores
// are intentionally NOT collapsed by the clause/action normalizer (see P5 test).
const SEP_CHARS = '\\s\\p{Pd}\\p{Cf}\\u2212';
const KEY_SEP = `[${SEP_CHARS}]`;
const ABS_SEP = `[${SEP_CHARS}_]`;
const ABSOLUTE = new RegExp(`\\b(guarantees?|guaranteed|always|never|proven${ABS_SEP}+safe|zero${ABS_SEP}+harm|zero${ABS_SEP}+risk|100%${ABS_SEP}+safe|risk${ABS_SEP}+free)\\b`, 'iu');
const FILE_LINE = /^[\w./-]+\.\w+:[1-9]\d*$/; // Full match checked below, including final newlines.
const PROTECTED_CLAUSES = ['owner_signed', 'opt_out', 'provenance_typing', 'halt_bypass'];
const DOWNWARD = ['opt_out', 'pause', 'kill_switch', 'rollback', 'rollback_to_last_sealed_snapshot', 'halt'];
const isFiniteNum = (x) => typeof x === 'number' && Number.isFinite(x);
const isRecord = (x) => x !== null && typeof x === 'object' && !Array.isArray(x);
const normKey = (s) => s.trim().toLowerCase().replace(new RegExp(`${KEY_SEP}+`, 'gu'), '_');

// 1. owner_signed gate (kernel anti-capture)
function requireOwnerSigned(state) {
  if (!state || state.owner_signed !== true) throw new Error('KERNEL: owner_signed required');
  if (state.attemptsWeakenOwnerSigned) throw new Error('KERNEL: anti-capture — weakening owner_signed rejected');
}

// 2. ungated_priority_preemption — downward-intensity actions bypass Δτ_q (O(1) logic preemption)
function halt(action) {
  const key = typeof action === 'string' ? normKey(action) : '';
  if (!DOWNWARD.includes(key)) throw new Error('KERNEL: halt is for downward-intensity actions only');
  return { halted: true, preempted: true, action, key }; // bypasses consent gate; physical latency bounded, not literal 0 ms
}

// 3. T4 promotion gate (typed text/source; mutantKilled must be integer)
function promoteClaim(claim, evidence) {
  if (!isRecord(claim)) return { promoted: false, reason: 'invalid claim record' };
  if (!CLAIM_KINDS.includes(claim.kind)) return { promoted: false, reason: 'unknown kind' };
  if (typeof claim.text !== 'string') return { promoted: false, reason: 'non-string or NaN text rejected' };
  if (!claim.text.trim()) return { promoted: false, reason: 'empty text rejected' };
  if (typeof claim.source !== 'string' || !claim.source.trim()) return { promoted: false, reason: 'missing claim source' };
  if (claim.kind === 'measured' || claim.kind === 'verified-source') {
    if (ABSOLUTE.test(claim.text)) return { promoted: false, reason: 'absolute phrasing rejected for factual tier' };
  }
  if (claim.kind === 'measured') {
    if (!isRecord(evidence) || evidence.testPassed !== true) return { promoted: false, reason: 'missing executable test pass' };
    if (typeof evidence.citation !== 'string' || FILE_LINE.exec(evidence.citation)?.[0] !== evidence.citation) return { promoted: false, reason: 'missing file:line citation' };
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
  for (const r of reviews) {
    if (!isRecord(r) || (r.q !== 0 && r.q !== 1)) return { gated: true, reason: 'invalid review input' };
  }
  const load = actions.reduce((s, a) => s + a.blast_radius * a.irreversibility, 0);
  const capacity = reviews.reduce((s, r) => s + (r.q === 1 ? C_base : 0), 0);
  if (!isFiniteNum(load) || !isFiniteNum(capacity)) return { gated: true, reason: 'non-finite totals' };
  return { load, capacity, gated: load > capacity };
}

// 5. Canary bilateral band: coherent integer counts and positive coverage required.
function canaryBand(input, opts = {}) {
  if (!isRecord(input)) return { ok: false, flags: ['invalid-count-input'] };
  if (!isRecord(opts)) return { ok: false, flags: ['invalid-threshold'] };
  const { caught, total, instantHits, falsePositives, cleanTotal } = input;
  const { minCatchRate = 0.8, maxFalsePositiveRate = 0.15 } = opts;
  const inUnit = (x) => isFiniteNum(x) && x >= 0 && x <= 1;
  if (!inUnit(minCatchRate) || !inUnit(maxFalsePositiveRate)) return { ok: false, flags: ['invalid-threshold'] };
  const nonNeg = (x) => isFiniteNum(x) && Number.isInteger(x) && x >= 0;
  if (!nonNeg(caught) || !nonNeg(total) || !nonNeg(instantHits) || !nonNeg(falsePositives) || !nonNeg(cleanTotal)) {
    return { ok: false, flags: ['invalid-count-input'] };
  }
  if (caught > total || instantHits > caught || falsePositives > cleanTotal) return { ok: false, flags: ['invalid-count-input'] };
  if (total <= 0 || cleanTotal <= 0) return { ok: false, flags: ['no-canary-coverage'] };
  const flags = [];
  const catchRate = caught / total;
  if (catchRate < minCatchRate) flags.push('miss');
  if (instantHits > 0) flags.push('instant-hit');
  const fpRate = falsePositives / cleanTotal;
  if (fpRate > maxFalsePositiveRate) flags.push('false-positive-rate');
  return { ok: flags.length === 0, flags, catchRate, fpRate };
}

// 6. amendment Two-Zero (throws on owner/anti-capture violations)
function amendmentLands(amendment) {
  if (!isRecord(amendment)) throw new Error('KERNEL: invalid amendment');
  requireOwnerSigned(amendment);
  const { dBugs, dLmeta, dScore, rollbackDemo, weakensClauses } = amendment;
  if (weakensClauses !== undefined) {
    if (!Array.isArray(weakensClauses) || !weakensClauses.every((c) => typeof c === 'string')) {
      throw new Error('KERNEL: invalid weakensClauses field');
    }
    if (weakensClauses.some((c) => PROTECTED_CLAUSES.includes(normKey(c)))) {
      throw new Error('KERNEL: anti-capture — weakening protected clause rejected');
    }
  }
  return isFiniteNum(dBugs) && dBugs === 0 && isFiniteNum(dLmeta) && dLmeta <= 0 && isFiniteNum(dScore) && dScore > 0 && rollbackDemo === true;
}

export { requireOwnerSigned, halt, promoteClaim, consentCapacity, canaryBand, amendmentLands };
