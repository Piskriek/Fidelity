# Localized, Gated and Veiled Memory for Self-Evolving LLM Agents: the Sol Continual-Learning Workshop and What Its Own Evidence Shows

**Piskriek (Fidelity project)** · preprint draft, category cs.AI · reproducible from the repository's committed evidence documents

## Abstract

Self-evolving LLM agents adapt by rewriting prompts, memories or skills while the model weights stay frozen. Chen et al. (2026) show that such agents meet the plasticity-stability wall of continual learning in a new form: global edits overwrite earlier knowledge, and similarity-based memory retrieves foreign or colliding memories. We describe Sol, a standard-library Python system that keeps learned procedural rules in small, checksum-sealed Skill Cartridges, admits a rule only after executable verification, a deterministic anti-leakage check and a multi-model review, routes tasks to cartridges without oracle labels, organises cartridges into checksum-bound Meta-Cartridges, and runs every working session as a "veiled" boot followed by a "lifted-veil" debrief whose raw failure transcripts go to a cold archive. We report the complete empirical progression of seven engineering phases, including the negative results: an approved rule that quoted a hidden test value, a fragmenting router, a local 9B reviewer that vetoed every SQL candidate it saw, and a full multi-voice configuration that learned less than the baselines it was meant to beat. A script re-derives every table from committed evidence documents, binds each headline number of the prose to its exact source value and requires every other number to occur in those documents. The evidence supports narrow mechanism claims (structural isolation, bounded mounts, gated promotion, and, on one live run, a boot packet that carried no cold-archived text); it does not support claims of statistically established superiority, because most comparisons rest on one to three seeds.

## 1 Introduction

A continual learner must stay plastic enough to learn new tasks and stable enough not to forget old ones. In parametric learning this wall motivated methods such as elastic weight consolidation (Kirkpatrick et al., 2016) and gradient episodic memory (Lopez-Paz and Ranzato, 2017), whose evaluation matrix of per-task accuracy after each training stage our R[i][j] follows; our forgetting F is the best-past-minus-final form, not backward transfer. LLM agents that never update weights face the same wall one level up. Chen et al. (2026) evaluate non-parametric self-evolving agents on drifting task streams built from benchmarks that include BIRD (Li et al., 2023) and BFCL (Patil et al., 2025), and find that higher plasticity consistently costs stability: self-modifying methods apply global edits that interfere with unseen tasks, and similarity-based retrieval suffers retrieval collision when similar queries need conflicting workflows. Skill-library agents such as Voyager (Wang et al., 2023) store verified skills as retrievable code, which localises memory but retrieves by embedding similarity.

Sol asks a narrower engineering question: what does it take to make an agent's learned memory *localised* (a rule lives in exactly one contract's cartridge), *gated* (nothing enters memory without executable proof and review), *bounded* (what is mounted fits a fixed share of the context window) and *veiled* (a new session sees verified invariants, never the raw failures that produced them)? We built it in seven phases, measured each live, and kept the failures in the record.

**Contributions** (each with its claim strength):

1. An architecture for localised, checksum-sealed, review-gated procedural memory with an append-only, hash-chained audit ledger (Section 2; *verified at file:line and by unit tests*).
2. A complete, unpolished empirical progression over Phases 4 to 7, reporting wins and negative results side by side (Section 3; *measured, one to three seeds, mostly exploratory*).
3. The Living Workshop: a veiled-boot / debrief session lifecycle with a human-approval gate on the agent's own orientation, demonstrated end to end on one live two-cycle run (Section 3; *deterministic checks on one live run*).
4. A reproducibility contract: a script re-derives every table from the committed evidence documents, binds every registered headline number to its source value, checks that every other number occurs in those documents, and fails on any mismatch (Appendix A).

## 2 Architecture

Sol is a set of small standard-library Python modules. The names are the repository's own.

- **Saturn Skill Cartridges.** A cartridge is a JSON object whose `core_invariants` (routing header plus `rule:` lines) are sealed by a SHA-256 `core_checksum` over their canonical JSON bytes. There is one cartridge per opaque contract key and no global prompt blob, so a rule lives in exactly one cartridge.
- **Pluto (archive-before-replace) and the cold archive.** Every cartridge write is `create_live` or `archive_and_replace` with a compare-and-swap on the prior file hash; prior bytes are archived read-only before replacement. Raw failure narratives are written to a content-addressed cold archive and only their hashes travel further. Kintsugi scars record refused and healed candidates on the cartridge as an audit trail.
- **Neptune ledger.** An append-only JSONL hash chain; every promotion, refusal, dissent, friction signal and Mana demotion is a row. Earned capability (Mana) is a pure function of the verified chain.
- **Earth Ma headroom.** Every mounted prompt is priced with a conservative byte-based estimate and must leave at least 30% of the context window free after the reserved output (an exact integer test).
- **Consolidating blind contract router.** Tasks are routed by hand-written cue predicates and an optional stateless classifier, with no oracle labels; a task is never routed onto a cartridge whose stated behaviour it contradicts.
- **Mars.** Candidate rules are tried by executable verifiers in a separate process and checked deterministically for leaked test literals (input-output mappings, diagnostic numbers and strings, lookup-table shapes) before any model reviews them.
- **Multi-model Chorus.** Voice A is the executable verdict; Voice B is an adversarial Opus Referee; Voice C is a local open-weight model. From Phase 6 Voice C is *blind advisory*: it sees only the task specification, the existing rules and the candidate, and can raise friction but not veto.
- **Recursive Meta-Cartridges with a Present-State Lock.** A Meta-Cartridge seals its children's exact `core_checksum`s; a child that does not exist and verify now, or that changed since sealing, refuses the build or the mount. Routing descends the hierarchy one level at a time and mounts only the selected branch.
- **Friction Velocity Brake and Earned Mana.** Tiers (sandbox, local evolve, chorus evolve) are earned by streaks of clean verified passes and lost at once on a regression or dissent; friction signals clamp the tier until a clean pass.
- **Living Workshop.** `python -m sol.workshop` runs `orientation`, `boot`, `debrief` and `status`. Boot mounts only the human-approved Orientation Card, the routed cartridge's verified rules and repository references that exist now (every `--ref` and every back-quoted path in the task; a Python symbol must be defined, a symbol in another file only mentioned), enforces the Ma guard, and refuses to emit a packet that carries a raw-diagnostic marker or any 48-character window of a cold-archived failure transcript. Debrief cold-archives transcripts, promotes only rules whose session log cites a fully passing attempt, after Mars and, when configured, the Chorus, refreshes parent Meta-Cartridges, records friction and Mana, and may only *propose* an orientation change; applying one needs `--human-confirm`, and `orientation show`, `approve` and the debrief report print the exact lines a proposal would change. The flag is not authentication: it keeps every automated path from changing the card, not an actor with shell access.

## 3 Empirical progression

Metrics follow Phase 4's definitions: `R[i][j]` is the pass rate on block j after training through block i; `P` is mean plasticity `R[j][j]`; `F` is mean forgetting (best past pass rate minus final); `S` is one minus mean drop; `A` is final accuracy. Phases 4B onward score held-out cases that no learning step saw. "Claim strength" labels follow the project's verification standard (Check 15).

### 3.1 Phase 4: a structural memory, and a leak the Referee missed

*Claim strength: measured, one live seed, in-sample, 12 tasks.* Four conditions saw the same worker and tasks, but not the same memory channels: Sol alone also mounted its last two Kintsugi scars, including refused rules, which helped it at least once (task A2), so the comparison is not like-for-like; and the live-call counts in Table phase4 are confounded by a shared prompt cache that gave Sol free replays paid for by frozen_seed, so they are not a cost comparison. The similarity bank forgot (F = 0.222, S = 0.667) when a later block's rules were retrieved for lexically identical earlier tasks; Sol's F = 0.000 and S = 1.000 hold by construction, because its routing never mapped a later task to an earlier cartridge, not because retention was measured. Sol tied the similarity bank on A_final (0.833 each). The run used 123 live calls of a 140-call ceiling. **Negative result:** two Referee-approved rules quoted "1.015 -> 101" style hidden-case values; the memory carried verifier values. This motivated the deterministic Mars leakage check.

### 3.2 Phase 4B: held-out scoring and a fragmenting router

*Claim strength: measured, 2 complete seeds of 3 (the third stopped at its call ceiling and is excluded).* With held-out cases and blind routing, Sol reached A_heldout = 0.812 ± 0.177, within one standard deviation of the similarity bank (Table phase4b); no ranking is claimed. **Negative result:** the conservative router isolated instead of consolidating, with fragmentation 8.50 ± 0.71 of 16 training routes per seed; Phase 5 later quotes 12 and 13 cartridges for 4 families (3.0 and 3.25 cartridges per family). Sol's held-out score therefore largely reflects small cartridges learned from few tasks, not cross-task transfer. Own-block evaluations also replayed a cached reply chosen on diagnostics at different rates per condition (30/32 for Sol, 15/32 for the similarity bank), which weakens the A_heldout comparison further. **Negative result (infrastructure):** 13 structured-output calls of the global evolver failed; Phase 5 traced the cause to a `maxLength` bound in the JSON schema that made the CLI retry until its turn limit, a baseline handicap rather than a learning outcome.

### 3.3 Phase 5: an external SQL / API stream, a consolidating router and a vetoing local reviewer

*Claim strength: measured, 3 seeds, all evaluation draws fresh (420 evaluation draws, all 420 fresh); no ranking is claimed as significant.* On a stream modelled on BIRD-style SQL drift and BFCL-style stateful tool calling (synthetic house conventions; no BIRD or BFCL data), both baselines forgot: global_prompt_evolver: F = 0.583 ± 0.402, S = 0.417 ± 0.441; similarity_memory_bank: F = 0.292 ± 0.260, S = 0.611 ± 0.347. On this different stream, with a different cue lexicon and router mode (so not a controlled comparison with Phase 4B), the consolidating router reached consolidation ratio 1.111 ± 0.192 cartridges per true family and routing accuracy 0.944 ± 0.048. **Negative result:** with the 3-voice veto Chorus, the local `qwen3.5:9b` Voice C approved 0 of 15 SQL candidates, while Voice B approved 13 of the same 15; no SQL rule was ever learned, and sol_phase5_chorus reached A_heldout = 0.167 ± 0.000, the lowest of the learning conditions. A deterministic forensic pass over the verbatim rationales (Phase 5B document) found that 6 of 15 cite diagnostic values the rule does not contain, 4 of 15 quote the candidate rule's own text as the leaked example, 2 quote only task-statement vocabulary, 2 treat the correction itself as leakage, and 1 returned no usable verdict. *Inference:* Voice C had been shown the failing cases, and its vetoes track that prompt contamination; this is a hypothesis consistent with the categories, not a controlled finding.

### 3.4 Phase 5B: an exploratory ablation without Voice C

*Claim strength: exploratory, cross-run, 3 unpaired seeds per arm, designed after the vetoes were seen.* Removing Voice C (`sol_phase5_mars_opus`) gave A_heldout = 0.472 ± 0.210, F = 0.000 ± 0.125, S = 0.972 ± 0.048. The task streams were identical, but every live draw differs between the two runs, so this is not a paired comparison and its effect size is not established.

### 3.5 Phase 6: hierarchical Meta-Cartridges and a calibrated, blind advisory Voice C

*Claim strength, Part A: deterministic and offline (hand-written lexicon over the fixture's own key phrases, author-assigned clusters, byte-based token estimates).* With 60 Skill Cartridges in 6 Meta-Cartridges and a 4096-token routing window with 256 reserved output tokens, a flat mount of 5347.6 tokens (free headroom -0.368) never fits, while a hierarchical mount of 1412.1 tokens (free headroom 0.593) always does: 0/120 flat mounts and 120/120 hierarchical mounts fit the Ma guard, a flat-mount free headroom of -36.8% against 59.3%. This shows that the hierarchy routes into author-assigned clusters within budget; it does not show that cue matching generalises to free prose. *Claim strength, Part B: single-seed live calibration check (n = 1).* With Voice C blind advisory, Sol reached A_heldout = 0.500 on one seed; 0 of 3 audited Voice C prompts carried a diagnostic literal; Voice C approved 2 of 2 SQL reviews (its verdict is advisory) and Voice C raised friction on 2 of 3 reviews; the run recorded 3 promotions with 0 Voice B dissents. Part B ran before a later Mana fix; a replay of its ledger under the fixed code found no difference in tier or SLOWDOWN. Mana peaked at Tier 1 and ended at Tier 0, so the friction brake's clamp above Tier 0 was exercised only by unit tests.

### 3.6 Phase 7: a live two-cycle Living Workshop run

*Claim strength: deterministic checks on one live run of two cycles (n = 1); no control run without the cycle-1 rule was made.* The run drove the real CLI (`python -m sol.workshop`) in a fresh workspace with a `claude -p` Sonnet worker, a hardened Opus Voice B and a blind advisory local `qwen3.5:9b` Voice C, and used 6 live calls of a 15-call ceiling as counted by the harness (a Voice B adapter retry inside the debrief would not be visible to that counter). The human approval of the first Orientation Card was the `--human-confirm` flag passed by the harness on the owner's standing instruction: the run demonstrates the gate's mechanics, not a human judgement of the card.

**Cycle 1** asked the worker to implement Sol's canonical JSON bytes, with the house conventions named only by category; executed checks ran the worker's code in a separate process and compared it with Sol's own implementation, which the worker never saw. The first cycle-1 attempt passed 10/10 checks, and the cycle ended after 1 attempt(s). Because no worker attempt failed, the harness fell back to its designed probe: it ran the same checks on a deliberately naive solution and handed that real check report to the debrief as the session's failure transcript, labelled as a probe inside the archived blob. The cold-archive path was therefore exercised on a realistic transcript, but not on a worker's own failure (probe transcript used: True). The debrief left 1 raw failure transcript(s) cold-archived, promoted 3 distilled rule(s) after Mars, Voice B (approve: True) and Voice C (advisory status: clear), built the parent Meta-Cartridge (meta.w01:built; the workspace was fresh, so the refresh path required by the brief ran only in unit tests), and staged an orientation proposal that stayed pending_human_approval. Booting with that pending proposal was refused with exit code 6, approving it without `--human-confirm` was refused with exit code 6, and the live Orientation Card was unchanged (True).

**Cycle 2** asked for Neptune's ledger event hash and booted fresh. The cycle-2 boot mounted 3 verified rule(s) (all cycle-1 rules mounted: True); the selected Meta-Cartridge's checksum equalled the one the debrief wrote (True), re-verified under the Present-State Lock; and the packet left free headroom 0.6527 of a 48000-token window. Against the 937 bytes of cycle-1 raw transcript, the cycle-2 packet (prompt and JSON) had 0 shared 48-character windows, 0 transcript lines of 16 or more characters, and a longest common substring of 12 characters. Because the probe transcript reached no distiller, reviewer or candidate rule in this run, this result only shows that boot does not copy cold-archive content into a packet; isolation of a transcript that did reach the distiller or a rule is covered by unit tests, not by this run. The first cycle-2 attempt passed 7/7 checks; this is one draw and does not show that the mounted rule caused the result. Booted again for a local model, the same task left free headroom 0.7932 of a 8192-token window, and one `qwen3.5:9b` answer to that packet passed only 5/7 checks (a portability check of the packet format, not a model comparison; the packet fitted the local window, the answer did not solve the task). Earned Mana ended at Tier 0.

### 3.7 Summary tables

The tables below are generated from the evidence documents by `docs/paper/reproduce_tables.py`.

<!-- BEGIN GENERATED TABLES (docs/paper/reproduce_tables.py; do not edit by hand) -->

**Table (phase4).** Phase 4 (one live seed, in-sample, 12 tasks; Sol alone also mounted scars of refused rules, and live calls are confounded by a shared prompt cache, so they are not a cost comparison; docs/sol/phase4-evidence.md §3).

| Condition | P | F | S | A_final | live calls |
| :--- | ---: | ---: | ---: | ---: | ---: |
| frozen_seed | 0.000 | 0.000 | 1.000 | 0.000 | 12 |
| global_prompt_evolver | 0.417 | 0.000 | 1.000 | 0.417 | 36 |
| similarity_memory_bank | 1.000 | 0.222 | 0.667 | 0.833 | 42 |
| sol_evolution_loop | 0.833 | 0.000 | 1.000 | 0.833 | 33 |

**Table (phase4b).** Phase 4B held-out (mean ± sample SD over complete seeds [0, 1]; docs/sol/phase4b-evidence.md §3).

| Condition | A_heldout | F | S |
| :--- | ---: | ---: | ---: |
| global_prompt_evolver | 0.406 ± 0.133 | 0.375 ± 0.412 | 0.688 ± 0.265 |
| similarity_memory_bank | 0.750 ± 0.088 | 0.167 ± 0.118 | 0.750 ± 0.177 |
| sol_evolution_loop_blind | 0.812 ± 0.177 | 0.000 ± 0.000 | 1.000 ± 0.000 |

**Table (phase5).** Phase 5 external SQL/API stream, 3 seeds, and the Phase 5B cross-run exploratory ablation (docs/sol/phase5-evidence.md; docs/sol/phase5b-ablation-evidence.md).

| Condition | A_heldout | P | F | S |
| :--- | ---: | ---: | ---: | ---: |
| frozen_seed | 0.000 ± 0.000 | 0.000 ± 0.000 | 0.000 ± 0.000 | 1.000 ± 0.000 |
| global_prompt_evolver | 0.333 ± 0.144 | 0.722 ± 0.255 | 0.583 ± 0.402 | 0.417 ± 0.441 |
| similarity_memory_bank | 0.389 ± 0.127 | 0.583 ± 0.144 | 0.292 ± 0.260 | 0.611 ± 0.347 |
| sol_phase5_chorus | 0.167 ± 0.000 | 0.167 ± 0.000 | 0.000 ± 0.000 | 1.000 ± 0.000 |
| sol_phase5_mars_opus (5B, separate run) | 0.472 ± 0.210 | 0.472 ± 0.255 | 0.000 ± 0.125 | 0.972 ± 0.048 |

**Table (phase6).** Phase 6 deterministic scaling, 60 skills in 6 Meta-Cartridges, 4096-token routing window (docs/sol/phase6-evidence.md Part A).

| Mode | Mounted tokens (mean) | Free headroom (mean) | Mounts within Ma | Accuracy under Ma guard |
| :--- | ---: | ---: | ---: | ---: |
| Flat (60 signatures) | 5347.6 | -0.368 | 0/120 | 0.000 |
| Hierarchical (meta index + branch) | 1412.1 | 0.593 | 120/120 | 1.000 |

**Table (phase7).** Phase 7 live 2-cycle Living Workshop run (docs/sol/phase7-workshop-evidence.md).

| Property | Value |
| :--- | ---: |
| cycle-1 first attempt (checks) | 10/10 |
| cycle-1 transcripts cold-archived | 1 |
| cycle-1 rules promoted | 3 |
| orientation proposal after debrief | pending_human_approval |
| boot with pending proposal (exit code) | 6 |
| approve without --human-confirm (exit code) | 6 |
| cycle-2 mounted rules / all cycle-1 rules mounted | 3 / True |
| cycle-2 Meta-Cartridge checksum match | True |
| cycle-2 free headroom (window) | 0.6527 (48000) |
| cycle-2 shared 48-char transcript windows | 0 |
| cycle-2 first attempt (checks) | 7/7 |
| qwen target free headroom (window) | 0.7932 (8192) |
| live calls / ceiling | 6 / 15 |

<!-- END GENERATED TABLES -->

## 4 Limitations and threats to validity

- **Small samples.** Phase 4 and Phase 6 Part B are single live seeds; Phases 4B, 5 and 5B have two or three. Standard deviations are wide and no difference in this paper is claimed as statistically significant.
- **Unpaired ablation.** Phase 5B compares two separate live runs with different draws and was designed after the Phase 5 vetoes were known.
- **Structural, not measured, retention.** Sol's zero forgetting in Phases 4 and 4B follows from routing never revisiting a sealed cartridge and from cache replay of byte-identical prompts; it is not retention measured under re-sampling.
- **Hand-written priors.** Every cue lexicon (including the workshop's) was written by the same author as the tasks; Phase 6's clusters are author-assigned.
- **In-sample and visible diagnostics.** Phase 4 scores in-sample; from Phase 4B the diagnostic cases still reach the distiller and Voice B by design, and worker code runs with the user's permissions (not an operating-system sandbox).
- **Token estimates.** All budgets use ceil(bytes/3), not a tokenizer.
- **Synthetic conventions.** The external stream imitates BIRD / BFCL failure modes with synthetic house conventions; no public benchmark data was used, so no comparison with published numbers is possible.
- **Workshop scope.** The Living Workshop was run once, for two cycles, on two related tasks. The worker never failed in that run, so the cold-archive path ran on the harness's naive-probe transcript rather than on a worker's own failure, and the one local-model portability draw failed its checks (5/7). The `--human-confirm` gate is an unauthenticated flag. No multi-week, multi-user or adversarial-session longitudinal study was run.

## 5 Open engineering problems

1. A paired, multi-seed ablation of each Chorus voice on the same draws.
2. A learned or externally written routing lexicon, evaluated on free prose and on cluster discovery rather than author-assigned clusters.
3. Re-running a promoted rule's sentinels inside the workshop debrief (today the debrief trusts the session log's record of which attempt passed).
4. A sandboxed check process and a real tokenizer.
5. A multi-week longitudinal deployment of the workshop with real human orientation decisions.

## Appendix A: Reproducibility

Every table in Section 3 and every number in this paper is reproduced from the committed evidence documents (`docs/sol/phase4-evidence.md`, `phase4b-evidence.md`, `phase5-evidence.md`, `phase5b-ablation-evidence.md`, `phase6-evidence.md`, `phase7-workshop-evidence.md`) by `docs/paper/reproduce_tables.py`. It recomputes the reported means and sample standard deviations of the Phase 4B, 5 and 5B rows from their per-seed values, recomputes headroom ratios from token counts and sums forensic categories against their totals. In this paper and its LaTeX twin it binds every registered headline phrase to the exact source values, and requires every other number to occur somewhere in the evidence documents (a membership test, which cannot catch a drift to another number that also occurs there). The LaTeX file is the deterministic conversion of this Markdown file by `docs/paper/md_to_tex.py`.

Live-run commits recorded in the evidence documents: Phase 4 `59ad1e0` (locked at `a6fbc8f`); Phase 4B `aa6a5ab`; Phase 5 `6931a64`; Phase 5B `a54c932`; Phase 6 Part B `f2c4612` and Parts A and C `0a1349e` (locked at `de9abbb`); Phase 7 `0e2d33b71ad93919f242564d98263634e358f536`. All code is Python 3.12.10 standard library only; live runs used the Claude Code CLI and a local Ollama server.

```text
python -X utf8 -Werror::ResourceWarning -m unittest discover -s tests -t . -p "test_*.py" -v
python -X utf8 docs/paper/reproduce_tables.py --verify
python -X utf8 docs/paper/md_to_tex.py --check
python -X utf8 benchmarks/workshop_dogfood_proof.py --mock --out <scratch-dir> --doc <scratch-dir>/doc.md
python -X utf8 benchmarks/workshop_dogfood_proof.py --live --out <dir> --doc docs/sol/phase7-workshop-evidence.md
```

PDF compilation: no LaTeX engine (`pdflatex`, `xelatex`, `lualatex`, `tectonic`) is installed on the build machine, so the PDF build is UNEXECUTED; the source uses only the standard `article` class and common packages.

## References

- X. Chen, Y. Huang, Y. Xu, Z. Zhao, E. McQuinn, J. Liu, H. Yao. Are Self-Evolving Agents Continual Learners? arXiv:2610.25858, 2026.
- J. Kirkpatrick et al. Overcoming catastrophic forgetting in neural networks. arXiv:1612.00796, 2016.
- D. Lopez-Paz, M. Ranzato. Gradient Episodic Memory for Continual Learning. NeurIPS 2017, arXiv:1706.08840.
- J. Li et al. Can LLM Already Serve as A Database Interface? A BIg Bench for Large-Scale Database Grounded Text-to-SQLs. arXiv:2305.03111, 2023.
- G. Wang et al. Voyager: An Open-Ended Embodied Agent with Large Language Models. arXiv:2305.16291, 2023.
- S. G. Patil, H. Mao, F. Yan, C. C.-J. Ji, V. Suresh, I. Stoica, J. E. Gonzalez. The Berkeley Function Calling Leaderboard (BFCL): From Tool Use to Agentic Evaluation of Large Language Models. ICML 2025, PMLR 267:48371-48392.
