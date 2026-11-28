<!-- Recovered verbatim from the session record (hand-back message at transcript line 3825, 2026-11-28T09:45:11.092Z UTC). Reader launched at line 3730 as "Code council CG2: data flow, pass 7". Written by the lead session for council CH2 #1 (P9: reports on disk). -->

Pass 7, lens: end-to-end data flow and leakage. Reviewed read-only: harness\run.py (all 948 lines), chaos_data.py, chaos_models.py, chaos_stats.py, chaos_bayes.py, plus results\ listing, run record, ledger and commands.log tails. Ran one read-only check script (council\scratch-CG2\codehash_check.py, created by me): the current harness code hash equals the gates record (de06a8a3…), and the data file hash equals gates data_sha256 (3f66b86d…). I did not run run.py, and I did not execute the resume paths; findings 1-3 come from reading the code.

Confirmed clean (with file:line):
- Learner inputs: learners get only xtr/xva/xte as x_hat (run.py:498-520, 707-710), labels for train and validation (run.py:707-709), and cells only for Memoriser (run.py:525). chaos_data.Split.top is never passed on. visible() enforces x_hat = m/2^b (chaos_models/run.py:281).
- Test labels: yte is used only for scoring (run.py:712, 777). Selection uses validation only: A1 bits (734-738), select_classifier (chaos_models.py:185-197), select_c1 (200-212).
- Test reads: one write_row per model per rung (run.py:714, 778); a finished learner is skipped (728-729).
- Frozen alpha: state holds n_tests and alpha (run.py:614, 617); reload refuses a changed control count or k set (604-609); config_ is written only when missing (619).
- Hash pairing: controls check gates code/data (463-468); ladder checks controls code/data and k set (585-590, 604-609). The phase plan is recomputed under the lock (905-911).
- Verdicts: match brief §6 (verdicts, 571-572; censored strings 567-568).
- Cliff machine: quiet streak and stop-after-second-quiet (780-799) match brief §6.
- archive(): the lock and the ordering mean no file the running phase needs is moved (run.py:226-245, 677, 652-653, 378-379, 478).

Findings:

| # | severity | file:line | finding | fix |
| :--- | :--- | :--- | :--- | :--- |
| 1 | High | run.py:660-662 | When state next_k is 0 (a crash during rung 0) and metrics exist, the CSV is reopened with "w", which erases the partial rung-0 rows with no archive. That breaks the stated "nothing erased / dropped rows archived" rule (run.py:652, brief §11). No number changes: rung 0 is recomputed identically. | Use the same archive-then-rewrite path as lines 650-659 for any dropped rows, including next_k 0. |
| 2 | Medium | run.py:650-659 (archive at 652-653) | The archived pre-drop copy holds the unfinished rung's test-read rows, and the redo reads test again. Two test reads for the same (model, k) now exist on disk, and nothing checks that the redo matches. | On resume, compare redone rows with the archived ones and ledger any mismatch, or state the exception in brief §7. |
| 3 | Low | run.py:794-799 with loop at 706 | If the process dies after the state write that sets the stop condition (796-799) but before cliffs.json (823), resume runs one extra rung and appends an extra Bayes row (learners are skipped). Cliffs are unchanged. | At loop start, skip the loop when all cliffs and bayes_cliff are set. |
| 4 | Low | run.py:869, imports at 42-44 | The code hash is taken after the chaos_* modules are imported, so an edit in that window goes undetected. | Hash the harness files at module top, before the imports. |
| 5 | Low | run.py:888-891 | `--phase controls` without --shuffle-k and with a passing record says "did not pass". Wording only; it still refuses. | Branch the message on _passed for both phases. |

Did NOT check: test_harness.py and unit_tests.log; the statistics in chaos_stats.py (p-values, cluster z) and gate maths beyond the data path; the council dispositions and probe scripts; the learner designs; the actual metrics content (no metrics file exists yet, and controls_ has not run). Findings 1-3 are reasoned from code, not reproduced.
