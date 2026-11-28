<!-- Recovered verbatim from the session record (hand-back message at transcript line 4075, 2026-11-28T09:53:55.624Z UTC). Reader launched at line 3733 as "Code council CG5: live break probe, pass 7". Written by the lead session for council CH2 #1 (P9: reports on disk). -->

CG5 report (pass 7, adversarial live runtime test). Copy: scratch-CG5\harness (run.py 52430 bytes, taken at start). Real harness and results were not written by me; the real harness changed during my run (see end).

RESULT: no High finding. One Medium, four Low.

Measured runs (driver scratch-CG5\drive.py; fakes: train_mlp steps=5, select_classifier/select_c1 one candidate; logs in scratch-CG5\logs\):
1. Full flow: --shuffle-k 8,12,16,20 --max-minutes 0.0001 gave exit 4 after rung 0; --phase all gave exit 0. Ledger has k_set_reused (REUSED), pause, ladder DONE. Metrics 72 rows, peak_mb 251-313 (all > 0). Cliffs written with verdicts. Prepare regenerated data with the same SHA256 (3F66B86D...).
2. Crash (RuntimeError at 2nd active learner, rung 2): exit 1, run record status "crashed", ledger CRASHED. Resume (--phase all): exit 0. archive_*_resume_* holds metrics...before_resume.tmp (3227 B), ledger ARCHIVED row present. Duplicate (model,k) rows: 0. Cliffs identical to the uninterrupted run.
3. Orphan C1 seed (marker file, 23 B) with c1:null state (crash injected inside select_c1): resume archived the marker to archive_*_c1-orphan_*, new seed written. Marker not overwritten.
4. controls passing with 8,12,16,20 (no ladder); --phase controls --shuffle-k 16: exit 2, HALTED message, controls hash unchanged. With --fresh: exit 0, old record archived (hash 3b56be..), new record written.
5. Data file moved aside, --phase all: exit 2, message "the data file (it is missing) changed..."; results listing unchanged except the moved file. Data file restored (hash matches).
6. test_harness.py under -I -B: Ran 36 tests, OK (exit 0). It writes to %TEMP%, not the scratch folder.

FINDINGS

| # | severity | run.py:line | finding | measured evidence | fix |
|---|---|---|---|---|---|
| 1 | Medium | 378-379 (real 386) | Non-fresh `--phase prepare` archives the passing controls record (and gates, config) even with no ladder. This contradicts the docstring at line 11 (--fresh only needed when a ladder exists). A later `--phase all` then needs the k set typed again. | Controls hash 0b6761... before; `--phase prepare` exit 0; controls_b24 gone from results and found in archive_20261128T095246087301Z_prepare_p30480. | Archive controls only with --fresh; without it, a passing controls record should block prepare as the ladder does. |
| 2 | Low | 888-890 (real 909, fixed in the real file at 904-908) | `--phase controls` with no k on a PASSING record prints "the last controls run did not pass". | all_pass true in record; exit 2; the printed message. | Check _passed first (done in the real file). |
| 3 | Low | 466 (real 474) | Missing data file with a passing controls record: `--phase controls --shuffle-k 16` dies with FileNotFoundError (traceback, exit 1). Run record is overwritten to "crashed" and a CRASHED ledger row is added. No results changed. | Log s5b; run record status "crashed". | Check os.path.exists before hashing and halt with the same message as the `--phase all` path. |
| 4 | Low | 883 | Missing data is reported as "changed since the controls ran". | Log s5_missing_data.log. | Say "is missing" when data_hash is None. |
| 5 | Low | 669 (real 684) | peak_mb is the process-lifetime peak working set, not per-model memory. It varies across rows of one process (251..313 MB). | Metrics CSV, 72 rows. | Rename to process_peak_mb or document it. |

NOT CHECKED: real data fits (all learners were fakes, so steps/candidates columns and verdicts are not evidence); kill -9 and Ctrl-C (only raised exceptions); lock contention beyond the unit tests; the real code changes (below) were not run.

REAL HARNESS DRIFT: at 11:48:05 the real harness run.py and test_harness.py were changed by another actor (run.py 52430 -> 53607 bytes; new backfill_ledger3.py and probe_determinism3.py; results_ledger.jsonl grew). The new code adds save_checkpoint (archives before overwrite), an already_done guard, and the passing-controls message. The real run.py still has finding 1 (line 386) and finding 3 (line 474). Findings 1, 3 and 4 need re-test on the new code. Snapshots: scratch-CG5\logs\real_*_before.txt and real_*_after.txt. Four blender-mcp python processes were running, but they are not mine; I started none.
