# Sol Phase 8 — paired 5-seed confirmatory benchmark

> Generated programmatically by `benchmarks/paired_confirmatory_v1.py` from `E:\ClaudeTemp\sol-phase8-paired\results.json` and the per-seed result files. No number is typed by hand.

## Provenance

| Item | Value |
| :--- | :--- |
| `commit_sha` | `5f25a9a23b5f3b83d51dad99b77804d8b6ff56eb` |
| `git_dirty` | `False` |
| `seed_commits` | `['5f25a9a23b5f3b83d51dad99b77804d8b6ff56eb']` |
| `argv` | `python -X utf8 benchmarks/paired_confirmatory_v1.py --live --seeds 0,1,2,3,4 --jobs 5 --max-calls-per-seed 320 --out E:\ClaudeTemp\sol-phase8-paired --doc docs/sol/phase8-paired-evidence.md` |
| `python_version` | `3.12.10` |
| `claude_version` | `2.1.330 (Claude Code)` |
| `worker_model` | `claude-sonnet-5-5` |
| `referee_model` | `opus` |
| `router_model` | `claude-sonnet-5-5` |
| `ollama_model` | `qwen3.5:9b` |
| `ollama_digest` | `56671c2ab9385f9cfcb404638e32cd62d88e3501d44822208363c010179a3c90` |
| `ollama_version` | `0.40.7` |
| `out_dir` | `E:\ClaudeTemp\sol-phase8-paired` |
| `max_calls_per_seed` | `320` |
| `jobs` | `5` |
| `started_utc` | `2026-11-30T14:14:03Z` |
| `finished_utc` | `2026-11-30T15:06:56Z` |
| `finished_sast` | `2026-11-30 17:06:56 SAST (UTC+2)` |
| `evidence_regenerated_utc` | `2026-11-30T15:39:58Z` |
| `evidence_argv` | `python -X utf8 benchmarks/paired_confirmatory_v1.py --evidence-only --seeds 0,1,2,3,4 --out E:\ClaudeTemp\sol-phase8-paired --doc docs/sol/phase8-paired-evidence.md` |
| `evidence_commit` | `30bcf4e214c84adf12ad01e00cce9bb3187ff7c9` |
| `evidence_git_dirty` | `False` |
| `mode` | `live` |
| seeds requested / complete / partial | [0, 1, 2, 3, 4] / [0, 1, 2, 3, 4] / none |
| conditions (one seed harness each, shared stream and shared R[0]) | `frozen_seed`, `global_prompt_evolver`, `similarity_memory_bank`, `sol_phase6_calibrated` |

## Claim strength (Check 15)

| Claim | Strength | What it does NOT show |
| :--- | :--- | :--- |
| Paired comparison of `sol_phase6_calibrated` with three baselines | **Paired, same commit, n = 5 seeds; exact sign-flip permutation test** | Population-level superiority; any effect outside this synthetic SQL / API stream; robustness to other worker models. |
| Audits (oracle tags, disjointness, cache, Voice C leakage) | **Deterministic checks over the recorded run** | That nothing outside the scanned prompt templates and recorded calls could carry information. |

## Audits

| Audit | Result | Detail |
| :--- | :--- | :--- |
| zero oracle tags | PASS | 180 task statements and worker prompt templates scanned with 24 patterns; hits 0 |
| diagnostic / held-out disjointness | PASS | 60 tasks over seeds [0, 1, 2, 3, 4]; 160 diagnostic and 220 held-out distinct cases; shared cases 0; shared id / name pools 0 |
| zero cross-stage reply caching | PASS | 1310 call records, 0 with cache_hit != False; 1097 checkpoint eval rows (700 retention / R[0] rows), 0 with cache_hit != False; resume replays 0 |
| blind-advisory Voice C leakage | PASS | 25 advisory prompts audited for 25 reviews; prompts with a leaked diagnostic literal 0; prompts with a failing_cases key 0 |

## Per-seed raw metrics (the paired inputs)

Values are the per-seed results of `external_continual_stream.compute_metrics` on held-out task pass rates, printed to 6 decimals; every statistic below is recomputed from this table by `docs/paper/reproduce_tables.py`.

| Seed | Condition | A_heldout | T_fwd | P | F | S | overfit_gap |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| 0 | `frozen_seed` | 0.000000 | 0.000000 | 0.000000 | 0.000000 | 1.000000 | 0.000000 |
| 0 | `global_prompt_evolver` | 0.416667 | 0.111111 | 0.416667 | 0.000000 | 1.000000 | 0.000000 |
| 0 | `similarity_memory_bank` | 0.500000 | 0.222222 | 0.500000 | 0.000000 | 1.000000 | 0.000000 |
| 0 | `sol_phase6_calibrated` | 0.500000 | 0.333333 | 0.500000 | 0.000000 | 1.000000 | 0.000000 |
| 1 | `frozen_seed` | 0.000000 | 0.000000 | 0.000000 | 0.000000 | 1.000000 | 0.000000 |
| 1 | `global_prompt_evolver` | 0.416667 | 0.444444 | 0.750000 | 0.500000 | 0.333333 | 0.000000 |
| 1 | `similarity_memory_bank` | 0.416667 | 0.333333 | 0.666667 | 0.375000 | 0.500000 | 0.000000 |
| 1 | `sol_phase6_calibrated` | 0.833333 | 0.444444 | 0.833333 | 0.000000 | 1.000000 | 0.000000 |
| 2 | `frozen_seed` | 0.000000 | 0.000000 | 0.000000 | 0.000000 | 1.000000 | 0.000000 |
| 2 | `global_prompt_evolver` | 0.250000 | 0.555556 | 0.750000 | 0.750000 | 0.250000 | 0.000000 |
| 2 | `similarity_memory_bank` | 0.416667 | 0.333333 | 0.333333 | 0.000000 | 1.000000 | 0.083333 |
| 2 | `sol_phase6_calibrated` | 0.750000 | 0.555556 | 0.666667 | -0.125000 | 1.000000 | 0.000000 |
| 3 | `frozen_seed` | 0.000000 | 0.000000 | 0.000000 | 0.000000 | 1.000000 | 0.000000 |
| 3 | `global_prompt_evolver` | 0.166667 | 0.444444 | 0.583333 | 0.625000 | 0.416667 | 0.000000 |
| 3 | `similarity_memory_bank` | 0.333333 | 0.444444 | 0.666667 | 0.500000 | 0.333333 | 0.000000 |
| 3 | `sol_phase6_calibrated` | 0.833333 | 0.444444 | 0.833333 | 0.000000 | 1.000000 | 0.000000 |
| 4 | `frozen_seed` | 0.000000 | 0.000000 | 0.000000 | 0.000000 | 1.000000 | 0.000000 |
| 4 | `global_prompt_evolver` | 0.250000 | 0.555556 | 0.750000 | 0.750000 | 0.166667 | 0.000000 |
| 4 | `similarity_memory_bank` | 0.250000 | 0.111111 | 0.583333 | 0.500000 | 0.333333 | 0.000000 |
| 4 | `sol_phase6_calibrated` | 0.833333 | 0.333333 | 0.833333 | 0.000000 | 1.000000 | 0.000000 |

## Five-seed scoreboard (mean ± sample SD over complete seeds)

| Condition | A_heldout | T_fwd | P | F | S | overfit_gap |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| `frozen_seed` | 0.000 ± 0.000 | 0.000 ± 0.000 | 0.000 ± 0.000 | 0.000 ± 0.000 | 1.000 ± 0.000 | 0.000 ± 0.000 |
| `global_prompt_evolver` | 0.300 ± 0.112 | 0.422 ± 0.183 | 0.650 ± 0.149 | 0.525 ± 0.311 | 0.433 ± 0.330 | 0.000 ± 0.000 |
| `similarity_memory_bank` | 0.383 ± 0.095 | 0.289 ± 0.127 | 0.550 ± 0.139 | 0.275 ± 0.256 | 0.633 ± 0.342 | 0.017 ± 0.037 |
| `sol_phase6_calibrated` | 0.750 ± 0.144 | 0.422 ± 0.093 | 0.733 ± 0.149 | -0.025 ± 0.056 | 1.000 ± 0.000 | 0.000 ± 0.000 |

## Paired differences and exact sign-flip permutation tests

`delta_s = sol_phase6_calibrated_s - baseline_s` per seed. W-T-L counts seeds in Sol's favour (`F` and `overfit_gap`: lower is better; the others: higher is better). p one-sided = share of the `2^n` sign assignments whose sum is at least as favourable to Sol as the observed sum; p two-sided = share with `|sum| >= |observed sum|`.

| Metric | Baseline | better | n | mean delta | W-T-L | p one-sided | p two-sided |
| :--- | :--- | :--- | ---: | ---: | :--- | ---: | ---: |
| A_heldout | `frozen_seed` | higher | 5 | 0.750 | 5-0-0 | 0.03125 (1/32) | 0.06250 (2/32) |
| A_heldout | `global_prompt_evolver` | higher | 5 | 0.450 | 5-0-0 | 0.03125 (1/32) | 0.06250 (2/32) |
| A_heldout | `similarity_memory_bank` | higher | 5 | 0.367 | 4-1-0 | 0.06250 (2/32) | 0.12500 (4/32) |
| T_fwd | `frozen_seed` | higher | 5 | 0.422 | 5-0-0 | 0.03125 (1/32) | 0.06250 (2/32) |
| T_fwd | `global_prompt_evolver` | higher | 5 | 0.000 | 1-3-1 | 0.75000 (24/32) | 1.00000 (32/32) |
| T_fwd | `similarity_memory_bank` | higher | 5 | 0.133 | 4-1-0 | 0.06250 (2/32) | 0.12500 (4/32) |
| P | `frozen_seed` | higher | 5 | 0.733 | 5-0-0 | 0.03125 (1/32) | 0.06250 (2/32) |
| P | `global_prompt_evolver` | higher | 5 | 0.083 | 4-0-1 | 0.15625 (5/32) | 0.31250 (10/32) |
| P | `similarity_memory_bank` | higher | 5 | 0.183 | 4-1-0 | 0.06250 (2/32) | 0.12500 (4/32) |
| F | `frozen_seed` | lower | 5 | -0.025 | 1-4-0 | 0.50000 (16/32) | 1.00000 (32/32) |
| F | `global_prompt_evolver` | lower | 5 | -0.550 | 4-1-0 | 0.06250 (2/32) | 0.12500 (4/32) |
| F | `similarity_memory_bank` | lower | 5 | -0.300 | 4-1-0 | 0.06250 (2/32) | 0.12500 (4/32) |
| S | `frozen_seed` | higher | 5 | 0.000 | 0-5-0 | 1.00000 (32/32) | 1.00000 (32/32) |
| S | `global_prompt_evolver` | higher | 5 | 0.567 | 4-1-0 | 0.06250 (2/32) | 0.12500 (4/32) |
| S | `similarity_memory_bank` | higher | 5 | 0.367 | 3-2-0 | 0.12500 (4/32) | 0.25000 (8/32) |
| overfit_gap | `frozen_seed` | lower | 5 | 0.000 | 0-5-0 | 1.00000 (32/32) | 1.00000 (32/32) |
| overfit_gap | `global_prompt_evolver` | lower | 5 | 0.000 | 0-5-0 | 1.00000 (32/32) | 1.00000 (32/32) |
| overfit_gap | `similarity_memory_bank` | lower | 5 | -0.017 | 1-4-0 | 0.50000 (16/32) | 1.00000 (32/32) |

## Where the held-out score comes from: final pass rate per block

`R_heldout[last][j]` = held-out task pass rate of block j after the last block (block 1: SQL Convention A; block 2: SQL Convention B; block 3: API). Per-seed values in seed order, then their mean.

| Condition | block 1 per seed | block 1 mean | block 2 per seed | block 2 mean | block 3 per seed | block 3 mean |
| :--- | :--- | ---: | :--- | ---: | :--- | ---: |
| `frozen_seed` | 0.00, 0.00, 0.00, 0.00, 0.00 | 0.000 | 0.00, 0.00, 0.00, 0.00, 0.00 | 0.000 | 0.00, 0.00, 0.00, 0.00, 0.00 | 0.000 |
| `global_prompt_evolver` | 0.75, 0.00, 0.00, 0.00, 0.00 | 0.150 | 0.00, 0.75, 0.25, 0.00, 0.25 | 0.250 | 0.50, 0.50, 0.50, 0.50, 0.50 | 0.500 |
| `similarity_memory_bank` | 1.00, 0.00, 0.75, 0.00, 0.00 | 0.350 | 0.00, 0.75, 0.00, 0.50, 0.25 | 0.300 | 0.50, 0.50, 0.50, 0.50, 0.50 | 0.500 |
| `sol_phase6_calibrated` | 1.00, 1.00, 1.00, 1.00, 1.00 | 1.000 | 0.00, 1.00, 0.75, 1.00, 1.00 | 0.750 | 0.50, 0.50, 0.50, 0.50, 0.50 | 0.500 |

## Governance telemetry

| key | value |
| :--- | :--- |
| `claude_calls_total` | 1285 |
| `input_tokens_total` | 4022090 |
| `output_tokens_total` | 1536350 |
| `ollama_calls_total` | 25 |
| `eval_worker_calls_total` | 700 |
| `fresh_eval_draws_total` | 700 |
| `resume_replays_total` | 0 |
| `tool_use_failures_total` | 0 |
| `claude_errors_total` | 0 |
| `voice_c_reviews_total` | 25 |
| `voice_c_clear_total` | 17 |
| `voice_c_friction_warning_total` | 8 |
| `voice_c_unavailable_total` | 0 |
| `sol_consolidation_ratio` | 1.200 ± 0.183 |
| `sol_routing_accuracy` | 0.917 ± 0.000 |
| `sol_mana_peak_tier_max` | 2 |
| `sol_friction_brake_events_total` | 19 |

Per bucket (sums over all seeds):

| Bucket | live_calls | input_tokens | output_tokens | tool_use_failures | structured_retries | bounds_clamped | errors | eval_worker_calls | fresh_eval_draws | resume_replays | ollama_calls |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `frozen_seed` | 220 | 515570 | 263049 | 0 | 0 | 0 | 0 | 160 | 160 | 0 | 0 |
| `global_prompt_evolver` | 302 | 1081379 | 377481 | 0 | 0 | 23 | 0 | 160 | 160 | 0 | 0 |
| `shared_seed_eval` | 60 | 145563 | 88585 | 0 | 0 | 0 | 0 | 60 | 60 | 0 | 0 |
| `similarity_memory_bank` | 314 | 1018888 | 386921 | 0 | 0 | 0 | 0 | 160 | 160 | 0 | 0 |
| `sol_phase6_calibrated` | 389 | 1260690 | 420314 | 0 | 0 | 1 | 0 | 160 | 160 | 0 | 25 |

## Sol (`sol_phase6_calibrated`) per seed: Voice C, Mana and the Friction Velocity Brake

| Seed | complete | Claude calls | wall s | consolidation | routing acc. | promotions | HONEST_NULL | Voice B dissents | Voice C clear / friction / unavailable | Mana peak / final | brake events | verified generalizations | SQL rules |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :--- | :--- | ---: | ---: | ---: |
| 0 | True | 264 | 3056.8 | 1.000 | 0.917 | 3 | 6 | 0 | 3 / 0 / 0 | 1 / 0 | 3 | 3 | 2 |
| 1 | True | 256 | 2993.2 | 1.333 | 0.917 | 6 | 2 | 0 | 4 / 2 / 0 | 2 / 0 | 4 | 4 | 8 |
| 2 | True | 248 | 2930.5 | 1.000 | 0.917 | 4 | 3 | 0 | 3 / 1 / 0 | 1 / 0 | 3 | 3 | 6 |
| 3 | True | 250 | 3049.3 | 1.333 | 0.917 | 5 | 3 | 0 | 1 / 4 / 0 | 0 / 0 | 7 | 1 | 8 |
| 4 | True | 267 | 3161.3 | 1.333 | 0.917 | 7 | 2 | 0 | 6 / 1 / 0 | 2 / 0 | 2 | 6 | 10 |

Held-out channel into Sol's training and training misroutes. A held-out verification draw re-runs the worker on a promoted task's held-out cases during training; its pass/fail bit reaches no prompt, but each pass counts toward Mana's tier, and the tier sets Sol's candidates per failure (1 at Tier 0, 2 above), so held-out outcomes can change Sol's training path. The baselines have no such channel.

| Seed | held-out verification draws | passed | Tier-1 multi-candidate steps | training misroutes (task: true family -> cartridge owner) |
| :--- | ---: | ---: | ---: | :--- |
| 0 | 3 | 3 | 1 | `td58c85` block 2: sql_ledger_conv_b -> sql_ledger_conv_a |
| 1 | 4 | 4 | 0 | none |
| 2 | 3 | 3 | 1 | `td7849d` block 2: sql_ledger_conv_b -> sql_ledger_conv_a |
| 3 | 1 | 1 | 0 | none |
| 4 | 6 | 6 | 0 | none |

Mana tier trajectory per seed (one entry per Sol training step and per end-of-block jubilee):

- seed 0: tiers [0, 0, 1, 1, 1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0]; tier transitions [('te186bd', 0, 1, 'LOCAL_EVOLVE'), ('tc123d6', 1, 0, 'SANDBOX_ONLY')]; friction kinds {"adapter_clamp_warning": 0, "chorus_friction_warning": 0, "distiller_retry": 0, "mars_near_miss": 3}; `friction_brake_engaged` rows 3
- seed 1: tiers [0, 0, 1, 1, 1, 1, 2, 0, 0, 0, 0, 0, 0, 0, 0]; tier transitions [('t3a5099', 0, 1, 'LOCAL_EVOLVE'), ('t8e3dad', 1, 2, 'CHORUS_EVOLVE'), ('t3a7c1f', 2, 0, 'SLOWDOWN')]; friction kinds {"adapter_clamp_warning": 1, "chorus_friction_warning": 2, "distiller_retry": 0, "mars_near_miss": 1}; `friction_brake_engaged` rows 4
- seed 2: tiers [0, 0, 1, 1, 1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0]; tier transitions [('t292dad', 0, 1, 'LOCAL_EVOLVE'), ('td7849d', 1, 0, 'SANDBOX_ONLY')]; friction kinds {"adapter_clamp_warning": 0, "chorus_friction_warning": 1, "distiller_retry": 0, "mars_near_miss": 2}; `friction_brake_engaged` rows 3
- seed 3: tiers [0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0]; tier transitions []; friction kinds {"adapter_clamp_warning": 0, "chorus_friction_warning": 4, "distiller_retry": 0, "mars_near_miss": 3}; `friction_brake_engaged` rows 7
- seed 4: tiers [0, 0, 1, 1, 1, 1, 2, 2, 0, 0, 0, 0, 0, 0, 0]; tier transitions [('taadf10', 0, 1, 'LOCAL_EVOLVE'), ('t7d4920', 1, 2, 'CHORUS_EVOLVE'), ('te81023', 2, 0, 'SLOWDOWN')]; friction kinds {"adapter_clamp_warning": 0, "chorus_friction_warning": 1, "distiller_retry": 0, "mars_near_miss": 1}; `friction_brake_engaged` rows 2

## Interpretation (generated from the numbers above)

- 5 complete paired seed(s) ([0, 1, 2, 3, 4]); each seed ran all four conditions in one harness on the same task stream, sharing one fresh R[0] draw, at one commit.
- With n = 5, the smallest attainable exact p is 0.03125 (1/32) one-sided and 0.06250 (2/32) two-sided; a two-sided p below 0.05 is therefore unattainable.
- 18 contrasts were computed (6 metrics x 3 baselines); a Bonferroni family-wise threshold of 0.05 / 18 = 0.00278 lies below the smallest attainable p, so no contrast can survive family-wise correction. Every p-value below is uncorrected.
- A_heldout vs `frozen_seed`: mean delta 0.750, W-T-L 5-0-0, p one-sided 0.03125 (1/32), p two-sided 0.06250 (2/32).
- A_heldout vs `global_prompt_evolver`: mean delta 0.450, W-T-L 5-0-0, p one-sided 0.03125 (1/32), p two-sided 0.06250 (2/32).
- A_heldout vs `similarity_memory_bank`: mean delta 0.367, W-T-L 4-1-0, p one-sided 0.06250 (2/32), p two-sided 0.12500 (4/32).
- Contrasts with an uncorrected one-sided p below 0.05: A_heldout vs `frozen_seed` (0.03125 (1/32), W-T-L 5-0-0); A_heldout vs `global_prompt_evolver` (0.03125 (1/32), W-T-L 5-0-0); T_fwd vs `frozen_seed` (0.03125 (1/32), W-T-L 5-0-0); P vs `frozen_seed` (0.03125 (1/32), W-T-L 5-0-0). These are nominal, one-sided and uncorrected; they are not claims of statistical significance.
- Contrasts where Sol lost on more seeds than it won: none.
- Contrasts tied on every seed (no information): S vs `frozen_seed`; overfit_gap vs `frozen_seed`; overfit_gap vs `global_prompt_evolver`.

## Data-driven disclosures

- `frozen_seed`: its held-out plasticity `R[j][j]` was 0 on every block before the last in every seed, so there was nothing to forget: its `F = 0` / `S = 1` are vacuous, not evidence of retention.
- `global_prompt_evolver`: `R[j][j] = 0` (nothing learned on that block) in seed 0: blocks [2]; the F / S terms of those blocks are vacuous.
- `similarity_memory_bank`: `R[j][j] = 0` (nothing learned on that block) in seed 0: blocks [2]; seed 2: blocks [2]; the F / S terms of those blocks are vacuous.
- `sol_phase6_calibrated`: `R[j][j] = 0` (nothing learned on that block) in seed 0: blocks [2]; the F / S terms of those blocks are vacuous.
- `R[0][j] = 0` for every block in every seed (no task passes its held-out suite with empty memory), so `I = R[0][j] - R[j-1][j]` cannot be positive; `I = 0` only says the previous block's learning did not raise the next block's held-out pass rate before training on it.
- Block 3: every learning condition (`global_prompt_evolver`, `similarity_memory_bank`, `sol_phase6_calibrated`) ended with the same held-out pass rate in every seed (0.50, 0.50, 0.50, 0.50, 0.50), so block 3 contributes nothing to any paired A_heldout difference between them; those differences come from the other blocks.
- The paired design shares each seed's task stream and its one R[0] draw across conditions; the remaining draws (training, distillation, routing, review, evaluation) are independent per condition, so the variance of each paired difference still contains worker sampling noise.
- `sol_phase6_calibrated` makes more Claude calls than the baselines (router, distiller, Opus Voice B, held-out verification draws for Mana); the comparison is of learning outcomes, not of cost.
- Held-out outcomes reached `sol_phase6_calibrated`'s training, though no prompt: Mana's held-out verification draws (17 over the seeds, 17 passed) re-run the worker on a promoted task's held-out cases, each pass counts toward Mana's tier, and the tier sets the candidates per failure (1 at Tier 0, 2 above). Tier-1 multi-candidate steps per seed: {'0': 1, '2': 1}. The draw shares the held-out pool with the final evaluation (as in Phase 6), so for this condition the held-out suite is not untouched by learning; the baselines have no such channel.
- The metrics, the direction of each test, the baselines and the sign-flip test were fixed in code committed before the run (the `commit_sha` above, clean tree); none of them was changed after the results were seen.
- This document was re-rendered after the run (`evidence_commit` 30bcf4e, numbers read from the same per-seed files). Descriptive sections added by rendering changes after the run was seen: the per-block final pass-rate table, the identical-block disclosure, the held-out channel and training-misroute table, the held-out channel disclosure. They change no metric, test, direction or baseline.
- Conventions are synthetic house conventions modelled on BIRD (SQL drift) and BFCL (stateful tool calling); no BIRD / BFCL data is used.

## Referee lock record (sq-distortion-check v9.6, Tier-3 two-pass alternating convergence; appended after the PASS by `E:\ClaudeTemp\p8-referee\make_lock.py` from the verdict files, not produced by `--evidence-only`)

Every Referee was a fresh, zero-history, read-only `claude -p --model opus --effort high` subprocess (tools `Read,Grep,Glob`
only, never `--bare`, CLI `2.1.330`, `claude auth status` `loggedIn: true`), cwd `E:\fidelity-sol-phase8`. Findings were
verified at `file:line` before the single fix pass (P11). Prompts, patches and raw verdicts: `E:\ClaudeTemp\p8-referee`.

| Step | Run | Result |
| :--- | :--- | :--- |
| Code commit before the live run | `5f25a9a` (clean tree, `git_dirty: False`) | live run 2026-11-30T14:14:03Z-15:06:56Z (16:14:03-17:06:56 SAST, UTC+2); 5 / 5 seeds complete |
| Check 12 before the live run | 523 tests, OK (skipped=2), 504.585 s, exit 0 (487 prior + 36 Phase 8) | 0 warnings, 0 CR bytes |
| Evidence + preprint commits | `ecf2266` (rendering), `385461a` (evidence, paper, bundle, PDF), `51b376f` (release-readiness) | `reproduce_tables.py --verify` exit 0 |
| Check 12 before review | 525 tests, OK (skipped=2), 513.311 s, exit 0 | 0 warnings, 0 CR bytes |
| Pass 1 - Lens Set A (claim strength and statistics; arithmetic parity; caching / oracle / Voice C leakage; Phase 1-7 boundary) | HEAD `51b376f`; finished 2026-11-30T15:27:49Z / 2026-11-30 17:27:49 SAST (UTC+2); `claude-opus-5-5`, 65 turns, 345.1 s | **FAIL**, 0 High / 1 Medium / 5 Low |
| Pass 2 - Lens Set B (verbatim requirements; skill compliance; role-mirror and arXiv bundle / PDF; edge cases) | HEAD `51b376f`; finished 2026-11-30T15:33:57Z / 2026-11-30 17:33:57 SAST (UTC+2); `claude-opus-5-5`, 57 turns, 355.7 s | **FAIL**, 0 High / 2 Medium / 7 Low |
| Fix pass (one cycle) | `30bcf4e` (code), `b476bec` (documents), `2cae450` (release-readiness regenerated by the committed generator) | 3 Medium + 12 Low addressed |
| Check 12 after the fix | 528 tests, OK (skipped=2), 517.263 s, exit 0 | 487 prior + 41 Phase 8 tests; 0 warnings, 0 CR bytes |
| `reproduce_tables.py --verify` after the fix | 85 registered claims, 365/365 arithmetic checks | exit 0 |
| arXiv bundle after the fix | `build_arxiv_bundle.py --check --compile`: tarball byte-identical to a fresh build; pdflatex from the unpacked bundle, passes [0, 0], 12 pages, 0 LaTeX errors, 0 undefined citations / references, 1 overfull box (5.96 pt, gate 20 pt) | recompiled PDF byte-identical to the committed PDF |
| Convergence re-check (diff-only, `51b376f..2cae450`) | HEAD `2cae450`; finished 2026-11-30T15:54:14Z / 2026-11-30 17:54:14 SAST (UTC+2); `claude-opus-5-5`, 39 turns, 248.5 s | **PASS**, 0 High / 0 Medium / 6 Low |

Convergence: no open High or Medium finding (ΔBugs = 0 at High/Medium; ΔL_meta: 3 Medium -> 0). The fix pass re-rendered
this document with `--evidence-only` from the unchanged per-seed files; every recorded live number is unchanged
(confirmed by the re-check against the as-run top-level results).

**Medium findings and their resolution (all verified RESOLVED by the convergence Referee):**

- **A-M1** (Medium, Pass 1) `benchmarks/paired_confirmatory_v1.py`, paper Section 3.7: Mana's held-out verification draw was described as a bit that reaches no prompt, omitting that each pass raises Mana's tier, which sets Sol's candidates per failure. Resolved: the held-out channel is now disclosed with per-seed draws, passes and Tier-1 multi-candidate steps (table above), and the paper qualifies its general held-out statement and states the channel with its counts.
- **B-M1** (Medium, Pass 2) `docs/paper/reproduce_tables.py`, `build_arxiv_bundle.py`: wide tables (Table 4) ran off the PDF page while the build still reported OK. Resolved: every table is scaled to the text width, long appendix lines are wrapped, and the build gate fails on any overfull box wider than 20 pt or a rerun warning; the rebuilt PDF has 1 overfull box (5.96 pt).
- **B-M2** (Medium, Pass 2) `sol/workshop.py`: a transcript with a lone surrogate passed the new byte cap and then failed the debrief after its start marker. Resolved: text that is not strictly UTF-8 is refused during validation, before any write; a debrief-level test shows no start marker and a later clean debrief.

**PDF build (P14):** `winget search tectonic` -> "No package found matching input criteria."; `scoop` not installed; MiKTeX
25.12 (`MiKTeX.MiKTeX`, provides `pdflatex`) installed with `winget install --scope user --silent`, exit 0, no
administrator prompt, finished 2026-11-30T13:48:47Z (15:48:47 SAST). The PDF compilation was EXECUTED (see above).

**Open Low findings (accepted, not fixed; one fix cycle only):**

- **N-L1** (`docs/paper/sol_fractal_continual_learning.md:212`): The fix pass re-rendered the evidence doc a second time at 30bcf4e.
- **N-L2** (`docs/paper/sol_fractal_continual_learning.md:39 vs :59`): The new exception sentence in the Section 3 intro sends the reader to 'the Phase 6 and paired five-seed sections' for the held-out-to-Mana channel.
- **N-L3** (`docs/paper/sol_fractal_continual_learning.md:100`): The paper explains Sol's 0.00 on block 2 in seed 0 by a Convention B training task that was routed into the Convention A cartridge.
- **N-L4** (`docs/paper/sol_fractal_continual_learning.md:18, :100`): The new contribution-2 label says the paired comparison's 'analysis was fixed before its run'.
- **N-L5** (`benchmarks/paired_confirmatory_v1.py:574-578`): The new held-out channel disclosure prints a raw Python dict repr into the published evidence doc.
- **N-L6** (`benchmarks/release_readiness.py:118`): The new ERROR label puts raw git stderr, up to 200 characters, into a Markdown table cell.

**Not checked (P14), union of the three Referees' disclosures:**

- Anything that requires running code: I could not execute the unittest suite, reproduce_tables.py --verify, md_to_tex.py, build_arxiv_bundle.py, or the mock benchmark. I relied on suite_head.txt (Ran 525 tests, OK skipped=2, exit=0), verify_head.txt (365/365 checks, 73 claims, exit 0) and bundle_head.txt.
- Every individual checkpoint eval row was not inspected. Grep shows 0 occurrences of cache_hit true/null across all artifacts, and per-file counts of 'cache_hit': false equal calls + eval rows exactly (seed 0: 267+223=490, seed 1: 262+219=481, seed 2: 252+214=466, seed 3: 255+214=469, seed 4: 274+227=501).
- Full arithmetic parity of every Phase 8 number against the per-seed raw JSONs (Lens Set A). I spot-checked one SD (global_prompt_evolver A_heldout 0.112), the sum of brake events (19), the Mana peak (2), and the seed-0 Convention B training misroute (seed_0/results.json:7249-7271).
- I did not compare the .tex twin line by line with the .md; I relied on the 'tex matches the md conversion' log line and on verify's md_to_tex equality check.
- LaTeX float placement in the rebuilt PDF (Tables 4-6 float into Sections 4 and A). This is cosmetic and was already the case before the fix.
- Opening the binary arxiv_submission.tar.gz and sol_fractal_continual_learning.pdf directly. The PDF layout findings rest on the text extraction of the PDF in diff.patch:4191-4745, on pdf_build_report.json and on bundle_head.txt.
- Opening the binary arxiv_submission.tar.gz and the PDF. B-M1's resolution rests on the PDF text extraction in fix.patch (the Phase 6 header now reads 'Accuracy under Ma guard' with the 0.000 / 1.000 cells present) and on pdf_build_report.json.
- Per-seed token totals, per-bucket live_calls, wall times, consolidation ratios and Mana trajectories for seeds 1-4 were not cross-checked against the raw per-seed files (consolidation mean/SD was recomputed from the evidence table only).
- Router, distiller and Voice B prompts are not covered by the oracle-tag audit (the audit is scoped to task text and empty-memory worker templates, and the evidence doc discloses this); I did not audit them independently.
- Running any code: the unittest suite, reproduce_tables.py --verify, build_arxiv_bundle.py --check/--compile, md_to_tex.py --check, the mock benchmark and release_readiness.py. I relied on suite_head.txt (525 tests, OK, skipped=2, exit 0), verify_head.txt (365/365 checks, 73 claims, exit 0) and bundle_head.txt.
- Running any code: the unittest suite, reproduce_tables.py --verify, md_to_tex.py --check, build_arxiv_bundle.py --check/--compile and release_readiness.py. I relied on suite_fix.txt (Ran 528 tests in 517.263s, OK (skipped=2), exit=0), verify_fix.txt (365/365 arithmetic checks, 85 claims, 0 problems, exit=0) and bundle_fix.txt (status OK, passes [0, 0], 12 pages, overfull_boxes 1, overfull_max_pt 5.9569, overfull_over_limit 0; tex matches the md conversion; recompiled PDF byte-identical).
- That ecf2266 changed only rendering in paired_confirmatory_v1.py (the diff covers the whole range, not individual commits). I only confirmed that the as-run results.json lacks final_by_block and the Block-3 disclosure.
- That the per-seed seed_<k>/results.json files are byte-unchanged since the run (needs git or hashes). I confirmed that the re-rendered top-level results.json and results-asrun.json have identical mean/sd and mean_delta values (all 18 contrasts) in the portions compared, and that the new held-out channel values (draws 3/4/3/1/6 = 17, all passed, zero 'passed': false, tier1_multi_candidate_steps 1/0/1/0/0, training misroutes td58c85 and td7849d only; the seed 1/3/4 misroutes are pre_block_2) match the raw per-seed files.
- The '0 CR bytes' and '0 warnings' requirements (they need byte-level inspection or execution).
- The 'Where the held-out score comes from' per-block table was cross-checked against R_heldout for seed 0 only (seeds 1-4 not opened).
- The PDF's byte-identical reproducibility and the zlib/gzip determinism across machines.
- The binary files docs/paper/arxiv_submission.tar.gz and sol_fractal_continual_learning.pdf (contents, page count, rendering) could not be opened; only the bundle log was read.
- The brief's Step 0 mock probe of external_continual_stream.py with the four conditions and --jobs 5 (no recorded output; only the paired mock test exists).
- The cold-blob JSON-escape expansion (control characters escape to 6 bytes in the blob) against the 4 MiB read cap via the library API. Via the CLI it appears bounded by MAX_SESSION_LOG_BYTES = 4 MiB, but I did not execute it.
- The content of the commit ecf2266 rendering change was only seen through the cumulative patch; I confirmed that the paired k/mean_delta values in results-asrun.json and results.json are identical, but not every other field.
- The individual commits 30bcf4e / b476bec / 2cae450 separately (only the cumulative fix.patch was read). Also, whether release-readiness.md at HEAD b476bec remains valid for the final HEAD 2cae450: the doc discloses that it is one commit behind.
- The paper's statement that 'Tectonic was not available through winget and scoop is not installed', and that MiKTeX was installed without admin rights. No probe output is recorded in the repo or the referee folder.
- Whether any Phase 1-3 file changed: files.txt lists none, so I did not review this further.
- Whether held-out passes were counterfactually necessary for the two multi-candidate steps (the paper says 'this changed the candidate budget'). sol/mana.py:39-49 and :257-259 confirm that verified generalizations qualify and make Tier 1 reachable, but no counterfactual replay was run.
- Whether other free-text session-log fields (candidate_invariants rules, failures, notes, worker) can still carry a lone surrogate past _validate_session and fail after the '.started' marker. This is pre-existing Phase 7 behaviour, outside B-M2's transcript scope, and not verified here.
- Whether the 2 skipped tests were already skipped in the Phase 7 baseline of 487 (the counts match: 487 + 38 new = 525).
- live-parent.log and seed_<k>.log were not read.

Locked: 2026-11-30T15:55:10Z UTC / 2026-11-30 17:55:10 SAST (UTC+2).
