# CJ5 - fresh diff reader on the last fix (pass 10, Lens Set B)

Reader: CJ5. Scope: council\pass10_diff.txt (pass-9 code to current), the current run.py around each changed hunk, test_harness.py, the five changed probe scripts. Times UTC.

## What I did
- Read the full diff (415 lines) and the current run.py at lines 1-420, 640-1192; test_harness.py helpers (190-300, 386-447); probes shuffle_sweep, shuffle_mechanism, shuffle_mechanism2, shuffle_null, shuffle_null2 in full.
- Recomputed the code hash from the five files: 021be9850facba06 (matches the frozen hash).
- Read unit_tests.log: header 11:08:07Z, "Ran 48 tests ... OK", the new test names present.
- Read BRIEF.md lines 320-346 and 440-446 (the mirrored claims).
- Started no process. Wrote nothing under harness\ or results\.

## What holds (file:line)
- Torn ledger line: ledger_append adds a leading newline when the last byte is not "\n" (run.py:220-227); ledger_rows skips and counts bad lines (178-197). Covered by test_harness.py:325-339.
- read_json: every branch sets `reason` or returns; non-dict JSON is refused (159-175).
- load_run_record archives wrong-shape JSON and returns a marker (248-261); run_state tolerates it (264-267).
- --shuffle-k refused for prepare/ladder before the lock (1076-1079), tested at test_harness.py:455.
- Lock covers every path: acquire (1123), try starts at 1125, release in finally (1186-1188). CURRENT phase "plan" (1124) only changes halt labels.
- Frozen block (715-722) is computed after the controls, code and data checks (697-711) and before the cliffs check (727). Missing state with leftovers or config still halts (737-741). Fresh start writes state first (764-765), then config (776), then CSV (818-821); a crash between them resumes cleanly.
- DONE rows carry frozen_sha256 (989) and finish_late appends it too (1024). done_rows filter (725-726) matches.
- Reused-k re-check compares list to list (1138-1143 vs 1099): no type mismatch.
- Probes open outputs with mode "x" (shuffle_mechanism.py:45, mechanism2.py:44, null.py:71, null2.py:76, sweep.py:53).
- shuffle_mechanism2 arithmetic: flipping excess//2 + 400 ones moves the train base rate below 1/2; the +0 and +400 variants stay above (probe lines 27-28).
- Unit tests: 48 tests, OK, with the new names. RunControl has 21 tests (test_harness.py 256-671), matching BRIEF.md:442.

## Findings
| # | severity | file:line | finding | evidence | fix |
|---|---|---|---|---|---|
| 1 | Medium | run.py:727-730 with run.py:1009-1026 | The late-finish path returns before the ladder state's frozen block is checked (746-756). finish_late compares only the cliffs, bayes_cliff, alpha and code_sha256 with the state and frozen values. It never compares state["frozen"], n_tests, shuffle_ks or data_sha256. BRIEF.md:340-342 says a cliffs file without a DONE row is accepted "only if it agrees with the ladder state and the frozen settings". | Read lines 727-730 (return at 730) and 1010-1021 (four comparisons). | Run the state frozen comparison (746-756) before the finish_late call, or narrow the BRIEF wording to the four fields actually compared. |
| 2 | Low | run.py:54-61 and 1068-1071; run.py:39 | The -I -B refusal runs after module-level imports of numpy, torch and the chaos_* modules, so code runs and __pycache__ can be written before the refusal. Line 39 inserts HERE at sys.path[0], so -I does not keep the harness folder off the path. "Refuses to start" is true; "nothing was changed" holds for results\ only. | Read the order of the import block and line 1068. | Move the flag check above the imports (before line 54). Insert HERE only when not isolated, or drop the insert. |
| 3 | Low | probe_shuffle_sweep.py:21-24, 32, 51 | The probe imports chaos_data, chaos_models and chaos_stats before `import run`, so run.py's START_CODE_HASH (run.py:52) is taken after those modules load. CODE is taken at line 32 after load_data. The final check at line 51 compares against CODE, not START_CODE_HASH, so an edit in that window goes unseen. The output file name and record carry the wrong hash. | Read the import order and lines 32 and 51. | Import run first and compare with R.START_CODE_HASH at both points. |
| 4 | Low | test_harness.py (no test); run.py:737-741, 1016-1021, 1140-1143, 162-163, 698-702 | Untested new branches: the -I -B refusal (every _main call runs under -I -B, so it is never reached); state missing with leftovers; the no-DONE-row mismatch in finish_late; the reused-k re-check; the FileNotFoundError branch of read_json; the "N unreadable line(s)" text. | grep of test_harness.py for these messages finds none. | Add a subprocess test for the -I -B refusal and a test for each listed halt. |
| 5 | Low | run.py:184 | errors="replace" turns undecodable bytes into U+FFFD and the line is then counted as readable. The unreadable count used in the seal halt (698-702) undercounts. | Read line 184. | Decode per line strictly and count the failures as bad lines. |
| 6 | Low | probe_shuffle_mechanism.py:45-46; probe_shuffle_mechanism2.py:44-45; probe_shuffle_null.py:71-72; probe_shuffle_null2.py:76-77 | These four outputs carry no code hash, data hash or time. probe_shuffle_sweep.py:37-38 does. They are the evidence for the owner's k decision (brief section 10). | Read the json.dump lines and the output dicts. | Add code_sha256, data_sha256 and started/finished UTC to each. |
| 7 | Low | unit_tests.log:1 | The header says 11:08:07Z, but test_harness.py (13:06:55) and run.py (13:05:49) were edited later. The log body shows the new test names and the current hash, so it is probably a later run under an old header, but the header does not prove when it ran. | Compare mtimes (ls) with the log header. | Re-run the suite under -I -B and refresh the log header. I did not re-run it. |

## Not checked
- I did not re-run the unit tests or any probe; I did not start any process.
- phase_controls, guard_ladder, phase_prepare, archive() internals, chaos_data, chaos_models, chaos_bayes and chaos_stats were not read beyond hash matching.
- The whole of BRIEF.md section 11 was not compared line by line; only the claims at lines 320-346 and 442-446 were checked.
- The results\ folder contents were not verified beyond the ledger tail and the listing; no .jsonl session transcript was opened.
- Whether a pre-pass-9 DONE row (no frozen_sha256) would be missed by done_rows (725-726) was not tested; no ladder has run, so this is not reachable now.
