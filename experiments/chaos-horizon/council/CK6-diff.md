# CK6 - fresh diff reader on the last fix (pass 11, Lens Set A)

Reader: CK6. Scope: `council\pass11_diff.txt` (pass 10 code, hash 021be9850facba06... -> current, hash fbb253f8175c2911...). Read-only: nothing written to `harness\` or `results\`; no process started and left running; no tests re-run (the existing log was checked instead, see below).

## Result

No High or Medium finding survived. Nine Low findings: coverage gaps, hardening, and doc drift.

## What holds (file:line)

- **-I -B check (run.py:38-42)** runs before the harness imports (run.py:59-66). Covered by `test_start_without_dash_B_writes_nothing` (test_harness.py:576-592). Stdlib imports at run.py:26-36 come earlier; see finding 1.
- **GuardError (run.py:375-398)** is a ValueError subclass. No `except` in the harness wraps a `visible()` call: the excepts are at run.py:169, 195, 263, 830, 1088, 1213, none enclosing `visible`. The new handler at run.py:1217 follows `except FloatingPointError` (1213), so nothing is shadowed. Tested at test_harness.py:666-680; `phase_ladder` looks `visible` up as a module global, so the monkeypatch takes effect.
- **load_checkpoint (run.py:886-895)**: `halt()` raises SystemExit (run.py:293), which `except Exception` does not catch. Covered by the garbage-C1 case (test_harness.py:615-656).
- **State and config checks before the cliffs branch (run.py:747-786)**: `cfg_expected` (run.py:761-773) uses only names bound earlier (`kmax` 728, `n_tests` 734, `frozen` 735, `alpha` 739, `controls` 702). The single `finish_late` caller (run.py:784) matches the new signature (run.py:1036-1037). The no-DONE path uses the validated `state` (run.py:1052).
- **Resume after a crash mid-rung**: write order is the Bayes row (run.py:917), then the learner rows (run.py:981), then the state (run.py:998-999). A crash between the Bayes row and the state leaves a Bayes row with `k == next_k`, which the keep filter (run.py:828) drops before the check at run.py:834. Every rung writes one Bayes row before the `bayes_cliff` branch, so rungs 0..next_k-1 each hold exactly one. Covered by test_harness.py:615-656 (duplicate row, moved resume point).
- **Strict ledger decoding (run.py:189-202)**: run read-only on `results\results_ledger.jsonl`: 40 non-blank lines, all decode as UTF-8 and parse as a dict, no BOM. Today's ledger gives no false "unreadable" halt. CRLF is tolerated by `json.loads`.
- **Gate 2 at k = b + 20 (run.py:79, 86, 93, 96-101)**: `at_k` maps `g2_ks[argmax]` correctly. `cd.labels` accepts k = 44 (chaos_data.py:23, 61, MAX_LABEL_K = 62). The record `results\gates_b24_s20261128.json`, key `gate2_base_rate`, has `also_k: [44]` and k = 44 rows with z 0.59, 0.73, -0.73, matching BRIEF.md:161. Holds with evidence.
- **Code hash and log**: recomputed read-only with `-I -B`: fbb253f8175c2911... (full value 	fbb253f8175c291111442134812d00491d36eb543ba3bb649816d88a8be0c080). It matches the header of `harness\unit_tests.log` line 1 and the gates record's `code_sha256`. The log ends `Ran 55 tests ... OK` at 11:45Z (13:45 SAST), after the last edits to run.py and test_harness.py (13:42 SAST).
- **Callers of the new stats guards**: `test_vs_chance` at run.py:916, 980 and `auc` at run.py:944, 948, 956, 978 all pass one label per sample (`te_cells`, `yte`). The guards at chaos_stats.py:51-52 and 78-79 do not fire on current callers.
- **BRIEF mirrors**: BRIEF.md §7 (lines 332-368) and §11 (lines 465, 467) match the code for the `-I -B` check, GuardError, the missing-`all_pass` halts, the data-file halt, ledger decoding and the config comparison.

## Findings

| # | severity | file:line | finding | evidence | fix |
|---|---|---|---|---|---|
| 1 | Low | run.py:36-40 | Comment says the -I -B check runs "before any other import"; ten stdlib imports come before it. | run.py:26-36 vs 38. Harmless: no harness module is imported before the check. | Reword to "before any harness import". |
| 2 | Low | chaos_stats.py:51-52, 78-79 | New ValueError guards in `test_vs_chance` and `auc` have no unit test. The auc tests (test_harness.py:119-135) cover NaN and one class only. | grep: no test calls `test_vs_chance`; no test passes mismatched shapes to `auc`. | Add assertRaises cases: mismatched cluster shape, non-0/1 array, mismatched auc shape. |
| 3 | Low | run.py:575, 706 | The `all_pass is not True` branches for a missing key are untested. | No test writes a controls or gates record without `all_pass`. | Add one test per phase. |
| 4 | Low | run.py:721-724 | The ladder data-file-missing halt is untested. | No test deletes `data_b24_s*.npz` before `--phase ladder`. | Add a test. |
| 5 | Low | run.py:193-201 | Invalid UTF-8 bytes and non-object JSON lines in the ledger are untested. `test_torn_ledger_line_does_not_swallow_the_next_row` (test_harness.py:459) covers torn JSON only. | Test file scan. | Add a test with a `b"\xff"` line and a `[1]` line. |
| 6 | Low | run.py:886-906 | The C2 checkpoint path of load_checkpoint is untested; only the garbage-C1 case runs. | test_harness.py:615-656. | Add a garbage-C2 case. |
| 7 | Low | run.py:177-189 | `cfg_expected` is serialised with `json.dumps` and no `default=`; `write_json` (run.py:155) has one. Safe today: chaos_models.py:15-18 holds plain tuples and ints. A numpy scalar added there would raise TypeError before any halt. | chaos_models.py:15-18. | Add the same `default=` as write_json. |
| 8 | Low | test_harness.py:639 | Lambda `open(..., "a").write(...)` is never closed. | Log line 271: ResourceWarning at test_harness.py:639. | Use a with-block. |
| 9 | Low | BRIEF.md:461 | Row says "27 run-control tests of 54". The suite has 55 (log: `Ran 55 tests`), and the paused-ladder test (test_harness.py:615) is not listed in the row. | unit_tests.log tail; test_harness.py:615. | Update the count and list the test. |

## NOT CHECKED

- Did not re-run the unit tests or the gates; relied on the log's hash and timestamp.
- Did not read run.py:484-675 (phase_prepare, phase_controls) line by line; only the changed hunks and their callers.
- Did not check `cm.make_mlp`, `select_classifier` or `c1_predict` signatures beyond their use at the call sites.
- Did not check `_small_world`, `_main` or `_fake_learners` internals in test_harness.py.
- Did not check Windows-only behaviour of the torn-line tests (CRLF) on a second platform.
- Did not check disposition.md or prior pass reports; did not open any `.jsonl` transcript.
- Did not check the "beyond" control's labels beyond the k = 44 gate-2 values.
