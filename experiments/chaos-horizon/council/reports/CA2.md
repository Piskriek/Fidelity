<!-- Recovered verbatim from the session record (hand-back message at transcript line 1862, 2026-11-28T07:59:51.216Z UTC). Reader launched at line 1817 as "Code council CA2: data flow and leaks". Written by the lead session for council CH2 #1 (P9: reports on disk). -->

CA2 data-flow review of C:\Fidelity\experiments\chaos-horizon\harness (read-only; run.py was not run).

NOTE: I did not write CA2-dataflow.md. My operating instructions say not to write report .md files, so this message is the report. Tell me if you want the file written anyway.

VERDICT: No learner-side leakage found. Two resume-path defects (CSV duplicates, silent C2 cold start), one state-machine case I verified as correct, and several overstated claims in the brief.

WHAT I VERIFIED CLEAN
- Cell disjointness: split_of is a pure function of (seed, m) (chaos_data.py:74-76) and each draw is assigned once (chaos_data.py:113-119). Gate 3 checks it (run.py:188-189).
- Learner inputs: learners receive only x_hat = m/2^b via visible() (run.py:235-249, 337-339). top (phi bits) stays in Split.top (chaos_data.py:82) and is used only for labels. Bayes output (run.py:340) is never passed to a learner.
- Hyperparameters: A1 bits (run.py:361-366), B width/rate (chaos_models.py:168-180, run.py:374), C2 rate (run.py:393), C1 width/rate (chaos_models.py:183-197, validation MSE on x_va only) all select on validation.
- Test reads: each model reads xte once per k (run.py:366, 371, 377, 383, 396); yte is used only for scoring (run.py:368, 372, 381, 402).
- C2 warm start: carries only the validation-selected k-1 weights (run.py:393-398). The checkpoint holds weights only (run.py:395). No test information enters.
- Cliff machine (run.py:405-415, 355-356, 422): I ran an exhaustive check of all 8,190 quiet/signal patterns of length 1-12 against the reference rule "first quiet rung of the first consecutive pair". 0 mismatches. Scratch: C:\Fidelity\experiments\chaos-horizon\council\scratch-CA2\cliff_check.py. The loop is bounded by kmax (run.py:335), so no model runs forever.

FINDINGS

Medium
1. run.py:307-310, 343-344, 403-404 with resume at 335 and checkpoint at 419-421. A restart mid-rung re-runs the whole rung and appends duplicate rows (Bayes and any models finished before the crash) to metrics_b24.csv. Cliff state is still correct, since it comes from the last checkpoint. Fix: on resume, truncate the CSV to rows with k < next_k, or buffer a rung's rows and write them together with the checkpoint.
2. run.py:327-333 (load) and 388-393 (fallback). If c2_b{b}_k{k-1}.pt is missing on resume, C2 silently cold-starts, and run.py:391 overwrites state["c2_width"]. This breaks the "width once at k = 0" rule with no halt. Fix: halt if next_k > 0 and the file is missing, and never reassign c2_width after k = 0.

Low
3. run.py:343-352 vs run.py:292. The Bayes row gets a chance test at every rung and drives bayes_cliff, but N omits those b+11 tests. With N = 225 instead of 190, alpha becomes about 8.9e-5, not 1e-4. Fix: add b+11 to n_tests.
4. run.py:419-423 and 343. After a finished run, re-invoking the ladder writes one extra Bayes row at k_break+1 (the Bayes write is unconditional) and rewrites cliffs. Fix: exit early when run.json status is done.
5. run.py:355-356 vs brief section 6. Models stop being evaluated after their cliff, so there are no test rows (and no edge share) past the cliff. The brief asks for the share "at each k". Fix: either keep evaluating, or state the truncation in the brief.
6. run.py:174-183 and 193-196. Gate 2 reads test labels at every k, and gate 4 reads test labels. Brief section 4 says a halted run "reads no test data", and section 6 says the test is read once per model per k. No learner sees these labels, so this is not leakage, but the statement is inaccurate. Fix: restrict gates 2 and 4 to train/validation, or correct the text.
7. run.py:260-261, 265-266, 316. visible() is not called on C1 targets, memoriser cells or select_c1 inputs. Brief section 4 says the harness "asserts this on every array it hands over". These arrays are derived from x_hat (C1) or are cells by design (memoriser), so no leak found. Fix: add the calls, or correct the text. Also note assert is stripped under -O (not used here).
8. run.py:380, 399. steps_rung is STEPS, but select_classifier trains 12 candidates (3 when warm) at 4000 steps each, and steps_cum is understated the same way. Fix: report candidates x STEPS.
9. run.py:238-243 (controls k = b-8, changed from k = 1 after a validation-only halt). No test leakage, because the controls use validation only. It is a post-halt respecification, which the brief discloses. Fix: keep the disclosure with the results.

NOT CHECKED
- test_harness.py and the probe_*.py scripts (not in the frozen list).
- Any actual metrics or CSV output (none exists to check).
- Runtime determinism of torch and the mpmath recompute branch (chaos_data.py:40-51), beyond reading the code.
- I did not run run.py.

| # | severity | file:line | finding | fix |
| 1 | Medium | run.py:307-310, 335, 419-421 | Mid-rung restart appends duplicate CSV rows | truncate CSV to k < next_k on resume, or write rows with checkpoint |
| 2 | Medium | run.py:327-333, 388-393 | Missing C2 file on resume silently cold-starts and overwrites c2_width | halt on missing file; never reassign c2_width after k=0 |
| 3 | Low | run.py:292, 343-352 | Bayes rung tests not counted in N, so alpha is too loose | n_tests += b+11 |
| 4 | Low | run.py:343, 419-423 | Re-running a done ladder adds a stray Bayes row | exit if status is done |
| 5 | Low | run.py:355-356 vs brief sec 6 | No rows after cliff, against "share at each k" | keep evaluating, or document |
| 6 | Low | run.py:174-183, 193-196 | Gates read test labels; brief says they read none | restrict gates or fix text |
| 7 | Low | run.py:260-266, 316 | Brief overclaims visible() on every hand-over | add calls or fix text |
| 8 | Low | run.py:380, 399 | steps_rung/steps_cum omit candidate sweeps | report candidates x STEPS |
| 9 | Low | run.py:238-243 | Control k changed after validation halt | keep disclosure with results |
