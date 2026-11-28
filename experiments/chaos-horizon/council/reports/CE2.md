<!-- Recovered verbatim from the session record (hand-back message at transcript line 3182, 2026-11-28T09:15:20.155Z UTC). Reader launched at line 3120 as "Code council CE2: data flow, pass 5". Written by the lead session for council CH2 #1 (P9: reports on disk). -->

CE2 data-flow review (pass 5, lens: end-to-end data flow and leakage). Read-only. I read run.py, chaos_data.py, chaos_models.py, chaos_stats.py, chaos_bayes.py and BRIEF.md §4-§7. I ran no scripts and wrote no files. I did not write council\CE2-dataflow.md, because my rules bar report files and this text is the report.

**Verdict: no High. No leak found.** Learners only receive arrays. The one Medium is a records-integrity gap.

**What holds (checked at file:line)**
- Learner inputs: every fit or predict call gets only x-hat arrays and labels from `cd.labels(...)` (run.py:472-486, 668-736). `Split.top` is used only inside `cd.labels` (chaos_data.py:83, 59-65). Bayes is fed `m` only (run.py:672, 707).
- Controls: each k gets its own shuffle (run.py:474-476, seeds [seed,3,k] and [seed,4,k]). Validation labels are used only to score (run.py:456-457, 491). Test labels never reach `visible` (run.py:671).
- Ladder: A1 bits, B width/rate and C2 rate are chosen on validation (run.py:698-699, chaos_models.py:189-197). C1's seed is chosen on validation MSE (chaos_models.py:200-212). Each learner's test read is once per rung (run.py:738). Bayes outputs feed only CSV rows and the stop, never a learner.
- Frozen alpha: fixed at ladder start (run.py:580, 583) and checked on resume (run.py:570-575).
- Verdicts match brief §6: KEEP at d>=2, PRUNE at d<=0, INCONCLUSIVE at d=1 or any censored cliff (run.py:531-539).
- Pairing: controls check gates code and data hash (run.py:440-445); the ladder checks controls code and data (run.py:551-556). `--phase all` skips prepare only on a matching gates record (run.py:841), and any prepare forces controls to rerun (run.py:844). So a ladder cannot pair with controls, gates or data from another run.
- Archive: the ladder is never archived by controls or prepare (run.py:343, 355, 447); gates and controls files move only with prepare or controls.

**Findings**

| # | severity | file:line | finding | fix |
|---|---|---|---|---|
| 1 | Medium | run.py:355, 361-365 | `--fresh` prepare overwrites `data_*.npz` with os.replace and never archives it. DERIVED omits `data_`, so the "nothing is deleted" rule (brief §7, run.py:11-12) is broken. Archived controls and ladder records carry the old data_sha256, which can no longer be checked. | Add `data_{tag}.npz` to the archive list at run.py:355 before the write at 361. |
| 2 | Low | run.py:831 | The k-set reuse for `--phase all` checks code only, not data. It is safe today only because a stale data file forces prepare and then controls (run.py:841, 844). | Add `data_sha256` to the `_passed` call at 831. |
| 3 | Low | run.py:226, 229 | The archive folder name has one-second resolution. A second same-phase archive in the same second would os.replace same-named files without warning. | Add a counter or microseconds to the folder name. |
| 4 | Low | run.py:434, 544, 824 | `chaos_models` is imported inside the phase functions, after CURRENT["code"] is set at 824. An edit between start and import would be loaded. The end-of-phase check (run.py:755, 509) would catch it only if the edit persists. | Import chaos_models at module top, or hash it at import. |
| 5 | Low | run.py:612, 667-674, 738 | On resume, the interrupted rung's test reads run again. The CSV drops the first rows (612), so the file has one row per model and k. The brief's "single test read per model per k" holds on disk but not in computation. Results are deterministic, so the value is the same. | Note it in the record, or cache the rung's test results. |
| 6 | Low | run.py:468, 485-486 vs 723-725 | Controls warm-start C2 from a base model trained on real k=0 training labels. The ladder's C2 starts cold at k=0 and is chosen on validation. The control therefore tests a different C2 procedure from the one that runs. | Document it, or mirror the ladder's k=0 start. |
| 7 | Low | run.py:577 vs 452, 458 | N counts control checks, but controls use a ±3 SE band, not alpha. The alpha budget is over-spent, which is conservative. | Document the choice, or exclude controls from N. |
| 8 | Low | run.py:531-534 | A censored candidate that outlasts a finite B is reported INCONCLUSIVE with no direction. This matches brief §6 but loses the sign. | Keep it, and add a `direction` field. |
| 9 | Low | run.py:378-390, 419-420 | Gate 2 reads test-split label base rates before the ladder, and a failure halts the run. It is disclosed (run.py:18, brief §5), so this is information use, not learner leakage. | Keep as disclosed. |

**Did NOT check**
- I did not run run.py, any scratch script or the harness, and I did not look at results\, the ledger, council\disposition.md or the scratch-CE2 folder.
- I did not test archive, resume or lock behaviour live.
- I did not check Bayes or statistics maths (chaos_bayes.py, chaos_stats.py beyond the data path), C1 regression correctness, or torch determinism.
- I did not verify that the ladder's stop rule matches the brief's text beyond the code I traced.
