<!-- Recovered verbatim from the session record (hand-back message at transcript line 1892, None UTC). Reader launched at line 1819 as "Code council CA4: process and sandbox". Written by the lead session for council CH2 #1 (P9: reports on disk). -->

CA4 review: process, file and sandbox safety of the harness. Full report also written to C:\Fidelity\experiments\chaos-horizon\council\CA4-process.md.

Scope: harness\run.py, chaos_models.py, chaos_data.py, chaos_bayes.py, the probe scripts, test_harness.py (grep only). Read-only. run.py was not run. I also read results\run.json, results\commands.log and the process list.

Overall: every read and write is under C:\Fidelity\experiments\chaos-horizon\ on C:. Nothing touches D:. torch.load is safe. The main risks are the run record (run.json) and resume after a crash, which can duplicate CSV rows.

Answers to the eight checks:
1. Paths: all from HERE and RESULTS, both absolute (run.py:22, 32, 43-44). No cwd-relative path. No D: path. The only outside read is the interpreter at C:\MarbleGp\tools\python312 (run.py:4) and its stdlib and site-packages.
2. run.json: holds pid, command, status, phase. started_utc is set once per file, not per process (run.py:63). Stale reason and detail from an earlier halt survive a later "ok" (run.py:60, 68). Confirmed in results\run.json: started_utc 07:30:46Z is the prepare run, while the record shows the controls phase updated 07:56:34Z with status "ok" and a halt reason still present. A crash leaves status "running": phases set "running" (run.py:157, 215, 286) and main has no try/except (run.py:437-447). Covers Ctrl-C and the RuntimeError at chaos_data.py:106.
3. Atomic writes: write_json uses tmp plus os.replace (run.py:47-51) but no fsync. The .npz and .pt files are written in place (run.py:160, 317, 376, 395), so a crash can leave partial files.
4. Resume: duplicates, not gaps. Each model's row is appended as it finishes (run.py:305-310, 343, 403). The state file is written only after the whole rung (run.py:419-421). A crash in rung k makes resume redo rung k (run.py:335) and append its rows again. Repeated rows match except wall_s and peak_mb.
5. Memory: A1 at up to 2^22 bins uses two 32 MB arrays per fit (chaos_models.py:19, 47-48), with the best fit kept (run.py:361-366), so about 128 MB peak. Data file is 3.67 MB on disk (observed). Unknown: split_cache (chaos_data.py:102, 113-116) holds every distinct cell drawn, never evicted; estimate 0.1 to 0.3 GB, not measured.
6. Time: at 20 s per 4000-step fit (from the brief, not measured), single thread: B = 35 rungs x 12 candidates x 20 s, about 8,400 s. C2 = 12 at k=0 plus 3 per rung for k=1..34, about 2,280 s. C1 seed: 12 float64 fits, not timed. Worst case about 3.0 h. The stop rule bounds a learner only after two consecutive quiet rungs (run.py:355-356, 405-413, 422-423). Significant anti-correlated rungs are not quiet (run.py:406-407), so they run to k=34. No wall-clock budget.
7. Child processes and threads: none in the harness. Torch and BLAS pools are in-process and end with it.
8. torch.load(weights_only=True) at run.py:322 and 331: safe. np.load at run.py:112 is not in a with block and does not set allow_pickle=False.

Findings (severity | file:line | finding | fix):
1 | High | run.py:305-310, 343, 403 with 419-421 | Crash mid-rung makes resume append duplicate CSV rows | Tag rows with rung, or truncate CSV to k < next_k on resume, or write state before rows
2 | Medium | run.py:59-64, 437-447 | Crash or Ctrl-C leaves run.json at "running" with dead pid | try/except BaseException in main writing status "crashed", then re-raise
3 | Medium | run.py:63, 60, 68 | started_utc kept from earlier processes; halt fields survive "ok" (seen in results\run.json) | Per-process run list with start times; clear reason/detail on success
4 | Medium | run.py:213, 294, 300, 313 | State, gates and c1 files keyed by b only; a different --seed reuses other seed's state | Put seed in file names or check it inside files
5 | Medium | run.py:89-91; all phases | No single-instance lock; two runs can write the same CSV and state | Exclusive lock file with pid; refuse if a live process holds it
6 | Medium | run.py:172, 290, 335, 355-356, 422-423; chaos_models.py:172-179 | Worst case about 3 h, no time budget; stop rule misses anti-correlated rungs | --max-minutes guard that halts cleanly after saving next_k; log per-rung time
7 | Medium | run.py:160, 317, 376, 395 | Non-atomic .npz and .pt writes | tmp name then os.replace
8 | Medium | run.py:160 with 202 | Data rewritten before gates file; crash leaves old all_pass=true gates beside new data | Delete gates file at start of prepare
9 | Medium | chaos_data.py:102, 113-116 | split_cache unbounded (estimate 0.1 to 0.3 GB, not measured) | numpy int8 array of size 2^b+1 (about 16.8 MB at b=24)
10 | Low | run.py:61, 444 | Command omits -I -B flags | Record sys.flags or full launch line
11 | Low | run.py:6 | Docstring says nothing read outside folder; interpreter stdlib on C:\MarbleGp is read | Reword
12 | Low | run.py:112 | np.load not in with block; no allow_pickle=False | with np.load(f, allow_pickle=False) as z
13 | Low | run.py:47-51 | No fsync; Windows os.replace can fail if file held, leaving "running" | fsync; retry on PermissionError
14 | Low | run.py:328-333, 388-393 | Missing C2 checkpoint silently reruns rung cold | Halt instead
15 | Low | probe_shuffle_null.py:71; probe_shuffle_null2.py:76 | Probe results not logged in commands.log or run.json, though cited by run.py:238-243 | Log them; atomic write

Passed: no D: writes; no harness process running (only blender-mcp python.exe processes); no stray .tmp files in results.

Not checked: run timings and RAM peaks (no run made); split_cache estimate; statistics and label correctness; the shuffle-control change (run.py:238-243) beyond the audit trail; chaos_stats.py, test_harness.py content, unit_tests.log, other council files. No git, network or installs used.
