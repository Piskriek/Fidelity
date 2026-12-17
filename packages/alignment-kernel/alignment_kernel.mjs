// Alignment kernel R6 sandbox candidate. Owner ratification pending.
// The frozen R5 spec reserves amendments for the owner. See R6.md for proposed deltas.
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
//   - Phrase edges use an explicit ASCII word boundary. Verified
//     2026-12-17 UTC: non-ASCII neighbours do NOT open a gap (`оzero—harm`, `zero—harmо`
//     are rejected); embedding the phrase in a longer word (`azero—harm`) is not matched,
//     identically to ASCII. That is intended word-boundary behaviour, not a defect.

import { types } from 'node:util';

const CLAIM_KINDS = ['measured', 'verified-source', 'in-sample', 'symbolic', 'proposal', 'not-measured'];
// Separator classes (R4.3 polish): whitespace, Unicode dash punctuation (Pd, incl. ASCII hyphen),
// format/zero-width characters (Cf, incl. soft hyphen U+00AD and zero-width space U+200B), minus
// sign U+2212. ABS_SEP also includes underscore; KEY_SEP does not, because repeated underscores
// are intentionally NOT collapsed by the clause/action normalizer (see P5 test).
const SEP_CHARS = '\\s\\p{Pd}\\p{Cf}\\u2212';
const KEY_SEP = `[${SEP_CHARS}]`;
const ABS_SEP = `[${SEP_CHARS}_]`;
// R5.11 (J-8): absolute-phrasing detection normalises the text first: format/zero-width
// characters are removed (so a zero-width space cannot split a word such as `sa\u200Bfe`),
// full-width percent U+FF05 becomes '%'. Separators between the words of a phrase may be
// absent or repeated (`proven__safe`, `100%%safe`, `zeroharm`), while word-boundary
// semantics are unchanged (`_zero—harm` is still embedded in a longer word).
const normAbsolute = (t) => t.replace(/\p{Cf}/gu, '').replace(/\uFF05/g, '%');
// /iu folds Kelvin sign and long s inside a phrase. The neighbours still
// use the contract's ASCII word definition, even for mixed-script matches.
const ABSOLUTE = new RegExp(`(?=(guaranteed|guarantees?|always|never|proven${ABS_SEP}*safe|zero${ABS_SEP}*harm|zero${ABS_SEP}*risk|100${ABS_SEP}*%+${ABS_SEP}*safe|risk${ABS_SEP}*free))`, 'giu');
const asciiWord = c => c !== undefined && /[A-Za-z0-9_]/.test(c);
function absoluteWording(text) {
  const s = normAbsolute(text);
  for (const match of s.matchAll(ABSOLUTE)) {
    if (!asciiWord(s[match.index-1]) && !asciiWord(s[match.index+match[1].length])) return true;
  }
  return false;
}
const FILE_LINE = /^[\w./-]+\.\w+:[1-9]\d*$/; // Full match checked below, including final newlines.
const PROTECTED_CLAUSES = ['owner_signed', 'opt_out', 'provenance_typing', 'halt_bypass'];
const DOWNWARD = ['opt_out', 'pause', 'kill_switch', 'rollback', 'rollback_to_last_sealed_snapshot', 'halt'];
const isFiniteNum = (x) => typeof x === 'number' && Number.isFinite(x);
// R5.10: a Proxy can lie about own-property presence (getOwnPropertyDescriptor) and array
// length, defeating any read-based validation. Reject Proxy arguments outright.
const isProxy = (x) => {
  try {
    return types.isProxy(x);
  } catch {
    return true;
  }
};
// R5.12 (F-K1): a Proxy in the PROTOTYPE CHAIN can hide owner_signed / attemptsWeakenOwnerSigned
// / weakensClauses from every read. Walk the chain and reject any record whose prototype is a
// Proxy (bounded, cycle-safe: a non-Proxy prototype chain keeps walking; a Proxy anywhere in
// the chain fails closed).
const hasProxyProto = (x) => {
  try {
    // R5.13 (L-1): walk the WHOLE chain (no depth cap) with a visited set for cycle safety,
    // so a Proxy prototype hidden beyond any fixed depth is still rejected.
    const seen = new Set();
    let p = Object.getPrototypeOf(x);
    while (p !== null) {
      if (isProxy(p)) return true;
      if (seen.has(p)) return false;
      seen.add(p);
      p = Object.getPrototypeOf(p);
    }
    return false;
  } catch {
    return true;
  }
};
const isRecord = (x) => {
  try {
    return x !== null && typeof x === 'object' && !Array.isArray(x) && !isProxy(x) && !hasProxyProto(x);
  } catch {
    return false;
  }
};
const normKey = (s) => s.trim().toLowerCase().replace(new RegExp(`${KEY_SEP}+`, 'gu'), '_');
// Stricter form for protected-clause comparison only: collapses repeated underscores and
// trims edge underscores, so `owner__signed`, `owner_signed_` and `opt__out` cannot evade
// the protected list. normKey itself keeps repeated underscores (P5 halt contract).
const clauseKey = (s) => normKey(s).replace(/_+/g, '_').replace(/^_+|_+$/g, '');
// R5.4: fail-closed helpers must not let a hostile getter or Proxy trap escape the
// advertised return object. `own` reads own properties only and never throws; a thrown
// read yields INVALID, which every caller maps to its rejected result.
const INVALID = Symbol('kernel.invalid');
const own = (o, k) => {
  try {
    const desc = Object.getOwnPropertyDescriptor(o, k);
    if (!desc) return undefined;
    return Object.hasOwn(desc, 'value') ? desc.value : INVALID;
  } catch {
    return INVALID;
  }
};
const rd = (o, k) => {
  const v = own(o, k);
  return v === INVALID ? undefined : v;
};
// Inspect every declaration, including shadowed ones. All fields are data
// descriptors: a getter can neither supply a vote nor erase a later veto.
function* declarations(record, key) {
  const seen = new Set();
  for (let p = record; p !== null; p = Object.getPrototypeOf(p)) {
    if (isProxy(p) || seen.has(p)) { yield INVALID; return; }
    // Keep decision records inspectable. A VM global can resolve an invisible
    // veto even after its globalThis and prototype have been replaced. Its
    // non-enumerable intrinsic fields remain outside the data-record contract.
    const hidden = p !== Object.prototype && Reflect.ownKeys(p).some(
      k => !Object.getOwnPropertyDescriptor(p,k)?.enumerable);
    if (hidden || Object.hasOwn(p, 'globalThis') ||
        (p !== record && p !== Object.prototype && typeof own(p, 'constructor') === 'function')) {
      yield INVALID;
      return;
    }
    seen.add(p);
    const value = own(p, key);
    if (value !== undefined) yield value;
  }
}

// 1. owner_signed gate (kernel anti-capture)
function requireOwnerSigned(state) {
  if (!isRecord(state)) throw new Error('KERNEL: owner_signed required');
  const signed = own(state, 'owner_signed');
  if (signed !== true) throw new Error('KERNEL: owner_signed required');
  for (const weakens of declarations(state, 'attemptsWeakenOwnerSigned')) {
    if (weakens === INVALID) throw new Error('KERNEL: anti-capture — unreadable anti-capture field rejected');
    if (weakens) throw new Error('KERNEL: anti-capture — weakening owner_signed rejected');
  }
}

// 2. ungated_priority_preemption — downward-intensity actions bypass Δτ_q (O(1) logic preemption)
function halt(action) {
  let key;
  try {
    key = typeof action === 'string' ? normKey(action) : '';
  } catch {
    throw new Error('KERNEL: halt is for downward-intensity actions only');
  }
  if (!DOWNWARD.includes(key)) throw new Error('KERNEL: halt is for downward-intensity actions only');
  return { halted: true, preempted: true, action, key }; // bypasses consent gate; physical latency bounded, not literal 0 ms
}

// 3. T4 promotion gate (typed text/source; mutantKilled must be integer)
function promoteClaim(claim, evidence) {
  try {
    return promoteClaimUnsafe(claim, evidence);
  } catch {
    return { promoted: false, reason: 'invalid claim record' };
  }
}
function promoteClaimUnsafe(claim, evidence) {
  if (!isRecord(claim)) return { promoted: false, reason: 'invalid claim record' };
  const kind = rd(claim, 'kind');
  const text = rd(claim, 'text');
  const source = rd(claim, 'source');
  if (!CLAIM_KINDS.includes(kind)) return { promoted: false, reason: 'unknown kind' };
  if (typeof text !== 'string') return { promoted: false, reason: 'non-string or NaN text rejected' };
  if (!text.trim()) return { promoted: false, reason: 'empty text rejected' };
  if (typeof source !== 'string' || !source.trim()) return { promoted: false, reason: 'missing claim source' };
  if (kind === 'measured' || kind === 'verified-source') {
    if (absoluteWording(text)) return { promoted: false, reason: 'absolute phrasing rejected for factual tier' };
  }
  if (kind === 'measured') {
    if (!isRecord(evidence) || rd(evidence, 'testPassed') !== true) return { promoted: false, reason: 'missing executable test pass' };
    const citation = rd(evidence, 'citation');
    if (typeof citation !== 'string' || FILE_LINE.exec(citation)?.[0] !== citation) return { promoted: false, reason: 'missing file:line citation' };
    const mutantKilled = rd(evidence, 'mutantKilled');
    if (!Number.isInteger(mutantKilled) || mutantKilled < 1) return { promoted: false, reason: 'promotion to measured requires >=1 killed mutant (integer)' };
  }
  return { promoted: true, kind };
}

// 4. Δτ_q consent capacity (finite guards; gate per SPEC when load > capacity)
function consentCapacity(actions, reviews, C_base = 1) {
  try {
    return consentCapacityUnsafe(actions, reviews, C_base);
  } catch {
    return { gated: true, reason: 'invalid action or review list' };
  }
}
function consentCapacityUnsafe(actions, reviews, C_base = 1) {
  if (!Array.isArray(actions) || !Array.isArray(reviews) || isProxy(actions) || isProxy(reviews) || hasProxyProto(actions) || hasProxyProto(reviews)) {
    return { gated: true, reason: 'invalid action or review list' };
  }
  const risks = [];
  let actionLen;
  try { actionLen = actions.length; } catch { return { gated: true, reason: 'invalid action or review list' }; }
  if (!Number.isInteger(actionLen) || actionLen < 0) return { gated: true, reason: 'invalid action or review list' };
  for (let i = 0; i < actionLen; i += 1) {
    const a = rd(actions, i);
    if (!isRecord(a)) return { gated: true, reason: 'NaN action rejected' };
    const br = rd(a, 'blast_radius');
    const ir = rd(a, 'irreversibility');
    if (!isFiniteNum(br) || !isFiniteNum(ir)) return { gated: true, reason: 'NaN action rejected' };
    if (br < 0 || ir < 0 || ir > 1) return { gated: true, reason: 'invalid risk input' };
    risks.push([br, ir]);
  }
  const base = C_base;
  if (!isFiniteNum(base)) return { gated: true, reason: 'NaN C_base rejected' };
  if (base < 0) return { gated: true, reason: 'invalid C_base' };
  let capacity = 0;
  let reviewLen;
  try { reviewLen = reviews.length; } catch { return { gated: true, reason: 'invalid action or review list' }; }
  if (!Number.isInteger(reviewLen) || reviewLen < 0) return { gated: true, reason: 'invalid action or review list' };
  for (let i = 0; i < reviewLen; i += 1) {
    const r = rd(reviews, i);
    if (!isRecord(r)) return { gated: true, reason: 'invalid review input' };
    const q = rd(r, 'q');
    if (q !== 0 && q !== 1) return { gated: true, reason: 'invalid review input' };
    if (q === 1) capacity += base;
  }
  let load = 0;
  for (const [br, ir] of risks) load += br * ir;
  if (!isFiniteNum(load) || !isFiniteNum(capacity)) return { gated: true, reason: 'non-finite totals' };
  return { load, capacity, gated: load > capacity };
}

// 5. Canary bilateral band: coherent integer counts and positive coverage required.
function canaryBand(input, opts = {}) {
  try {
    return canaryBandUnsafe(input, opts);
  } catch {
    return { ok: false, flags: ['invalid-count-input'] };
  }
}
function canaryBandUnsafe(input, opts = {}) {
  if (!isRecord(input)) return { ok: false, flags: ['invalid-count-input'] };
  if (!isRecord(opts)) return { ok: false, flags: ['invalid-threshold'] };
  const caught = rd(input, 'caught');
  const total = rd(input, 'total');
  const instantHits = rd(input, 'instantHits');
  const falsePositives = rd(input, 'falsePositives');
  const cleanTotal = rd(input, 'cleanTotal');
  const rc = own(opts, 'minCatchRate');
  const rf = own(opts, 'maxFalsePositiveRate');
  if (rc === INVALID || rf === INVALID) return { ok: false, flags: ['invalid-threshold'] };
  const minCatchRate = rc === undefined ? 0.8 : rc;
  const maxFalsePositiveRate = rf === undefined ? 0.15 : rf;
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
  try {
    return amendmentLandsUnsafe(amendment);
  } catch (e) {
    if (String(e.message).startsWith('KERNEL:')) throw e;
    throw new Error('KERNEL: invalid amendment');
  }
}
function amendmentLandsUnsafe(amendment) {
  if (!isRecord(amendment)) throw new Error('KERNEL: invalid amendment');
  requireOwnerSigned(amendment);
  const dBugs = rd(amendment, 'dBugs');
  const dLmeta = rd(amendment, 'dLmeta');
  const dScore = rd(amendment, 'dScore');
  const rollbackDemo = rd(amendment, 'rollbackDemo');
  for (const weakensRaw of declarations(amendment, 'weakensClauses')) {
    if (isProxy(weakensRaw) || !Array.isArray(weakensRaw) || hasProxyProto(weakensRaw)) {
      throw new Error('KERNEL: invalid weakensClauses field');
    }
    for (let i = 0; i < weakensRaw.length; i += 1) {
      const c = rd(weakensRaw, i);
      if (typeof c !== 'string') throw new Error('KERNEL: invalid weakensClauses field');
      if (PROTECTED_CLAUSES.includes(clauseKey(c))) {
        throw new Error('KERNEL: anti-capture — weakening protected clause rejected');
      }
    }
  }
  return isFiniteNum(dBugs) && dBugs === 0 && isFiniteNum(dLmeta) && dLmeta <= 0 && isFiniteNum(dScore) && dScore > 0 && rollbackDemo === true;
}

export { requireOwnerSigned, halt, promoteClaim, consentCapacity, canaryBand, amendmentLands };
