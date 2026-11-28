# CH3 operator review (pass 8, Lens Set B, role mirror: the operator)

Read: BRIEF.md §6 and §7 (plus §4 and §10 where §7 points), run.py in full (975 lines), and the output of `run.py --help`. Nothing else was run. Times are not needed for these findings.

## 1. The seven jobs

1. **Controls with k 8,12,16,20: works, with gaps.** The run writes `controls_b24_s20261128.json` before any halt (run.py:559-560) and prints a reason on halt (:199-202). Gaps: BRIEF §7 step 1 says "read the file" but not the exit code, and a halt before the archive step leaves an old record in place (F1). Pass has no summary line on the console (F2). The brief says "foreground" for about 10 minutes (F3). Unquoted `8,12,16,20` (F4).
2. **Ladder in background, find the process: works.** `Start-Process -PassThru` returns the python process id. The run record stores `pid` (run.py:189, written at run.py:608). Gap: §7 gives no alive check (F12).
3. **Pause, then resume: resume works, pause is not available as written.** Pause only happens after the rung's state is saved (run.py:817-826), so no partial rung is left. Resume drops rows of the unfinished rung (run.py:652-673). But BRIEF §7 step 2 has no `--max-minutes`, so a launched run can only be paused by killing it (F5).
4. **Reboot or kill mid-rung: works.** The OS releases the lock (run.py:206-222, :969-970). Rows of the unfinished rung are dropped (run.py:660), redone checkpoints are archived (run.py:682), and C2 warm-starts from the previous rung's checkpoint (run.py:717-725). Gap: a hard kill writes no ledger row, and the record stays "running" with a dead pid (F6).
5. **Harness file edited while paused: resume halts, which is correct.** The start hash (run.py:52, :891) differs from the controls hash, so the ladder halts (run.py:599-601). Gaps: the halt text does not say that restoring the file and rerunning without `--fresh` clears it (F8). Metrics and state files are not hashed (F9).
6. **Finish: works, with a gap.** Cliffs and verdicts go to `cliffs_b24_s20261128.json` (`verdicts_vs_B`, run.py:845). The ledger gets a DONE row (:846) and the record becomes "done" (:848). Gap: an early return when cliffs already exist changes nothing (F7). BRIEF §7 gives no "clean" checklist (F14).
7. **Same command twice, or prepare while a ladder exists: works.** The second process is refused by the lock (run.py:923, exit 3) before any log line (:924) or record write. Prepare with a ladder present halts (run.py:373-383) or is refused by the lock. `--fresh` archives, it does not delete. Gap: a refused `--b` is not refused cleanly (F11).

## 2. Findings

| # | Sev | BRIEF line | run.py file:line | What goes wrong for the operator | Fix |
| :-- | :-- | :-- | :-- | :-- | :-- |
| F1 | Medium | §7 step 1 ("then read controls_*.json") | :477-491 (halts before the archive at :492) | A rerun that halts before the archive leaves an old passing record in place. Reading `all_pass` alone shows a pass that did not happen for this code. | Operator checks `$LASTEXITCODE` (0 = pass) and `code_sha256` in the file. Code: archive old controls record before any halt. |
| F2 | Low | §7 step 1 | :508-509, :564 | No console line says "all controls passed"; the pass is only in the JSON. | Print a final `controls: ALL PASS (n checks)` line. |
| F3 | Low | §7 step 1 ("foreground", about 10 min) | n/a (timing from brief) | A default 2-minute tool timeout can kill the shell mid-run. | Say to use a 600000 ms timeout or to run it in background and poll. |
| F4 | Low | §7 step 1 (`--shuffle-k 8,12,16,20`) | :864-871 (parse) | Not checked whether PowerShell passes the comma list as one argument. If it splits, argparse rejects it with exit 2 before any file is touched (safe but confusing). | Quote the value: `--shuffle-k '8,12,16,20'`. |
| F5 | Medium | §7 step 2 (no `--max-minutes`) | :822-826 | Pause is only possible if M is set at launch. Without it the only pause is a kill, which leaves "running" and no pause row. | Add `--max-minutes 60` (or chosen M) to step 2, or document kill-then-resume explicitly. |
| F6 | Medium | §4 (ledger "crash, pause, stop") | :955-968 (only exceptions and Ctrl-C are logged); :280-282 (commands.log) | A hard kill or power loss leaves no ledger row. The operator may believe the ledger is complete. | On resume, log a ledger row that says the prior status was "running" with a dead pid. |
| F7 | Medium | §7 Files / progress (finish) | :605-607 (early return) vs :845-848 | If the process dies between writing cliffs (:845) and the DONE row and "done" record (:846-848), a resume prints "already finished", writes nothing, and the record stays "running" with no DONE row. | On the early return, write the "done" record and the DONE row if they are missing. |
| F8 | Low | §7 step 4 | :599-601 (halt text) and :124-126 | The halt tells the operator to rerun with `--fresh`, which archives the whole ladder. It does not say that restoring the edited file and rerunning the same command clears the halt. | Add that sentence to the halt's `next_step`. |
| F9 | Medium | §7 Files ("JSON, data and model files are written atomically") | :647-673, :615-631 | Resume trusts the metrics CSV and ladder state as they are on disk. A hand edit of either is accepted silently (only the header and k column are checked). | Store and check a hash of the metrics and state files at each rung end. |
| F10 | Low | §7 commands | :874-883 (no description) | `--help` shows no exit codes and no description. The only copy of the exit codes is the module docstring. | Pass `description=__doc__` to `ArgumentParser`; add help text to `--phase`, `--b`, `--seed`, `--max-minutes`. |
| F11 | Low | §7 "refused before anything is touched" | :392 (run record), :394 with :310 (quotas) | `--b` other than 24 writes a "running" record and then exits with status 1 (not 2). The docstring's promise of "no record" does not hold. | Validate `--b` in `main` before the lock. |
| F12 | Low | §7 step 2 (no alive check) | :819 (`updated_utc` only at rung boundaries) | The operator has no command to tell alive from hung. | Give `Get-Process -Id <pid>` plus the log tail, and say a run is suspect if `updated_utc` is more than about 15 min old. |
| F13 | Low | §7 step 2 | :923-924 | A refused second start exits 3, and its `$p.Id` is a dead pid. The operator might read it as the run. | Say in §7 to check the first run's record, not `$p`. |
| F14 | Low | §7 (no clean-finish check) | :244-245, :668-669 (archive and resume lines in commands.log) | A finished run can contain resume or archive events; the brief does not say whether that counts as clean. | Add a short "clean" list: status done, DONE row, no halt rows, and what each resume or archive line means. |

Verified working as written: the lock message at run.py:220-221 (exit 3); resume after pause (run.py:652-673); kill and resume mid-rung (run.py:206-222, :660, :682, :717-725); edit-then-resume halt (run.py:599-601); prepare while a ladder exists (run.py:373-383, :923).

## 3. NOT CHECKED

- chaos_data.py, chaos_stats.py, chaos_models.py were not read. The FloatingPointError path (run.py:949) depends on a numpy error setting I did not verify, and so do the learner details and memory behaviour.
- Whether PowerShell splits an unquoted comma list (F4): no probe is allowed by the brief for this review.
- Real Windows behaviour of `msvcrt.locking` against a second reader, and the PowerShell tool's timeout (F3).
- Whether the pre-lock reads (run.py:895-922) can hit a file during `os.replace` on Windows (a PermissionError would give a traceback before the lock). Not run.
- No run, no prepare, no controls, no ladder. The ledger, commands.log, and the existing results folder were not read, so the state of the current run is not known.
- The 10-minute and 1-to-3-hour timings in the brief are not measured here.
