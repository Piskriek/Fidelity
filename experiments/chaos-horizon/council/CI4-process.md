# CI4 - process, file and sandbox safety (pass 9, Lens Set A)

Reader: CI4. Scope: harness\run.py (1123 lines, read in full), the chaos_* modules (checked for file I/O), probe and backfill scripts (checked for writers). Code hash checked against the brief: 1bd6693cb21147da. No process was started; nothing under harness\ or results\ was written.

## What holds

| Claim | Evidence (file:line) |
| --- | --- |
| Every write goes under results\ built from __file__ (no D:, no C:\MarbleGp write) | RESULTS normpath of HERE/../results, run.py:67; HERE from __file__, :38; writers path()-based: write_json :147-153, save_torch :217-224, data tmp :460-464, log_cmd :341-343, ledger_append :205-208, lock :270. Interpreter libraries read only (:21). Grep: no D: or MarbleGp path in code. |
| Atomic writes | tmp + fsync + replace for records (:148-153), torch (:219-224), data (:459-464), metrics resume (:776-779). |
| No deletion in run.py | Only os.replace, copy2 and "w" opens (grep). Moves go to archive_ folders: archive :297-316, fresh folder with exist_ok=False (:304). |
| Lock taken before any phase write | Only pre-lock write is os.makedirs (:1022), after the argument checks. Lock :1060; log_cmd :1062; all phase writes after. |
| Argument refusals write nothing | --b refusal :1013-1016 (before makedirs); shuffle parse :1017 (parse_shuffle_ks :990-995); --fresh ladder :1018-1021. |
| Pre-lock read_json | Exits 2 with no write (:162-168); CURRENT["locked"] false pre-lock. |
| controls_sealed and _passed are read-only | :192-198, :977-981; ledger_rows read-only :172-183. |
| load_run_record archives, never deletes | :236; used only under lock (run_state :243, killed row :1064, finish_late :972). Recursion check: archive does not call run_state, so no loop. |
| finish_late | Called only from phase_ladder :687 (under lock, after the seal check :673). Appends DONE only if no readable row has the same sha (:966-967); never rewrites cliffs; no loop. |
| Killed row | Only when prior status is "running" (:1065), once per kill, after the lock. |
| Exact seed matching | files_for :104-111 uses tag + "." or "_"; glob.escape on root. Seed 2026112 does not match 20261128. |
| Lock release on exits | finally :1117-1119 covers halt (SystemExit), pause, crash. OS releases the lock at process exit (brief section 7). |
| No unbounded loops | Only bounded for-loops over rungs and splits; replace_retry 20 tries (:138-144). |
| Present state | run record status "ok" at 2026-11-28T10:29:24Z (run_b24_s20261128.json); ledger ends with a newline (od check); no __pycache__ or .pyc anywhere under chaos-horizon. |

## Findings

| # | Severity | file:line | Finding | Evidence | Fix |
| --- | --- | --- | --- | --- | --- |
| 1 | Medium | run.py:201-208 with :172-183, :186-189 | ledger_append does not check for a trailing newline. A torn last line (the case :173 says is possible) gets the next row glued onto it, and ledger_rows silently skips the glued line (:181-182). A PASS or DONE row then disappears from last_ledger (:186-189) and finish_late (:292-293). | Ledger ends with "\n" now, so not yet triggered. Failure: controls_sealed false (ladder halts safely), or a duplicate DONE row, and two rows mixed in one line. | Before the append, if the file is non-empty and its last byte is not "\n", write "\n" first. Count and report skipped lines. |
| 2 | Medium | probe_shuffle_mechanism.py:45; probe_shuffle_mechanism2.py:44 | Probes write shuffle_mechanism_b24.json and shuffle_mechanism2_b24.json into R.RESULTS with "w": no OS lock, no archive, overwrite. They import run (probe_cross_process.py:18). A re-run loses the existing result file. | Source lines above. | Archive before writing, or take the lock, or move out of results. |
| 3 | Medium | backfill_ledger.py:42; backfill_ledger2.py:43; backfill_ledger3.py:20; backfill_ledger4.py:31 | Backfill scripts append to results_ledger.jsonl without the OS lock and without fsync (ledger_append does fsync, :206-207). Concurrent use with a live run could interleave rows. The probes and backfills are not in CODE_FILES, so the code hash does not cover them. | Source lines above. | Retire them, or route through ledger_append under the lock. |
| 4 | Low | run.py:1062 with :1060-1063, :1117-1119 | log_cmd sits between acquire_lock and the try. An exception there exits without release_lock in-process. The OS releases the lock at exit, so no stale lock, but the brief's "released on every exit path" is not met in-process. | Lines above. | Move log_cmd inside the try. |
| 5 | Low | run.py:1027-1059 with :159-161, :1028 | Pre-lock checks read files the lock holder may archive between exists() and open(). read_json catches only ValueError and UnicodeDecodeError (:162), so FileNotFoundError becomes a traceback. Nothing is written. A second run during a live run gets a misleading message instead of exit 3. | Lines above. | Catch OSError pre-lock, or try the lock before the reads (lock file is the only write). |
| 6 | Low | run.py:1027, :1030, :1081 with :552-559, :1047-1051 | An explicit --shuffle-k skips all pre-lock guards (:1027). A passing controls record with the same k set is then archived and re-run without --fresh (:552-559 halts only on a different k set). Nothing is erased (ARCHIVED row logged), but the sealed record is replaced without the --fresh gate the docstring (:11-12) describes. An edited unsealed record is also re-computed silently. | Lines above. | Require --fresh when all_pass is true, or document it as intended. |
| 7 | Low | run.py:1035-1037 used at :1074-1085 | reused_k and shuffle_ks are decided from pre-lock reads, not re-read under the lock. The REUSED ledger row (:1075) can be stale. Phase guards re-check, so no wrong result. | Lines above. | Re-read controls under the lock before the REUSED row. |
| 8 | Low | run.py:772, :776-777, :148-149 | Stale ".tmp" and ".before_resume.tmp" files are overwritten with "w" or copy2 without archive. The live metrics file still holds the same rows until :779, so no loss. | Lines above. | Archive stale temps first, or accept (nit). |
| 9 | Low | run.py:38-61, :250-251, :361-362 | Neither -I nor -B is enforced. Without -B a run writes harness\__pycache__ (outside results). The run record only records the flags. None exists now. | Lines above; find under chaos-horizon returned nothing. | Set sys.dont_write_bytecode = True before the import block (next pass; changes the code hash). |
| 10 | Low | run.py:926 | ladder_state is overwritten at every rung (write_json, atomic). Previous rung state is replaced, not archived. This is a checkpoint by design and csv rows are append-only; noted for the "never delete" rule. | Line above. | Accept, or keep the previous rung in archive. |
| 11 | Nit | test_harness.py:263, :270 | Unit tests use a mkdtemp folder under system TEMP and rmtree it in tearDown. Not results, not a record. | Lines above. | None needed. |

## NOT CHECKED

- No run of any kind: no torch import trace, so writes made by torch or mpmath internals were not observed (only read paths in source).
- D: was not touched or listed; "no D: access" is from source reading only.
- Concurrency was not exercised (no two-process test); findings 5 and 7 are from reading.
- Unit test log (unit_tests.log) and the probe outputs were not re-run or verified.
- Correctness of the numbers, the cliff rule, the frozen block arithmetic and the verdicts belong to other lenses.
- Git and network: not used.
