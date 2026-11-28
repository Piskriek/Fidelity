<!-- Recovered verbatim from the session record (hand-back message at transcript line 2981, 2026-11-28T09:06:43.524Z UTC). Reader launched at line 2853 as "Code council CD4: live break probe, pass 4". Written by the lead session for council CH2 #1 (P9: reports on disk). -->

CD4 runtime report (adversarial live test of run.py run-control). Drivers and logs are in C:\Fidelity\experiments\chaos-horizon\council\scratch-CD4\ (drive.py, lock_holder.py, lock_probe.py, lock_test.ps1, forge.py, setup_check.py, unit_tests_CD4.log). Real results and harness folders were not written to (newest results mtime 10:52, before my runs). I did NOT write CD4-runtime.md under council\ because the brief limits writes to scratch-CD4; this report is the deliverable. Fakes replaced only train_mlp (5 steps), select_classifier and select_c1. A1 lookup, A2 logistic, Bayes and the data are real. Code hash of the copied records matches the code on disk (b0a3dffd...). Every child process I started has exited.

MEASURED PASSES
- Lock (two real processes, lock_test.ps1): holder held the lock; second process exited 3 ("refusing to start"); Stop-Process on the holder; a third process got the lock and exited 0 within 0.5 s.
- Alpha: ladder paused after rung 0 (alpha 9.05e-05, n_tests 221). Controls with --shuffle-k 8,12,16,20 without --fresh halted with the progress message; state and metrics md5 unchanged. A forged controls record (shuffle_ks changed, control_checks kept) halted the ladder resume at run.py:504-507 with no change to state or CSV. Controls rerun with --fresh: control_checks 26, alpha 8.4746e-05 = 0.02/236, which matches run.py:512.
- Code hash: a stale code_sha256 halts --phase ladder at run.py:486-488 with a clear message. --phase all with no progress reran controls and rewrote the current hash.
- Torn CSV: after a pause, I appended one complete unfinished-rung-1 row and a half line. Resume logged "dropped 2 metrics rows", left 12 rows, no torn line, no duplicate (model, k).
- Shuffle parse: "--shuffle-k=16" gives [16]; "16,16" dedupes to [16]; "4,34" passes the range check.
- Unit tests: 29 of 29 OK (test_harness.py). None of the findings below is covered by a unit test; RunControl only covers the lock and files_for.

FINDINGS
| # | severity | run.py:line | finding | measured evidence | fix |
|1|High|398 (clear_derived call) before 407-408 (k range check)|With --fresh, an invalid --shuffle-k deletes the paused ladder's whole progress and then halts. The range check runs after the destructive clear.|Paused ladder, then "--phase controls --shuffle-k 3 --fresh": halted "shuffle k values must lie in 4 .. b + 10", but before it the folder lost ladder_state, metrics, c1_seed, c2 and b_mlp checkpoints, config and controls. Only commands.log, data, gates, lock and run record remained.|Validate shuffle_ks in main() right after parsing (line 728), before any clear_derived or run_state call.|
|2|Medium|308-309 (clear_derived stale list, called at 398)|Without --fresh, a run that is about to halt on bad input still deletes the existing controls record and config. The deletion does not depend on --fresh.|Controls record from a "4,34" run existed; then "--phase controls --shuffle-k 35" (no --fresh) halted on the range check, and afterwards controls_b24 was gone (commands.log: "controls removed 1 derived files").|Same fix as 1: validate first, delete only when the new record is about to be written.|
|3|Medium|407 (range 4..b+10)|The range accepts k=4, which the harness's own sweep shows is unsafe for A2_logistic. The control halts cleanly, but the range check reads as if any k in range is valid.|Real code, real logistic: "--shuffle-k 4,34" halted "a negative control left the band". A2 at k=4 gave acc 0.4794, z=-7.28 (OUTSIDE BAND). shuffle_sweep_b24.json (A2, 200 shuffles per k): k=4 share_outside_band 0.375, max|z| 12.99. k=8,12,20 were 0.0; k=16 was 0.02.|Restrict the allowed set to k values with zero outside-band share in the sweep, or recalibrate the band; state in the message that the check is per-k, not per-range.|
|4|Low|304-305 (clear_derived halt message)|The message says "or use --phase ladder / --phase all to resume". With a stale code hash, --phase all halts again, so the advice is wrong in that case.|--phase all with stale hash and progress: "HALTED in controls: ladder progress exists ... or use ... --phase all to resume" (exit 2). --phase ladder halts at 486-488.|Say "--phase ladder resumes only when code, controls and k set are unchanged; otherwise --fresh".|
|5|Low|728 (shuffle_ks parse, before the try block at 732)|A malformed --shuffle-k value ("1,,2", "abc") raises an uncaught ValueError. There is no run record and no halt, just a traceback and exit 1.|Measured: traceback "invalid literal for int() with base 10: ''" and 'abc'.|Catch ValueError here and halt with a reason and exit 2.|

NOT CHECKED
- Real (non-fake) B_mlp, C1 and C2 fits. The fakes used 5 steps, so the controls outcomes for those learners reflect the fakes. The A2 result in finding 3 is real.
- --phase prepare, gate 1/1b/2/3/4 and the --fresh deletion of data-adjacent files.
- Power-loss or machine-crash durability beyond the fsync calls.
- Crash inside the middle of a rung with the real learners. I tested the torn-line case only by appending rows.
- Quoted torn settings fields (a half line inside the settings JSON field).
- Whether the lock survives the other handle-holding tools on D: (the lock test used one process per role).
- Whether a refused run (exit 3) appends to commands.log, since run.py:731 writes the log before the lock at 732. Not measured.
- Whether the 5-step fakes make the halts in controls (5b, 5c) differ from a full run.

NOTES
- Leftover python.exe processes on this machine started 27 Nov 2026 (other tools, not mine). I did not stop them.
- The brief's 'if allowed' report path conflicted with the write-scope rule, so no report file was written. Evidence is in scratch-CD4.
