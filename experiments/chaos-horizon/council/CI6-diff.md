# CI6 report: fresh diff reader on the last fix (pass 9, Lens Set A)

Reader: CI6. Scope: council\pass9_diff.txt (pass-8 -> current) against the current files
harness\run.py, harness\chaos_stats.py, harness\test_harness.py. Code hash 1bd6693cb21147da... taken as given.
Run record time: 2026-11-28, SAST (UTC+2) session.

## What holds (file:line, current code)

- **read_json split** (run.py:156-169). Pre-lock: print, then sys.exit(2), no write. Under lock: halt() records the reason. CURRENT["locked"] is set True only after acquire_lock (run.py:1061) and reset in finally (run.py:1118). Pre-lock callers (_passed at run.py:1035, 1040, 1048; the 1052-1058 branch) never write. Holds, except finding 4.
- **load_run_record / run_state** (run.py:227-254). archive() does not call run_state, so there is no recursion. archive() is called only after CURRENT["b"] is set (run.py:1023). Holds; the archive branch is untested (finding 7).
- **controls seal** (run.py:192-198, 633-634, 673, 1030, 1081). The PASS row is appended after the file is final (run.py:626 then 633). The check is byte-level sha256 of the file, and the ladder, the pre-lock check and the phase plan all use it. Holds.
- **Frozen block** (run.py:708-711, 714-721). alpha is a Python float. json.dumps uses float repr, which round-trips exactly, so `state.get("alpha") != frozen["alpha"]` (run.py:715) is safe. Both alpha edits in test_edited_frozen_alpha (test_harness.py:351-364) hit the halt. Holds.
- **Write order** (run.py:732-787). config is written before state (run.py:739, 781-782). State is written before the CSV header (run.py:781-787). A crash after state and before CSV: next run takes the else branch (run.py:780-787), archives the empty CSV, rewrites the header. The leftovers check (run.py:691-696) is consistent with this. Holds.
- **finish_late** (run.py:961-974). Idempotent through cliffs_sha256 (run.py:966-967). Covered by test_harness.py:386-408. Holds, subject to finding 1.
- **Killed row** (run.py:1064-1072). "running" is written only by run_state("running") at run.py:456, 560, 697 and the other run_state("running") calls, and every normal or halted path overwrites it. So a leftover "running" under the lock means an abnormal end. Holds.
- **Eager imports and post-import hash** (run.py:52, 54-65). START_CODE_HASH is taken before the chaos modules are imported. The check at run.py:63 catches a change during import. Holds, subject to finding 5.
- **auc** (chaos_stats.py:70-83; test_harness.py:118-128). The one-class raise is tested. Callers at run.py:871, 875, 883, 905 use test labels, which are never one-class at these sizes. The raise is caught at run.py:1097. Holds, subject to finding 3.
- **--b guard** (run.py:1013-1016; test_harness.py:534). Holds.
- **gates and controls b/seed checks** (run.py:537-539, 668-670). Correct. Untested (finding 7).

## Findings

| # | severity | file:line | finding | evidence | fix |
|---|---|---|---|---|---|
| 1 | Medium | run.py:172-183, 201-208 | A crash mid-append leaves a partial last line with no newline. The next ledger_append writes onto that same line, so the complete row is skipped by ledger_rows (the try/except at 179-182). | Probe run with python -I -B on a scratch copy of the same read and write logic: a complete DONE row written after a torn line is not read (`DONE row visible: False`). Probe file: C:\Users\Pierro\AppData\Local\Temp\claude\278cd9609e2073c7\24e516ff-aafb-492e-9f52-c95999a26d68\scratchpad\ci6\torn_ledger_probe.py. Effect: a glued controls PASS makes controls_sealed() False (run.py:198), so the ladder halts at run.py:673 (a false halt, not silent numbers). A glued DONE makes finish_late (run.py:966-967) append a second DONE row. | In ledger_append, if the file is non-empty and does not end with a newline, write a newline first (or move the torn tail aside into an archive file, never deleted). Add a unit test: torn line, then append, then ledger_rows must include the new row. |
| 2 | Low | run.py:714, 733-734, 668-670, 678, 244 | Valid JSON that is not an object (e.g. `"frozen": null`, or a list in a record file) raises AttributeError, which is a traceback. CH4 #3 says a torn or hand-broken record never gives a traceback. The run ends as "crashed". | Reading of the .get() calls: state.get (run.py:714), cfg.get (734), controls.get (668, 678), state.setdefault after load_run_record (244). read_json returns any JSON type (run.py:159-161). | Make read_json require a dict (halt with the same reason text otherwise). |
| 3 | Low | run.py:1097-1098; chaos_stats.py:78 | A one-class auc now halts with the message "non-finite output: auc: needs both classes in the labels". The reason text is wrong for this case. | run.py:1098 prefixes every FloatingPointError with "non-finite output". | Raise a separate exception type, or reword the halt for auc. |
| 4 | Low | run.py:1012, 1035-1040, 1078-1083, 1089 | CURRENT["phase"] is "start" during the under-lock _passed() reads (phases are set only inside the loop at run.py:1089). A torn record found under the lock is logged with phase "start" in the run record and in the ledger halt row. | Read of the phase assignment order. | Set CURRENT["phase"] to a named lock-check phase before run.py:1073. |
| 5 | Low | run.py:52, 63 | START_CODE_HASH hashes the files on disk at process start. It does not hash the bytes Python compiled for run.py. An edit to run.py between Python's compile and line 52 is not caught. Pre-existing, and the window is milliseconds. | Read of run.py:43-65. | Hardening only: hash run.py from the source Python loaded, or note the window in the record. |
| 6 | Low | run.py:711, 727, 955 | frozen_sha256 is computed and written to the state, config and DONE rows, but is never compared on resume. The guard is the dict equality at run.py:715 and 734. | Grep of frozen_sha. | Compare it on resume, or drop the label so it is not read as a check. |
| 7 | Low | test_harness.py (no test); run.py:166-168, 235-237, 537-539, 668-670, 734-737, 1043-1045 | New branches with no test: torn ledger line (ledger_rows); unreadable run record archive (load_run_record); pre-lock torn controls exit (read_json); gates and controls b/seed mismatch; config frozen mismatch; the "changed since" message at run.py:1043. | Test names listed; none covers these. | One test per branch. The torn-ledger test is the most important (finding 1). |

## Not checked

- Did not run test_harness.py or run.py. The 43/43 result is taken from harness\unit_tests.log, and I did not confirm it was produced by the current code hash.
- Did not run chaos_data.py, chaos_models.py or chaos_bayes.py; read only the parts that run.py calls.
- Did not inspect results\ (real records) or any .jsonl transcript. Read only the procedure.
- Did not test msvcrt locking on Windows or the archive() copy path under real file locks.
- The "roughly 7 %" figure in run.py:630-631 is an inference from a normal approximation (about 1 - (1 - 0.0027)^26), and the text labels it as inference. Not re-derived.
- No process was started by this reader. The only subprocess was the scratch probe, which exited before this report was written.
- No write to harness\ or results\. The only file written under council\ is this report.
