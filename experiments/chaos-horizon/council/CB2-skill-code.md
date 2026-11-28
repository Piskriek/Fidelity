# CB2 — skill compliance of the harness code (code council pass 2, Lens Set B)

Saved by the director from the reader's message (the reader returned it as a message only). Haiku reader; run.py not run;
scratch probes in `scratch-CB2\` (probe_cb2.py, probe_ceiling.py).

**Verdict:** no High defects; one Medium; the rest Low. Every number compared between the gates/controls JSON and brief
§4/§6 matches. Met: recount (N = 6 × 35 + 11 = 221, alpha 9.05e-5, 11 control checks), sums (exact cell weights sum to
1.000000000), precision (float32 B/C2, float64 C1; labels vs label_exact for k = 0..62, 0 mismatches), boundaries
(quiet when p >= alpha; bands use <=), seams (npz and checkpoint keys), P3/P5/P9 (absolute paths, atomic writes, C2
halt, lock removal), recorded numbers (262,144 draws; 1,403 near-boundary cases; bayes_acc 0.99628 reproduced; band
±0.00850; z 176.44 and 7.8; halted values 61.0 / 68.6 / 69.7; 674 rows → 0.49847).

| # | Severity | Check | file:line | Finding | Fix |
| :- | :- | :- | :- | :- | :- |
| 1 | Medium | 15, P2 | run.py:338-344; controls JSON | Control-1 move disclosed in code and brief but not in the controls record | Add a deviations field; mark the k choice as an open owner decision |
| 2 | Low | 15 | shuffle_null2_b24.json | 1 of 50 clean shuffles outside 3 SE; band calibration not measured | ~500 shuffles; record the false-halt rate |
| 3 | Low | 4, 5 | chaos_stats.py:36-43, 53 | One cluster gives p = 0.3173 for any n | Return NaN / raise below 2 clusters |
| 4 | Low | 5 | chaos_stats.py:58-63 | se_half on empty input gives NaN | Raise |
| 5 | Low | 5, 9 | chaos_models.py:37-62 | Lookup.predict before fit, or after an empty fit, raises an unclear error | Explicit errors / coin path |
| 6 | Low | 8, 12 | test_harness.py | k = 62, m = 0 and m = 2^b, one-class AUC not unit-tested | Add tests |
| 7 | Low | 12 | unit_tests.log, commands.log | Test runs not timestamped or logged | Log each test run |
| 8 | Low | 12 | run.py:277-281 | Gate 2 stores only k = 0, 1, 34 rows | Store max |z| per split |
| 9 | Low | 15, 3 | brief §6 | ± 0.77 % uses the plain SE; the clustered worst case gives ± 0.79 % | Say which SE |
| 10 | Low | 15 | brief §6 | Bayes at k = b + 20 not checked in-run (exact 50.000 %; measured 50.34 % on test, within ~1 SE) | Add a Bayes check at k = b + 20 |

Not checked: the ladder phase; full shuffle/determinism logs; chaos_bayes at b ≠ 24; vendored seal; brief §1–3, §8–9.
