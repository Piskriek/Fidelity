<!-- Recovered verbatim from the session record (hand-back message at transcript line 3562, 2026-11-28T09:34:28.525Z UTC). Reader launched at line 3469 as "Code council CF2: skill compliance, pass 6". Written by the lead session for council CH2 #1 (P9: reports on disk). -->

COUNCIL PASS 6, lens: sq-distortion-check compliance (SKILL.md v9.6, laws P1-P14, checks 0-15, section 5). Read-only. I wrote one scratch script, council/scratch-CF2/hash_check.py, and ran it with -I -B. It computes hashes only.

VERIFIED (met)
- Current code hash 181f4e40... (five harness files, same method as run.py:102-107) equals gates and run-record code_sha256. Data hash 3f66d86d... equals the gates record. The unit log (09:26:35Z) and gates (09:26:50Z) ran on the same code.
- Gate numbers match results/gates_b24_s20261128.json: 1000 samples / 45000 labels (gate1); 1403 near-boundary cases, 10 recomputed, 0 mismatches (gate1b); max|z| 2.059/2.865/2.843 (gate2); 0 cell overlap (gate3); Bayes val 0.99628 (gate4); 0.50101, z 0.36 (gate4b); 262144 draws.
- N = 6*35 + 26 = 236 and alpha = 0.02/236 = 8.47e-5 (run.py:594-597). 221 gives 9.05e-5. Both match the brief.
- 31 'def test_' in test_harness.py; unit_tests.log says 'Ran 31 tests ... OK'.
- Sweep figures in BRIEF s4/s10 match shuffle_sweep_b24.json: k1 52.5%, k2 55%, k4 37.5%, k8 0, k12 0, k16 2% (4/200), k20 0; 79% above half at k16; val base 50.12% (k16) and 49.79% (k12); 29.5% above at k12.
- Ledger has 19 logged_afterwards rows, as the brief says.
- archive() (run.py:224-240): microsecond stamp, pid, exist_ok=False (229-231). The run-record copy is taken before overwrite: the archived record is pid 32600 from the 09:10 prepare.
- Argument checks come before the lock: parse_shuffle_ks, --fresh with ladder, missing k (run.py:841-866), then lock at 867. k-set reuse is keyed to code and data hash (851-855).
- glob.escape and exact-seed matching (run.py:87; test_harness.py:299-306).
- Non-finite outputs raise FloatingPointError (chaos_models.py:118, 161, 177; chaos_stats.py:74) and are caught and halted (run.py:890-893).
- The archived 08:50 gates/controls files match the backfilled ledger values (planted z 176.44, copy 7.8, 1403/10, gate4b 0.50101).

FINDINGS
| # | severity | check or law | file:line | finding | fix |
|---|---|---|---|---|---|
| 1 | Medium | Check 15, Check 12 | BRIEF.md:190-191 | 'Current run: z = +176 (each k) and +7.8' comes from the archived pass-3 controls (archive_20261128T091030Z_prepare/controls_b24_s20261128.json, code b0a3dffd49b4). The current code (181f4e) has no controls record and the ladder has not run. | Label it as archived pass-3 evidence. |
| 2 | Medium | Check 12 (UNSUPPORTED), Check 14 | run.py:841-866, 890-893, 778-782; test_harness.py:255-306 | No test runs main(): refusals, FloatingPointError halt, pause exit 4, stop row. The archive test sets CURRENT b=None (test_harness.py:289-297), so the run-record copy is untested. 'A bad or missing k changes nothing' (BRIEF.md:351) rests on a hand-typed ledger row (backfill_ledger2.py:40-41). | Subprocess tests of run.py with a temp RESULTS folder: missing k, k=0, --fresh with --phase ladder, synthetic NaN halt, pause exit 4. |
| 3 | Medium | P3 record integrity | results/commands.log 09:10:42 line; backfill_ledger2.py:40-41; run.py:864-868 | commands.log records a locked controls run with flags at 09:10:42. The ledger records the same time as a pre-lock refusal with no k. Current code logs only after the lock (868), so it cannot have logged a refused run. The archived run record (updated 09:10:41, phase prepare) shows no controls step, which supports the refusal. backfill_ledger2 itself is not in commands.log. | Reconcile from console output; append a correction; log backfill runs. |
| 4 | Medium | Check 12, Check 14 | run.py:539-556, 758-768, 615-639 | The cliff state machine, verdicts() and ladder resume have no tests and there is no dry run. The KEEP/PRUNE rule is unexercised. | Unit tests on synthetic state: cliff at d=0/1/2, censored cases; a resume test that drops an unfinished rung. |
| 5 | Medium | P2 dual counts, Check 15 | BRIEF.md:179-180, 325; run.py:530-532, 56-57 | The false-halt rate is measured for logistic only (shuffle_sweep_b24.json, learner A2_logistic). At k16 logistic had 2% outside band and max|z| 3.08. B, C1 and C2 at k8-20 are unswept. 26 checks run, and any halt needs the owner's word. The brief gives the correction (325) but no number. | Sweep the other four learners at 8,12,16,20 first, or state the expected halt probability. |
| 6 | Low | Check 1, P7 (overclaim) | run.py:621-639 (only a count is logged, 634); run.py:655-660; BRIEF.md:351, 286 | 'No result can be erased' is overstated. Resume deletes metrics rows of the unfinished rung without archiving them, and overwrites an orphan c1 seed without archiving. | Archive dropped rows to a file, or narrow the claim. |
| 7 | Low | P5, P9 | BRIEF.md:255; run.py:52-53 | The documented command redirects with '>' to ladder_console.log. That file is not archived or in DERIVED, so each re-run overwrites the earlier console log. | Use '>>' or a timestamped name; add it to the archive set. |
| 8 | Low | P3 (lock ordering) | run.py:850-866 vs 867; 870-880 | The phase plan and data hash are read before the lock. The plan can be stale if another run releases the lock in that window. | Compute the plan after acquire_lock. |
| 9 | Low | Check 9 (state record) | run.py:172-174 | run_state pops reason and detail on running/ok, but not next_step, so a stale next_step survives a later ok. | Pop next_step with reason. |
| 10 | Low | Check 14, P9 | council/ listing; BRIEF.md:302-312 | Reader reports for CC2-CC4, CD3 and CE1-CE4 are not on disk. Only disposition.md summarises them. | Save the raw reader outputs under council/. |
| 11 | Low | P3, Check 12 | harness/backfill_ledger2.py:17-41 | Hand-typed values for the 08:09 and 08:35 rows cannot be checked because those files were deleted. The 08:50 rows match archived files. The brief labels this correctly. | None beyond #3. |

NOT CHECKED: gate0 logs and their numbers (BRIEF s3 table, the B4 figures, '0 of 40'); shuffle_null and shuffle_mechanism JSON; disposition.md content; vendor seal; contents of other council scratch folders; numerical correctness of the Bayes maths beyond reading the code. I did not run the harness, unit tests or any experiment, and did not touch D:, git or the network.
