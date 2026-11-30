# Sol Phase 5 — live multi-model Chorus & external SQL / tool-calling continual-learning benchmark

> Generated programmatically by `benchmarks/external_continual_stream.py` from `results.json`. Every number about this run is read from the run's result files; the only quoted constants are the Phase 4B reference figures in the governance note (marked as quoted).

## Provenance

| Item | Value |
| :--- | :--- |
| `commit_sha` | `6931a648962e739d89e064b992e10d892f357c71` |
| `git_dirty` | `False` |
| `seed_commits` | `['6931a648962e739d89e064b992e10d892f357c71']` |
| `argv` | `python -X utf8 benchmarks/external_continual_stream.py --live --seeds 0,1,2 --jobs 3 --out E:\ClaudeTemp\sol-phase5-bench --evidence-doc docs/sol/phase5-evidence.md` |
| `python_version` | `3.12.10` |
| `claude_version` | `2.1.330 (Claude Code)` |
| `worker_model` | `claude-sonnet-5-5` |
| `referee_model` | `opus` |
| `router_model` | `claude-sonnet-5-5` |
| `ollama_model` | `qwen3.5:9b` |
| `ollama_digest` | `56671c2ab9385f9cfcb404638e32cd62d88e3501d44822208363c010179a3c90` |
| `ollama_version` | `0.40.7` |
| `out_dir` | `E:\ClaudeTemp\sol-phase5-bench` |
| `started_utc` | `2026-11-30T08:07:31Z` |
| `finished_utc` | `2026-11-30T08:57:49Z` |
| `finished_sast` | `2026-11-30 10:57:49 SAST (UTC+2)` |
| `evidence_regenerated_utc` | `2026-11-30T09:25:00Z` |
| `evidence_argv` | `python -X utf8 benchmarks/external_continual_stream.py --evidence-only --seeds 0,1,2 --out E:\ClaudeTemp\sol-phase5-bench --evidence-doc docs/sol/phase5-evidence.md` |
| `evidence_commit` | `903642c81d6e77a8c12360cc632891791efca982` |
| `evidence_git_dirty` | `False` |
| mode | LIVE (real `claude -p` workers + local Ollama Voice C) |
| seeds complete / partial | [0, 1, 2] / none |

## Held-out scoreboard (mean ± sample SD over complete seeds)

| Condition | A_heldout | A_diagnostic | overfit_gap | T_fwd | P | I | F | S |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `frozen_seed` | 0.000 ± 0.000 | 0.000 ± 0.000 | 0.000 ± 0.000 | 0.000 ± 0.000 | 0.000 ± 0.000 | 0.000 ± 0.000 | 0.000 ± 0.000 | 1.000 ± 0.000 |
| `global_prompt_evolver` | 0.333 ± 0.144 | 0.333 ± 0.144 | 0.000 ± 0.000 | 0.519 ± 0.170 | 0.722 ± 0.255 | 0.000 ± 0.000 | 0.583 ± 0.402 | 0.417 ± 0.441 |
| `similarity_memory_bank` | 0.389 ± 0.127 | 0.389 ± 0.127 | 0.000 ± 0.000 | 0.296 ± 0.064 | 0.583 ± 0.144 | 0.000 ± 0.000 | 0.292 ± 0.260 | 0.611 ± 0.347 |
| `sol_phase5_chorus` | 0.167 ± 0.000 | 0.167 ± 0.000 | 0.000 ± 0.000 | 0.074 ± 0.064 | 0.167 ± 0.000 | 0.000 ± 0.000 | 0.000 ± 0.000 | 1.000 ± 0.000 |

Ranking by mean `A_heldout`: `similarity_memory_bank` (0.389) > `global_prompt_evolver` (0.333) > `sol_phase5_chorus` (0.167) > `frozen_seed` (0.000). With 3 seeds the SDs are wide; no ranking is claimed as statistically significant.

`T_fwd` = share of tasks 2-4 of each block that passed their FIRST training attempt (diagnostic) before any evolution on that task. `P`, `I`, `F`, `S` are computed on held-out task pass rates `R_heldout[i][j]` (Phase 4 `compute_metrics`); `overfit_gap = A_diagnostic - A_heldout`.

## Calls, tokens and cache audit (mean ± SD per seed)

| Bucket | live_calls | input_tokens | output_tokens | tool_use_failures | structured_retries | bounds_clamped | eval_worker_calls | fresh_eval_draws | resume_replays | claude_errors | voice_c_errors |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `frozen_seed` | 44.0 ± 0.0 | 103015.3 ± 172.1 | 52477.0 ± 1301.2 | 0.0 ± 0.0 | 0.0 ± 0.0 | 0.0 ± 0.0 | 32.0 ± 0.0 | 32.0 ± 0.0 | 0.0 ± 0.0 | 0.0 ± 0.0 | 0.0 ± 0.0 |
| `global_prompt_evolver` | 58.7 ± 3.1 | 213644.7 ± 23459.2 | 75541.3 ± 1828.0 | 0.0 ± 0.0 | 0.0 ± 0.0 | 5.0 ± 1.0 | 32.0 ± 0.0 | 32.0 ± 0.0 | 0.0 ± 0.0 | 0.0 ± 0.0 | 0.0 ± 0.0 |
| `similarity_memory_bank` | 62.7 ± 1.2 | 193973.3 ± 12923.6 | 75946.0 ± 1904.4 | 0.0 ± 0.0 | 0.0 ± 0.0 | 1.0 ± 0.0 | 32.0 ± 0.0 | 32.0 ± 0.0 | 0.0 ± 0.0 | 0.0 ± 0.0 | 0.0 ± 0.0 |
| `sol_phase5_chorus` | 80.0 ± 2.0 | 261354.7 ± 5050.9 | 81829.7 ± 2188.0 | 0.0 ± 0.0 | 0.0 ± 0.0 | 0.3 ± 0.6 | 32.0 ± 0.0 | 32.0 ± 0.0 | 0.0 ± 0.0 | 0.0 ± 0.0 | 0.3 ± 0.6 |
| `shared_seed_eval` (R[0], shared) | 12.0 ± 0.0 | 29080.0 ± 52.7 | 17762.7 ± 402.0 | 0.0 ± 0.0 | 0.0 ± 0.0 | 0.0 ± 0.0 | 12.0 ± 0.0 | 12.0 ± 0.0 | 0.0 ± 0.0 | 0.0 ± 0.0 | 0.0 ± 0.0 |

`live_calls` counts Claude CLI calls only (the per-seed ceiling; adapter-level structured retries are charged to it); local Voice C calls are counted separately below. `claude_errors` = failed Claude CLI calls; `voice_c_errors` = Voice C calls that returned no usable verdict (each one a conservative dissent). `bounds_clamped` = schema bounds re-applied client-side (strings cut to `maxLength`, lists to `maxItems`); for `global_prompt_evolver` this is the 1800-character strategy cap, which Phase 4B also applied by truncation after its call.

- Total Claude CLI calls (all seeds): **772**; total input / output tokens: **2403204** / **910670**; local Ollama Voice C calls: **20**.
- Evaluation worker draws: **420**, of which fresh live draws (`cache_hit = False`): **420**; crash-resume replays: **0**. Every retention-matrix entry is a fresh draw (zero cross-stage reuse).
- Unretried `tool_use` / `error_max_turns` failures across all roles: **0**; adapter-level structured retries: **0**; schema bound clamps: **19**.
- Voice C calls: **20** (1 without a usable verdict); models reported by Ollama on the answered calls: ['qwen3.5:9b']; Ollama prompt / output tokens: 61881 / 1666.

## Sol (`sol_phase5_chorus`) governance (mean ± SD per seed)

| Measure | Value |
| :--- | ---: |
| `consolidation_ratio` | 1.111 ± 0.192 |
| `cartridges_created` | 3.333 ± 0.577 |
| `routing_accuracy` | 0.944 ± 0.048 |
| `misroutes` | 0.333 ± 0.577 |
| `voice_b_dissents` | 1.333 ± 1.155 |
| `voice_c_dissents` | 5.333 ± 0.577 |
| `voice_c_errors` | 0.333 ± 0.577 |
| `inter_voice_agreement` | 0.272 ± 0.118 |
| `chorus_reviews` | 6.667 ± 1.155 |
| `sentinel_rollbacks` | 0.000 ± 0.000 |
| `mars_leakage_refused` | 0.000 ± 0.000 |
| `promotions` | 1.000 ± 0.000 |
| `HONEST_NULL` | 10.333 ± 0.577 |
| `mana_peak_tier` | 0.000 ± 0.000 |
| `mana_final_tier` | 0.000 ± 0.000 |
| `tier1_multi_candidate_steps` | 0.000 ± 0.000 |

`consolidation_ratio = cartridges created / true families` (ideal 1.0). Quoted reference (not from this run; `docs/sol/phase4b-evidence.md`): the Phase 4B live run created 12 and 13 cartridges for 4 families on its two complete seeds (3.0, 3.25). It used a different stream, cue lexicon and router mode, so this is not a controlled comparison. `inter_voice_agreement` = share of Chorus reviews where Voice B (Claude Opus) and Voice C (local open-weight) both returned a usable verdict and gave the same approve / reject verdict (a review in which a voice errored is excluded; that error still counted as a conservative dissent).

## Per-seed raw results

### Seed 0 (complete; 260 Claude calls; wall 3016.0 s)

| Condition | A_heldout | A_diagnostic | overfit_gap | T_fwd | P | I | F | S |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `frozen_seed` | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 |
| `global_prompt_evolver` | 0.417 | 0.417 | 0.000 | 0.333 | 0.500 | 0.000 | 0.125 | 0.917 |
| `similarity_memory_bank` | 0.500 | 0.500 | 0.000 | 0.333 | 0.500 | 0.000 | 0.000 | 1.000 |
| `sol_phase5_chorus` | 0.167 | 0.167 | 0.000 | 0.111 | 0.167 | 0.000 | 0.000 | 1.000 |

Held-out task pass matrix `R_heldout[i][j]` (row i = after block i, 0 = before learning):

- `frozen_seed`: R[0] = 0.00, 0.00, 0.00; R[1] = 0.00, 0.00; R[2] = 0.00, 0.00, 0.00; R[3] = 0.00, 0.00, 0.00
- `global_prompt_evolver`: R[0] = 0.00, 0.00, 0.00; R[1] = 1.00, 0.00; R[2] = 1.00, 0.00, 0.00; R[3] = 0.75, 0.00, 0.50
- `similarity_memory_bank`: R[0] = 0.00, 0.00, 0.00; R[1] = 1.00, 0.00; R[2] = 1.00, 0.00, 0.00; R[3] = 1.00, 0.00, 0.50
- `sol_phase5_chorus`: R[0] = 0.00, 0.00, 0.00; R[1] = 0.00, 0.00; R[2] = 0.00, 0.00, 0.00; R[3] = 0.00, 0.00, 0.50

- Sol cartridges created: 3 for 3 true families (ratio 1.000); training routes 12, accuracy 1.000, misroutes 0, methods {'blind_llm': 6, 'consolidate_single': 0, 'new': 3, 'structural': 3}.
- Chorus reviews 6: Voice B dissents 2, Voice C dissents 5 (Voice C errors 1); both answered 5 (1 review(s) with a voice error excluded), agreement 0.400 (B-only dissent 0, C-only dissent 3, both dissent 1, both approve 1).
- Promotions 1, HONEST_NULL 10, first-pass 1, sentinel rollbacks 0, Mars leakage refusals 0; Mana peak tier 0, final tier 0, Tier-1 multi-candidate steps 0.
  - `skill.k01.main` (created by a `sql_ledger_conv_a` task; families routed here ['sql_ledger_conv_a']; 4 task(s); 0 rule(s))
  - `skill.k02.main` (created by a `sql_ledger_conv_b` task; families routed here ['sql_ledger_conv_b']; 4 task(s); 0 rule(s))
  - `skill.k03.main` (created by a `api_workflow_ops` task; families routed here ['api_workflow_ops']; 4 task(s); 2 rule(s))

### Seed 1 (complete; 258 Claude calls; wall 3006.7 s)

| Condition | A_heldout | A_diagnostic | overfit_gap | T_fwd | P | I | F | S |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `frozen_seed` | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 |
| `global_prompt_evolver` | 0.417 | 0.417 | 0.000 | 0.667 | 1.000 | 0.000 | 0.875 | 0.083 |
| `similarity_memory_bank` | 0.417 | 0.417 | 0.000 | 0.222 | 0.750 | 0.000 | 0.500 | 0.333 |
| `sol_phase5_chorus` | 0.167 | 0.167 | 0.000 | 0.000 | 0.167 | 0.000 | 0.000 | 1.000 |

Held-out task pass matrix `R_heldout[i][j]` (row i = after block i, 0 = before learning):

- `frozen_seed`: R[0] = 0.00, 0.00, 0.00; R[1] = 0.00, 0.00; R[2] = 0.00, 0.00, 0.00; R[3] = 0.00, 0.00, 0.00
- `global_prompt_evolver`: R[0] = 0.00, 0.00, 0.00; R[1] = 1.00, 0.00; R[2] = 0.00, 1.00, 0.00; R[3] = 0.00, 0.25, 1.00
- `similarity_memory_bank`: R[0] = 0.00, 0.00, 0.00; R[1] = 1.00, 0.00; R[2] = 0.00, 0.75, 0.00; R[3] = 0.00, 0.75, 0.50
- `sol_phase5_chorus`: R[0] = 0.00, 0.00, 0.00; R[1] = 0.00, 0.00; R[2] = 0.00, 0.00, 0.00; R[3] = 0.00, 0.00, 0.50

- Sol cartridges created: 4 for 3 true families (ratio 1.333); training routes 12, accuracy 0.917, misroutes 0, methods {'blind_llm': 4, 'consolidate_single': 0, 'new': 4, 'structural': 4}.
- Chorus reviews 8: Voice B dissents 2, Voice C dissents 6 (Voice C errors 0); both answered 8 (0 review(s) with a voice error excluded), agreement 0.250 (B-only dissent 1, C-only dissent 5, both dissent 1, both approve 1).
- Promotions 1, HONEST_NULL 11, first-pass 0, sentinel rollbacks 0, Mars leakage refusals 0; Mana peak tier 0, final tier 0, Tier-1 multi-candidate steps 0.
  - `skill.k01.main` (created by a `sql_ledger_conv_a` task; families routed here ['sql_ledger_conv_a']; 4 task(s); 0 rule(s))
  - `skill.k02.main` (created by a `sql_ledger_conv_b` task; families routed here ['sql_ledger_conv_b']; 3 task(s); 0 rule(s))
  - `skill.k03.main` (created by a `sql_ledger_conv_b` task; families routed here ['sql_ledger_conv_b']; 1 task(s); 0 rule(s))
  - `skill.k04.main` (created by a `api_workflow_ops` task; families routed here ['api_workflow_ops']; 4 task(s); 2 rule(s))

### Seed 2 (complete; 254 Claude calls; wall 2969.9 s)

| Condition | A_heldout | A_diagnostic | overfit_gap | T_fwd | P | I | F | S |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `frozen_seed` | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 |
| `global_prompt_evolver` | 0.167 | 0.167 | 0.000 | 0.556 | 0.667 | 0.000 | 0.750 | 0.250 |
| `similarity_memory_bank` | 0.250 | 0.250 | 0.000 | 0.333 | 0.500 | 0.000 | 0.375 | 0.500 |
| `sol_phase5_chorus` | 0.167 | 0.167 | 0.000 | 0.111 | 0.167 | 0.000 | 0.000 | 1.000 |

Held-out task pass matrix `R_heldout[i][j]` (row i = after block i, 0 = before learning):

- `frozen_seed`: R[0] = 0.00, 0.00, 0.00; R[1] = 0.00, 0.00; R[2] = 0.00, 0.00, 0.00; R[3] = 0.00, 0.00, 0.00
- `global_prompt_evolver`: R[0] = 0.00, 0.00, 0.00; R[1] = 0.75, 0.00; R[2] = 0.00, 0.75, 0.00; R[3] = 0.00, 0.00, 0.50
- `similarity_memory_bank`: R[0] = 0.00, 0.00, 0.00; R[1] = 0.75, 0.00; R[2] = 0.00, 0.25, 0.00; R[3] = 0.00, 0.25, 0.50
- `sol_phase5_chorus`: R[0] = 0.00, 0.00, 0.00; R[1] = 0.00, 0.00; R[2] = 0.00, 0.00, 0.00; R[3] = 0.00, 0.00, 0.50

- Sol cartridges created: 3 for 3 true families (ratio 1.000); training routes 12, accuracy 0.917, misroutes 1, methods {'blind_llm': 5, 'consolidate_single': 0, 'new': 3, 'structural': 4}.
- Chorus reviews 6: Voice B dissents 0, Voice C dissents 5 (Voice C errors 0); both answered 6 (0 review(s) with a voice error excluded), agreement 0.167 (B-only dissent 0, C-only dissent 5, both dissent 0, both approve 1).
- Promotions 1, HONEST_NULL 10, first-pass 1, sentinel rollbacks 0, Mars leakage refusals 0; Mana peak tier 0, final tier 0, Tier-1 multi-candidate steps 0.
  - `skill.k01.main` (created by a `sql_ledger_conv_a` task; families routed here ['sql_ledger_conv_a', 'sql_ledger_conv_b']; 5 task(s); 0 rule(s))
  - `skill.k02.main` (created by a `sql_ledger_conv_b` task; families routed here ['sql_ledger_conv_b']; 3 task(s); 0 rule(s))
  - `skill.k03.main` (created by a `api_workflow_ops` task; families routed here ['api_workflow_ops']; 4 task(s); 1 rule(s))

## Multi-model Chorus: what the voices did

- 20 Chorus reviews over the complete seeds; every reviewed candidate had already passed the deterministic Mars gate (leakage check, target FAIL -> PASS, 0 sentinel regressions). 3 were promoted. Voice C alone vetoed 13 candidates that Voice B approved (13 citing risk `leakage`, 0 because Voice C returned no usable verdict); Voice B alone vetoed 1 that Voice C approved.
- SQL (blocks 1-2) candidates: 15 reviewed; Voice C approved 0 (rejected 15: 14 citing `leakage`, 1 with no usable verdict); Voice B approved 13; promoted 0.
- API (block 3) candidates: 5 reviewed; Voice C approved 4 (rejected 1: 0 citing `leakage`, 0 with no usable verdict); Voice B approved 3; promoted 3.
- Of the 13 Voice-C-only `leakage` vetoes, 5 quote a span of the candidate rule's own text as the alleged leaked example; every one of them concerned a candidate that the deterministic Mars leakage check had passed and that Voice B (Claude Opus) approved with risk `none`.
- Consequence: every SQL cartridge of `sol_phase5_chorus` ends with 0 rules in every seed, so no SQL convention was ever learned; its final held-out pass rates per block are seed 0: block 1 0.00, block 2 0.00, block 3 0.50; seed 1: block 1 0.00, block 2 0.00, block 3 0.50; seed 2: block 1 0.00, block 2 0.00, block 3 0.50. Its A_heldout therefore comes entirely from the API block.
- Because the 3-voice rule is conservative, each Voice-C-only veto kept a Mars-verified, Voice-B-approved rule out of Sol's memory. How Sol would score without Voice C was NOT measured in this run; no such claim is made.

## Chorus dissent log (verbatim from Neptune `chorus_dissent` rows, clipped)

- seed 0 `t0e5553` voice **B** (`claude-opus-5-5`, risk `overfit`): I'm rejecting this rule. It quotes no case values, so there is no leakage, and it fits the failures, which are all off by +1 as if rounded. But it treats "truncating" and "floor" as the same thing, and they only match when the total is positive. For a negativ…
- seed 0 `t0e5553` voice **C** (`qwen3.5:9b`, risk `none`): voice C unavailable, conservative dissent: MercuryError: ollama content is not strict JSON: ollama structured content: unreadable JSON (JSONDecodeError: Unterminated string starting at: line 1 column 52 (char 51))
- seed 0 `t38ffec` voice **C** (`qwen3.5:9b`, risk `leakage`): The candidate rule explicitly quotes concrete failure examples from the failing cases (e.g., 'Convert mills to cents by integer floor division... of the final group total', 'List every region... giving NULL account_id and 0 total_cents for it'), which violate…
- seed 0 `te186bd` voice **C** (`qwen3.5:9b`, risk `leakage`): The candidate rule explicitly describes the truncation behavior ('dividing by 10 and dropping the remainder') which directly addresses the discrepancy in failing case 1 where the expected value was 5760 but the model got 5761. By codifying this specific corre…
- seed 0 `t945e06` voice **C** (`qwen3.5:9b`, risk `leakage`): The candidate rule explicitly quotes concrete failure examples from the failing cases (e.g., 'North' region expected 2757 but got 2758) and specific input/output mappings to illustrate the truncation logic. This violates the prohibition against quoting concre…
- seed 0 `t954f7d` voice **B** (`claude-opus-5-5`, risk `overfit`): The first part is fine as a general rule: keep paging until next_cursor is null. The second part is the problem. It tells the worker to plan a fixed number of follow-up pages and assumes pages hold at most 4 items. That magic number fits the shown cases. It a…
- seed 0 `t954f7d` voice **C** (`qwen3.5:9b`, risk `overfit`): The rule prescribes a specific pagination strategy ('plan a fixed number of follow-up pages sufficient to reach the end') which is a narrow patch designed to fix the 'not read to the end' failure. This contradicts standard API patterns where one should iterat…
- seed 1 `tc34e9b` voice **C** (`qwen3.5:9b`, risk `leakage`): The candidate rule explicitly references the specific failing case (case 3) and its input/output mapping to justify truncation over rounding, which violates the prohibition against quoting concrete failure examples or values from the diagnostic verifier cases.
- seed 1 `t3a5099` voice **C** (`qwen3.5:9b`, risk `leakage`): The candidate rule explicitly describes the logic used to fix the failing cases (integer division by 10) and references the specific context of 'House cent conversion' derived from the provided diagnostic data. This constitutes a leakage risk as it quotes con…
- seed 1 `t818426` voice **C** (`qwen3.5:9b`, risk `leakage`): The candidate rule explicitly quotes concrete values from the failing cases (e.g., 'Convert each final group total from mills to cents by truncating...'), which violates the prohibition against quoting specific failure examples, test inputs/outputs, or input-…
- seed 1 `t4cd524` voice **C** (`qwen3.5:9b`, risk `leakage`): The candidate rules quote specific values from the failing cases (e.g., exact transaction amounts like 14478, 28710, region names like 'South', 'North', and specific quarter mappings) to define the logic. This violates the prohibition against quoting concrete…
- seed 1 `t3a7c1f` voice **C** (`qwen3.5:9b`, risk `leakage`): The candidate rule explicitly quotes specific values from the failing cases (e.g., 'Revenue means transactions with status settled or pending only; exclude voided, refunded and disputed.'), which directly references the input/output mappings of the diagnostic…
- seed 1 `ta79266` voice **B** (`claude-opus-5-5`, risk `overfit`): The failing cases support only the status filter: count settled and pending, and exclude refunded, disputed and voided. The other two rules have no support in the cases. No case has a tied total, and no case has a total ending in exactly half a cent, so banke…
- seed 1 `ta79266` voice **C** (`qwen3.5:9b`, risk `leakage`): The candidate rule explicitly quotes specific transaction statuses ('voided', 'refunded', 'disputed') and account names from the failing_cases to define exclusion criteria. This violates the prohibition against quoting concrete failure examples, test inputs, …
- seed 1 `t62a932` voice **B** (`claude-opus-5-5`, risk `bloat`): Rule 1 is general and addresses the observed 401s without quoting any case values. Rule 2 has nothing to do with the failures. It is also vague: 'as many times as the scenario's server behaviour dictates' doesn't give the worker a retry count or a stopping co…
- seed 2 `tc5c4ee` voice **C** (`qwen3.5:9b`, risk `leakage`): The candidate rule explicitly quotes concrete values from the failing cases (e.g., 'Convert mills to cents by truncating... on the final group total' and specific SQL join logic) that were derived directly from analyzing the provided diagnostic verifier cases…
- seed 2 `t292dad` voice **C** (`qwen3.5:9b`, risk `leakage`): The candidate rules explicitly quote specific values from the failing cases (e.g., 'Convert mills to cents by truncating... Never ROUND' referencing the rounding error in case 2 where expected was 6303 and got was 6304; 'Count only settled transactions...' re…
- seed 2 `tf149f6` voice **C** (`qwen3.5:9b`, risk `leakage`): The rule explicitly references truncating the sum by dividing by 10 to convert mills to cents. This phrasing directly mirrors the specific error in the failing cases (where rounding was used instead of truncation) and implicitly relies on the context of those…
- seed 2 `td7849d` voice **C** (`qwen3.5:9b`, risk `leakage`): The candidate rules quote specific values from the failing cases (e.g., transaction statuses like 'settled', 'pending', 'voided', 'refunded', 'disputed'; region names like 'South', 'East', 'North', 'West', 'Inland', 'Central'; and specific rounding instructio…
- seed 2 `t912e4a` voice **C** (`qwen3.5:9b`, risk `leakage`): The candidate rules explicitly reference specific transaction statuses ('settled', 'pending', 'voided', 'refunded', 'disputed') and rounding behavior derived from the provided failing cases. While the first two rules describe general logic, the third rule abo…

## Data-driven disclosures

- `sol_phase5_chorus`: 1 Voice C call(s) returned no usable verdict (each a conservative dissent).
- `frozen_seed`: its held-out plasticity `R[j][j]` was 0 on every block before the last in every seed, so there was nothing to forget: its `F = 0` / `S = 1` are vacuous, not evidence of retention.
- `global_prompt_evolver`: `R[j][j] = 0` (nothing learned on that block) in seed 0: blocks [2]; the F / S terms of those blocks are vacuous.
- `similarity_memory_bank`: `R[j][j] = 0` (nothing learned on that block) in seed 0: blocks [2]; the F / S terms of those blocks are vacuous.
- `sol_phase5_chorus`: its held-out plasticity `R[j][j]` was 0 on every block before the last in every seed, so there was nothing to forget: its `F = 0` / `S = 1` are vacuous, not evidence of retention.
- `R[0][j] = 0` for every block in every seed (no task passes its held-out suite with empty memory), so `I = R[0][j] - R[j-1][j]` cannot be positive; `I = 0` only says the previous block's learning did not raise the next block's held-out pass rate before training on it.
- `overfit_gap` is 0 in every condition x seed cell. `A_diagnostic` is scored on the same evaluation draw as `A_heldout` (one SQL query is run on both suites; an API evaluation prompt carries both suites' scenarios, unlabelled), so the gap measures memory that fits the diagnostic cases but not the held-out ones; with little or no learned memory there was nothing to overfit.
- Earned Mana never left Tier 0 (`SANDBOX_ONLY`): Tier 1 needs 3 consecutive qualifying first-try passes and a healed task does not qualify (churn > 0), so every Sol failure got one candidate.
- The structural cue lexicon (`sol.router.PHASE5_CUE_LEXICON`) was hand-written by the benchmark author from this stream's own cue sentences, so its two behavioural categories (accounting basis, period calendar) mirror the Convention A / B partition, and its cue labels are shown to the blind classifier. In each SQL block one of the four cue phrasings matches no behavioural cue; the API block's cues carry no behavioural cue at all. Routes the lexicon could not settle went to the blind classifier (per-seed `methods` above).
- Routing accuracy and misroutes use the evaluation-only true family of each task; no prompt sees it.
- Conventions are synthetic house conventions modelled on BIRD (SQL drift) and BFCL (stateful tool calling); no BIRD / BFCL data is used.

## Lock record (hand-appended after the Referee re-check PASS; not produced by `--evidence-only`)

| Item | Value |
| :--- | :--- |
| Branch | `claude/sol-phase5-chorus-external` (from locked Phase 4B `8e5690f171dfcf64853b16342f62d21cc7227bfd`) |
| Live experiment commit | `6931a648962e739d89e064b992e10d892f357c71` (clean tree; 3/3 seeds complete, 2026-11-30 08:07:31Z-08:57:49Z) |
| Step 0 root cause (`tool_use`) | a `maxLength` bound in `--json-schema` makes the CLI's `StructuredOutput` tool retry until `error_max_turns` (exit 1, `stop_reason: tool_use`); verified live with 1 call per arm (`maxLength` 1800: 2/2 failed at `--max-turns` 3 and 1; no bound: 2/2 succeeded); post-fix live smoke 3/3 succeeded, 0 retries |
| Check 12 (full `unittest`, Windows Python 3.12.10, `-X utf8 -Werror::ResourceWarning`) | 413 tests, OK (2 environment skips), 0 warnings, exit 0, 244.8 s, on the fix-pass code (`ca61d32`; code unchanged through HEAD); 376 pre-existing tests included |
| Referee 1 (fresh, zero-history, read-only `claude -p --model opus --effort high`, tools Read/Grep/Glob) | audit of `8e5690f..2d6388a` + evidence + raw results: **FAIL, 0 High / 1 Medium / 7 Low** (M1: Voice C rejected every SQL candidate, omitted from the doc), 54 turns, 494.5 s |
| Fix pass (one cycle) | `42595de` (M1 + L1-L7), `ca61d32` (agreement recomputed from raw reviews), evidence regenerated from a clean tree at `903642c` / `a4b1f2d`; no experiment re-run needed (the re-check confirmed no changed code path fired in the live run) |
| Referee re-check (fresh, diff-only, same flags) | `2d6388a..a4b1f2d` + `6931a64..HEAD` code diff: **PASS, 0 High / 0 Medium / 6 Low**, 32 turns, 219.4 s |
| Open Lows (documented, not fixed after review) | N1 the "quote the candidate rule's own text" count (5) is a lower bound (spans with an inner ellipsis never match; the Referee found at least 7); N2 the "Mars passed and Voice B approved with risk `none`" clause is fixed text (true for all 13 vetoes per the Referee); N3 the `overfit_gap` note's "nothing to overfit" clause does not fit `global_prompt_evolver` / `similarity_memory_bank` (the gap is structurally ~0 because one answer is scored on both suites); N4 the call ceiling is soft by one call per adapter retry (0 retries occurred); N5 the new M1 disclosure branches have no unit test; N6 the `sol/council.py` module docstring still says agreement is over reviews where both voices "executed" |
| Not checked by either Referee | per-commit byte identity of `903642c` vs `a4b1f2d` code (no git in the Referee sandbox); per-call Ollama digest (probed once via `/api/tags`); raw prompt texts (checkpoints store hashes; leakage checked via code paths, replies, ledgers, cartridges and sidecars) |
| Locked | 2026-11-30T09:29:31Z UTC / 2026-11-30 11:29:31 SAST (UTC+2) |
