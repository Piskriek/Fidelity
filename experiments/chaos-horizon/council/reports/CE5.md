<!-- Recovered verbatim from the session record (hand-back message at transcript line 3376, None UTC). Reader launched at line 3123 as "Code council CE5: live break probe, pass 5". Written by the lead session for council CH2 #1 (P9: reports on disk). -->

CE5 break report. No High findings. Two Medium, four Low. Measured on a scratch copy with fakes; the real harness and results folders were not touched.

Scope and setup. Copy at C:\Fidelity\experiments\chaos-horizon\council\scratch-CE5\harness\. Drivers in scratch-CE5\drivers\drv.py set run.RESULTS to the scratch results folder and patch train_mlp (5 steps), select_classifier and select_c1 (one candidate each). Prepare regenerated the data with identical bytes. Gates, controls and ladder all ran under the copy's code hash cab78e9f. Caveat: fake candidate counts make adam_steps 4000 in records; this is an artifact of the fakes, not a finding.

Measured results
1. Invalid shuffle-k: --shuffle-k 0, 35, a,b and 1,,2 all exit 2 with no change. No-argument --phase controls also exits 2 but appends to commands.log (171 B to 343 B). Row 1.
2. --phase all --shuffle-k 16 --max-minutes 0.0001 exits 4 after rung 0. --phase all with no k reuses k=[16], exits 0, and writes cliffs_b24_s20261128.json. Ledger gets gates, controls and ladder rows.
3. --phase all --fresh --shuffle-k 8,12,16,20 exits 0. The controls record has control_checks 26, all pass. 17 old files sit in archive_20261128T091757Z_prepare with identical bytes. Exception: the data npz was overwritten in place, not archived (row 2).
4. Edited chaos_stats.py while paused. --phase ladder halts with the code-change message. --phase all and --phase all --shuffle-k both refuse, with other messages (row 3). File restored; sha matches the pre-edit value.
5. Injected KeyboardInterrupt in B_mlp: exit 130, run record status "stopped". A fresh-process lock probe acquires the lock, so it was released.
6. Ledger: first 11 lines byte-identical before and after. Rows are gates, controls, ladder, plus halt rows. No rows for pause or stop.
7. test_harness.py: 31 tests, OK.

Findings
#1 | Low | run.py:826 (log_cmd), 829-837 (k check) | No-k --phase controls exits 2 but writes to commands.log, and says "nothing was changed" | commands.log 171 B to 343 B; exit 2 (out1_noshuffle) | Validate k before log_cmd, or reword the message.
#2 | Medium | run.py:355 (archive list), 359-365 (np.savez) | Prepare overwrites the data npz without archiving it; --fresh is supposed to keep old files | Data rewritten (new mtime, same sha 3f66b86d); archive folder has 17 files and no data file | Archive the old data file before replace_retry; or refuse when the rebuilt data differs.
#3 | Medium | run.py:831-837 (resume k check), 345-349 (ladder guard), 551-553 (code check) | After a code edit during a pause, the documented resume --phase all exits 2 with the "owner decision, no default" k message. --phase all --shuffle-k exits 2 with "a ladder exists". Only --phase ladder gives the code-change message. Nothing is written in any of these, so no false result | Three exits 2 with three messages; diffs show only commands.log, a ledger halt row, and the run record | Check the controls' code hash before the k message; name the code change in the 345 halt.
#4 | Low | run.py:761-764 (pause), 862-864 (KeyboardInterrupt) | Pause and Ctrl-C leave only the run record; no ledger row, though the brief asks for one per event | Ctrl-C run: ledger 11 to 13, only gates and controls rows; no stop row | ledger_append in both branches.
#5 | Low | run.py:355 | The _prepare archive also takes controls_ and config_, so a folder labelled "prepare" holds controls files | archive_20261128T091757Z_prepare: 17 files including controls_b24 and config_b24 | Name archives by content, or archive per phase.
#6 | Low | run.py:168-178 (run_state) | The run record is overwritten (only first_started_utc survives); old status and reason are lost, not archived | run_b24 changed in place on every run | Copy the old record to the archive folder before rewriting.

Not checked: real learners or real timings (fakes only); a live second process holding the lock during a run (only a probe after exit); non-KeyboardInterrupt crashes; kill -9 or torn ledger lines; b other than 24; more than one pause-resume cycle; same-second archive name collisions (static reading only, run.py:226). I did not write council\CE5-break.md because it is outside scratch-CE5\, the only writable area under the brief. Also not loaded: the full sq-distortion-check skill, since this run was briefed as a single lens.

Other observations: no child processes of mine are running. A probe_determinism2.py process (PID 35944, started 11:19:49, not mine) is still running from the real harness; I left it alone. The real harness gained backfill_ledger2.py (11:20), and the real ledger changed after my copy at 11:13. Neither came from my runs, which used only scratch paths.
