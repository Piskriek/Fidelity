<!-- Recovered verbatim from the session record (hand-back message at transcript line 4503, None UTC). Reader launched at line 4395 as "Code council CH3: operator mirror, pass 8". Written by the lead session for council CH2 #1 (P9: reports on disk). -->

CH3 operator review (pass 8, Set B, role mirror). Report also written to C:\Fidelity\experiments\chaos-horizon\council\CH3-operator.md. Read: BRIEF.md §6-7, run.py in full, `run.py --help` output. Nothing else was run.

1. THE SEVEN JOBS
1. Controls with k 8,12,16,20: works, with gaps. The record is written before any halt (run.py:559-560) and halts print a reason (:199-202). Gaps: §7 says read the JSON but not the exit code, and a halt before the archive (:477-491, archive at :492) leaves an old passing record in place (F1). No console "all pass" line (F2). "Foreground, ~10 min" can hit a tool timeout (F3). Unquoted comma list (F4).
2. Ladder in background, find the process: works. The Start-Process pid is the python pid; the run record stores it (run.py:189, written :608). No alive check in §7 (F12).
3. Pause then resume: resume works (run.py:652-673; pause only after state is saved, :817-826). But §7 step 2 has no --max-minutes, so a launched run can only be paused by killing it (F5).
4. Reboot or kill mid-rung: works (lock released by OS, :206-222, :969-970; unfinished-rung rows dropped, :660; redone checkpoints archived, :682; C2 warm start, :717-725). A hard kill writes no ledger row and leaves "running" with a dead pid (F6).
5. Harness file edited while paused: resume halts correctly (:599-601, start hash at :52/:891). Halt text does not say that restoring the file and rerunning clears it (F8). Metrics and state files are not hashed (F9).
6. Finish: cliffs and verdicts in cliffs_b24_s20261128.json (verdicts_vs_B, :845); DONE row (:846); record "done" (:848). Gap: if the process dies between :845 and :848, a resume prints "already finished" (:605-607), writes nothing, and the record stays "running" (F7). §7 has no clean-finish checklist (F14).
7. Same command twice, or prepare while a ladder exists: works (lock refuses with exit 3 at :923 before any log or record write; guard_ladder :373-383). Gap: --b other than 24 writes a "running" record and exits 1 (:392, :394, quotas :310) (F11).

2. FINDINGS (sev | BRIEF | run.py | operator impact | fix)
F1 | Medium | §7 step 1 | :477-491 | Stale passing record can be read as a pass after a pre-archive halt | Check $LASTEXITCODE and code_sha256; archive old record before halts
F2 | Low | §7 step 1 | :508-509, :564 | No pass summary on console | Print "controls: ALL PASS (n checks)"
F3 | Low | §7 step 1 | timing note | 2-min tool timeout may kill controls | Use 600000 ms timeout or background and poll
F4 | Low | §7 step 1 | :864-871 | Unquoted 8,12,16,20 may split (argparse then exits 2, loud) | Quote '8,12,16,20'
F5 | Medium | §7 step 2 | :822-826 | No pause path without kill | Add --max-minutes to step 2 or document kill path
F6 | Medium | §4 ledger claim | :955-968, :280-282 | Hard kill leaves no ledger row | Log a resume row noting prior "running" with dead pid
F7 | Medium | §7 finish | :605-607 vs :845-848 | Crash in the 3-line window leaves "running", no DONE row | Write "done" record and DONE row on early return if missing
F8 | Low | §7 step 4 | :599-601, :124-126 | Halt text omits "restore file and rerun clears it" | Add that sentence
F9 | Medium | §7 files | :647-673, :615-631 | Hand edit of metrics or state CSV/JSON accepted silently | Hash metrics and state at each rung end
F10 | Low | §7 commands | :874-883 | --help has no description, exit codes only in docstring | description=__doc__; help text for all flags
F11 | Low | §7 refusals | :392, :394, :310 | --b != 24 writes a record and exits 1, not 2 | Validate --b before the lock
F12 | Low | §7 step 2 | :819 | No command to tell alive from hung | Get-Process plus updated_utc staleness (~15 min)
F13 | Low | §7 step 2 | :923-924 | Refused second start's $p.Id is a dead pid | Tell operator to check the first run's record
F14 | Low | §7 finish | :244-245, :668-669 | Resume or archive lines in a finished run; no rule for clean | Add a clean-run checklist

3. NOT CHECKED
- chaos_data.py, chaos_stats.py, chaos_models.py not read (FloatingPointError path at :949 depends on numpy error settings; learner details and memory not verified).
- Whether PowerShell splits an unquoted comma list (F4): no probe allowed.
- Real Windows msvcrt.locking behaviour against a second reader; PowerShell tool timeout (F3).
- Pre-lock reads (:895-922) racing os.replace on Windows (PermissionError traceback before the lock). Not run.
- No run, prepare, controls or ladder run. Ledger, commands.log and results folder not read, so current run state is unknown.
- Timings in the brief (10 min, 1-3 h) not measured.
