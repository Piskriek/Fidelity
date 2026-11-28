<!-- Recovered verbatim from the session record (hand-back message at transcript line 2234, 2026-11-28T08:21:15.317Z UTC). Reader launched at line 2178 as "Code council CB1: goalpost audit". Written by the lead session for council CH2 #1 (P9: reports on disk). -->

CB1 goalposts review (read-only). Full report also written to C:\Fidelity\experiments\chaos-horizon\council\CB1-goalposts.md.

Verdict: one change was made because a check failed and moved a pinned control parameter without asking the owner: control 1 moved from k = 1 to k = b - 8 = 16. The diagnosis of the k = 1 failure is measured and holds. The choice of k = 16 does not: it was picked from validation control outcomes, its evidence ran under settings the final control does not use, and the brief still says shuffled learners "centre" on 50 %.

Strongest case against the director: the halt (pre_fix_1/controls_b24.halted-1.json, shuffle k=1: A2 z 38.8, C2 65.6, C1 69.7) was a failed control. Brief §4 says a halt means "look, not leak". The director then ran probes scoring shuffles on validation (probe_shuffle_null2.py uses yva and K = B-8), tried one replacement k, and moved the control to where it passed. Brief §4 says "no selection on validation for controls", which is not true for k.

Concessions: the mechanism is measured (shuffle_mechanism_b24.json: share above half 1.0 to 0.0 when the base rate moves below 1/2), and k=1 labels are one band in x, so the k=1 shuffle was not a true null. Moving the control is defensible; choosing the replacement k without the owner is not. Thread change, gate-4 move, self-tests, near-boundary scan and A1=b bits each tighten or match the brief. Alpha 1e-4 to 9.05e-5 changes power by under 1 %.

Findings:
- F1 (High) control 1 k: run.py:345 uses b-8; run.py:338-344 cites three JSONs. Evidence differs from the final run: probe_shuffle_null2.py uses 4 threads, Lookup(22), validation labels; final run uses 1 thread (run.py:311) and A1_bits 24 (controls_b24_s20261128.json settings). Only k=16 was probed, no sweep.
- F2 (Medium) "centre" overstated: shuffle_null2_b24.json A2 mean 0.50232, share above half 0.82, max_abs_z 3.08. Mean about 5.8 SE above 0.5 (rough: shuffles share validation labels). B, C2, C1 have 4 shuffles each.
- F3 (Medium) moved control has no in-run power check: planted self-tests (run.py:368-375) cover only k=b+20. The "1 in 3 4" figure is from CA5 at an unstated k.
- F4 (Medium) threads 4 to 1 was made because determinism_probe.log showed 0.0298 difference at 4 threads. Fixed within a process; cross_process_probe.log shows different hashes and accuracies across processes with set_num_threads(1). Brief §5a discloses this; run.py:311 and :395 still say "bit-reproducible".
- F5 (Medium-Low) probe_shuffle_mechanism.py drops 674 label-1 rows (changes data and base rate, one k, one seed); "cause now measured" is stronger than that supports.
- F6 (Medium) brief change notes cover only k and threads. Gate 4 move, N/alpha, A1 bits, self-tests and near-boundary scan appear only in disposition.md.
- F7 (Medium) disposition.md does not reproduce the pre-change v3 text as the task states; it holds a change table only. No BRIEF.v1 or v3 copy in council\. prepare deletes derived configs (run.py:245), so pre-fix N and alpha are unrecoverable.
- F8 (Low) disposition timestamps off: halt listed ~09:55 SAST, file says 09:33 SAST.
- F9 (Low) two passing 4-thread k=16 control runs before code fixes (pre_fix_1/controls_b24.pass-4threads.json, controls_b24.json) are not mentioned in the brief.

Table (change | made because a check failed | weaker/equal/stronger | disclosed):
1 High, control 1 k 1 to 16 | yes | weaker (unmeasured power) | brief and disposition; owner not asked
2 High, evidence at 4 threads, A1 22 bits, validation-scored | basis for #1 | settings differ from final | no
3 Medium, "centre" claim | n/a | n/a | partly
4 Medium, no self-test for moved shuffle | no | weaker | no
5 Medium, threads 4 to 1 | yes | stronger within process | partly
6 Medium, mechanism "measured" | n/a | n/a | yes
7 Medium, change notes incomplete | no | n/a | disposition only
8 Medium, pre-fix baseline and N unrecoverable | no | unknown | no
9 Medium, N 221, alpha 9.05e-5 | no | equal | disposition only
10 Low, gate 4 test to validation | no | stronger | disposition only
11 Low, A1 bits 22 to b | no | stronger or equal | disposition only
12 Low, near-boundary scan | no | stronger | yes
13 Low, two passing 4-thread runs | no | n/a | no
14 Low, timestamps | n/a | n/a | no

Owner decision still open: whether control 1 should sit at k=16 or elsewhere.

Not checked: did not run run.py or probes; did not recompute 5.8 SE or N beyond run.py:409-410; did not read chaos_models/data/stats internals; did not read CA1-CA5 or B-series council files, so CA5's "3 in 4" and disposition counts are unverified; no git or network used.
