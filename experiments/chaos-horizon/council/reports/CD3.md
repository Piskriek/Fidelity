<!-- Recovered verbatim from the session record (hand-back message at transcript line 2921, None UTC). Reader launched at line 2852 as "Code council CD3: operator view, pass 4". Written by the lead session for council CH2 #1 (P9: reports on disk). -->

CD3 operator review (role mirror). Read only BRIEF.md (§5a, §6, §7, §10, plus status lines 3-5 and §11) and harness/run.py. No commands run, no council reports read. Per the system rule against report files, I did not write council\CD3-operator.md; this message is the report.

**Walkthrough (what I would type, and where I would guess)**

1. Full run, k 8,12,16,20: `C:\MarbleGp\tools\python312\python.exe -I -B C:\Fidelity\experiments\chaos-horizon\harness\run.py --phase all --shuffle-k 8,12,16,20`. Guess: BRIEF:241 and run.py:4 show a bare `run.py`, so I would need the full path. BRIEF gives no stdout redirect for "in the background", so gate and control verdicts would be lost. Also the k set is still an open owner decision (BRIEF:4, :297-298).
2. Progress: no progress command exists. I would read `results\run_b24_s20261128.json` (next_k) and tail `metrics_*.csv` (run.py:46-47). The brief does not say which file shows progress.
3. Pause after an hour: not possible on a live run. It works only if launched with `--max-minutes 60` (run.py:688-691; BRIEF:246-247). Otherwise the only option is a kill.
4. Resume: repeat the same command. If I omit --shuffle-k, the default 16 differs from the stored set, controls rerun, and clear_derived halts (run.py:742, 303-305).
5. Finished / crashed / halted / paused / killed: run record status (run.py:145-156). Done = "done" plus cliffs file. Halted = exit 2. Crashed = only a Python exception (run.py:757-759). Paused = "paused" but exit 0, same as done (run.py:691). Killed or power loss = "running" with a dead pid. Ctrl+C = "crashed". I cannot tell killed from power loss.
6. Stop safely: no stop command. Stop-Process is data-safe (rung redone, run.py:535-551), but the record then says "running".
7. Change k after start: `--phase all --shuffle-k 8,12,16,20 --fresh`. --fresh deletes the finished cliffs file and every rung row with no archive (run.py:306-309). This is the main risk. Without --fresh the halt is clear (run.py:303-305), but the same message suggests `--phase all` to resume, which halts again.
8. New seed: `--seed 20261129`. Files and lock are per tag (run.py:74-75); no --fresh needed. I might add --fresh out of habit, which is harmless here.
9. Cliffs and ceiling: `cliffs_b24_s20261128.json`. Output is printed to console only. Censored learners are the string "censored above 34", and cliffs_minus_bayes_cliff is null for them, with no note explaining why (run.py:693-699). The expected Bayes cliff b+5 ±1 (BRIEF:121-122) is not compared in the output.

**Specific checks**
- Two copies, same seed: the OS lock refuses the second with exit 3 (run.py:177-180) and the record is intact. But log_cmd runs before the lock (run.py:731-732), so commands.log gets a line for the refused run. Two different seeds: no concurrency cap, and the brief sets 500 MB per run against 1.5 GB free (BRIEF:234; G1).
- Power loss mid-rung: writes are atomic (run.py:113-119); unfinished metrics rows are dropped (run.py:535-547); the C2 checkpoint fallback looks right (run.py:586-593). Verified by reading only.
- Code edited between runs: five-file hash (run.py:44, 95-100); ladder halts correctly (run.py:486). BRIEF.md edits are not hashed, and the run record has no code hash.
- Halt messages: gate failure (run.py:380-382) and out-of-band control (run.py:470-472) say nothing about the next step. The ladder "--fresh to start over" (run.py:506-507) does not warn that finished results are deleted. The C1 message (run.py:580) says --fresh, but phase_ladder has no fresh parameter (run.py:477), so `--phase ladder --fresh` does nothing.

**Not checked:** nothing was run; msvcrt locking behaviour on this Windows build; chaos_data, chaos_stats, chaos_models and chaos_bayes bodies; whether the MarbleGp interpreter exists today; D: locks; power loss tested in practice.

| # | severity | file:line | what the operator would do wrong | fix |
| :- | :- | :- | :- | :- |
| 1 | High | run.py:306-309; run.py:10-11; BRIEF:243-245 | Uses --fresh to change k or restart, deleting the finished cliffs and all rung rows with no archive | Move old files into results\archive_<utc>\ first, or refuse --fresh while cliffs exists unless an archive flag is given |
| 2 | Medium | run.py:303-305 | After a code or k change, follows "--phase ladder / --phase all to resume", which halts again | Name the real choices: restore the code, or --fresh after archiving |
| 3 | Medium | run.py:145-156; run.py:757-759; BRIEF:252-254 | Reads a killed or power-lost run as "running" forever; reads Ctrl+C as a crash | Record KeyboardInterrupt as "stopped"; add a stale-pid check command |
| 4 | Medium | run.py:688-691; BRIEF:246-247 | Expects to pause a live run; pause exists only if --max-minutes was given at launch | Put the launch flag in the brief's step list; say that stop is a kill |
| 5 | Medium | run.py:691; run.py:707 | Cannot script "finished" vs "paused"; both exit 0 | Return a distinct exit code for paused |
| 6 | Medium | run.py:504-507; run.py:742; run.py:728 | Resumes without --shuffle-k, which restarts controls and halts | Store the k set in the run record and read it on resume, or make the flag required |
| 7 | Medium | run.py:580; run.py:477; run.py:736-744 | Follows "--fresh" from the ladder halt under --phase ladder; nothing happens | Say "--phase all --fresh" in the message |
| 8 | Medium | run.py:380-382; run.py:470-472 | Sees a gate or control halt with no next step, so may change k or seed until it passes | Add "do not change k or seed to pass; record any change" to the halt text |
| 9 | Medium | run.py:731-732; BRIEF:234 | Starts two seeds with no memory cap on 1.5 GB free; refused duplicates still write commands.log | Count live locks before starting; write the log line after the lock is taken |
| 10 | Medium | BRIEF:241; run.py:4; BRIEF:236-237 | Runs a relative run.py with no log file, and loses console verdicts | Give the absolute command and a stdout log path in the brief |
| 11 | Low | run.py:425-429 | Compares the k=16 control across runs, though its shuffle depends on the other k values | Seed each k's shuffle from k itself |
| 12 | Low | run.py:693-699 | Mixes int and string cliffs and nulls for censored learners without a note | Document the types in BRIEF §6 |
| 13 | Low | run.py:44; run.py:95-100; BRIEF:253 | Brief edits are not hashed; run record has no code hash | Put the code hash in the run record |
