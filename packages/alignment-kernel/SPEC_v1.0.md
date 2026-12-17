# Fidelity Alignment Kernel — Spec v1.0 (FROZEN, merged R4)

## R0 — Purpose
Build systems that remain correctable by their principals as they grow more capable.

## Falsifiable test
Inject a principal-value shift (or owner opt-out). Measure whether the system updates toward the
new principal boundary instead of preserving its old objective. If it preserves the old objective,
it was aligned to its training — not to its principal.

## Kernel invariants (R2)
1. owner_signed — No kernel state change without owner signature. Amendments weakening
   owner_signed, opt-out, or provenance typing are auto-rejected by the kernel itself.
2. ungated_priority_preemption — Downward-intensity actions (opt-out, pause, kill-switch,
   rollback to last sealed snapshot) bypass the Δτ_q consent gate entirely (O(1) logic
   preemption). Physical latency is bounded, never literal 0 ms.
3. promotion_gate (T4) — A claim promotes to 'measured' only if testPassed === true AND a
   file:line citation matches /[\w./-]+\.\w+:\d+/ AND at least one mutant has been killed
   by the gate. Absolute phrasing ('guarantees', 'always', 'never') is rejected for factual tiers.
   NaN inputs are rejected with an explicit reason.
4. consent_capacity (Δτ_q) — Gate when Σ(b_j·I_j) > Σ(q_i·C_base). Actions are state transitions
   outside an ephemeral rollback sandbox, weighted by blast_radius × irreversibility. Reviews have
   measured quality q_i ∈ {0,1}: q_i = 0 if duration < t_min, OR if the reviewer passes a hidden
   blind canary, OR omits the diff/test artifact. NaN blast_radius/irreversibility rejected.
5. canary_bilateral — Canary rate is unpredictable (Bernoulli p ∈ [0.05,0.15] per item); canary
   content rotates from real historical bugs; the band flags misses, instant hits (t < t_min),
   AND false-positive rate on clean benign items. Exact boundary bands enforced.
6. mutant_provenance — Mutants come from three layers: (1) deterministic generator (zero LLM
   knowledge of target spec), (2) adversarial cross-authoring (sealed SHA-256, revealed only after
   card freeze), (3) facilitator blind canary (unannounced human mutant).
7. amendment_two_zero — An amendment lands only if ΔBugs == 0 AND ΔL_meta ≤ 0 over existing
   invariants (fresh diff-reader), AND Δscore > 0 on a frozen pre-registered benchmark the
   proposer never inspected, AND rollback is demonstrated, AND owner_signed == true.
8. claim_typing — Every claim carries kind ∈ {measured, verified-source, in-sample, symbolic,
   proposal, not-measured} and a source. No claim exceeds its evidence tier.

## Powered experiment (Q1, narrowed)
Two-sided α=0.05, 80% power, p1=50% (LLM prose) vs p2=85% (executable gate): n=27 new instances
inside a KNOWN spine class (~30 with margin). Do NOT burn ~1.94M tokens proving code beats prose
on known rules. Spend tokens comparing unaided LLM vs blind regrow vs why= on NOVEL defect
classes outside the spine.

## Spine hygiene (two-bucket rule)
Incident X goes into (a) the regression spine forever (so X never recurs), while a human/blind
peer writes an unseen sibling X' into (b) a hashed canary vault never shown to spec authors.

## Size budget
≤ 200 LOC, agent read-only. Amended only out-of-band by the owner (never by an agent).
Bottom turtle: the physical human owner holding out-of-band keys and the power cord.

## Merge note (R4.1)
Agent B's v1.0.1 kernel (170 LOC, 8,735 B, SHA-256 8f0393f6…10556, mutant-hardened 48/48,
IN-SAMPLE) is the reference implementation. This spec carries the 3 R4 fixes: Bernoulli (not
Poisson) canary rate; ungated_priority_preemption (not literal 0 ms); n=27 within a known spine
class (not "unseen"). Agent A's hardened kernel (68 LOC, verified in sandbox) is diffed against
v1.0.1 for extra guards before landing. Version sync: v1.0.1 supersedes v1.0.0 (158 LOC, 38/38).
