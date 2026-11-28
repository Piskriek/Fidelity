# CB3 operator review (role mirror, pass 2)

Read: BRIEF.md (all, with §5a, §6, §7 closely) and harness/run.py. Not read: chaos_data, chaos_models, chaos_stats, chaos_bayes (run.py:31-33), vendor\, council reports. Nothing run.

## What the operator would type, and where I am guessing

1. **Start in background.** Brief gives the rule, not the command (BRIEF.md:219-220, 256). My guess: `C:\MarbleGp\tools\python312\python.exe -I -B C:\Fidelity\experiments\chaos-horizon\harness\run.py --phase all --seed 20261128` (run.py:4, 590-593). Guessing: how to detach and where stdout goes. Every progress line goes to stdout only (run.py:104, 262-293, 330, 559); no log file is named. `--phase all` runs prepare first, which deletes earlier results (table #1, #2), and runs the ladder without any council gate the brief requires (BRIEF.md:218-220; run.py:600).

2. **See progress.** The brief names files (BRIEF.md:190, 227) but not which to read. I would open `run_b24_s20261128.json` (`status`, `phase`, `next_k`, `cliffs`; run.py:564) and the metrics CSV (run.py:426-446). `commands.log` (run.py:163) is not in the brief's file list (BRIEF.md:227).

3. **Pause after an hour.** There is no manual pause. The brief says `--max-minutes` "pauses cleanly" (BRIEF.md:216), so I would have to set the budget at launch. It is checked only after a finished rung (run.py:567-570). One rung is roughly 12 B fits at 18-22 s each (BRIEF.md:185, 215), about 4-5 min; rung 0 also has 12 C2 fits, and the C1 seed (12 fits, run.py:448-454) runs before any check. A 60-minute budget can overrun by about 10 min at the first pause. Ctrl-C instead records "crashed" (run.py:609-610).

4. **Resume.** The brief gives no command (BRIEF.md:190 names only the resume file). The pause message says "rerun the ladder phase" (run.py:569), so I would type `--phase ladder --seed 20261128 --max-minutes 60`. Typing the start command again (`--phase all`) would wipe the progress (table #1).

5. **Finished, crashed, halted or paused.** Status set and "done = cliffs file + status done" are in BRIEF.md:190, 221-222 and match run.py:92-99, 568, 584, 610. Gaps: `run_state` merges into the old record (run.py:90-99), so a restarted run shows old `cliffs` and `next_k` under status "running". Exit codes 2 (halt) and 3 (lock) are not documented anywhere.

6. **Stop safely.** The brief says "stops the run when the owner says stop" (BRIEF.md:225) with no command. Ctrl-C gives status "crashed" but still releases the lock (run.py:609-616). `Stop-Process` skips the `finally`: the lock stays and status stays "running". The next start clears a lock whose pid is dead (run.py:139-143), and the last finished rung is safe (run.py:563). A mid-rung stop loses that rung, which is redone on resume.

7. **Cliffs and the Bayes ceiling.** Output: `cliffs_b24_s20261128.json` (run.py:572-583), which has `cliffs_minus_bayes_cliff` and `bayes_cliff_minus_b`. Expected Bayes cliff is b+5 ±1 (BRIEF.md:113-114). The edge share (BRIEF.md:207-208) is in the CSV only (run.py:442, 446), not in the cliffs file.

8. **Start over with a new seed.** `--phase all --seed <new>`. Locks are per seed (run.py:126), so two seeds can run together. Caution: table #1.

**Second copy:** refused with exit 3 and a message before any run record is written (run.py:139-141, 598). Good.

**Power cut:** the lock stays. The next start removes it if the pid is dead (run.py:139-143). After a reboot a reused pid can make it refuse with no hint to delete the file (table #11). The metrics CSV is not fsynced but the state file is (run.py:444, 563), so the state can say a rung is done while its rows are lost, and resume will not redo them (table #7).

**--max-minutes:** pauses only between rungs (run.py:567). A rung is about 4-5 min; the first check comes after C1 selection and rung 0.

**Held-out clarity:** CSV `split` is always "test" (run.py:444): held-out. Settings are chosen on validation (run.py:454, 502-508, 515, 531), and controls run on validation (run.py:322-325, 377). `val_acc` sits in the settings JSON without a label. Gate 2 reads test labels for base rates before the ladder (run.py:270-273); labels only, no learner. The Bayes row is tagged "exact-ceiling" (run.py:483-484), but the cliffs file tag says "measured-heldout" for everything (run.py:582).

## Findings

| # | severity | file:line | what the operator would do wrong | fix |
| :-- | :-- | :-- | :-- | :-- |
| 1 | High | run.py:245-246 | Prefix glob: `gates_b24_s2*` matches `gates_b24_s20261128.json`. A new seed "2" (or any prefix of 20261128) silently deletes the default run's gates, controls, metrics, cliffs, ladder state and checkpoints. | Match the tag followed by `.` or `_k`, e.g. `tag + ".*"` and `tag + "_k*"`. Add a test with seeds 2 and 20261128. |
| 2 | High | run.py:245-250, 400, 600 | `--phase all` (the natural start and resume command) runs prepare, which deletes `ladder_state`, `metrics`, `cliffs`. A paused run restarts from zero, and the "already finished" guard at run.py:400 is unreachable. The deletion is logged only to commands.log. | Prepare refuses if ladder files exist unless `--restart`; print deletions to stdout. |
| 3 | High | BRIEF.md:218-220; run.py:600 | Nothing in code or command enforces the council gate before the ladder. `--phase all` runs the ladder straight after gates. | Require a council-signed file for the ladder phase, or split the commands in the brief. |
| 4 | Medium | BRIEF.md:216; run.py:567-570, 609 | No manual pause; Ctrl-C shows "crashed"; the first pause overruns by about 10 min. | Add a pause-file check after each rung; label SIGINT as "stopped". |
| 5 | Medium | run.py:90-99 | Restarted run keeps old `cliffs`/`next_k` under "running"; `first_started_utc` never resets. | Clear run-specific keys on each fresh start. |
| 6 | Medium | BRIEF.md:190, 223-225; run.py:569 | No exact resume or stop command; the pause message does not give the budget flag. | Write the five commands into the brief. |
| 7 | Medium | run.py:442-446, 563 | CSV rows are not flushed or fsynced before the state file is. A power cut can lose rows for a rung the state counts as done; resume will not redo them. | fsync the CSV before `write_json(state)`. |
| 8 | Medium | run.py:442; BRIEF.md:207-208 | `edge_share` divides by the empirical test Bayes edge. From about b+5 the denominator is around 0.5 points, with sampling SE about 0.2 points, so the share is noise. | Use the exact G15 ceiling; blank the share where the edge is under 1 point. |
| 9 | Medium | run.py:448-454; run.py:396 | C1 selection and rung 0 run before any budget check; under `--phase all` prepare and controls are not counted in the budget. | Check the budget inside the C1 and C2 loops; document what the budget covers. |
| 10 | Medium | run.py:95, 104, 262-293, 559 | Progress goes to stdout only; a background launch without redirection loses it. | Write a log file under results. |
| 11 | Medium | run.py:398, 312 | Prepare then ladder (skipping controls) raises FileNotFoundError, recorded as "crashed" with no hint about the missing step. A stale lock from a reused pid gives "refusing" with no hint to delete it. | Check file existence and halt with a named reason; say how to clear a lock. |
| 12 | Low | run.py:9 | Docstring says `run.json`; the real file is `run_b24_s<seed>.json` (run.py:90). | Fix the docstring. |
| 13 | Low | BRIEF.md:67, 73, 75, 158 | `gate0\` and `results\pre_fix_1\` are not created by run.py; the folder for gate0 is never stated. | State the folders in §7. |
| 14 | Low | BRIEF.md:231-234 | Brief says the seed card is "sealed with the seed command"; run.py has no such step and does not use vendor\. Operator cannot tell if it is needed for a new seed. | Say whether it is required, or remove it. |
| 15 | Low | BRIEF.md:215 vs 256 | Time estimate: "1-2 hours" vs "about 3 hours worst case". | Use one figure with its basis. |
| 16 | Low | run.py:572 | "censored above 34" hides whether a learner was still above chance or never learned. | Report the last-rung sign and edge. |

## Not checked
Helper modules (chaos_data, chaos_models, chaos_stats, chaos_bayes); whether the interpreter, `vendor\` or `gate0\` exist; actual stdout, locking and power-cut behaviour (nothing was run); council reports (excluded by instruction); the `D:` drive (the brief says nothing on it).
