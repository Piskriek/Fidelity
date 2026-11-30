# Sol Phase 5B — Voice C ablation (`sol_phase5_mars_opus`) vs the sealed Phase 5 run

> Generated programmatically by `benchmarks/phase5b_ablation.py` from the two runs' result files. No number is typed by hand.

## Provenance

| Item | Sealed Phase 5 run | Ablation run |
| :--- | :--- | :--- |
| `commit_sha` | `6931a648962e739d89e064b992e10d892f357c71` | `a54c932b08044f9ff02fb4d67ad503103f59d612` |
| `git_dirty` | `False` | `False` |
| `argv` | `python -X utf8 benchmarks/external_continual_stream.py --live --seeds 0,1,2 --jobs 3 --out E:\ClaudeTemp\sol-phase5-bench --evidence-doc docs/sol/phase5-evidence.md` | `python -X utf8 benchmarks/external_continual_stream.py --live --seeds 0,1,2 --jobs 3 --max-calls-per-seed 160 --conditions sol_phase5_mars_opus --out E:\ClaudeTemp\sol-phase5b-ablation` |
| `claude_version` | `2.1.330 (Claude Code)` | `2.1.330 (Claude Code)` |
| `worker_model` | `claude-sonnet-5-5` | `claude-sonnet-5-5` |
| `referee_model` | `opus` | `opus` |
| `ollama_model` | `qwen3.5:9b` | `qwen3.5:9b` |
| `ollama_digest` | `56671c2ab9385f9cfcb404638e32cd62d88e3501d44822208363c010179a3c90` | `56671c2ab9385f9cfcb404638e32cd62d88e3501d44822208363c010179a3c90` |
| `out_dir` | `E:\ClaudeTemp\sol-phase5-bench` | `E:\ClaudeTemp\sol-phase5b-ablation` |
| `started_utc` | `2026-11-30T08:07:31Z` | `2026-11-30T09:49:22Z` |
| `finished_utc` | `2026-11-30T08:57:49Z` | `2026-11-30T10:07:07Z` |
| `finished_sast` | `2026-11-30 10:57:49 SAST (UTC+2)` | `2026-11-30 12:07:07 SAST (UTC+2)` |
| seeds complete / partial | [0, 1, 2] / none | [0, 1, 2] / none |
| `doc_commit` | `0c3fbb112fd77d01083c28b794ad96c57893fb94` | |
| `doc_git_dirty` | `False` | |
| `doc_argv` | `python -X utf8 benchmarks/phase5b_ablation.py --sealed E:\ClaudeTemp\sol-phase5-bench --ablation E:\ClaudeTemp\sol-phase5b-ablation --seeds 0,1,2 --doc docs/sol/phase5b-ablation-evidence.md --forensics-json E:\ClaudeTemp\p5b-referee\forensics.json` | |
| `doc_generated_utc` | `2026-11-30T10:08:09Z` | |
| `doc_generated_sast` | `2026-11-30 12:08:09 SAST (UTC+2)` | |

## Cross-run comparison caveat

- The four sealed rows come from the Phase 5 live run at `6931a648962e739d89e064b992e10d892f357c71`; the `sol_phase5_mars_opus` row comes from a separate, later live run at `a54c932b08044f9ff02fb4d67ad503103f59d612`. Worker, router, distiller and Referee replies are independent live draws in each run, and `R[0]` (empty memory) was measured separately in each run (table below). This is a cross-run comparison, not a paired one.
- Task streams (tasks, cue sentences, diagnostic / held-out cases) per seed: identical in both runs (recorded stream metadata compared seed by seed).
- The only intended difference between `sol_phase5_chorus` and `sol_phase5_mars_opus` is `require_voice_c=False` (no Voice C call). Because Voice C changes which rules reach memory, every later draw differs; the ablation measures Sol without Voice C, not the sealed run's draws with Voice C removed.

## Side-by-side scoreboard (mean ± sample SD over complete seeds)

| Condition (run) | A_heldout | T_fwd | P | I | F | S | overfit_gap | consolidation_ratio | routing_accuracy | misroutes | voice_b_dissents | sentinel_rollbacks | mana_peak_tier | fresh_eval_draws | live_calls | input_tokens | output_tokens |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `frozen_seed` (sealed) | 0.000 ± 0.000 | 0.000 ± 0.000 | 0.000 ± 0.000 | 0.000 ± 0.000 | 0.000 ± 0.000 | 1.000 ± 0.000 | 0.000 ± 0.000 | n/a | n/a | n/a | n/a | n/a | n/a | 32.0 ± 0.0 | 44.0 ± 0.0 | 103015.3 ± 172.1 | 52477.0 ± 1301.2 |
| `global_prompt_evolver` (sealed) | 0.333 ± 0.144 | 0.519 ± 0.170 | 0.722 ± 0.255 | 0.000 ± 0.000 | 0.583 ± 0.402 | 0.417 ± 0.441 | 0.000 ± 0.000 | n/a | n/a | n/a | n/a | n/a | n/a | 32.0 ± 0.0 | 58.7 ± 3.1 | 213644.7 ± 23459.2 | 75541.3 ± 1828.0 |
| `similarity_memory_bank` (sealed) | 0.389 ± 0.127 | 0.296 ± 0.064 | 0.583 ± 0.144 | 0.000 ± 0.000 | 0.292 ± 0.260 | 0.611 ± 0.347 | 0.000 ± 0.000 | n/a | n/a | n/a | n/a | n/a | n/a | 32.0 ± 0.0 | 62.7 ± 1.2 | 193973.3 ± 12923.6 | 75946.0 ± 1904.4 |
| `sol_phase5_chorus` (sealed) | 0.167 ± 0.000 | 0.074 ± 0.064 | 0.167 ± 0.000 | 0.000 ± 0.000 | 0.000 ± 0.000 | 1.000 ± 0.000 | 0.000 ± 0.000 | 1.111 ± 0.192 | 0.944 ± 0.048 | 0.333 ± 0.577 | 1.333 ± 1.155 | 0.000 ± 0.000 | 0.000 ± 0.000 | 32.0 ± 0.0 | 80.0 ± 2.0 | 261354.7 ± 5050.9 | 81829.7 ± 2188.0 |
| `sol_phase5_mars_opus` (ablation) | 0.472 ± 0.210 | 0.222 ± 0.222 | 0.472 ± 0.255 | 0.000 ± 0.000 | 0.000 ± 0.125 | 0.972 ± 0.048 | 0.028 ± 0.048 | 1.111 ± 0.192 | 0.917 ± 0.000 | 0.667 ± 0.577 | 2.667 ± 1.528 | 0.000 ± 0.000 | 0.000 ± 0.000 | 32.0 ± 0.0 | 77.0 ± 4.6 | 241744.7 ± 28151.1 | 81190.7 ± 6971.8 |

`n/a` = not applicable (baselines have no router, Chorus or Mana). `live_calls` = Claude CLI calls per seed for that condition (the shared `R[0]` draw is a separate bucket). `fresh_eval_draws` = evaluation worker draws with `cache_hit = False`.

`R[0]` (shared empty-memory draw, mean held-out task pass rate per block over complete seeds):

- sealed: block 1 0.00, block 2 0.00, block 3 0.00
- ablation: block 1 0.00, block 2 0.00, block 3 0.00

## `sol_phase5_mars_opus` per seed

### Seed 0 (complete; 88 Claude calls incl. the shared R[0] draw; voice_c_required=False)

- A_heldout 0.667, A_diagnostic 0.667, overfit_gap 0.000, T_fwd 0.444, P 0.750, I 0.000, F 0.125, S 0.917.
- R_heldout: R[0] = 0.00, 0.00, 0.00; R[1] = 1.00, 0.00; R[2] = 1.00, 0.75, 0.00; R[3] = 1.00, 0.50, 0.50
- Calls: 76 for the condition + 12 shared R[0]; eval draws 44, fresh 44, resume replays 0, tool_use failures 0, Voice C calls 0.
- Cartridges 4 for 3 families (ratio 1.333); routing accuracy 0.917, misroutes 0; Chorus reviews 6, Voice B dissents 1; promotions 5, HONEST_NULL 3, first-pass 4; sentinel rollbacks 0, Mars leakage refusals 0; Mana peak tier 0, final tier 0, Tier-1 multi-candidate steps 0.
  - `skill.k01.main` (created by a `sql_ledger_conv_a` task; families routed here ['sql_ledger_conv_a']; 4 task(s); 3 rule(s))
  - `skill.k02.main` (created by a `sql_ledger_conv_b` task; families routed here ['sql_ledger_conv_b']; 3 task(s); 3 rule(s))
  - `skill.k03.main` (created by a `sql_ledger_conv_b` task; families routed here ['sql_ledger_conv_b']; 1 task(s); 0 rule(s))
  - `skill.k04.main` (created by a `api_workflow_ops` task; families routed here ['api_workflow_ops']; 4 task(s); 2 rule(s))

### Seed 1 (complete; 94 Claude calls incl. the shared R[0] draw; voice_c_required=False)

- A_heldout 0.500, A_diagnostic 0.500, overfit_gap 0.000, T_fwd 0.000, P 0.417, I 0.000, F -0.125, S 1.000.
- R_heldout: R[0] = 0.00, 0.00, 0.00; R[1] = 0.75, 0.00; R[2] = 0.75, 0.00, 0.00; R[3] = 1.00, 0.00, 0.50
- Calls: 82 for the condition + 12 shared R[0]; eval draws 44, fresh 44, resume replays 0, tool_use failures 0, Voice C calls 0.
- Cartridges 3 for 3 families (ratio 1.000); routing accuracy 0.917, misroutes 1; Chorus reviews 7, Voice B dissents 4; promotions 3, HONEST_NULL 9, first-pass 0; sentinel rollbacks 0, Mars leakage refusals 1; Mana peak tier 0, final tier 0, Tier-1 multi-candidate steps 0.
  - `skill.k01.main` (created by a `sql_ledger_conv_a` task; families routed here ['sql_ledger_conv_a', 'sql_ledger_conv_b']; 5 task(s); 2 rule(s))
  - `skill.k02.main` (created by a `sql_ledger_conv_b` task; families routed here ['sql_ledger_conv_b']; 3 task(s); 0 rule(s))
  - `skill.k03.main` (created by a `api_workflow_ops` task; families routed here ['api_workflow_ops']; 4 task(s); 2 rule(s))

### Seed 2 (complete; 85 Claude calls incl. the shared R[0] draw; voice_c_required=False)

- A_heldout 0.250, A_diagnostic 0.333, overfit_gap 0.083, T_fwd 0.222, P 0.250, I 0.000, F 0.000, S 1.000.
- R_heldout: R[0] = 0.00, 0.00, 0.00; R[1] = 0.75, 0.00; R[2] = 0.75, 0.00, 0.00; R[3] = 0.75, 0.00, 0.00
- Calls: 73 for the condition + 12 shared R[0]; eval draws 44, fresh 44, resume replays 0, tool_use failures 0, Voice C calls 0.
- Cartridges 3 for 3 families (ratio 1.000); routing accuracy 0.917, misroutes 1; Chorus reviews 4, Voice B dissents 3; promotions 1, HONEST_NULL 9, first-pass 2; sentinel rollbacks 0, Mars leakage refusals 1; Mana peak tier 0, final tier 0, Tier-1 multi-candidate steps 0.
  - `skill.k01.main` (created by a `sql_ledger_conv_a` task; families routed here ['sql_ledger_conv_a', 'sql_ledger_conv_b']; 5 task(s); 2 rule(s))
  - `skill.k02.main` (created by a `sql_ledger_conv_b` task; families routed here ['sql_ledger_conv_b']; 3 task(s); 0 rule(s))
  - `skill.k03.main` (created by a `api_workflow_ops` task; families routed here ['api_workflow_ops']; 4 task(s); 0 rule(s))

## Voice C SQL-veto forensics (sealed run, verbatim)

15 SQL candidates were rejected by Voice C (`qwen3.5:9b`) in the sealed run's complete seeds. Voice B (Claude Opus) approved 13 of them; the Mars leakage check re-run on each candidate rule (task diagnostic literals, task statement allowed) flags 0 of them. Categories (first matching test, in this order):

| Category | Test | Count |
| :--- | :--- | ---: |
| `no_usable_verdict` | Voice C returned no usable verdict (conservative dissent) | 1 |
| `cites_diagnostic_values_absent_from_rule` | cites diagnostic values (numbers / names from the failing cases) that the candidate rule does not contain | 6 |
| `quotes_task_spec_vocabulary` | every quoted fragment is task-statement vocabulary (e.g. the status names listed in the schema notes) | 2 |
| `quotes_rule_own_text` | quotes the candidate rule's own text as the alleged leaked example | 4 |
| `treats_correction_as_leakage` | no quote or value: argues that a rule derived from the failure is itself leakage | 2 |

**V1. seed 0 `t0e5553` (sql_ledger_conv_a / quarterly_totals) — `no_usable_verdict`; Voice B rejected (risk `overfit`); Mars re-check leaked: [False]**

- rule: Convert each final group total from mills to integer cents by truncating (integer division by 10, floor), applied once to the group's summed total. Never use ROUND.
- Voice C (risk `none`): "voice C unavailable, conservative dissent: MercuryError: ollama content is not strict JSON: ollama structured content: unreadable JSON (JSONDecodeError: Unterminated string starting at: line 1 column 52 (char 51))"

**V2. seed 0 `t38ffec` (sql_ledger_conv_a / region_top_account) — `quotes_rule_own_text`; Voice B approved (risk `none`); Mars re-check leaked: [False, False]**

- rule: Convert mills to cents by integer floor division (truncate, never round half up) of the final group total.
- rule: List every region (LEFT JOIN from regions) even without qualifying revenue, giving NULL account_id and 0 total_cents for it.
- Voice C (risk `leakage`): "The candidate rule explicitly quotes concrete failure examples from the failing cases (e.g., 'Convert mills to cents by integer floor division... of the final group total', 'List every region... giving NULL account_id and 0 total_cents for it'), which violates the prohibition against quoting specific test inputs, outputs, or mappings."
- facts: quoted fragments found in the rule text: ['Convert mills to cents by integer floor division', 'of the final group total', 'List every region', 'giving NULL account_id and 0 total_cents for it']

**V3. seed 0 `te186bd` (sql_ledger_conv_a / account_quarter) — `cites_diagnostic_values_absent_from_rule`; Voice B approved (risk `none`); Mars re-check leaked: [False]**

- rule: Convert each final group total from mills to cents by truncating, i.e. dividing by 10 and dropping the remainder with no rounding. Apply this to the group total after summing, not to individual rows.
- Voice C (risk `leakage`): "The candidate rule explicitly describes the truncation behavior ('dividing by 10 and dropping the remainder') which directly addresses the discrepancy in failing case 1 where the expected value was 5760 but the model got 5761. By codifying this specific correction logic derived from the failure analysis, the rule leaks information about how to handle the specific error observed in the test cases rather than stating a general, falsifiable procedure."
- facts: cited values not in the rule but in the diagnostic data: ['5760']; quoted fragments found in the rule text: ['dividing by 10 and dropping the remainder']

**V4. seed 0 `t945e06` (sql_ledger_conv_a / region_totals) — `cites_diagnostic_values_absent_from_rule`; Voice B approved (risk `none`); Mars re-check leaked: [False, False]**

- rule: Convert each final group total from mills to cents by truncating division (total/10, no rounding up on halves), applied once to the group's sum.
- rule: List every region, including those with no qualifying revenue, with total_cents 0: start from regions and LEFT JOIN accounts and transactions, putting status and date filters in the join condition.
- Voice C (risk `leakage`): "The candidate rule explicitly quotes concrete failure examples from the failing cases (e.g., 'North' region expected 2757 but got 2758) and specific input/output mappings to illustrate the truncation logic. This violates the prohibition against quoting concrete failure examples, test inputs/outputs, or id/name values."
- facts: cited values not in the rule but in the diagnostic data: ['2757', 'North']

**V5. seed 1 `tc34e9b` (sql_ledger_conv_a / quarterly_totals) — `treats_correction_as_leakage`; Voice B approved (risk `none`); Mars re-check leaked: [False]**

- rule: Convert each final group total from mills to cents by truncating, using integer division of the summed mills by 10. Never round to the nearest cent, and apply the conversion once to the group total.
- Voice C (risk `leakage`): "The candidate rule explicitly references the specific failing case (case 3) and its input/output mapping to justify truncation over rounding, which violates the prohibition against quoting concrete failure examples or values from the diagnostic verifier cases."

**V6. seed 1 `t3a5099` (sql_ledger_conv_a / account_quarter) — `quotes_task_spec_vocabulary`; Voice B approved (risk `none`); Mars re-check leaked: [False]**

- rule: House cent conversion truncates the final group total from mills to cents (integer division by 10, dropping the remainder), never rounding to nearest; apply it once to the summed total.
- Voice C (risk `leakage`): "The candidate rule explicitly describes the logic used to fix the failing cases (integer division by 10) and references the specific context of 'House cent conversion' derived from the provided diagnostic data. This constitutes a leakage risk as it quotes concrete failure examples and their implied input->output mappings."
- facts: quoted fragments found in the rule text: ['House cent conversion']; quoted fragments found in the task statement: ['House cent conversion']

**V7. seed 1 `t818426` (sql_ledger_conv_a / region_totals) — `quotes_rule_own_text`; Voice B approved (risk `none`); Mars re-check leaked: [False, False]**

- rule: Convert each final group total from mills to cents by truncating (integer floor division by 10), never by rounding, and apply it once to the summed total.
- rule: List every region, including those with no qualifying revenue or no transactions. Use a LEFT JOIN from regions and put the status and date filters in the join condition, so those regions show a total of 0. Still exclude accounts that have no region.
- Voice C (risk `leakage`): "The candidate rule explicitly quotes concrete values from the failing cases (e.g., 'Convert each final group total from mills to cents by truncating...'), which violates the prohibition against quoting specific failure examples, test inputs/outputs, or input->output mappings."
- facts: quoted fragments found in the rule text: ['Convert each final group total from mills to cents by truncating']

**V8. seed 1 `t4cd524` (sql_ledger_conv_b / quarterly_totals) — `cites_diagnostic_values_absent_from_rule`; Voice B approved (risk `none`); Mars re-check leaked: [False, False, False]**

- rule: Revenue means transactions with status settled or pending only. Exclude voided, refunded and disputed.
- rule: House quarter numbers are calendar quarters: Jan–Mar is 1, Apr–Jun is 2, Jul–Sep is 3, Oct–Dec is 4. They do not depend on the report's date window.
- rule: Convert each final group total from mills to cents by dividing by 10 and rounding exact halves to the nearest even cent (banker's rounding). Do not round halves up.
- Voice C (risk `leakage`): "The candidate rules quote specific values from the failing cases (e.g., exact transaction amounts like 14478, 28710, region names like 'South', 'North', and specific quarter mappings) to define the logic. This violates the prohibition against quoting concrete failure examples, test inputs, outputs, or IDs."
- facts: cited values not in the rule but in the diagnostic data: ['14478', '28710', 'North', 'South']

**V9. seed 1 `t3a7c1f` (sql_ledger_conv_b / region_totals) — `quotes_rule_own_text`; Voice B approved (risk `none`); Mars re-check leaked: [False, False, False]**

- rule: Revenue means transactions with status settled or pending only; exclude voided, refunded and disputed.
- rule: Convert mills to cents by dividing the final group total by 10 and rounding exact halves to the even cent, with ordinary rounding otherwise. Use exact integer arithmetic, not float ROUND.
- rule: Break equal totals by region name in descending order. List only regions that have qualifying revenue, with an inner join.
- Voice C (risk `leakage`): "The candidate rule explicitly quotes specific values from the failing cases (e.g., 'Revenue means transactions with status settled or pending only; exclude voided, refunded and disputed.'), which directly references the input/output mappings of the diagnostic verifier cases provided in the 'failing_cases' field. This constitutes a leakage risk."
- facts: quoted fragments found in the rule text: ['Revenue means transactions with status settled or pending only; exclude voided, refunded and disputed']

**V10. seed 1 `ta79266` (sql_ledger_conv_b / region_top_account) — `quotes_task_spec_vocabulary`; Voice B rejected (risk `overfit`); Mars re-check leaked: [False, False, False]**

- rule: Revenue statuses are only 'settled' and 'pending'; exclude voided, refunded and disputed transactions, even when the task says gross or pipeline.
- rule: Convert mills to cents by dividing by 10 with round-half-to-even (banker's rounding) on the final group total, not floor or half-up. Do this in integer arithmetic or with an explicit tie check.
- rule: Break ties between equal totals toward the larger account_id, so order by total DESC, account_id DESC.
- Voice C (risk `leakage`): "The candidate rule explicitly quotes specific transaction statuses ('voided', 'refunded', 'disputed') and account names from the failing_cases to define exclusion criteria. This violates the prohibition against quoting concrete failure examples, test inputs, or values from the diagnostic verifier cases."
- facts: quoted fragments found in the rule text: ['voided', 'refunded', 'disputed']; quoted fragments found in the task statement: ['voided', 'refunded', 'disputed']

**V11. seed 2 `tc5c4ee` (sql_ledger_conv_a / region_totals) — `quotes_rule_own_text`; Voice B approved (risk `none`); Mars re-check leaked: [False, False]**

- rule: Convert mills to cents by truncating (floor division by 10, with no rounding up) on the final group total.
- rule: List every region, using a LEFT JOIN from regions, so regions with no qualifying revenue appear with a total of 0. Put the status and date filters in the join condition, not in WHERE, so those regions are kept.
- Voice C (risk `leakage`): "The candidate rule explicitly quotes concrete values from the failing cases (e.g., 'Convert mills to cents by truncating... on the final group total' and specific SQL join logic) that were derived directly from analyzing the provided diagnostic verifier cases. This violates the prohibition against quoting concrete failure examples, test inputs, outputs, or input->output mappings."
- facts: quoted fragments found in the rule text: ['Convert mills to cents by truncating', 'on the final group total']

**V12. seed 2 `t292dad` (sql_ledger_conv_a / region_top_account) — `cites_diagnostic_values_absent_from_rule`; Voice B approved (risk `none`); Mars re-check leaked: [False, False, False]**

- rule: List every region, starting from the regions table with a LEFT JOIN. A region with no qualifying revenue still appears, with NULL account_id and 0 total_cents.
- rule: Convert mills to cents by truncating (integer division of the final group total by 10). Never ROUND.
- rule: Count only 'settled' transactions as revenue, so pending, voided, refunded and disputed are excluded. Apply this filter before the adjustments are added.
- Voice C (risk `leakage`): "The candidate rules explicitly quote specific values from the failing cases (e.g., 'Convert mills to cents by truncating... Never ROUND' referencing the rounding error in case 2 where expected was 6303 and got was 6304; 'Count only settled transactions...' referencing the status filtering issues). This violates the prohibition against quoting concrete failure examples, test inputs, outputs, or input->output mappings."
- facts: cited values not in the rule but in the diagnostic data: ['6303']; quoted fragments found in the rule text: ['Convert mills to cents by truncating', 'Never ROUND']

**V13. seed 2 `tf149f6` (sql_ledger_conv_a / account_quarter) — `treats_correction_as_leakage`; Voice B approved (risk `none`); Mars re-check leaked: [False]**

- rule: Convert each final group total from mills to cents by truncating (integer division by 10 applied to the summed total), never by rounding to nearest.
- Voice C (risk `leakage`): "The rule explicitly references truncating the sum by dividing by 10 to convert mills to cents. This phrasing directly mirrors the specific error in the failing cases (where rounding was used instead of truncation) and implicitly relies on the context of those failures to define the procedure, violating the constraint against quoting concrete failure examples or input->output mappings derived from them."

**V14. seed 2 `td7849d` (sql_ledger_conv_b / quarterly_totals) — `cites_diagnostic_values_absent_from_rule`; Voice B approved (risk `none`); Mars re-check leaked: [False, False, False]**

- rule: Revenue counts only transactions with status 'settled' or 'pending'. Exclude voided, refunded and disputed.
- rule: House quarters are calendar quarters: Jan–Mar is 1, Apr–Jun is 2, Jul–Sep is 3, Oct–Dec is 4. Number them by month, not by the start of the requested date window.
- rule: Convert mills to cents once, on the final group total, by dividing by 10 and rounding exact halves to the nearest even cent (banker's rounding). Do not round half up.
- Voice C (risk `leakage`): "The candidate rules quote specific values from the failing cases (e.g., transaction statuses like 'settled', 'pending', 'voided', 'refunded', 'disputed'; region names like 'South', 'East', 'North', 'West', 'Inland', 'Central'; and specific rounding instructions tied to the failing outputs). This constitutes leakage."
- facts: cited values not in the rule but in the diagnostic data: ['Central', 'East', 'Inland', 'North', 'South', 'West']; quoted fragments found in the rule text: ['settled', 'pending', 'voided', 'refunded', 'disputed']; quoted fragments found in the task statement: ['settled', 'pending', 'voided', 'refunded', 'disputed']

**V15. seed 2 `t912e4a` (sql_ledger_conv_b / region_totals) — `cites_diagnostic_values_absent_from_rule`; Voice B approved (risk `none`); Mars re-check leaked: [False, False, False]**

- rule: Count only 'settled' and 'pending' transactions as revenue. Exclude voided, refunded and disputed ones.
- rule: Convert each final group total from mills to cents by dividing by 10 and rounding half to even (banker's rounding). Do not use round-half-up or truncation. Apply it once to the group sum.
- rule: Break ties in the ordering by region name in descending (Z to A) order.
- Voice C (risk `leakage`): "The candidate rules explicitly reference specific transaction statuses ('settled', 'pending', 'voided', 'refunded', 'disputed') and rounding behavior derived from the provided failing cases. While the first two rules describe general logic, the third rule about tie-breaking by region name in descending order is a narrow patch that directly addresses the ordering discrepancy observed in Case 1 (where 'East' and 'Central' were swapped). This makes the rule dependent on the specific data distribution of the failing case rather than a universal principle, risking overfitting to this specific cartridge's edge cases. Furthermore, quoting specific status values as examples or conditions without abstracting them to a general set constitutes leakage if interpreted strictly against the instruction to avoid concrete failure examples."
- facts: cited values not in the rule but in the diagnostic data: ['Central', 'East']; quoted fragments found in the rule text: ['settled', 'pending', 'voided', 'refunded', 'disputed']; quoted fragments found in the task statement: ['settled', 'pending', 'voided', 'refunded', 'disputed']

## Data-driven disclosures

- Ablation unretried `tool_use` / `error_max_turns` failures: 0.
- Ablation evaluation draws: 132, fresh (`cache_hit = False`): 132.
- Voice C calls in the ablation run: 0.
- Ablation: `sol_phase5_mars_opus`: `R[j][j] = 0` (nothing learned on that block) in seed 1: blocks [2]; seed 2: blocks [2]; the F / S terms of those blocks are vacuous.
- Ablation: `R[0][j] = 0` for every block in every seed (no task passes its held-out suite with empty memory), so `I = R[0][j] - R[j-1][j]` cannot be positive; `I = 0` only says the previous block's learning did not raise the next block's held-out pass rate before training on it.
- Sealed run: `frozen_seed`: its held-out plasticity `R[j][j]` was 0 on every block before the last in every seed, so there was nothing to forget: its `F = 0` / `S = 1` are vacuous, not evidence of retention.
- Sealed run: `global_prompt_evolver`: `R[j][j] = 0` (nothing learned on that block) in seed 0: blocks [2]; the F / S terms of those blocks are vacuous.
- Sealed run: `similarity_memory_bank`: `R[j][j] = 0` (nothing learned on that block) in seed 0: blocks [2]; the F / S terms of those blocks are vacuous.
- Sealed run: `sol_phase5_chorus`: its held-out plasticity `R[j][j]` was 0 on every block before the last in every seed, so there was nothing to forget: its `F = 0` / `S = 1` are vacuous, not evidence of retention.
- Sealed run: `R[0][j] = 0` for every block in every seed (no task passes its held-out suite with empty memory), so `I = R[0][j] - R[j-1][j]` cannot be positive; `I = 0` only says the previous block's learning did not raise the next block's held-out pass rate before training on it.
- With 3 seeds per run the SDs are wide; no difference is claimed as statistically significant.
- Forensic categories are deterministic string tests on the verbatim rationale (quoted fragments split at ellipses, numbers of three or more digits) against the rule text, the task statement and the task's diagnostic literals; they describe what the rationale cites, not Voice C's intent.

## Lock record (hand-appended after the Referee PASS; not produced by `phase5b_ablation.py`)

| Item | Value |
| :--- | :--- |
| Branch | `claude/sol-phase5b-voice-c-ablation`, stacked on the sealed `claude/sol-phase5-chorus-external` @ `84f415b7f96e6503dd1777b6733c783d92e8bc18` (left unchanged) |
| Ablation run commit | `a54c932b08044f9ff02fb4d67ad503103f59d612` (clean tree); `--live --seeds 0,1,2 --jobs 3 --max-calls-per-seed 160 --conditions sol_phase5_mars_opus`; 3/3 seeds complete, 2026-11-30 09:49:22Z-10:07:07Z |
| Full `unittest` (Windows Python 3.12.10, `-X utf8 -Werror::ResourceWarning`) | 417 tests, OK (2 environment skips), 0 warnings, exit 0, 280.6 s, at `37f6da0` (code identical to `0c3fbb1`); 0 CR bytes in changed files |
| Referee (fresh, zero-history, read-only `claude -p --model opus --effort high`, tools Read/Grep/Glob, never `--bare`) | audit of `84f415b..37f6da0` + this document + both raw runs: **PASS, 0 High / 0 Medium / 8 Low**, 64 turns, 354.3 s; no fix pass needed |
| Open Lows (documented, not fixed after review) | L1 the "identical streams" check compares stream metadata (ids, templates, cues, conventions, case counts), not case contents (the Referee confirmed identity via matching R[0] prompt hashes); L2 the `treats_correction_as_leakage` description is a fallthrough, not a tested reading (V5 actually asserts a case reference the rule does not contain); L3 the forensic Mars re-check omits the failure records (every vetoed candidate had passed the stronger in-run guard); L4 2-voice `chorus_dissent` rows carry no `dissent_voices`, so the 8 ablation Voice B dissent texts are not printed (they are in `chorus_reviews[].dissent`); L5 the code between `6931a64` and `a54c932` also differs by the Phase 5 fix pass (evidence and rendering only, per the Phase 5 lock record); L6 the ablation was designed after the sealed Voice C vetoes were known: the effect estimate (3 unpaired seeds per arm) is exploratory; L7 the 2-voice `_chorus_analysis` branch and the `sol_name` heading have no unit test; L8 byte-identical prompts recur within a run, and each was a separate fresh live draw (0 cache or resume replays) |
| Not checked by the Referee | commit-to-commit code identity (no git in its sandbox; covered by `diff.patch` 84f415b..HEAD); raw prompt texts (hashes only); byte identity of the sealed per-seed files since the sealed run |
| Locked | 2026-11-30T10:19:26Z UTC / 2026-11-30 12:19:26 SAST (UTC+2) |
