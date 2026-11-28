<!-- Recovered verbatim from the session record (hand-back message at transcript line 2258, 2026-11-28T08:22:23.833Z UTC). Reader launched at line 2179 as "Code council CB2: skill compliance on code". Written by the lead session for council CH2 #1 (P9: reports on disk). -->

CB2 compliance review (harness code and records, lens: sq-distortion-check Checks 0-15 and laws P3, P5, P7, P9, P12-P14). Not written to CB2-skill-code.md: my standing instructions say to return reports as the final message, not as .md files, so the caller should save this text if the file is still needed. Scratch probes are in C:\Fidelity\experiments\chaos-horizon\council\scratch-CB2\ (probe_cb2.py, probe_ceiling.py). Nothing under results\ was written and run.py was not run.

Verdict: no High defects. One Medium (a post-hoc control change not recorded in the controls file). Everything else is Low. Every number I compared between gates/controls JSON and BRIEF §4 and §6 matches, except the rounding noted in row 9.

Checked and met:
- Check 1 recount: N = 6x35 + 11 = 221 (run.py:409), alpha = 0.02/221 = 9.05e-5 (run.py:410), 11 control checks (run.py:37, 5+5+1).
- Check 2 sums: exact cell weights sum to 1.000000000 (probe_ceiling).
- Check 3 precision: float32 for B/C2, float64 for C1 (run.py:336, 360, 462) as BRIEF §5a says. labels() bit positions verified against label_exact for k=0..62, 0 mismatches on 300 draws per k.
- Check 8 boundaries: cliff is quiet when p >= alpha (run.py:548), matching BRIEF §6. Gate 2 and control band use <= (run.py:275, 325), matching "within/outside". binom returns 1.0 when 2*lo == n (chaos_stats.py:22-23).
- Check 9 seams: npz keys written at run.py:256 and read at run.py:188. Checkpoint keys written at run.py:455, 516, 536 and read at run.py:461, 471.
- P3/P5/P9: absolute paths (run.py:25-35), atomic writes (run.py:67-85), missing-C2-checkpoint halt (run.py:467-470), lock removal (run.py:614-616), no writes outside results (run.py:35).
- Numbers: draws 262,144; 1,403 near-boundary cases and 10 recomputed; 0 overlaps; bayes_acc 0.99628 (reproduced from the npz); band +-0.00850; z 176.44 and 7.8; halted-run values 61.0/68.6/69.7 match pre_fix_1/controls_b24.halted-1.json; 674 dropped rows gives base 0.49847 (130,398 rows in shuffle_mechanism_b24.json).

Findings:

| # | severity | check or law | file:line | finding | fix |
|---|---|---|---|---|---|
| 1 | Medium | Check 15, P2 record | run.py:338-344; results/controls_b24_s20261128.json (settings block); BRIEF §4 control 1 | The shuffle control moved from k=1 to k=b-8 after the k=1 run halted (logistic 0.60983 z=38.76; C2 0.68588; C1 0.69748). The change is disclosed in code and BRIEF, but the controls record the gates rely on has no field for it. | Add a deviations field to the controls JSON citing the halted record and the reason. Mark the k choice [reading] in BRIEF. |
| 2 | Low | Check 15 calibration | results/shuffle_null2_b24.json (A2_logistic) | 1 of 50 clean shuffles fell outside 3 SE (max_abs_z 3.08; sd 0.00305 vs se 0.00283). The nominal false-halt rate is 0.27%. With 50 draws this is not significant, but the band is not calibrated. | Run about 500 shuffles and record the measured false-halt rate in the controls file. |
| 3 | Low | Check 4, Check 5 | chaos_stats.py:36-43, 53 | One cluster gives p = 0.3173 for any n (probe: all-ones n=1000 gives z=1.0). test_vs_chance then reports quiet. Not reachable here (64,412 test clusters). | Return NaN or raise when fewer than 2 clusters. |
| 4 | Low | Check 5 | chaos_stats.py:58-63 | se_half on empty input returns NaN with a RuntimeWarning, with no guard. | Raise ValueError when n == 0. |
| 5 | Low | Check 5, Check 9 | chaos_models.py:37-62 | Lookup.predict before fit raises AttributeError on keys. fit on empty data then predict raises IndexError (probe). Not reachable in the harness. | Add an explicit fit-first error and an empty-fit path that returns the coin. |
| 6 | Low | Check 8, Check 12 | test_harness.py:28-35 (k range(45), so k=62 untested); :122-151 (cells 1..2^b-1 only); chaos_stats.py:71-72 (one-class NaN untested) | Edge cases are verified only by my probe: labels k=62 correct, m=0 and m=2^24 posterior correct, k=63 raises. None are in the unit tests. | Add these cases to test_harness.py. |
| 7 | Low | Check 12 | harness/unit_tests.log; results/commands.log | unit_tests.log has no date or command, and commands.log has no entry for the unit test run. | Log the command and timestamp for each test run. |
| 8 | Low | Check 12 | run.py:277-281; results/gates_b24_s20261128.json gate2_base_rate | Only k=0, 1, 34 rows are stored. The pass across all k is a boolean with no max |z| per split. | Store max |z| per split across all k. |
| 9 | Low | Check 15, Check 3 | BRIEF §6 ("about 50% +- 0.77%") | 0.77% uses the iid SE of 1/512. The clustered worst-case test SE is 0.002007, which gives 0.79%. | State which SE the line uses. |
| 10 | Low | Check 15 | BRIEF §6 (Bayes ceiling <= 50.02% at b+10, 50.00% at b+20) | Exact computation over all 2^24 cells gives 50.016% (k=34) and 50.000% (k=44), so the claim holds. Measured Bayes accuracy on val at k=34 is 50.20% and on test at k=44 is 50.34%, within about 1 SE (0.28%). No gate checks Bayes at these k. | Label the ceiling "exact-computed" and add a Bayes check at k=b+20 beside gate 4. |

Did NOT check: I did not run run.py or the ladder phase, and I did not review the full shuffle_null, shuffle_mechanism or determinism logs beyond the fields cited. I did not check chaos_bayes at b other than 24, or float64 error at k near 44 beyond the exact-ceiling match. I did not re-run the unit tests. I did not check the vendored fidelity_fractal seal, BRIEF §1-3 and §8-9, or council\disposition.md. Checks 10, 13 and 14 were judged not to apply to this code.
