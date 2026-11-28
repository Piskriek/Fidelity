# CA4 review: process, file and sandbox safety of the harness

Scope: `harness\run.py`, `chaos_models.py`, `chaos_data.py`, `chaos_bayes.py`, the probe scripts, `test_harness.py` (grep only). Read-only. run.py was not run. I also read `results\run.json`, `results\commands.log` and the process list.

Overall: every read and write is under `C:\Fidelity\experiments\chaos-horizon\` on C:. Nothing touches D:. `torch.load` is safe. The main risks are the run record (run.json) and resume after a crash, which can duplicate CSV rows.

## Answers to the eight checks

1. **Paths.** All paths come from `HERE` and `RESULTS`, both absolute (run.py:22, 32, 43-44). No cwd-relative path. No D: path in the harness. The one outside read is the interpreter, `C:\MarbleGp\tools\python312\python.exe` (run.py:4), with its stdlib and site-packages.
2. **run.json.** It holds pid, command, status and phase. `started_utc` is set once per file, not per process (run.py:63). Stale `reason` and `detail` from an earlier halt survive a later "ok" (run.py:60, 68). Confirmed in `results\run.json`: `started_utc` is 07:30:46Z (the prepare run) while the record shows the controls phase updated at 07:56:34Z, with status "ok" and a halt reason still present. An exception leaves status "running": phases set "running" (run.py:157, 215, 286) and `main` has no try/except (run.py:437-447). This also covers Ctrl-C and the RuntimeError at chaos_data.py:106.
3. **Atomic writes.** `write_json` uses tmp plus `os.replace` (run.py:47-51), but without fsync. The `.npz` and `.pt` files are written in place (run.py:160, 317, 376, 395), so a crash leaves a partial file.
4. **Resume.** Duplicates, not gaps. Each model's row is appended to the CSV as it finishes (run.py:305-310, 343, 403). The state file is written only after the whole rung (run.py:419-421). A crash in rung k makes resume redo rung k (run.py:335) and append its rows again. The repeated rows match except `wall_s` and `peak_mb`, but a count of rows per model would double.
5. **Memory.** A1 fits up to 2^22 bins: two 32 MB arrays per fit (chaos_models.py:19, 47-48), with the best fit kept (run.py:361-366), so about 128 MB peak. The data file is 3.67 MB on disk (observed). The bigger unknown is `split_cache` in `build_dataset` (chaos_data.py:102, 113-116). It holds every distinct cell drawn, including after its quota is full, and is never evicted. My estimate is 0.1 to 0.3 GB, not measured. A numpy array of size 2^b+1 (about 16.8 MB for b=24) would be bounded.
6. **Time.** Assuming 20 s per 4,000-step fit, single thread (run.py:212, 283): B takes 35 rungs x 12 candidates (chaos_models.py:168-180) x 20 s, about 8,400 s. C2 takes 12 candidates at k=0 plus 3 per rung for k=1..34, about 2,280 s. C1's seed takes 12 float64 fits, not timed. The rest is seconds. Worst case is about 3.0 h. The stop rule (run.py:355-356, 405-413, 422-423) bounds a learner only after two consecutive quiet rungs. Rungs with significant anti-correlation are not quiet (run.py:406-407), so they run to k=34. There is no wall-clock budget.
7. **Child processes and threads.** None in the harness (no subprocess, threading or multiprocessing). Torch and BLAS pools live inside the process and end with it. OpenBLAS threads are not capped, which matters only for speed.
8. **Loading.** `torch.load(..., weights_only=True)` at run.py:322 and 331, which is safe. `np.load` at run.py:112 is outside a `with` block and does not state `allow_pickle=False`.

Other checks that passed: no D: writes; no harness process running (the only python.exe processes are blender-mcp); no stray `.tmp` files in results.

## Findings

| # | severity | file:line | finding | fix |
|---|---|---|---|---|
| 1 | High | run.py:305-310, 343, 403 with 419-421 | Crash mid-rung makes resume append duplicate rows to the CSV. | Record the rung in each row, or truncate the CSV to rows with k < next_k on resume, or write the state before the rows. |
| 2 | Medium | run.py:59-64, 437-447 | A crash or Ctrl-C leaves run.json at "running" with a dead pid. | Wrap `main` in try/except BaseException: write status "crashed" with the traceback, then re-raise. |
| 3 | Medium | run.py:63, 60, 68 | `started_utc` is kept from earlier processes; halt fields survive a later "ok". Seen in results\run.json. | Keep a list of runs with per-process start times; clear `reason` and `detail` on success. |
| 4 | Medium | run.py:213, 294, 300, 313 | State, gates and c1 files are keyed by b only, so a different `--seed` reuses another seed's state. | Put the seed in every file name, or store and check the seed inside each file. |
| 5 | Medium | run.py:89-91; all phases | No single-instance lock. Two runs can write the same CSV and state. | Take an exclusive lock file holding the pid, and refuse to start if it is held by a live process. |
| 6 | Medium | run.py:172, 290, 335, 355-356, 422-423; chaos_models.py:172-179 | Worst case about 3 h with no time budget; the stop rule does not cover anti-correlated rungs. | Add a `--max-minutes` guard that halts cleanly after saving next_k, and log per-rung wall time. |
| 7 | Medium | run.py:160, 317, 376, 395 | Non-atomic writes of .npz and .pt. A crash can leave partial files. | Write to a tmp name and `os.replace`. |
| 8 | Medium | run.py:160 with 202 | Prepare rewrites the data before the gates file. A crash in between leaves an old gates file with all_pass true beside new data. | Delete the gates file at the start of prepare. |
| 9 | Medium | chaos_data.py:102, 113-116 | `split_cache` is an unbounded dict of every distinct cell drawn (estimate 0.1 to 0.3 GB, not measured). | Use a numpy int8 array of size 2^b+1 (about 16.8 MB at b=24). |
| 10 | Low | run.py:61, 444 | The command omits the `-I -B` interpreter flags (sys.argv only). | Record `sys.flags` or the full launch line. |
| 11 | Low | run.py:6 | Docstring says the run reads nothing outside the folder; it reads the interpreter's stdlib and packages on C:\MarbleGp. | Reword the docstring. |
| 12 | Low | run.py:112 | `np.load` is not in a `with` block and does not set `allow_pickle=False`. | `with np.load(f, allow_pickle=False) as z:` |
| 13 | Low | run.py:47-51 | No fsync; Windows `os.replace` can fail if another process holds the file, which leaves "running". | fsync before replace; retry on PermissionError. |
| 14 | Low | run.py:328-333, 388-393 | If a C2 checkpoint is missing, resume silently runs that rung cold. | Halt instead. |
| 15 | Low | probe_shuffle_null.py:71; probe_shuffle_null2.py:76 | Probe results are written with plain open, outside commands.log and run.json, though run.py:238-243 cites them. | Log them and use the same atomic write. |

## Not checked

- Run timings and RAM peaks (no run was made); the 20 s figure is taken from the brief.
- Whether the split_cache estimate holds.
- Statistics, label correctness and the shuffle-control change (run.py:238-243), beyond the audit trail.
- chaos_stats.py, test_harness.py content, unit_tests.log, the other council files.
- Whether results files are kept on D: when copied out (outside the harness).
- No git, network or installs were used.
