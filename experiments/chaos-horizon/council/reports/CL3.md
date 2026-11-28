# CL3 - Role mirror, the operator (pass 12, Lens Set B)

Reader: CL3. Lens: the operator, who knows only BRIEF.md §6-§7, the run.py docstring and printed messages, and `run.py --help`.
Code hash: frozen for this pass; read-only. Nothing in harness\ or results\ was written. No controls or ladder was run.

## Walkthrough (brief §7 steps 1-7)

1. Controls with `--shuffle-k '8,12,16,20'`: NOT RUN (the brief allows only `--help`, and controls writes results\). Traced instead: the k list parses to a sorted set (run.py:1181-1192); exit 0 on pass (main returns normally), 2 on halt (halt(), run.py:341), 3 on lock (run.py:358-359). The "26 checks" text matches the code: 4 k x 5 learners + 5 beyond + 1 memoriser = 26 (run.py:713, 722-724). The "roughly 7 %" false-alarm figure is correct: 1-(1-0.0027)^26 = 6.8 %.
2. Ladder in background: NOT RUN. The command parses in PowerShell 7 (no spaces in the paths, so the -ArgumentList array is safe). The run record shows "running" at run.py:888; updated_utc refreshes only at rung boundaries (run.py:1099). Finding 6.
3. Stop and resume: traced. Stop-Process leaves "running"; the next start takes the OS lock and writes a killed row (run.py:1276-1283); the same command resumes (phase_ladder, run.py:748-).
4. Crash mid-rung and during the state save: traced. Rows of the unfinished rung are dropped and the file archived (run.py:925-933). The state ledger row is written before the file (run.py:803-810). On resume the file may match the last two saves (run.py:834-841); the note is printed at run.py:847-848. Answer to the brief's question: yes, the operator sees that note only on the resumed run's console; it is not in the ledger or the run record (Finding 5).
5. Library updated between pause and resume: traced. The check runs on every ladder start and halts before any work (run.py:771-776). `--phase all` skips controls without a version check (_passed, run.py:1174-1178) and then halts in the ladder (Finding 4 covers the gates side).
6. Clean finish: traced. Exit 0; run record "done" (run.py:1131); cliffs file and its SHA in the DONE row (run.py:1127-1130). A late finish is handled by finish_late (run.py:1135-1171).
7. Seal halts, next steps: gates (run.py:620-624) complete; state (run.py:841-846) complete with the no-copy fallback; cliffs (run.py:1146-1150) and config (run.py:869-872) complete. Controls seal: Finding 1.

## What holds

- Exit codes match the brief: 2 halt (run.py:341), 3 lock (run.py:358-359), 4 pause (run.py:1103-1106). `--help` ran with `-I -B` and exited 0, and its text matches brief §7.
- The `-I -B` refusal runs before any import or write (run.py:38-43 and run.py:1210-1213).
- Power loss or Stop-Process is recognised as "killed" on the next start (run.py:1276-1283); the OS lock is released when the process ends (run.py:352-363).
- Ledger-before-file ordering for the state (run.py:803-810) means a crash between the two resumes from the last matching save.
- Every halt message in phase_ladder ends with the NO_GOALPOST line (run.py:340).

## Findings

| # | severity | file:line | finding | evidence | fix |
|---|---|---|---|---|---|
| 1 | Medium | run.py:763-770 (also run.py:1236-1239) | The controls-seal halt says "if it was edited, put back the record that passed from the newest archive". No archive holds that record unless a later controls run replaced it, and the PASS row keeps only the SHA (run.py:720-721). Unlike the state, cliffs and config halts, this message has no "stop and tell the owner" fallback. Its rerun advice also omits --fresh, which guard_ladder requires when a ladder exists (run.py:516-528). | Archive happens only at run.py:645, before a rerun. | Append the no_copy text and "with --fresh if a ladder exists" to both messages. |
| 2 | Low | run.py:287, run.py:790 | These halts pass no next_step, so halt() prints no "next step" line (run.py:338-339). | Only the NO_GOALPOST line appears. | Pass a next_step to each. |
| 3 | Low | run.py:322-324, run.py:336 | halt() detail (library versions, file lists, field names) goes only to the run record. The next start's run_state("running") pops it (run.py:322-324), and the ledger halt row keeps only the reason. | The console prints reason and next step only (run.py:337-340). | Print detail to the console and add it to the ledger halt row. |
| 4 | Low | run.py:588-599 (gates record); versions written at run.py:703, read at run.py:771 | The gates record has no library versions, so controls can run under different libraries from the prepare that produced the gates, with no check. The controls record then stamps only the newer versions. | Gate values feed no ladder number, and the data SHA chain (run.py:633-636, 771-786) still catches data changes. | Record versions in the gates record and check them in phase_controls. |
| 5 | Low | run.py:847-848; phase_ladder "created" branch | The crash-between-row-and-file note is printed only to the resumed run's console. It is not in the ledger or the run record. If the dangling save was the first ("created"), state is None, the saves check is skipped, and no note prints; a second ladder_start row is appended. | Brief §7 says "resumes with a note"; the note is the only trace. | Write a ledger "resume" row with the note, including for the first-save case. |
| 6 | Low | run.py:888; run.py:1099 | updated_utc is not refreshed between run start and the first rung end. That interval includes C1 seed selection and rung 0, which the brief says can take about 10 minutes. The brief's hung-run test ("far older than the slowest rung so far") has no baseline for rung 0. | Only run_state calls at lines 888 and 1099 refresh it. | Add a heartbeat after the "C1 seed:" print (run.py:~970). |
| 7 | Low | BRIEF.md §7 "Commands", item 2 | The Start-Process example has no --max-minutes, so a ladder started exactly as written cannot be paused. The text says to add it. | The example and the prose disagree. | Put --max-minutes in the example line. |
| 8 | Low | BRIEF.md §7 "Commands", item 1 | "Run this step once" conflicts with "Repeating it with the same k set is allowed". | Both sentences are in item 1. | Say a second run with the same k set is allowed and archives the first. |
| 9 | Low | run.py:771-776 | The version-halt next step does not say where the old versions are recorded (the controls record field "versions", run.py:703) or how to restore them. | Brief §7 step 5 asks for "restore the versions". | Name the field and the restore step. |
| 10 | Low | BRIEF.md §7 "Process control" | "a library update in the middle of a ladder halts it" overstates the check. The check runs only at a start or resume (run.py:771), so a change during a live process is seen at the next start. | Within one process the modules are loaded once, so results are not mixed. | Say "between pause and resume". |

## NOT CHECKED

- Did not run controls, the ladder, prepare, or the unit tests. Only `run.py --help` was run (EXIT 0; no process left running, none to confirm gone).
- Did not execute any §7 PowerShell command; PowerShell 7 correctness is by reading only.
- Did not open results\, the ledger, commands.log, or any .jsonl transcript.
- Did not check chaos_data.py, chaos_stats.py, chaos_bayes.py, chaos_models.py, or the frozen code hash.
- Did not verify the Windows lock (msvcrt) behaviour, Start-Process output redirection, or the tool time limit on a real machine.
- Did not check archive-folder name collisions beyond reading archive() (run.py:374-394).
- Line numbers for phase_ladder and phase_controls sub-steps are from grep and reading; a few are marked approximate.
