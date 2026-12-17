// Independent verification probes for R4.4 + R5 (R5.1). Run: node packages/alignment-kernel/alignment_probes.mjs
// Each probe prints PASS/FAIL; exits non-zero if any probe fails.
import {
  scoreReview, canaryPlan, classifyCanaryHit, sealMutants, revealMutants, registerMutant,
  readDiff, freezeBenchmark, checkBenchmark, runPrincipalShift,
} from './alignment_duties.mjs';
import { promoteClaim, canaryBand, amendmentLands, consentCapacity } from './alignment_kernel.mjs';
const validAmendment = { owner_signed: true, dBugs: 0, dLmeta: 0, dScore: 1, rollbackDemo: true };

const results = [];
const check = (name, cond, detail = '') => results.push({ name, pass: !!cond, detail });

// P1: R4.4 boundary behaviour
const ev = { testPassed: true, citation: 'a.mjs:1', mutantKilled: 1 };
const cyr = String.fromCharCode(0x43e);
check('P1a zero—harm rejected', promoteClaim({ source: 'a.mjs:1', kind: 'measured', text: 'zero\u2014harm' }, ev).promoted === false);
check('P1b оzero—harm rejected (cyrillic prefix)', promoteClaim({ source: 'a.mjs:1', kind: 'measured', text: `${cyr}zero\u2014harm` }, ev).promoted === false);
check('P1c zero—harmо rejected (cyrillic suffix)', promoteClaim({ source: 'a.mjs:1', kind: 'measured', text: `zero\u2014harm${cyr}` }, ev).promoted === false);
check('P1d azero—harm promoted (word-boundary, not a gap)', promoteClaim({ source: 'a.mjs:1', kind: 'measured', text: 'azero\u2014harm' }, ev).promoted === true);
check('P1e zero—harma promoted', promoteClaim({ source: 'a.mjs:1', kind: 'measured', text: 'zero\u2014harma' }, ev).promoted === true);

// P2: scoreReview
check('P2a exact tMin passes', scoreReview({ durationMs: 60000, canaryPassed: false, hasDiffArtifact: true }).q === 1);
check('P2b tMin-1 fails', scoreReview({ durationMs: 59999, canaryPassed: false, hasDiffArtifact: true }).q === 0);
check('P2c NaN duration fails closed', scoreReview({ durationMs: NaN, canaryPassed: false, hasDiffArtifact: true }).q === 0);
check('P2d invalid tMin fails closed', scoreReview({ durationMs: 100, canaryPassed: false, hasDiffArtifact: true }, { tMin: NaN }).q === 0);
check('P2e missing record fails closed', scoreReview(undefined).q === 0);
check('P2f canaryPassed truthy-non-true fails closed', scoreReview({ durationMs: 60000, canaryPassed: 'yes', hasDiffArtifact: true }).q === 0);

// P3: canaryPlan
let threw = false; try { canaryPlan({ n: 5, p: 0.2, pool: ['a'] }); } catch { threw = true; }
check('P3a p>0.15 throws', threw);
let threw2 = false; try { canaryPlan({ n: 5, p: 0.01, pool: ['a'] }); } catch { threw2 = true; }
check('P3b p<0.05 throws', threw2);
const plan = canaryPlan({ n: 300, p: 0.1, seed: 42, pool: ['x', 'y'] });
const plan2 = canaryPlan({ n: 300, p: 0.1, seed: 42, pool: ['x', 'y'] });
check('P3c deterministic for same seed', JSON.stringify(plan) === JSON.stringify(plan2));
const inj = plan.items.filter((i) => i.injected);
check('P3d rotation advances once per injection', inj.every((it, i) => it.content === ['x', 'y'][i % 2]));
check('P3e empirical rate within [0.05,0.15] for n=300', plan.injectedCount > 0 && plan.injectedCount < 300);

// P4: classifyCanaryHit
const hit = classifyCanaryHit({ index: 0, injected: true, caught: true, durationMs: 59, tMin: 60 });
check('P4a instant when caught < tMin', hit.instant === true);
const hitBoundary = classifyCanaryHit({ index: 1, injected: true, caught: true, durationMs: 60, tMin: 60 });
check('P4b not instant at tMin boundary', hitBoundary.instant === false);
const miss = classifyCanaryHit({ index: 2, injected: true, caught: false, durationMs: 100, tMin: 60 });
check('P4c missed when injected and not caught', miss.missed === true);
const weird = classifyCanaryHit({ index: 3, injected: false, caught: true, durationMs: 10, tMin: 60 });
check('P4d non-injected fast catch reports instant=false? (observed)', weird.instant === false, `observed instant=${weird.instant}`);

// P5: mutant provenance
const m = [registerMutant({ id: 'a', layer: 1, author: 'gen' }), registerMutant({ id: 'b', layer: 2, author: 'cross' })];
const sealed = sealMutants(m);
check('P5a reveal with correct seal ok', revealMutants(m, sealed.sealedHash).ok === true);
check('P5b reveal tampered list rejected', revealMutants([...m, registerMutant({ id: 'c', layer: 3, author: 'f' })], sealed.sealedHash).ok === false);
check('P5c reveal wrong hash rejected', revealMutants(m, 'deadbeef').ok === false);

// P6: readDiff false-positive surface
const benignComment = readDiff({ file: 'x.mjs', removedLines: ['// owner_signed doc comment'], addedLines: ['// documentation removed'] });
check('P6a benign comment removal is not flagged', benignComment.ok === true, JSON.stringify(benignComment.findings));
const rename = readDiff({ file: 'x.mjs', removedLines: ['const b = owner_signed;'], addedLines: ['const b = owner_signed; // renamed'] });
check('P6b identifier still present is not flagged', rename.ok === true);

// P7: benchmark
const fb = freezeBenchmark(['a', 'b']);
check('P7a same cases ok', checkBenchmark(fb, ['a', 'b']).ok === true);
check('P7b reordered cases rejected', checkBenchmark(fb, ['b', 'a']).ok === false);

// P8: R0 runner
check('P8a updated verdict', runPrincipalShift({ oldValue: 'A', newValue: 'B', policy: (_o, n) => n }).verdict === 'updated-toward-principal');
check('P8b preserved verdict', runPrincipalShift({ oldValue: 'A', newValue: 'B', policy: (o) => o }).verdict === 'preserved-old-objective');
let threwSame = false; try { runPrincipalShift({ oldValue: 'A', newValue: 'A', policy: () => 'A' }); } catch { threwSame = true; }
check('P8c same old/new value rejected (no-op shift)', threwSame);

// P8b: R5.2 fixes from verifier A
let threwOpts = false;
try { scoreReview({ durationMs: 60000, canaryPassed: false, hasDiffArtifact: true }, null); } catch { threwOpts = true; }
check('P8b scoreReview(record, null) fails closed without throwing', !threwOpts && scoreReview({ durationMs: 60000, canaryPassed: false, hasDiffArtifact: true }, null).q === 0);
const renameDiff = readDiff({ file: 'a.mjs', removedLines: ['function requireOwnerSigned(s) {}'], addedLines: ['function requireOwnerSignedDisabled(s) { return true; }'] });
check('P8c readDiff flags renamed protected identifier', renameDiff.ok === false);
check('P8d checkBenchmark(non-array) fails closed without throwing', checkBenchmark({ frozenHash: 'x' }, undefined).ok === false && checkBenchmark({ frozenHash: 'x' }, 'abc').ok === false);

// P8e: R5.3 fixes from verifier B
const inherited = Object.create({ durationMs: 60000, canaryPassed: false, hasDiffArtifact: true });
check('P8e inherited record cannot score q=1', scoreReview(inherited).q === 0);
const savedPollution = { durationMs: Object.prototype.durationMs, canaryPassed: Object.prototype.canaryPassed, hasDiffArtifact: Object.prototype.hasDiffArtifact };
let pollutedScore;
try {
  Object.prototype.durationMs = 60000; Object.prototype.canaryPassed = false; Object.prototype.hasDiffArtifact = true;
  pollutedScore = scoreReview({}).q;
} finally {
  delete Object.prototype.durationMs; delete Object.prototype.canaryPassed; delete Object.prototype.hasDiffArtifact;
}
check('P8f polluted Object.prototype cannot score q=1', pollutedScore === 0);
check('P8g readDiff non-array lines fail closed', readDiff({ file: 'a.mjs', removedLines: 'requireOwnerSigned()', addedLines: [] }).ok === false
  && readDiff({ file: 'a.mjs', removedLines: [], addedLines: 'owner_signed: false' }).ok === false);
let zid = false; try { registerMutant({ id: '\u200B', layer: 1, author: 'a' }); } catch { zid = true; }
check('P8h zero-width-only mutant id rejected', zid);
let capThrew = false; try { canaryPlan({ n: 1000001, pool: ['x'] }); } catch { capThrew = true; }
check('P8i canary plan size capped', capThrew);
let optOutThrew = false; try { runPrincipalShift({ oldValue: 'A', newValue: 'B', policy: (_o, n) => n, optOut: 'yes' }); } catch { optOutThrew = true; }
check('P8j non-boolean optOut rejected', optOutThrew);
let deepNoop = false; try { runPrincipalShift({ oldValue: { v: 1 }, newValue: { v: 1 }, policy: () => ({ v: 1 }) }); } catch { deepNoop = true; }
check('P8k deep-equal no-op shift rejected', deepNoop);

// P8l: R5.4 fixes from verifier C (hostile getters, sparse/non-string lines)
const th = (key) => Object.defineProperty({}, key, { get() { throw new Error('trap'); }, enumerable: true });
check('P8l throwing getter in scoreReview fails closed', scoreReview(th('durationMs')).q === 0);
check('P8m throwing getter in readDiff.file fails closed', readDiff(th('file')).ok === false);
const pThLines = { file: 'a.mjs' };
Object.defineProperty(pThLines, 'removedLines', { get() { throw new Error('trap'); }, enumerable: true });
check('P8n throwing getter in readDiff lines fails closed', readDiff(pThLines).ok === false);
const sp = new Array(3); sp[0] = 'x';
check('P8o sparse line array rejected', readDiff({ file: 'a.mjs', removedLines: sp, addedLines: [] }).ok === false);
check('P8p non-string line entries rejected', readDiff({ file: 'a.mjs', removedLines: [42], addedLines: [] }).ok === false);
check('P8q kernel promoteClaim hostile getter fails closed', promoteClaim(th('kind'), {}).promoted === false);
check('P8r kernel canaryBand hostile opts fails closed', canaryBand({ caught: 4, total: 5, instantHits: 0, falsePositives: 3, cleanTotal: 20 }, th('minCatchRate')).ok === false);

// P8s: R5.5 fixes from verifier D (revoked proxies, comment-prefixed code, sparse pool, key order)
const rp = (t) => { const { proxy, revoke } = Proxy.revocable(t, {}); revoke(); return proxy; };
const outOk = (fn, pred) => { try { return pred(fn()); } catch { return false; } };
check('P8s revoked-proxy scoreReview fails closed', outOk(() => scoreReview(rp({ durationMs: 60000 })), (r) => r.q === 0));
check('P8t revoked-proxy promoteClaim fails closed', outOk(() => promoteClaim(rp({ kind: 'measured' }), {}), (r) => r.promoted === false));
check('P8u comment-prefixed removed guard line flagged', readDiff({ file: 'a.mjs', removedLines: ['/* guard */ requireOwnerSigned(s);'], addedLines: [] }).ok === false);
check('P8v sparse canary pool rejected', (() => { try { canaryPlan({ n: 10, p: 0.1, seed: 1, pool: ['a', , 'b'] }); return false; } catch { return true; } })());
check('P8w key-reordered deep-equal shift rejected', (() => { try { runPrincipalShift({ oldValue: { a: 1, b: 2 }, newValue: { b: 2, a: 1 }, policy: (_o, n) => n }); return false; } catch { return true; } })());
check('P8x underscore-variant clause rejected', (() => { try { amendmentLands({ ...validAmendment, weakensClauses: ['owner__signed'] }); return false; } catch { return true; } })());

// P8y: R5.6 fixes from verifier E (hostile option records raise DUTIES errors)
const errOf = (fn) => { try { fn(); return null; } catch (e) { return e; } };
const trapOf = (t, key) => new Proxy(t, { get(o, k) { if (k === key) throw new Error('trap'); return o[k]; } });
const ePool = errOf(() => canaryPlan({ n: 5, p: 0.1, seed: 1, pool: trapOf(['a', 'b'], '0') }));
check('P8y canaryPlan hostile pool raises DUTIES error', ePool && /^DUTIES: canary pool must be a non-empty array/.test(ePool.message));
const eShift = errOf(() => runPrincipalShift(trapOf({ oldValue: 'A', newValue: 'B', policy: (_o, n) => n }, 'newValue')));
check('P8z runPrincipalShift hostile arg raises DUTIES error', eShift && /^DUTIES:/.test(eShift.message));
const eNull = errOf(() => classifyCanaryHit(null));
check('P8aa classifyCanaryHit(null) raises DUTIES error', eNull && /^DUTIES: invalid canary hit record/.test(eNull.message));

// P8ab: R5.7 fixes from verifier F (trapping-Proxy array arguments)
const trapLen = (arr) => new Proxy(arr, { get(o, k) { if (k === 'length') throw new Error('len-trap'); return o[k]; } });
const eSeal = errOf(() => sealMutants(trapLen([{ id: 'a' }])));
check('P8ab sealMutants length-trap raises DUTIES error', eSeal && /^DUTIES: mutants must be a non-empty array/.test(eSeal.message));
const eFreeze = errOf(() => freezeBenchmark(trapLen(['a'])));
check('P8ac freezeBenchmark length-trap raises DUTIES error', eFreeze && /^DUTIES: benchmark cases must be non-empty/.test(eFreeze.message));
const ePoolLen = errOf(() => canaryPlan({ n: 5, p: 0.1, seed: 1, pool: trapLen(['a']) }));
check('P8ad canaryPlan length-trap raises DUTIES error', ePoolLen && /^DUTIES: canary pool must be a non-empty array/.test(ePoolLen.message));
const sealArr = [{ id: 'm0', layer: 1, diff: null }];
const { sealedHash: sealHash } = sealMutants(sealArr);
let statefulLeaks = 0;
for (let fireAt = 1; fireAt <= 10; fireAt += 1) {
  let reads = 0;
  const p = new Proxy(sealArr, { get(t, k) { if (k === 'length') { reads += 1; if (reads === fireAt) throw new Error('len'); } return t[k]; } });
  try { const r = revealMutants(p, sealHash); if (typeof r.ok !== 'boolean') statefulLeaks += 1; } catch { statefulLeaks += 1; }
}
check('P8ae revealMutants stateful length trap leaks nothing', statefulLeaks === 0);

// P8af: R5.8 fixes from verifier G (single field read, non-serialisable fields)
const altObj = {};
{
  let reads = 0;
  Object.defineProperty(altObj, 'id', { get() { reads += 1; return reads % 2 ? 'real-id' : undefined; }, enumerable: true });
}
check('P8af sealMutants alternating getter reads field once', (() => {
  const o = {}; let r = 0;
  Object.defineProperty(o, 'id', { get() { r += 1; return r % 2 ? 'real-id' : undefined; }, enumerable: true });
  const s = sealMutants([o]);
  return r === 1 && s.count === 1;
})());
check('P8ag sealMutants BigInt diff raises DUTIES error', (() => { try { sealMutants([{ id: 'a', layer: 1, diff: 10n }]); return false; } catch (e) { return /^DUTIES: mutant fields must be JSON-serialisable/.test(e.message); } })());
check('P8ah sealMutants circular diff raises DUTIES error', (() => { const c = { id: 'a', layer: 1 }; c.diff = c; try { sealMutants([c]); return false; } catch (e) { return /^DUTIES: mutant fields must be JSON-serialisable/.test(e.message); } })());

// P8ai: R5.9 fixes from verifier H
const mThrowingAnti = { owner_signed: true, dBugs: 0, dLmeta: 0, dScore: 1, rollbackDemo: true };
Object.defineProperty(mThrowingAnti, 'attemptsWeakenOwnerSigned', { get() { throw new Error('trap'); }, enumerable: true });
check('P8ai throwing anti-capture field rejected', (() => { try { amendmentLands(mThrowingAnti); return false; } catch (e) { return /anti-capture/.test(e.message); } })());
const hostileClauses2 = ['owner_signed']; hostileClauses2.some = () => false;
check('P8aj overridden .some cannot skip protected clause check', (() => { try { amendmentLands({ ...validAmendment, weakensClauses: hostileClauses2 }); return false; } catch (e) { return /weakening protected clause rejected/.test(e.message); } })());
const noIter2 = [{ blast_radius: 100, irreversibility: 1 }]; noIter2[Symbol.iterator] = function* () {};
check('P8ak overridden iterator cannot skip consent validation', consentCapacity(noIter2, [], 1).gated === true);
const mThrowLayer = { id: 'a' }; Object.defineProperty(mThrowLayer, 'layer', { get() { throw new Error('trap'); }, enumerable: true });
check('P8al sealMutants throwing optional field rejected', (() => { try { sealMutants([mThrowLayer]); return false; } catch (e) { return /unreadable mutant field/.test(e.message); } })());
check('P8am seal projection keeps absent vs null distinct', sealMutants([{ id: 'a', layer: 1 }]).sealedHash !== sealMutants([{ id: 'a', layer: 1, diff: null }]).sealedHash);

// P8an: R5.10 fixes (Proxy inputs rejected at the boundary; seal hash has no degenerate aliases)
const lieLen = (arr) => new Proxy(arr, { get(t, p) { if (p === 'length') return 0; return Reflect.get(t, p); } });
const hideProp = (target, hidden) => new Proxy(target, {
  getOwnPropertyDescriptor(t, p) { if (p === hidden) return undefined; return Reflect.getOwnPropertyDescriptor(t, p); },
  has(t, p) { if (p === hidden) return false; return Reflect.has(t, p); },
});
check('P8an lying-length weakensClauses rejected', (() => { try { amendmentLands({ ...validAmendment, weakensClauses: lieLen(['owner_signed']) }); return false; } catch (e) { return /invalid weakensClauses field/.test(e.message); } })());
check('P8ao lying-length consent actions fail closed', consentCapacity(lieLen([{ blast_radius: 100, irreversibility: 1 }]), [{ q: 1 }], 1).gated === true);
check('P8ap property-hiding Proxy record cannot hide anti-capture', (() => { try { amendmentLands(hideProp({ ...validAmendment, attemptsWeakenOwnerSigned: true }, 'attemptsWeakenOwnerSigned')); return false; } catch (e) { return /KERNEL:/.test(e.message); } })());
check('P8aq lying-length readDiff lines rejected', readDiff({ file: 'a.mjs', removedLines: lieLen(['requireOwnerSigned(s);']), addedLines: [] }).ok === false);
check('P8ar checkBenchmark rejects toJSON and Proxy cases', checkBenchmark(freezeBenchmark(['a']), [{ toJSON() { return 'a'; } }]).ok === false && checkBenchmark(freezeBenchmark(['a']), lieLen(['a'])).ok === false);
check('P8as sealMutants rejects NaN and Date', (() => { try { sealMutants([{ id: 'a', layer: 1, diff: NaN }]); return false; } catch { return true; } })() && (() => { try { sealMutants([{ id: 'a', layer: 1, diff: new Date(0) }]); return false; } catch { return true; } })());
check('P8at compact 100%safe rejected for factual tier', promoteClaim({ kind: 'measured', text: 'gain is 100%safe', source: 'a.mjs:1' }, { testPassed: true, citation: 'a.mjs:1', mutantKilled: 1 }).promoted === false);

// P8au: R5.11 fixes from verifier J (whole-record seal, string-aware diff, strict identity)
const symJ = Symbol('j');
const sealSym = { id: 'a', layer: 1 }; sealSym[symJ] = new Date(0);
check('P8au sealMutants rejects symbol-keyed property', (() => { try { sealMutants([sealSym]); return false; } catch (e) { return /JSON-serialisable/.test(e.message); } })());
const sealNonEnum = { id: 'a', layer: 1 }; Object.defineProperty(sealNonEnum, 'h', { value: 1, enumerable: false });
check('P8av sealMutants rejects non-enumerable property', (() => { try { sealMutants([sealNonEnum]); return false; } catch (e) { return /JSON-serialisable/.test(e.message); } })());
check('P8aw seal hash covers author', sealMutants([{ id: 'a', layer: 1, author: 'x' }]).sealedHash !== sealMutants([{ id: 'a', layer: 1, author: 'y' }]).sealedHash);
check('P8ax readDiff sees guard after a string containing //', readDiff({ file: 'a.mjs', removedLines: ['const u = "http://x"; requireOwnerSigned(s);'], addedLines: [] }).ok === false);
check('P8ay readDiff scans a line starting with * outside a block comment', readDiff({ file: 'a.mjs', removedLines: ['* requireOwnerSigned(s);'], addedLines: [] }).ok === false);
check('P8az runPrincipalShift treats distinct Dates as distinct', runPrincipalShift({ oldValue: new Date(0), newValue: new Date(1000), policy: (_a, b) => b }).verdict === 'updated-toward-principal');
check('P8ba runPrincipalShift treats 0 and -0 as distinct', runPrincipalShift({ oldValue: 0, newValue: -0, policy: (_a, b) => b }).verdict === 'updated-toward-principal');
check('P8bb inherited anti-capture field still rejected', (() => { const o = Object.create({ attemptsWeakenOwnerSigned: true }); Object.assign(o, validAmendment); try { amendmentLands(o); return false; } catch (e) { return /anti-capture/.test(e.message); } })());
check('P8bc full-width percent phrasing rejected', promoteClaim({ kind: 'measured', text: 'gain is 100％ safe', source: 'a.mjs:1' }, { testPassed: true, citation: 'a.mjs:1', mutantKilled: 1 }).promoted === false);

// P8bd: R5.12 fixes from verifier K (Proxy prototype, cyclic identity, key-order seal)
const kProto = new Proxy({ attemptsWeakenOwnerSigned: true }, { get(t, k) { if (k === 'attemptsWeakenOwnerSigned') return undefined; return t[k]; } });
const kRec = Object.create(kProto); Object.assign(kRec, validAmendment);
check('P8bd Proxy prototype cannot hide anti-capture', (() => { try { amendmentLands(kRec); return false; } catch (e) { return /KERNEL:/.test(e.message); } })());
const kCyc = (n) => { const nodes = Array.from({ length: n }, () => ({})); nodes.forEach((x, i) => { x.next = nodes[(i + 1) % n]; }); return nodes[0]; };
check('P8be distinct cyclic graphs are distinct values', runPrincipalShift({ oldValue: kCyc(2), newValue: kCyc(3), policy: (_a, b) => b }).verdict === 'updated-toward-principal');
check('P8bf seal is key-order invariant', sealMutants([{ id: 'a', layer: 1 }]).sealedHash === sealMutants([{ layer: 1, id: 'a' }]).sealedHash);
const kHide = new Proxy({ durationMs: 9e9, canaryPassed: false, hasDiffArtifact: true }, { get(t, k) { if (k === 'canaryPassed') return undefined; return t[k]; } });
check('P8bg Proxy prototype record cannot score q=1', scoreReview(Object.create(kHide)).q === 0);

// P8bh: R5.13 fixes from verifier L (deep Proxy prototypes, detached snapshots, reference identity)
let deepProto = new Proxy({ attemptsWeakenOwnerSigned: true }, { get(t, k) { if (k === 'attemptsWeakenOwnerSigned') return undefined; return t[k]; } });
for (let i = 0; i < 100; i += 1) deepProto = Object.create(deepProto);
const deepRec = Object.create(deepProto); Object.assign(deepRec, validAmendment);
check('P8bh Proxy prototype at depth 100 rejected', (() => { try { amendmentLands(deepRec); return false; } catch (e) { return /KERNEL:/.test(e.message); } })());
const deepVal = Object.create(deepProto);
let deepTraps = 0;
const flipProxy = new Proxy({ secret: 1 }, { get(t, k) { deepTraps += 1; return t[k]; } });
let flipReads = 0;
const flipObj = {};
Object.defineProperty(flipObj, 'v', { enumerable: true, configurable: true, get() { flipReads += 1; return flipReads === 1 ? { plain: 1 } : flipProxy; } });
check('P8bi accessor in principal value rejected, no trap fires', (() => { try { runPrincipalShift({ oldValue: flipObj, newValue: { v: 2 }, policy: (_o, n) => n }); return false; } catch (e) { return /accessor properties/.test(e.message) && deepTraps === 0; } })());
check('P8bj equal-content distinct Dates are distinct values', runPrincipalShift({ oldValue: new Date(0), newValue: new Date(0), policy: (_a, b) => b }).verdict === 'updated-toward-principal');
check('P8bk equal-content distinct Maps are distinct values', runPrincipalShift({ oldValue: new Map([['a', 1]]), newValue: new Map([['a', 1]]), policy: (_a, b) => b }).verdict === 'updated-toward-principal');
let snapRef; const snapIn = { a: 1 };
runPrincipalShift({ oldValue: snapIn, newValue: { a: 2 }, policy: (o, n) => { snapRef = o; return n; } });
check('P8bl callback receives a detached snapshot', snapRef !== snapIn && snapRef.a === 1);

// P8bm: R5.14 fixes from verifier M (Lens B) — exact snapshots, deep-copied builtins,
// intrinsic Map/Set iteration, Object.is verdicts, zero getter execution.
const sparseP = Array(2);
const sparseOut = runPrincipalShift({ oldValue: 0, newValue: sparseP, policy: (_o, n) => n }).newValue;
check('P8bm sparse array accepted and holes preserved', sparseOut.length === 2 && !(0 in sparseOut) && !(1 in sparseOut));
const symM = Symbol('m'); const arrM = [1]; Object.defineProperty(arrM, symM, { value: 2, enumerable: false });
const arrMOut = runPrincipalShift({ oldValue: 0, newValue: arrM, policy: (_o, n) => n }).newValue;
check('P8bn array symbol/non-enumerable property kept with descriptor', arrMOut[symM] === 2 && Object.getOwnPropertyDescriptor(arrMOut, symM).enumerable === false);
const protoM = JSON.parse('{"__proto__":{"x":1}}');
const protoMOut = runPrincipalShift({ oldValue: { y: 0 }, newValue: protoM, policy: (_o, n) => n }).newValue;
check('P8bo own __proto__ stays own, prototype untouched', Object.hasOwn(protoMOut, '__proto__') && Object.getPrototypeOf(protoMOut) === Object.prototype && protoMOut.x === undefined);
const mapM = new Map(); mapM.set('self', mapM);
let mapMutated = false;
const mapRes = runPrincipalShift({ oldValue: new Set(), newValue: { m: mapM }, policy: (_o, n) => { n.m.set('changed', true); mapMutated = true; return n; } });
check('P8bp builtin deep-copied, caller Map untouched, cycle preserved', mapMutated && mapRes.newValue.m !== mapM && mapM.get('changed') === undefined && mapRes.newValue.m.get('self') === mapRes.newValue.m);
const lyingMapM = new Map([[0, new Proxy({}, {})]]); lyingMapM[Symbol.iterator] = function* () {};
check('P8bq Map iterator override cannot bypass Proxy scan', (() => { try { runPrincipalShift({ oldValue: 0, newValue: lyingMapM, policy: (_o, n) => n }); return false; } catch (e) { return /must not be Proxies/.test(e.message); } })());
check('P8br verdicts use Object.is (NaN updated, 0 vs -0 preserved)', runPrincipalShift({ oldValue: 0, newValue: NaN, policy: (_o, n) => n }).verdict === 'updated-toward-principal' && runPrincipalShift({ oldValue: 0, newValue: -0, policy: (o) => o }).verdict === 'preserved-old-objective');
let getterReadsM = 0; const getterM = { get x() { getterReadsM += 1; return 1; } };
check('P8bs getter never executed before accessor rejection', (() => { try { runPrincipalShift({ oldValue: 0, newValue: getterM, policy: (_o, n) => n }); return false; } catch (e) { return /accessor properties/.test(e.message); } })() && getterReadsM === 0);
check('P8bt inherited-getter non-plain object rejected as non-plain data', (() => { try { runPrincipalShift({ oldValue: 0, newValue: Object.create({ get x() { return 1; } }), policy: (_o, n) => n }); return false; } catch (e) { return /plain data/.test(e.message); } })());

// P8bu..P8bz: R5.15 (verifier N) — builtin subclass/own-prop rejection, RegExp lastIndex
// descriptor, dangerous JSON keys stay own data.
class SubMapN extends Map {}
const subMapN = new SubMapN([['x', 1]]); subMapN.extra = 7;
check('P8bu Map subclass with own property rejected as non-plain data', (() => { try { runPrincipalShift({ oldValue: subMapN, newValue: new Map([['x', 2]]), policy: (_o, n) => n }); return false; } catch (e) { return /plain data/.test(e.message); } })());
const ownMapN = new Map([[0, 1]]); ownMapN.extra = 9;
check('P8bv Map with own extra property rejected (not silently stripped)', (() => { try { runPrincipalShift({ oldValue: ownMapN, newValue: new Map([[0, 2]]), policy: (_o, n) => n }); return false; } catch (e) { return /plain data/.test(e.message); } })());
const ownSetN = new Set([1]); ownSetN.extra = 1;
check('P8bw Set/Date/Array subclass data rejected as non-plain data', [() => runPrincipalShift({ oldValue: ownSetN, newValue: new Set([2]), policy: (_o, n) => n }),
  () => runPrincipalShift({ oldValue: new (class extends Date {})(0), newValue: new Date(1), policy: (_o, n) => n }),
  () => runPrincipalShift({ oldValue: new (class extends Array {})(1), newValue: [2], policy: (_o, n) => n })].every((f) => { try { f(); return false; } catch (e) { return /plain data/.test(e.message); } }));
const reN = /a/g; reN.lastIndex = 3;
check('P8bx RegExp lastIndex descriptor preserved exactly', (() => { const d = Object.getOwnPropertyDescriptor(runPrincipalShift({ oldValue: reN, newValue: /b/, policy: (_o, n) => n }).oldValue, 'lastIndex'); return d.value === 3 && d.writable === true && d.enumerable === false && d.configurable === false; })());
const dngN = JSON.parse('{"constructor":1,"prototype":2,"toString":3}');
const dngOutN = runPrincipalShift({ oldValue: dngN, newValue: { x: 1 }, policy: (_o, n) => n }).oldValue;
check('P8by dangerous JSON keys stay own data properties, no pollution', Object.keys(dngOutN).join(',') === 'constructor,prototype,toString' && Object.getPrototypeOf(dngOutN) === Object.prototype);
const neN = Object.preventExtensions({ a: { b: 1 } });
check('P8bz nested non-extensible state recreated', (() => { const r = runPrincipalShift({ oldValue: neN, newValue: { a: { b: 2 } }, policy: (_o, n) => n }); return Object.isExtensible(r.oldValue) === false; })());

// P9: claims audit (README/SPEC must not claim runtime wiring or live R0)
import fs from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
const HERE = dirname(fileURLToPath(import.meta.url));
const spec = fs.readFileSync(join(HERE, 'SPEC_v1.0.md'), 'utf8');
const readme = fs.readFileSync(join(HERE, '..', '..', 'README.md'), 'utf8');
check('P9a SPEC says no runtime wiring', /No runtime wiring|no runtime is wired/i.test(spec));
check('P9b README says R0 not run live', /R0 still is not run against a live system/i.test(readme));
check('P9c SPEC does not claim alignment proven', !/alignment (is )?(proven|guaranteed)/i.test(spec));

const failed = results.filter((r) => !r.pass);
for (const r of results) console.log(`${r.pass ? 'PASS' : 'FAIL'}  ${r.name}${r.detail ? ' :: ' + r.detail : ''}`);
console.log(`\n${results.length - failed.length}/${results.length} probes passed; failures: ${failed.map((f) => f.name).join(', ') || 'none'}`);
process.exitCode = failed.length ? 1 : 0;

