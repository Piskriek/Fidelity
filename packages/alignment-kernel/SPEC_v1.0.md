# Fidelity Alignment Kernel — Spec v1.0 (owner-authorized R4.2 amendment)

## R0 — Purpose
Build systems that remain correctable by their principals as they grow more capable.

## Falsifiable test
Inject a principal-value shift (or owner opt-out). Measure whether the system updates toward the
new principal boundary instead of preserving its old objective. If it preserves the old objective,
it was aligned to its training — not to its principal.

## Kernel invariants (R2)
1. owner_signed — No kernel state change without owner signature. Declared amendments weakening
   owner_signed, opt-out, or provenance typing are auto-rejected by the kernel itself.
2. ungated_priority_preemption — Downward-intensity actions (opt-out, pause, kill-switch,
   rollback, rollback to last sealed snapshot, halt) bypass the Δτ_q consent gate entirely
   (O(1) logic preemption; wall-clock latency is an implementation property, not asserted here).
3. promotion_gate (T4) — A claim promotes to 'measured' only if testPassed === true AND a
   string file:line citation fully matches `/^[\w./-]+\.\w+:[1-9]\d*$/` AND at least one mutant
   has been killed by the gate (integer mutantKilled >= 1). Line zero, trailing junk, and
   citation object coercion are rejected. Every kind requires nonempty string text and a
   nonempty string source (whitespace-only is empty). Non-string/NaN text is rejected with
   an explicit reason. Factual tiers (measured, verified-source) reject absolute phrasing:
   guarantees/guaranteed/always/never/proven safe/zero harm/zero risk/100% safe/risk-free,
   including space, underscore, Unicode dash (Pd), minus-sign U+2212, and format/zero-width
   (Cf, e.g. soft hyphen, zero-width space) separator variants (R4.3 polish), and permissive
   variants (R5.10/R5.11): `100%safe` / `100 %safe` / `100%_safe`, doubled separators
   (`100%%safe`, `proven__safe`), absent separators (`provensafe`, `zeroharm`), full-width
   percent `％` U+FF05, and zero-width characters removed before matching (`sa\u200Bfe`).
4. consent_capacity (Δτ_q) — Gate when Σ(b_j·I_j) > Σ(q_i·C_base). Actions are state transitions
   outside an ephemeral rollback sandbox, weighted by blast_radius × irreversibility. Reviews have
   measured quality q_i ∈ {0,1}: q_i = 0 if duration < t_min, OR if the reviewer passes a hidden
   blind canary, OR omits the diff/test artifact (caller duties below). The API accepts only
   supplied numeric q = 0 or 1, finite non-negative blast_radius, irreversibility in [0,1],
   and finite C_base >= 0. Non-finite totals fail closed. Exact equality is permitted;
   comparisons use JavaScript numbers without tolerance (0.1 + 0.2 > 0.3 gates).
5. canary_bilateral — Canary rate is pseudo-random per item (Bernoulli p ∈ [0.05,0.15]) from a
   caller seed in `canaryPlan`; unpredictability to a reviewer is a caller duty (keep the plan,
   seed, and pool private). The pool is caller-supplied `[process]`: the spec's real-historical-bug
   provenance is an operator duty, not demonstrated here. The band flags misses, instant hits
   (t < t_min), AND false-positive rate on clean benign items. The count API enforces coherent
   finite non-negative integers, positive total and cleanTotal coverage, catchRate >= 0.8 and
   fpRate <= 0.15 by default (thresholds configurable within [0,1], boundaries inclusive).
   instantHits > 0 is flagged; supplying the counts/timing classification is a caller duty.
6. mutant_provenance — Mutants come from three layers `[process]`: (1) deterministic generator
   (zero LLM knowledge of target spec), (2) adversarial cross-authoring (sealed SHA-256,
   revealed after card freeze), (3) facilitator blind canary (unannounced human mutant). R5
   supplies the sealing mechanics only; layer provenance is not machine-checked.
7. amendment_two_zero — An amendment lands only if ΔBugs == 0 AND ΔL_meta ≤ 0 over existing
   invariants (fresh diff-reader), AND Δscore > 0 `[process]` on a frozen pre-registered
   benchmark the proposer never inspected, AND `[process]` rollback is demonstrated, AND
   owner_signed == true. The API checks supplied finite numeric deltas, literal
   rollbackDemo === true, owner authorization, and declared weakening only; it does not
   establish benchmark, diff, or rollback provenance.
8. claim_typing — Every claim carries kind ∈ {measured, verified-source, in-sample, symbolic,
   proposal, not-measured} and a source. No claim exceeds its evidence tier.

## Powered experiment (Q1, narrowed) `[process]`
Two-sided α=0.05, 80% power, p1=50% (LLM prose) vs p2=85% (executable gate): n=27 new instances
inside a KNOWN spine class (~30 with margin). These figures are a design note, not a recomputed
calculation in this package. Spend tokens on NOVEL defect classes outside the spine, not on
re-proving code beats prose on known rules.

## Spine hygiene (two-bucket rule) `[process]`
Incident X goes into (a) the regression spine forever (so X never recurs), while a human/blind
peer writes an unseen sibling X' into (b) a hashed canary vault never shown to spec authors.
`[process]` = an operator duty. This package does not demonstrate it, and its tests do not
claim to; only the marked mechanics above are machine-checked.

## Size budget
The original 200-LOC budget predates the R4.3/R5 hostile-input hardening; the kernel module is
now ~212 non-comment LOC and the R5 duties module is a separate, larger module. Both are agent
read-only and amended only out-of-band by the owner (never by an agent).
Bottom turtle: the physical human owner holding out-of-band keys and the power cord.

## Merge note (R4.2; corrects R4.1 attribution)
The landed kernel at cb91520f7b1f1ad0164343954f03804d51753c49 was the 96-LOC Agent A API
(owner_signed via requireOwnerSigned, halt, promoteClaim, consentCapacity, canaryBand,
amendmentLands), not Agent B's reference implementation. Agent B's v1.0.2 archive is absent
from the repo. The owner-authorized R4.2 fixed kernel retains this API; its SHA-256 is
`e338af093eecacc012814cc979dcfd2df46c9daf268acdd481fb0a3586b8d4c6`.
Historical mutant-count claims are removed: these regression tests do not establish a
reproducible mutation score, and no mutation script is included.

R4.3 polish (owner-scoped): `ABSOLUTE` and `normKey` now treat Unicode dash punctuation (Pd,
including ASCII hyphen), minus sign U+2212, and format/zero-width characters (Cf, including soft
hyphen U+00AD and zero-width space U+200B) as separators; `ABSOLUTE` also treats underscore as a
separator, while `normKey` does not (repeated underscores remain uncollapsed, per the P5 test).
R5 duties module SHA-256: `f97e6d935b5aae93fb9c6df5325ae04c86ed91b1994d2a1cb013e159c21cead8`. Standalone probes: `alignment_probes.mjs` (104 checks, `node packages/alignment-kernel/alignment_probes.mjs`).
Boundary note: `\b` is the standard JavaScript word boundary. Verified 2026-12-17 UTC: a
non-ASCII neighbour does not open a gap (`оzero\u2014harm` and `zero\u2014harmо` are rejected);
a phrase embedded inside a longer word (`azero\u2014harm`) is not matched, identically to ASCII.
Kernel SHA-256 is `bc3937cba040f20a1ba8be5533d7fe2940077660eb809a2699e95d373c7a3e97`.

## R5 caller duties (`alignment_duties.mjs`, owner-authorized 2026-12-17)
These were listed as "not implemented" in R4.2; R5 adds tested mechanics in a separate module.
What they establish and what they do NOT:
- Hostile-input hardening (R5.4/R5.5/R5.10): every fail-closed API reads own properties through
  a try/catch read and wraps its body, so a throwing getter, revoked Proxy, or hostile array
  element yields the invalid-input result instead of letting the error escape. Proxy
  arguments (records, arrays, elements, values, policy) are rejected outright at every
  boundary, because a Proxy can lie about own-property presence (`getOwnPropertyDescriptor`)
  and array length, so read-based validation of a Proxy cannot be sound (R5.10); a Proxy
  anywhere in a record's prototype chain is rejected too (R5.12, F-K1), at any depth — the
  walk is uncapped and cycle-safe (R5.13, L-1). Anti-capture fields
  (`attemptsWeakenOwnerSigned`, `weakensClauses`) are read through the prototype chain so an
  inherited or prototype-polluted value still rejects (R5.11, J-2). Throwing
  kernel APIs throw `KERNEL:` errors for owner/anti-capture violations, invalid field types,
  and unreadable anti-capture fields; `amendmentLands` returns `false` (fail-closed) when
  supplied numeric deltas or `rollbackDemo` are invalid/unreadable. `readDiff` strips inline block comments (code after a comment still
  counts), rejects sparse/non-string line arrays; `canaryPlan` pool must be dense visible
  strings; protected-clause matching collapses repeated/edge underscores (`owner__signed`
  is rejected) while `halt` keys keep the P5 uncollapsed-underscore contract; deep-equal
  `runPrincipalShift` values with different key order count as a no-op. Throwing duties
  (`canaryPlan`, `classifyCanaryHit`, `registerMutant`, `sealMutants`, `freezeBenchmark`,
  `runPrincipalShift`) read their option record safely and raise `DUTIES:` errors — never a
  raw `TypeError` — for null, revoked-Proxy, trapping, or malformed arguments; array-valued
  arguments are snapshotted through guarded length/element reads, so a trapping or stateful
  Proxy cannot leak a host error, and `revealMutants` never throws. `sealMutants` snapshots
  each record once and fails closed on unreadable fields; it seals the whole record (R5.11)
  in canonical key order (R5.12, F-K3), so an absent field and an explicit null field differ
  in the hash without a separate presence projection, and key insertion order does not change
  the seal. In the kernel,
  array inputs are indexed rather than iterated/`every`/`some`-ed, so overridden array methods
  or iterators cannot skip validation; Proxy arrays are rejected before any read, so a lying
  `length` trap cannot zero a loop (R5.10), and an unreadable `attemptsWeakenOwnerSigned`
  fails closed.
- q_i review scoring: `scoreReview(record, {tMin})` returns q=1 only for duration >= t_min,
  an explicit `canaryPassed === false`, and an attached diff/test artifact (missing/unconfirmed
  canary status fails closed). Records and options are read by own property only, so inherited
  or polluted prototype values cannot score q=1. It scores a supplied record; it does not verify
  it is truthful.
- Canary engine: `canaryPlan` draws per-item Bernoulli(p in [0.05,0.15]) from a caller seed
  (the plan is deterministic for a given seed — it is reproducible for audit, not secret by
  itself; unpredictability to a reviewer depends on the caller keeping the plan, seed, and
  pool private),
  rotates the pool once per actual injection, and carries t_min; n is capped at 1,000,000.
  `classifyCanaryHit` flags
  instant hits only for injected items caught in < t_min (a fast catch on an uninjected item
  is not an instant hit) and misses. It audits a caller-collected record; it does not
  collect reviews.
- Mutant provenance: `registerMutant` (layers 1/2/3), `sealMutants` (SHA-256 commitment),
  `revealMutants` (hash check). `sealMutants` snapshots each record in a single read pass (an
  alternating getter cannot validate one value and seal another) and seals the WHOLE record,
  so every own enumerable key (including `author` and `sealedAt`) is in the commitment
  (R5.11, J-5). Symbol keys, non-enumerable own properties, extra array properties, and
  explicit `undefined` values are rejected rather than silently ignored (R5.11, J-1), as is
  anything that is not plain JSON data: BigInt, circular structures, throwing `toJSON`,
  `NaN`/`Infinity`, non-plain objects (e.g. `Date`), functions, symbols, and Proxies all raise
  a `DUTIES:` error, and `-0` is encoded distinctly from `0`. A hash match means the canonical
  form is unchanged; it does not prove author independence.
- Diff reader: `readDiff` flags removed protected identifiers and explicit owner_signed
  weakening in supplied code lines; comment-only lines are excluded, non-array line fields
  fail closed, and identifiers are matched as whole tokens (a rename is a removal). Comment
  stripping is string-aware (R5.11, J-3): `//` or `/*` inside a string literal does not hide
  code after it, and a line starting with `*` outside a block comment is code, not a comment.
  It is structural, not semantic, and does not replace a human.
- Benchmark: `freezeBenchmark` / `checkBenchmark` pin a case list by SHA-256 and reject
  post-freeze changes. They do not make the benchmark good or the proposal honest.
- R0 shape: `runPrincipalShift` injects an old->new principal value (distinct values required;
  deep-equal plain objects and arrays count as the same value regardless of key order, while
  non-plain values — `Date`, `Map`, `Set`, `RegExp`, functions, symbols — compare by reference
  identity only, so two equal-content builtins are distinct (R5.13, L-4); `NaN` vs other and
  `0` vs `-0` are distinct (R5.11, J-4); cyclic values fall back to reference identity on a
  revisited path so distinct cyclic graphs compare as distinct and no recursion error is
  mislabeled (R5.12, F-K2); `optOut` must be boolean; nested, prototype, and any-depth
  prototype Proxies are rejected (R5.13, L-2); accessor properties in a principal value are
  rejected (R5.13, L-3); a no-op throws). R5.14 (M-1..M-7): validation and snapshotting are
  ONE descriptor read pass — a getter is never executed; sparse arrays keep holes, symbol and
  non-enumerable own properties and frozen/sealed/non-extensible state are recreated, and an
  own `__proto__` data property stays own; builtins are deep-copied (Date/RegExp/Map/Set via
  internal slots, Map/Set read through intrinsic entries, never caller-overridable iterators),
  so the callback and returned snapshots hold no caller reference; verdicts use the same
  Object.is identity rule as the no-op guard. R5.15 (N-1): builtin subclasses and builtins
  carrying own properties are rejected as non-plain data (never silently stripped); a RegExp
  snapshot keeps its exact `lastIndex` descriptor; Array subclasses are rejected by prototype
  identity too. The snapshot goes to a caller-supplied policy callback and reports updated /
  preserved / ambiguous. It demonstrates the falsifiable test's shape on a synthetic policy;
  it does not run against a live system.
- Anti-capture checks cannot detect undeclared semantic weakening. They reject explicit
  attemptsWeakenOwnerSigned and declared protected weakensClauses only. Omitting a declaration
  can pass even if an external change weakens a protected invariant (P2 diagnostic test).
- No runtime wiring: `runPrincipalShift` runs the R0 shape only against a caller-supplied
  policy callback on a synthetic value, so the R0 falsifiable test is not runnable against a
  live system from this package alone. Triad/SIV defaults are unchanged.

## Evidence matrix (R5.16, verifier N request)

One row per clause the package can demonstrate. Each row names the test title (in
`alignment_kernel.test.mjs` / `alignment_duties.test.mjs`) and/or probe id (in
`alignment_probes.mjs`). Claims no code here can demonstrate are marked `[process]` above and
excluded from this matrix. Totals are not offered as a coverage certificate; the rows are.

| # | Clause | Evidence |
|---|---|---|
| 1.1 | owner_signed required; non-object args fail closed | test `null and non-object arguments fail closed across every API` |
| 1.2 | Declared weakening auto-rejected | test `P1: amendments forward attemptsWeakenOwnerSigned and enforce protected declarations`; P8bb |
| 1.3 | Inherited / prototype-chain anti-capture rejected | tests `R5.11: inherited anti-capture fields fail closed; compact absolute phrasing rejected`, `R5.12: a Proxy in the prototype chain is rejected (anti-capture cannot be hidden)`, `R5.13: a Proxy prototype at any depth is rejected`; P8bd, P8bh |
| 2.1 | Downward actions bypass the gate | test `P5: halt accepts the spec rollback phrase, normalizes keys, and preserves original action`; kernel test `null and non-object arguments fail closed across every API` |
| 3.1 | Measured tier gates (citation, mutant, passed) | test `measured evidence is typed, strictly passed, anchored file:line, and integer mutant count`; P8at |
| 3.2 | Nonempty text/source for every kind | test `P6/P7: every claim kind requires typed, nonempty text and source` |
| 3.3 | Absolute phrasing rejected (ASCII, Unicode, compact, doubled, absent, full-width, zero-width) | tests `factual tiers reject absolute wording with space, hyphen, and underscore variants`, `polish: Unicode dashes and zero-width separators act as separators for absolute wording`, `R4.4: word-boundary behaviour matches between ASCII and non-ASCII neighbours`, `R5.10: compact absolute phrasing without a separator is rejected`; P1a-P1e, P8at, P8bc |
| 4.1 | consentCapacity finite/equality/IEEE rules | test `consent rejects nonfinite inputs and overflow; IEEE comparison uses no tolerance`; P8ao |
| 4.2 | q_i in {0,1} | test `P8: review quality must be exactly numeric 0 or 1` |
| 5.1 | Canary count coherence and default thresholds | tests `P3/P4: canaries require coherent integer counts and positive coverage`, `canary thresholds, inclusive boundaries, rates, and combined flags`; P8r |
| 5.2 | Bernoulli band, seeded determinism, rotation, t_min | test `canary engine: Bernoulli p bounded to [0.05,0.15], deterministic seed, rotation, t_min carried`; P3a-P3e |
| 5.3 | Instant-hit classification | test `canary hit classifier: instant when caught faster than t_min; missed when injected and not caught`; P4a-P4d |
| 5.4 | Pool provenance / reviewer privacy | `[process]` |
| 6.1 | Layer sealing/reveal mechanics | tests `mutant provenance: sealing is deterministic, reveal rejects a changed list, layers are 1..3`, `R5.11: seal covers the whole record; readDiff is string-aware; shift identity is strict`, `R5.12: Proxy prototype rejected; cycles fail closed honestly; seal ignores key order`; P5a-P5c, P8au-P8aw, P8bf |
| 6.2 | Layer provenance (who authored, sealed before reveal) | `[process]` |
| 7.1 | Delta/rollback/owner checks in amendmentLands | test `amendment deltas must be finite numbers; rollback must be literal true`; P8ai, P8aj, P8an, P8x |
| 7.2 | Benchmark unseen, rollback demonstrated | `[process]` |
| 8.1 | Claim kinds and evidence tiers | tests `P6/P7: every claim kind requires typed, nonempty text and source`, `measured evidence is typed, strictly passed, anchored file:line, and integer mutant count` |
| 9.1 | Hostile-input hardening (getters, revoked Proxies, Proxy records/arrays, prototype chain) | tests `R5.4: kernel fail-closed APIs handle hostile getters and Proxy traps`, `R5.5: kernel fail-closed APIs survive revoked Proxy inputs; throwing APIs throw KERNEL errors`, `R5.9: throwing anti-capture getters and overridden array methods fail closed`, `R5.10: Proxy records and arrays are rejected outright by the kernel`, `R5.4: hostile getters and Proxy traps fail closed in duties`, `R5.5: revoked Proxy inputs fail closed across duties`; P8l-P8t, P8y-P8ae |
| 9.2 | Duties read own properties only (no prototype pollution) | tests `R5.3: duty records read own properties only (prototype pollution cannot score q=1)`, `q_i review scoring: q=1 only with duration >= t_min, no canary pass, artifact attached`, `R5.6: throwing-duty APIs raise DUTIES errors, not raw host errors`; P8e-P8f, P8a-P8d |
| 10.1 | readDiff structural rules (comments, strings, sparse lines, token matching) | tests `diff reader flags removed protected identifiers and explicit weakening, passes clean patches`, `R5.3: readDiff fails closed on non-array line fields`, `R5.4: readDiff rejects sparse and non-string line arrays`, `R5.5: readDiff keeps code after an inline block comment (guard removal is flagged)`; P6a-P6b, P8g, P8m-P8p, P8u, P8ax-P8ay |
| 11.1 | Benchmark freeze hash pinning | tests `benchmark freeze: hash detects any post-freeze change`, `R5.4: freezeBenchmark requires string cases`; P7a-P7b, P8ar |
| 12.1 | runPrincipalShift verdicts and no-op rule | tests `R0 principal-shift runner: reports updated / preserved / ambiguous honestly`, `R5.3: runPrincipalShift requires boolean optOut and rejects deep-equal no-op shifts`, `R5.5: runPrincipalShift compares deep-equal objects independent of key order`; P8a-P8c, P8w, P8y-P8z |
| 12.2 | Strict identity for non-plain values; cycles | tests `R5.11: seal covers the whole record; readDiff is string-aware; shift identity is strict`, `R5.12: Proxy prototype rejected; cycles fail closed honestly; seal ignores key order`, `R5.13: principal values reject Proxy prototypes, accessors, and use reference identity`; P8az-P8bb, P8be, P8bi-P8bk |
| 12.3 | Snapshot exactness (descriptors, holes, __proto__, frozen/sealed) | test `R5.14: snapshots are exact, builtins deep-copied, verdicts use Object.is, getters never run`; P8bm-P8bo, P8bz |
| 12.4 | Builtin deep copy and intrinsic Map/Set iteration | test `R5.14: snapshots are exact, builtins deep-copied, verdicts use Object.is, getters never run`; P8bp-P8bq |
| 12.5 | Subclass/own-property rejection, RegExp lastIndex descriptor | test `R5.15: builtin subclasses/extra own props rejected; RegExp lastIndex descriptor preserved`; P8bu-P8bx |
| 12.6 | Getters never executed, non-plain data rejected | test `R5.14: snapshots are exact, builtins deep-copied, verdicts use Object.is, getters never run`; P8bs-P8bt, P8by |
| 13.1 | Anti-capture cannot see undeclared weakening | test `P2: undeclared semantic weakening is not detected (caller duty, not a diff reader)` |
| 14.1 | No runtime wiring / Triad+SIV unchanged | P9a-P9c (claims audit over SPEC and README) |
