<!-- Recovered verbatim from the session record (hand-back message at transcript line 3850, 2026-11-28T09:46:36.882Z UTC). Reader launched at line 3729 as "Code council CG1: claims, pass 7". Written by the lead session for council CH2 #1 (P9: reports on disk). -->

Claim-strength review, pass 7 (Set A). Read-only. No run.py, git, network or installs. Paths are relative to C:\Fidelity\experiments\chaos-horizon\.

HOLDS (checked against records): 36 tests (test_harness.py has 36 def test_; unit_tests.log "Ran 36 tests OK"). 25 ledger rows, 19 with logged_afterwards (lines 1-11, 13-20). Gate figures match results/gates_b24_s20261128.json (45,000 label checks, 0 mismatches; 1,403/10 near-boundary; max |z| 2.059/2.865/2.843; Bayes 0.99628; gate 4b 50.10 %, z 0.36). N = 236 and alpha 8.47e-5 (run.py:611-614, 26 checks). Bayes table matches gate0/bayes_exact.log to 0.01 pt; b=16 vs b=24 max gap 0.107 pt (claim: 0.12). Sweep, mechanism2 and shuffle_null numbers match their JSON (B 59.0 %, 7/8; C1 52.1 %, 4/8; C2 52.9 %, 7/8). Planted z 176.44 and 7.8 are in archive_20261128T091030Z_prepare/controls_b24_s20261128.json. The ~7 % figure is 1-(1-0.0027)^26 = 6.8 % (labelled inference, arithmetic fine). Cliff, verdict and stop rules match run.py:556-573 and 780-790.

FINDINGS:

1. High. run.py:660-663 (else branch of phase_ladder), run.py:748, 768. Brief section 11 says "no result can be erased from now on"; section 7 says dropped rows are archived. If a ladder is killed during rung 0, next_k stays 0. On resume the else branch reopens metrics_*.csv with "w" and no archive, so partial rung-0 rows are lost. B and C2 checkpoints for that rung are overwritten without archive. test_harness.py:361-379 pauses after rung 0 (next_k=1), so this path is untested. Numbers would be redone identically, so the loss is partial rows only, but the guarantee as written is false. Fix: archive existing metrics and checkpoints before truncating or overwriting; add a kill-at-rung-0 test.

2. Medium. results_ledger.jsonl has one archive row (line 24). commands.log:21 and :24 record two more archives (091030Z, p16676) with no ledger row. Brief section 11 says "archives are logged in the ledger". Fix: append marked backfill rows and say which code versions log archives.

3. Medium. Brief line 3 ("the owner chose ... 8, 12, 16, 20") and the section 11 "Owner's decision" row. Section 10 itself says the owner "pasted a reply drafted for them"; only section 10 carries [reading]. ledger line 22 verdict is "DECIDED". Fix: header says the owner sent a drafted reply adopting the set [reading]; verdict "ADOPTED".

4. Medium. Brief section 5a and section 11 repeatability row ("identical with 4 and 1 threads and across processes"). determinism_probe2.log covers one trainer (probe_determinism2.py:20-26: width 64, rate 3e-3, float32 warm chain, cross-process at threads=1 only). C1 (float64), A2 (L-BFGS) and per-k selected B/C2 are untested. "came from different starting weights, not threads" is inferred from determinism_probe.log:1, which was never rerun seeded at the same settings. Fix: scope the sentence; run the seeded probe for C1 and A2 at both thread counts and across processes.

5. Low. Section 10 "clean false-halt rate was 0 %, 0 %, 2 %, 0 %". These are 0/200 counts (shuffle_sweep_b24.json, logistic only); the 95 % upper bound on 0/200 is about 1.5 %. Fix: write "0 of 200".

6. Low. Section 5 says ledger rows carry "the code hash and seed". 19 backfilled rows have no code_sha256 (lines 1-11, 13-20). Fix: say so.

7. Low. Section 10 quotes the same question two ways ("Which k set should..." and "Which k values should..."). Fix: one exact quote.

8. Low. Sections 4 and 11: "spread about 9 points" for C1 shuffles. That is the SD (0.0895); the range is 42.7-73.3 % (shuffle_null_b24.json). Fix: "SD 8.9 points".

9. Low. Section 6: "502 above half at 9.05e-5" uses the superseded N = 221 alpha. At 8.47e-5 the threshold is slightly higher (about 503 by normal approximation, not computed). Fix: recompute.

10. Low. Section 5a "1 thread ... costs nothing" and section 7 "under 500 MB" are unmeasured. Fix: measure, or mark [proposal].

11. Low. run.py:264-265, 669; test_harness.py:284. peak_mb is the process-wide peak working set written on every row, and the test asserts only > 1.0 MB. The memory column is real but is a running high-water mark, not per-learner. Fix: say so.

12. Low. Section 11 "end-to-end unit tests ... (36 tests)": 36 is the whole suite; the RunControl group is 9 (test_harness.py:255-411). Fix: "9 of 36".

NOT CHECKED: CA5 planted-leak figures (22,499/45,000; 30 of 40; 0 of 40 copies); B4 cliff probabilities (78.7/7.0/13.7 %); owner wording beyond ledger line 22 (no transcript); D: lock claims; C1 clipping; whether unit_tests.log ran on the current code hash (its mtime matches pass 6, but the log has no hash); G12 depth figure taken from the log only.

| # | severity | file:line | claim | finding | fix |
|---|---|---|---|---|---|
| 1 | High | run.py:660-663, 748, 768 | "no result can be erased" (s.11, s.7) | rung-0 resume truncates metrics CSV, overwrites checkpoints, unarchived; untested | archive before truncate/overwrite; kill-at-rung-0 test |
| 2 | Medium | results_ledger.jsonl:24; commands.log:21,24 | "archives are logged in the ledger" (s.11) | 2 of 3 archives have no ledger row | backfill marked rows; state which code logs |
| 3 | Medium | brief line 3; s.10; ledger:22 | "the owner chose 8,12,16,20" | owner pasted a drafted reply; only s.10 says [reading] | say so in header; verdict ADOPTED |
| 4 | Medium | s.5a; s.11; determinism_probe2.log; probe_determinism2.py:20-26 | repeatable with 4/1 threads and across processes | one trainer, threads=1 cross-process only; cause inferred | scope claim; seeded probe for C1 and A2 |
| 5 | Low | s.10; shuffle_sweep_b24.json | "clean false-halt rate 0 %" | 0/200 counts, logistic only | write "0 of 200" |
| 6 | Low | s.5; ledger lines 1-11, 13-20 | rows carry code hash and seed | 19 rows lack code_sha256 | say so |
| 7 | Low | s.10 | owner-question quote | two different wordings | one exact quote |
| 8 | Low | s.4, s.11; shuffle_null_b24.json | C1 "spread about 9 points" | that is SD; range 42.7-73.3 | "SD 8.9 points" |
| 9 | Low | s.6 | "502 above half at 9.05e-5" | superseded alpha | recompute at 8.47e-5 |
| 10 | Low | s.5a, s.7 | 1 thread costs nothing; under 500 MB | unmeasured | measure or mark [proposal] |
| 11 | Low | run.py:264-265, 669; test_harness.py:284 | peak_mb memory column | process high-water mark; test only > 1 MB | say what it measures |
| 12 | Low | s.11 | "end-to-end unit tests (36 tests)" | 36 is whole suite; 9 are RunControl | "9 of 36" |
