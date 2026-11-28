<!-- Recovered verbatim from the session record (hand-back message at transcript line 3775, 2026-11-28T09:42:47.639Z UTC). Reader launched at line 3732 as "Code council CG4: process safety, pass 7". Written by the lead session for council CH2 #1 (P9: reports on disk). -->

Council pass 7, lens: process, file and sandbox safety. Read-only. Target: harness\run.py (949 lines), plus BRIEF.md §7 (lines 246-270). I did not run run.py, and used no git or network.

Overall: the path handling is sound. Every read and write is under RESULTS = ..\results (run.py:46), built from HERE, so it does not depend on the current directory. Nothing touches D:. The chaos_data, chaos_stats, chaos_bayes and chaos_models modules have no file I/O (grep found none). The OS lock is taken before any phase work (run.py:897). Archive folders are fresh per call (run.py:233). Files are moved, never deleted. The findings below are the gaps.

Findings:
1. archive() moves files one at a time (236-237). If a move fails after 20 retries (120-127), or Ctrl-C lands mid-loop, some files are archived with no ledger row (243 runs only after the loop). The crash row does not list the moved files. Nothing is lost, but the ledger cannot say what moved.
2. Ledger rows are written after the record they describe: controls at 545-550, ladder DONE at 823-825, gates at 436-449. A crash between the two leaves a passing record with no PASS or DONE row. The record still governs _passed() and resume, so the ledger can disagree with the state the code acts on.
3. peak_mb() (248-265, called at 669) returns the process lifetime peak working set. It includes torch import and the data load, and it only rises. It cannot show a per-learner or per-rung peak, so a memory claim against the "under 500 MB" target would be measuring the wrong thing.
4. run_state clears stale fields only in prepare (380). The controls run (479) keeps next_k and cliffs from an earlier ladder. A plain `--phase controls --fresh` therefore leaves a run record with status "ok" plus old ladder fields.
5. BRIEF:262 launches the ladder with Start-Process but no -PassThru, and no --max-minutes. The PID is known only from the run record (179), which is written after imports. If the process dies during import, there is no record, no lock and no PID. The only handle is the err log.
6. BRIEF:267-268 tells the operator to check the record PID with Get-Process. After a kill, PID reuse can make a dead run look alive. The lock file is the reliable test. The brief should say so, and should add a process search by command line.
7. ledger_append (144-151) and log_cmd (268-270) are not locked across seeds. Two seeds run in parallel can interleave appends to the shared ledger and commands.log.
8. The code hash is taken at 869, after the top-level imports (39-44). An edit to a chaos_*.py between import and hash is not caught. The window is short.
9. Redo of an unfinished rung overwrites its checkpoints (748, 768) without archiving them. The CSV rows are archived (638-655), but the checkpoint files are not.
10. The `--phase all` read-only checks (873-896) run before the lock. Another process can rewrite the controls file between the check and the lock. The lock-side re-check (900-909) only re-reads the data hash.
11. Prepare archives the old data file (378-379) before the new one is built. A crash in between leaves no data file. Recovery works through `--phase all`, but `--phase ladder` would then crash with a raw FileNotFoundError.
12. CODE_FILES (47) lists five files. Any other module the harness imports, such as test_harness.py or a future helper, is outside the hash.
13. Windows lock (196-212) and release (215-223) look correct. Byte 0, fresh fd, LK_NBLCK. Nothing was observed live.

Not checked: SKILL.md laws P3, P5, P9 (not read); BRIEF.md sections 1-6, 8, 9; test_harness.py (not run or read); the chaos_* modules beyond the I/O grep; the MarbleGp interpreter's own write behavior; CLAUDE.md was taken from the system context, not re-read. No run, no test.

| # | severity | file:line | finding | fix |
|---|---|---|---|---|
| 1 | Medium | run.py:236-244 | Partial archive with no ledger row if a move fails | Write a manifest row before moving, or one row per file |
| 2 | Medium | run.py:545-550, 823-825, 436-449 | Record written before its ledger row; crash between leaves them disagreeing | Append the ledger row first with status "pending", or reconcile on resume |
| 3 | Medium | run.py:248-265, 669 | peak_mb is a process lifetime high-water mark, not a learner peak | Report it as process peak only, or sample per fit |
| 4 | Medium | run.py:479, 170-178 | controls run keeps stale next_k and cliffs | Add clear=("cliffs","next_k") to the controls run_state |
| 5 | Medium | BRIEF.md:262 | Start-Process without -PassThru and no --max-minutes; unbounded background run | Add -PassThru and log $p.Id; add --max-minutes if a cap is wanted |
| 6 | Medium | BRIEF.md:267-268 | PID reuse can make a dead run look alive | Tell the operator to test the lock file and match the command line |
| 7 | Low | run.py:144-151, 268-270 | Shared ledger and commands.log not serialized across seeds | Document one run at a time, or add a global lock |
| 8 | Low | run.py:39-44, 869 | Code hash taken after imports | Hash before the chaos_* imports |
| 9 | Low | run.py:748, 768 | Checkpoints of an unfinished rung overwritten silently | Archive before overwriting |
| 10 | Low | run.py:873-896 | Pre-lock controls read races a writer | Re-check the controls record under the lock |
| 11 | Low | run.py:378-379 | Data archived before rebuild; crash leaves no data | Build to tmp first, then archive and swap |
| 12 | Low | run.py:47 | CODE_FILES omits other imported modules | Add every harness module, or hash the whole folder |
| 13 | Low | run.py:196-223 | Windows lock path not observed live | Run a two-process lock test once before the ladder |
