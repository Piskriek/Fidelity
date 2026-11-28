<!-- Recovered verbatim from the session record (hand-back message at transcript line 3163, 2026-11-28T09:14:56.527Z UTC). Reader launched at line 3122 as "Code council CE4: process safety, pass 5". Written by the lead session for council CH2 #1 (P9: reports on disk). -->

CE4 process, file and sandbox review (read-only; run.py read in full, chaos_models/chaos_data/chaos_stats/chaos_bayes and backfill_ledger.py searched for I/O, test_harness.py setUp read). No High findings. I did not write council\CE4-process.md (the reminder says no report files; this report is the return).

Checked and OK:
- Paths: all run.py paths derive from __file__ (run.py:34, 44). Nothing is relative to cwd, and nothing touches D:. The -I flag is recorded (run.py:175).
- parse_shuffle_ks runs (run.py:822) before makedirs (823) and before any file write. Malformed or out-of-range values exit 2 with nothing changed.
- Lock: acquired before the try (825); a refused run exits 3 without writing a log line (206). The OS releases it on death. release_lock (210-218) seeks to 0 before unlocking on Windows.
- Ledger ordering: PASS/DONE rows are appended only after the record is written (425, 519, 784).
- Exceptions: SystemExit is re-raised (858-859), so halts do not produce "crashed". KeyboardInterrupt writes "stopped". Other exceptions write "crashed" and re-raise the original; the inner try/except Exception does not mask it (866-872). The lock is released in finally (873-874).
- Ladder resume: rows of an unfinished rung are dropped (604-621), and code_unchanged runs after the rung's rows but before next_k advances (755-757), so a halt there is safely resumable.
- No subprocess, thread or network use in run.py. Loads use weights_only=True (652, 663) and allow_pickle=False (285).

Findings:

| # | severity | file:line | finding | fix |
|---|---|---|---|---|
| 1 | Medium | run.py:355, 359-365; docstring 11-12 | `--phase prepare --fresh` overwrites `data_b24_sN.npz` in place with os.replace. It is not in DERIVED, so it is never archived, which contradicts "Nothing is deleted". The archived controls and ladder records cite the old data_sha256. Data is regenerable from the seed, so this is recoverable but not auditable. | Add the data file to the archive list before writing, or move it to archive_* first. |
| 2 | Low | run.py:226, 229 | Archive folder name has one-second resolution, and os.replace silently overwrites a same-named file. Two processes with the same phase in the same second share a folder. Names are tag-specific, so no collision happens today. | Add microseconds or PID, and refuse to overwrite (exists check). |
| 3 | Low | run.py:228-230 | archive() moves files one by one. A failure partway leaves some files moved, and the crash record does not list them. The next run then needs --fresh again. | Write a manifest first, or log each move to commands.log. |
| 4 | Low | run.py:139-146, 251-253; backfill_ledger.py:40 | results_ledger.jsonl and commands.log are appended by concurrent seeds with no shared lock. Each row is small, so it is probably fine, but a write over the buffer size can interleave. | Write each line with one os.write on an O_APPEND fd, or take a ledger.lck around appends. |
| 5 | Low | run.py:74-75, 87 | glob.glob runs on an unescaped RESULTS path. A path containing [ or * would silently match nothing, and files would not be archived. | Use glob.glob(os.path.join(glob.escape(RESULTS), ...)). |
| 6 | Low | run.py:40-42 vs 52, 824 | The start hash is computed after run.py and chaos_data/stats/bayes are imported. An edit in that window is hashed but not the code that runs. run.py itself is hashed from disk, not from the loaded code. Later edits are caught at 755 and 111. | Hash at the top of run.py before the chaos_* imports, and record it. |
| 7 | Low | run.py:825-837 | --shuffle-k missing (exit 2) happens after the lock is taken and a commands.log line is written. A refused run (exit 3) leaves no trace. Exit 2 is also used for halts (188), which makes the code ambiguous. | Validate before the lock, and log refusals. |
| 8 | Low | run.py:866-872 | If a KeyboardInterrupt or SystemExit fires while the crash record is being written, it is not caught by except Exception and replaces the original error. Uncaught errors and Ctrl-C exit with code 1 or a Windows code, which is not documented. | Catch BaseException in the inner write, and document exit 1. |
| 9 | Low | backfill_ledger.py:40 | One-off script appends with no guard. A second run duplicates all history rows. | Add a marker, or check for existing rows before appending. |
| 10 | Low | probe_shuffle_*.py (e.g. probe_shuffle_sweep.py:41) | Probes write results/*.json with plain open("w"), no tmp+replace and no lock. They are outside CODE_FILES, so their edits are not in the hash. | Not in the run path. Use write_json, or note it as evidence-only. |

What I did NOT check: runtime behaviour (no run, per the rules). I did not read the probe_*.py bodies beyond the write lines, nor test_harness.py beyond setUp and the archive and lock tests. I did not check the logic of chaos_models, chaos_stats or chaos_bayes beyond the I/O grep. I did not measure memory or time (A1 Lookup, gate1b scan, B/C2 select loops), and I did not check the msvcrt.locking behaviour on this exact Windows build or the durability of os.replace after power loss.
