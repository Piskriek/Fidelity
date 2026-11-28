# CL5 fresh diff reader, pass 12 (Set B), on pass12_diff.txt

Reader: CL5. Scope: every changed hunk in council\pass12_diff.txt, checked against the current harness files (run.py, chaos_stats.py, test_harness.py) and the real records. Code hash 95257243... as stated in the brief and the unit log header. Nothing was run; no process was started.

## What holds

- **Byte-level write (run.py:150-177, write_json/json_bytes/write_bytes).** Only the seal writes use the new hash. The one current-code gates PASS row (results_ledger.jsonl line 42, code 95257243..., 12:38:54Z) carries gates_sha256 84fd258b..., and results\gates_b24_s20261128.json hashes to the same value. Earlier gates/controls PASS rows (lines 1-40) have other code hashes and no seal, so `_passed`/`gates_sealed`/`controls_sealed` reject them; no false accept.
- **save_state order (phase_ladder, save_state).** Ledger row first, then file. The crash case is covered by test_harness.py:683 (test_crash_between_state_row_and_file_resumes). The resume check accepts saves[-2:] (run.py seal block) and only the matched row's metrics hash is used.
- **Metrics hash, save vs resume (run.py:219-236, rows_sha; 933-939; write_row 947-950).** Both sides read the file back via metrics_rows_kept with the same next_k filter. write_row opens and closes the file per row, so rung k's rows are on disk before the rung-end save. Consistent.
- **Checkpoint fingerprints on a redone rung (save_checkpoint, run.py:941-945).** The old file is archived, the new hash goes only into the in-memory dict, and the disk state gets it at the rung-end save. A disk state never carries a stale entry for a redone name, so a crash in between does not halt on a stale hash.
- **gates_sealed in planning (run.py:1298-1299).** Written after the gates file and before the row, so an unsealed record fails safe into a prepare rerun.
- **Versions (run.py:176, 1174-area ladder check, test_harness.py:696-710).** np, torch and mpmath are imported at run.py:61-62 and 60, before any use. The check precedes the code check and is tested.
- **sys.path.append (run.py:18).** Under -I the script folder is not on sys.path, so appending it still lets the chaos_* imports (run.py:64-67) resolve, and puts it last.
- **cs.InputError (chaos_stats.py:7-8, 55, 82; run.py:1325).** Subclass of ValueError, raised only in the two shape checks. The catch sits after GuardError and no inner handler swallows it. test_harness.py:103-109 covers the raise.
- **Redo text (run.py:121-124).** prepare archives DERIVED (run.py:78, 532-536), which includes gates_, controls_ and config_, so the "archives the gates, controls and config records" claim is true.
- **Unit log.** unit_tests.log: 59 tests, OK, first line carries code hash 95257243...; its mtime (12:37:38Z) is after the last edit of run.py and test_harness.py (12:32Z, 12:35Z).

## Findings

| # | severity | file:line | finding | evidence | fix |
|---|---|---|---|---|---|
| 1 | High | BRIEF.md:484; run.py:703, 754-800, 1298 | Brief says a hand edit of the gates record "now halts the run". On `--phase ladder` it does not: the ladder never reads the gates record, and the `gates_sha256` written into the controls record (run.py:703) is never compared. Halts happen only in `--phase controls` (run.py:619-624) and planning (run.py:1298). No number changes on that path, but a stated guarantee is broken as written. | grep for `gates` in run.py: only lines 607, 619-624, 703, 1298-1299. | Either call `gates_sealed` and compare `controls["gates_sha256"]` to `sha256_file(gates)` at the top of phase_ladder, or change BRIEF.md:484 to name the phases where it halts. |
| 2 | Medium | run.py:1325-1328; test_harness.py (none) | The new `except cs.InputError` halt in main has no test. test_harness.py:103-109 only tests that the functions raise; no test drives run.py into this branch. | grep "InputError" test_harness.py: only the shape-check test. | Add a `_main` test with a bad shape (e.g. a mismatched label array via a fake learner) asserting exit 2 and "statistics input check failed". |
| 3 | Medium | run.py:1241-1246; test_harness.py (none) | The new "no usable shuffle k set" refusal (CK4 #4) has no test. | grep "usable" in test_harness.py: no match. | Add a test that edits `shuffle_ks` in a sealed passing controls record to a string/empty list and asserts exit 2 with "no usable shuffle k set". |
| 4 | Low | run.py:188-189 (read_json OSError branch) | New OSError branch untested. | No test for "could not be read" in test_harness.py. | Add a test that makes the record unreadable (e.g. a directory at the path) and checks the reason. |
| 5 | Low | load_checkpoint, width check (about run.py:985-991); test_harness.py:641-660 | The width check (`blob["width"] != width`) and the "unreadable" message text (`{e}`) are untested. The "garbage C1 seed" case now hits the SHA check first, so the "is unreadable" path is no longer exercised by any test. | Test expectation changed from "is unreadable" to "checkpoint c1_seed..." in the diff. | Add a case where the checkpoint's SHA matches the state (re-seal the state after writing a wrong-width blob) and assert the width halt. |
| 6 | Low | run.py seal block (saves[-2:], about run.py:1140-1200 in phase_ladder) | The seal accepts the immediately previous sealed state, so a hand restore of an archived earlier state passes silently. Only a stdout note is printed, not a ledger row or run record. The metrics hash still matches (rows filtered by next_k), so no mixed numbers were seen; the rung is redone deterministically. Brief line 484 ("a hand edit ... now halts") does not state this scope. | Code path reviewed; not run. | Write a ledger row (`state_rollback` with both hashes) when state_row is not saves[-1], and state the rollback acceptance in BRIEF.md §7. |
| 7 | Low | BRIEF.md:233 | Brief says "A row is written right after its record" and "a gate record without its row stays as it is (it is re-checked by hash)". Code now writes the state row before the state file, and `--phase all` with an unsealed gates record re-runs prepare (run.py:1298), which archives the controls and config records. Both statements are stale. | run.py:1298-1299; save_state order. | Update BRIEF.md:233 to the state-row-first order and to the planning rerun. |
| 8 | Low | run.py:703 | `gates_sha256` in the controls record is decorative (see #1). | grep: written, never read. | Fold into the fix for #1. |

## Not checked

- Did not run unit tests, the harness, or any probe; did not start a process, touch D:, or write under harness\ or results\.
- Did not recompute the code hash 95257243... from the files (I relied on the log header and file mtimes).
- Did not read BRIEF.md §6, §9, §10 or §11 in full; only lines 233, 365-366, 421-423 and 484 were read.
- Did not read chaos_data.py, chaos_models.py, chaos_bayes.py (no changes in the diff) or the full bodies of the changed test cases beyond the diff.
- Did not verify the checkpoint save_torch internals or the exact line numbers of the ladder save_state, load_checkpoint and seal block (cited by function and approximate range).
- Did not verify the ledger backfill rows (lines 1-40) beyond their code hashes and seals.
