<!-- Recovered verbatim from the session record (hand-back message at transcript line 2637, 2026-11-28T08:40:56.233Z UTC). Reader launched at line 2551 as "Code council CC2: data flow, pass 3". Written by the lead session for council CH2 #1 (P9: reports on disk). -->

CC2 data-flow review (pass 3, lens: end-to-end data flow and leakage). Read-only. I did not write the report file, because the standing instructions forbid report .md files; this message is the report.

**Verdict:** no leak of phi, top bits, validation or test labels into any learner's fit was found. Two Medium findings concern run-control integrity: the significance threshold can change mid-ladder, and controls can be rewritten under live ladder progress.

**Checked and holds (file:line):**
- Learner inputs: every fit gets `x_hat` plus labels from `cd.labels(sp[s].top, k)` (run.py:381-416, 525-528). `top` is loaded (run.py:221) but never handed to a learner. `visible()` (run.py:200-209) asserts dtype, range, 0/1 labels and `x == m/2^b` on the arrays passed. It does not prove which arrays a call receives.
- Model seeding: `make_mlp(..., seed=)` (chaos_models.py:121-126) and `train_mlp` (chaos_models.py:132-133) re-seed the global torch RNG on every call. No RNG state carries between rungs or splits. Lookup and Memoriser are deterministic (chaos_models.py:57-64, 85-90).
- Selection: A1 bits (run.py:549-557), B (run.py:563-570), C2 (run.py:578-592) and C1 seed (run.py:499-509, chaos_models.py:194-208) choose on validation only. The test split is read once per learner per rung. Bayes (run.py:529-531) is an oracle with no selection.
- C2 warm start (run.py:583-584, 516-522) carries weights chosen on validation at rung k-1 into rung k. This is validation-to-validation flow with no test or label leak.
- Shuffle controls (run.py:387-401) permute training labels and C1 targets only; validation labels stay unshuffled. The planted-leak rows use validation labels by design.
- Prepare ordering (run.py:282-293): it deletes DERIVED files, including `controls_` and `gates_`, before rewriting the `.npz`. Controls therefore cannot outlive a data rebuild that goes through prepare.
- Resume (run.py:472-483): rows with k >= next_k are dropped, which also drops Bayes rows. State is written once per rung (run.py:611-613), so a cliff set mid-rung is redone. Missing metrics CSV halts (run.py:473-474). Missing C2 checkpoint halts (run.py:517-519).
- Cliff machine (run.py:534-543, 597-607, 545-546): two consecutive quiet rungs; the confirming rung is the single row past the cliff; anti-correlation resets the count. Matches the brief §6.

**Findings:**

| # | severity | file:line | finding | fix |
|---|---|---|---|---|
| 1 | Medium | run.py:453-454 and 456-460 vs 462-469 | `n_tests` and `alpha` are recomputed from the live controls file on every invocation. The copies saved in state (run.py:459) are never read back. `config_` is written once and can disagree with the controls actually used. A changed shuffle set therefore moves alpha between rungs of one ladder. | Read `alpha` and `n_tests` from state. Halt if `control_checks` or `shuffle_ks` in the controls file differ from `config_`. |
| 2 | Medium | run.py:353-360, 427 with 666 and 444-447 | `phase_controls` checks only gates, then rewrites `controls_` even when ladder progress or a cliffs file exists. `--phase all --shuffle-k-offsets X` with a different X reruns controls and then resumes the old ladder state. A failing rerun also overwrites a passing controls file before it halts. | Halt in `phase_controls` and `phase_ladder` when `ladder_state_`, `metrics_` or `cliffs_` exist for this tag, unless `--fresh`. |
| 3 | Low | run.py:358, 441 | `read_json` on a missing gates or controls file raises and records "crashed", not a clean halt. | Check existence first and halt with a reason. |
| 4 | Low | run.py:476-477, 510 | An empty metrics CSV gives IndexError on `rows[0]`. A missing `c1_seed_*.pt` on resume gives a raw crash. | Halt with a named reason in both places. |
| 5 | Low | run.py:306-311 | Gate 2 reads base rates of the test labels before any model runs. No learner is involved and nothing is selected, so this is not a leak, but it contradicts the wording "no ... test split before the ladder". | Note it in the brief. |
| 6 | Low | run.py:597-607, 614-615 | The stop rule decides on test p-values, so the number of rungs read is data-dependent. The union bound on `n_tests` covers the count, not the adaptive stop. | State in §6 that the bound is on the count of tests, not on adaptive stopping. |
| 7 | Low | run.py:638-642 | `_passed(controls)` does not check that the controls file came from the current gates or data. This is safe only because of the ordering in finding-free row 282-293. | Add a data hash to the gates and controls records. |
| 8 | Low | run.py:200-209 | `visible()` checks values, not call sites. The C1 target array (run.py:399-404) is not passed through it. | Acceptable; note the limit. |

**Not checked:** I did not run any Python, the harness, or the gate and control records. I did not read `results\`, `BRIEF` §9-10 council disposition files, `chaos_models.py` beyond lines 1-209 as shown, or the numerical correctness of the statistics (only their data flow). I did not verify torch's `weights_only` behaviour, cross-process determinism, or the stated results figures.
