# B1 Set A: V3 Checks 0-15 and V2 Closure

## Thesis
V3 closes V2-F1, F2, F3 and F4 in code, and F6 in part. I found 0 High, 2 Medium and 4 Low issues. The two Mediums concern evidence strength. I re-ran the suite myself on this host (Python 3.12.10, Windows-11, venv): `Ran 86 tests`, `OK (skipped=1)`, matching log 05, with the same 86 test names as Linux log 20 (diff empty; *measured*). Mutation tests in copies under `S\probes\B1`: reverting `last_ledger` failed 3 tests; reverting the bool guard, the ladder-state single read or the `halt` flag failed 1 each; reverting the controls under-lock single read failed none (B1-1). Windows 3.12.10 is now measured for the synthetic suite only, not for live controls or ladder (B1-2). Check 0 `why=`, all served by the code: `last_ledger` "void seals on destructive events only"; `halt` "flag seal-destroying halts explicitly"; ladder-state read "one read feeds parse and hash"; `NO_COPY` "stop and escalate, never hand-rebuild"; bool guard "reject True as resume point"; reused-k block "one verified controls read". Check 13 N/A (no UI); Checks 2-8 have no V3 surface. Check 9: `invalidates_seal` matches at producer `run.py:421`, consumer `:288` and tests. Check 11: manifest, log 22 and code agree on 86 tests, 3 `NO_COPY` sites and 27/6 hunks (`diff -u`; the Referee's 20/5 uses other context).

## Ranked findings
**B1-1 Medium** `test_harness.py:1330` `self.assertEqual(plan_reads, [(f"controls_b24_s{seed}.json", "plan")])`. The V2-F3 controls test counts only `read_verified_json` calls. V2's `controls_sealed()` plus `read_json()` pair makes exactly one such call and hashes through an uncounted `sha256_or_halt`. I restored that V2 block over `run.py:1528` (`ctl_record, ctl_digest = read_verified_json(ctl_now, "plan")`) and all 86 tests still passed (*measured*). The code is fixed (*verified at file:line*), but this regression cannot catch a revert. Fix: also count `sha256_file` and `sha256_or_halt` on the controls name and assert 0, as the ladder-state test does at `:1283`.

**B1-2 Medium** `test_harness.py:315` `self.skipTest("symlink creation is not available on this platform")`. On Windows this is the only test of link rejection in `_open_regular_binary` (`run.py:125-146`), and it did not run. `os.symlink` here fails with WinError 1314 (no privilege, *measured*), so an owner without Developer Mode would skip it too. Manifest line 162 still says `"result": "UNEXECUTED"` and line 173 lists the Windows suite as not run. Log 05 sits in no journal. Fix: record it with its exact scope, and run the skipped test with symlink privilege or declare it unexercised.

**B1-3 Low** `run.py:720` `"label code is wrong", invalidates_seal=True)`. Removing this flag leaves the suite green (*measured*). The mid-controls test (`test_harness.py:520`) patches `read_verified_json`, `archive` and `write_json`, injects a synthetic PASS row, and cites a stale `:839`. Manifest line 104 says "real ... halt paths". Inference: the flags are redundant in real flows because the archive row already invalidates. Fix: reword the manifest and add a prepare-gate-failure test.

**B1-4 Low** `run.py:760` `halt("controls", "the data file does not match the one the gates checked", None, next_step=redo)`. Removing `NO_COPY` at `:742` or `:950` leaves the suite green; only `:832` is tested. The sibling controls data/gates halts (745, 757, 760) lack `NO_COPY`, though the cited three have it. Fix: decide intent (`redo` legitimately rebuilds) and add one assertion per site.

**B1-5 Low** `run.py:1122` `if state["next_k"] > 0:`. The bool guard (`:1046`) covers only the finished path. The resume path (`:1122-1137`) takes `next_k` unvalidated. Reachable only with state and ledger row both re-sealed (*inference*); deferred V2-F6 remainder, non-blocking.

**B1-6 Low** `cl4-patch-manifest-v3.json:44` `"source_copy": "/tmp/fidelity-v2-pass2-audit-UBeeiA",`. A sandbox path no reader can open; log 01 line 10 lists the same class as UNCHECKABLE. Fix: mark them historical.

**Windows suite: what it does not exercise.** Link rejection (B1-2), the owner's interpreter (`C:\MarbleGp	ools\python312`; this was a venv, torch 2.5.1+cpu), CUDA, b=24 full-scale data and memory, antivirus sharing violations in `replace_retry`, and cross-process lock contention (the lock test is in-process). By inference, ledger append (`a+b`, `O_BINARY`), `st_dev`/`st_ino` and `peak_mb` ran on NTFS via passing tests, though none is isolated.

## Not Checked
- Every council voice is an Anthropic Claude same-family model (Sonnet 5.5 / Opus 5.5) spawned by a Claude Opus 5.5 Referee session, so this is not cross-model review. The V1/V2 rounds had cross-model history (Codex) that this V3 round does not repeat.
- Not checked: live controls and ladder, CUDA, the owner's interpreter, Linux re-execution (log 20 read only), `evidence.jsonl` chain, Lens Set B items, V2-F5 deferrals, and the `load_checkpoint` double-open (Low, unchanged).

## SQ distortion log
- `[solar-projection]`: tested by mutation whether the new tests discriminate; B1-1 resulted.
- `[sacral-insecurity]`: re-ran log 05's "86 OK" myself.

| ID | Severity | file:line | Status |
|---|---|---|---|
| B1-1 | Medium | test_harness.py:1330 | Open |
| B1-2 | Medium | test_harness.py:315 | Open |
| B1-3 | Low | run.py:720 | Open |
| B1-4 | Low | run.py:760 | Open |
| B1-5 | Low | run.py:1122 | Open, deferred |
| B1-6 | Low | cl4-patch-manifest-v3.json:44 | Open |
| V2-F1 | n/a | test_harness.py:556, 1193 | CLOSED (`other_py`; `"torch": "0.0.0"` at :1187) |
| V2-F2 | n/a | run.py:283-291, 414-423 | CLOSED (flag only at :720, :832, :850; test at :434) |
| V2-F3 | n/a | run.py:985, 1528 | CLOSED in code; test gap B1-1 |
| V2-F4 | n/a | run.py:87, 742, 832, 950 | CLOSED |
| V2-F5 | n/a | run.py:1407 | DEFERRED, not assessed |
| V2-F6 | n/a | run.py:1046 | PARTIAL (bool fixed; remainder Low) |
