# CH4 live break probe (pass 8, Lens Set B): adversarial run control on a copy of the harness

Times UTC. All runs used a copy in `C:\Fidelity\experiments\chaos-horizon\council\scratch-CH4\` and FAKE learners: `train_mlp` 5 Adam steps (real 4000), one candidate in `select_classifier` and `select_c1`. Every number below is from fakes. The real `harness\` and `results\` were not written (27 entries, run record still `ok`). Driver: `scratch-CH4\drive.py` (own driver, not CG5's). Logs: `scratch-CH4\logs\`.

## 1. Attacks

1. **Hard kill mid-rung: PASS.** Started `--phase all --shuffle-k 8,12,16,20 --sleep 0.5` (kill folder), `Stop-Process -Force` at 10:07:04Z when metrics showed k=5 (state `next_k`=5, run record `running`). Partial rung-5 Bayes row found in `kill\results\archive_20261128T100728501628Z_resume_p26656\metrics_b24_s20261128.csv.before_resume.tmp` (not erased). Resume exit 0. 72 metrics rows, no duplicate (model,k). Metrics and cliffs identical to the uninterrupted baseline (`base\`), ignoring `wall_s`, `peak_mb` and the C1 `fit_s` timing inside `settings`. The OS released the lock (resume acquired it). Compare output: `logs\compare_base_kill.txt`. Gap: no ledger row for the kill (finding 5).
2. **Two runs at once: PASS.** Run A live in `cli\` (PID 15580, exit 0 later). Against it: `--phase prepare --fresh` exit 3, `--phase all --shuffle-k …` exit 3, `--phase ladder` exit 3. No archive folder created, no commands.log line from the B runs, data file untouched. Logs `logs\conc_B1.out`, `conc_B2.out`, `conc_B3.out`.
3. **Truncated or corrupt JSON: FAIL on exit code, PASS on no silent overwrite.**
   - 3a ladder_state truncated: exit 1 (JSONDecodeError traceback), run record `crashed`. Not exit 2.
   - 3b controls JSON truncated (no `--shuffle-k`): exit 1 traceback, run record left as it was (`paused`), file not rewritten.
   - 3c run record truncated to 30 bytes: exit 1, file left at 30 bytes.
   - 3d ladder_state deleted (metrics and checkpoints present): exit 0 and `done`, silent restart from rung 0. See finding 4.
   - 3e alpha edited to 0.01 in ladder_state: exit 0, accepted. See finding 1.
4. **Edit harness while paused: PASS.** `c4a` (`--phase all`): exit 2, halt text "the harness code changed". `c4b` (`--phase ladder`): exit 2, "the harness code changed since the controls ran". Edit during a live run (`c4d`, PID 24452): halted exit 2 at the end of rung 1 with "the harness code changed while this run was going". Rung-1 rows stayed in metrics with `next_k`=1 (resume would drop them, as in attack 1; not resumed here).
5. **Other breaks.**
   - `--shuffle-k` edited inside ladder_state only: exit 2 "controls changed since this ladder started" (`c5b`). PASS.
   - `--shuffle-k` edited inside controls JSON before the ladder started: exit 0, the ladder ran and reported the edited k set (finding 2).
   - Real `Stop-Process` on prepare and controls phases: not run.

## 2. Findings

| # | sev | run.py:line | finding | measured evidence | fix |
|---|---|---|---|---|---|
| 1 | High | 628, 631 (state alpha used); 633-645 (config written only if absent, never compared) | Alpha is read from ladder_state on every resume and is not checked against config_ or the controls record. A hand edit changes the frozen alpha silently. | `scratch-CH4\c3e\results\cliffs_b24_s20261128.json` alpha 0.01; `config_b24_s20261128.json` alpha 8.474576e-05; ledger DONE row alpha 0.01; exit 0. Cliffs happened to match baseline here, so the number was not moved in this case. | Store a SHA-256 of the frozen block (alpha, n_tests, shuffle_ks, control_checks, code, data) when the ladder starts; halt on any mismatch at each resume. |
| 2 | High | 895-900 (k set read from controls JSON), 629-630 (state copies it) | The shuffle k set is taken from the controls record and has no hash over its rows. Editing that record changes the k set the ladder runs and reports, and the controls rows still belong to the old set. | `scratch-CH4\c5a\results\results_ledger.jsonl`: ladder row and `k_set_reused` row show `[8,12,16,21]`; controls rows still computed for 20; `base` ledger shows `[8,12,16,20]`. Exit 0. | Record the k set and a hash of the controls rows at controls time, verify both on `_passed` and at ladder start; halt if changed. |
| 3 | Medium | 149-151 (read_json), 617, 855, 962-968 (crash handler re-raises) | Corrupt or truncated JSON ends in a Python traceback and exit 1, not the clean exit 2 the docstring promises. No overwrite happened. | c3a: exit 1, run record `crashed`; c3b: exit 1, run record untouched; c3c: exit 1, file left at 30 bytes. Logs `scratch-CH4\logs\c3a.out`, `c3b.out`, `c3c.out`. | Wrap `read_json` in try/except and `halt(...)` with the file name, exit 2. |
| 4 | Medium | 616-631 (missing state gives fresh state), 648-678 (archives metrics and restarts at rung 0) | Deleting ladder_state makes the ladder restart silently. Everything is archived, so nothing is lost, but it re-runs the ladder with no warning on stdout. | c3d: exit 0, `done`, stdout has no "resume" or "archiv" text; commands.log lists 4 archive moves (resume, c1-orphan, two redo); cliffs equal baseline (deterministic seeds). | If metrics, checkpoints or c1 seed exist without ladder_state, halt exit 2, as `guard_ladder` does for prepare and controls. |
| 5 | Low | 180-193 (run_state), 962-968 (handles exceptions only) | A hard kill writes no ledger row and leaves the run record `running` with a dead PID. Resume adds only an `archive` row. | `kill\results\results_ledger.jsonl` events: gates, controls, archive, ladder; no crash, stop or halt row for the killed attempt. Run record after kill: `running`, pid 26556. | On resume, detect a `running` record with no live PID and write a "resumed after unclean stop" ledger row. |
| 6 | Low | 378 and 931-933 (prepare-phase guard) | Edited harness under `--phase all` reports "HALTED in prepare: a ladder ... exists". The reason is the code change, so the message misleads. | `scratch-CH4\logs\c4a.out`, `c4c` first attempt (`logs\c4c.out`). | Check the code hash before choosing phases and print the code-change message. |
| 7 | Low | 52 (start hash) vs lazy `import chaos_models` inside phase functions | A `chaos_models.py` edit between the start hash and its import, then reverted before the next check, would run unnoticed. Narrow window. | Not measured. | Import all code modules at top level, or hash each module at import. |
| 8 | Low | 596-604 (controls checked by file name only) | Controls and gates are not checked for matching `b` and `seed` fields, only the data hash. A renamed controls file for another seed passes if the data matches. | Not measured. | Compare `controls["b"]`, `["seed"]` with the tag. |

## 3. PIDs started and confirmed gone (Get-Process -Id, 10:16Z)

Gone: 32944 (prepare), 26556 (killed run), 26656 (resume), 15580 (run A, exit 0), 35760 (B1, exit 3), 9064 (B2, exit 3), 31080 (B3, exit 3), 24452 (c4d, exit 2). Foreground bash runs (base, pause, c3a to c5b, c4a, c4b, c4c first attempt on bash subshell 139) all returned their exit codes before the next command. No python processes of this probe remain (the python.exe still running belong to uv and blender-mcp).

## 4. NOT CHECKED

- Real learners (4000 steps, real width/rate selection, real C1 selection): all numbers are fakes.
- Hard kill during prepare, controls, gates, archive moves, or the DONE ledger write (kill window between `cliffs` write and ledger row).
- Resume after the c4d edit (rung-1 rows dropping) and after reverting the edit.
- Torn last line in metrics (code path read, not tested).
- Lock behaviour on a zero-byte lock file across a reboot, and two seeds running at once.
- Whether `run.py` hash (`START_CODE_HASH`) matches the real harness's current content (real `results\` not compared).
- Unit tests (`test_harness.py`) were not run.
