<!-- Recovered verbatim from the session record (hand-back message at transcript line 3669, 2026-11-28T09:38:25.629Z UTC). Reader launched at line 3471 as "Code council CF4: live break probe, pass 6". Written by the lead session for council CH2 #1 (P9: reports on disk). -->

CF4 adversarial runtime report (pass 6, lens: live runtime test of the newest harness). No High defects. One Medium, two Low. All work was in C:\Fidelity\experiments\chaos-horizon\council\scratch-CF4\ (copy harness, results, drivers, logs\). Real harness and results untouched (sha256 checked). All runs were foreground, each under 40 s. No stray processes from my runs; four python.exe processes belong to blender-mcp (started 27 Nov), not mine, left alone.

Measured results (fakes: train_mlp steps=5, select_classifier and select_c1 fast stand-ins; cliffs are therefore not scientific numbers):

1. PASS. Leg 1 (logs\t1a.log): prepare, controls, 26 checks all_pass True, shuffle_ks [8,12,16,20], ledger gates/controls PASS. Ladder paused after rung 0, exit 4, run record status "paused", PAUSED ledger row (run.py:778-782). Resume with `--phase all` (logs\t1b.log): exit 0 in 36 s, cliffs_b24_s20261128.json has verdicts_vs_B, run record "done", DONE ledger row. Ledger order: gates, controls, pause, ladder DONE.
2. PASS. Data file archived to archive_20261128T093314681850Z_prepare_p31152 with sha 3f66b86d... identical to the original. Gates, controls and run record moved there too, and the run-record copy is byte-identical. Rebuilt data hash is again 3f66b86d... (deterministic rebuild). Ledger prefix is byte-identical, with one row appended. Every pre-run file hash is present after, except the ledger (appended) and the gates (rewritten with new timings). Nothing deleted (logs\t2_before_hashes.txt, t2_after_hashes.txt).
3. PASS. Two archives 7 ms apart gave distinct folders. Same file name archived twice kept b'first' and b'second' in separate folders. 3000 back-to-back calls gave 3000 distinct folders, 0 exceptions (logs\t3.log).
4. PASS. NaN in the B learner: exit 2, run record status "halted", reason "non-finite output: MLP produced non-finite scores", HALTED ledger row (run.py:890-893; chaos_models.py:160-161). The lock was released by the finally path, which I did not probe after this run.
5a. PASS. `--phase ladder --fresh`: exit 2, "nothing was changed", full sha256 listing of results and harness identical before and after.
5b. PASS. Comment-only edit to the copy's chaos_stats.py, `--phase all` with no k: exit 2 with "the harness code changed since the controls ran (k set [8, 12, 16, 20])". No file changed (hash diff empty). File restored; sha 905216d6... matches the real file.
6. PASS. Raised KeyboardInterrupt: process exit 130, run record "stopped", STOPPED ledger row. A separate lock probe then acquired the lock, so it was free. Note: this was a raised exception, not a real Ctrl-C signal.
7. PASS. test_harness.py: 31 tests OK, exit 0 (logs\t7_unit.log).
Extra. Lock contention: a holder process held the lock and a child `run.py --phase ladder` exited 3 with "another run holds ... refusing to start".

Findings

| # | severity | run.py:line | finding | measured evidence | fix |
|---|---|---|---|---|---|
| 1 | Medium | 243-256, esp. 255 | peak_mb() always returns 0.0 on this host, so the peak_mb column in metrics CSV is 0 in every row, and the return code of GetProcessMemoryInfo is ignored. Cause: GetCurrentProcess() returns -1 with no restype, so the handle is truncated. | Probe: as written, ok=0, GetLastError=6 (invalid handle), peak 0.0 MB. With the handle typed as c_void_p, ok=1, peak 12.5 MB. metrics_b24 CSV peak_mb column is 0 on all rows. | Set GetCurrentProcess.restype = c_void_p (and argtypes on GetProcessMemoryInfo); check the return value and write NaN, not 0, on failure. |
| 2 | Low | 856-861 | With data file missing and controls present, `--phase all` (no k) says "the data file changed since the controls ran". The data file was not changed; it is missing. Code path: data_hash is None, so the first branch is skipped and the elif at 856 uses the generic text. | Measured exit 2 with that exact message, with no data file present. | Branch on os.path.exists(data) and print "the data file is missing". |
| 3 | Low | 730, 748, 752 | Recorded steps and compute (steps_rung, steps_cum, chosen_chain_steps, c1 adam_steps) use the constant cm.STEPS, not the steps actually run. Fine in production, but silently wrong if steps is ever changed or a fake is patched in. | Fake run: C1 record shows adam_steps 4000 for 5 real Adam steps; B and C2 steps_rung 4000. | Derive from the steps value actually passed, or record a measured count. |

Checked and not a defect: archive name collisions (run.py:229-231, 3000 calls, none); lock (run.py:194-213, contention exit 3); guard and fresh logic (349-362, 842-845); NaN halt (run.py:890-893).

Not checked: crash path (BaseException, status "crashed", exit code); `--phase all --fresh` on an existing ladder (archive of ladder progress files, only prepare archive was exercised); `--phase controls` alone; real Ctrl-C signal; real learners (fakes used); multi-pause resume (only one pause); other b or seed; the peak fix itself (not applied: copy only, not edited, real harness unchanged); anything on D:.
