# O1 P11 Refutation of Set A (V3 Pass 1)

## Thesis
Both of Subagent 1's Mediums are real, but neither is a code defect, so I rule both down to Low. B1-1 is a regression test that cannot catch a revert of a fix that is correct in code. B1-2 is a Windows check that did not run, which belongs on the unexecuted-checks list (`ΔL_meta`), not in the bug count. The four Lows hold. V2-F1, F2, F3 (in code) and F4 are closed, and so is the F6 `bool` subfix. V2-F5 and the rest of V2-F6 stay Low. Tiers: *measured* = my probes on copies in `S\probes\ADJ\` (venv 3.12.10, `-I -B`); *verified* = read at file:line in the V3 copy (run.py `c23be1b7…`, test_harness.py `e68cf40b…`); *inference*.

## Ranked findings
**B1-1: Medium → Low, DOWNGRADED.** `test_harness.py:1330` `self.assertEqual(plan_reads, [(f"controls_b24_s{seed}.json", "plan")])`. The quote is exact. I put the V2 `controls_sealed` + `read_json` pair back over `run.py:1528-1531`, and the suite still gives `Ran 86`, `OK (skipped=1)` (*measured*). The code is right: `run.py:1528` `ctl_record, ctl_digest = read_verified_json(ctl_now, "plan")` takes its digest from the bytes it parses (*verified*). No runtime defect; only the test is weak. Fix: also count `sha256_or_halt` and `sha256_file` on the controls name, as `:1300-1309` does for the ladder state.

**B1-2: Medium → Low, DOWNGRADED.** `test_harness.py:315` `self.skipTest("symlink creation is not available on this platform")`. The quote is exact, and `os.symlink` fails here with WinError 1314 (*measured*). The rejection code at `run.py:133-134` and `:142-143` does not depend on the platform. On existing reparse points (none created), a directory symlink (`C:\Users\All Users`, tag 0xA000000C) and two junctions were refused with "refusing a symlink or non-regular file" (*measured*). File symlinks and FIFOs stay unexercised. Manifest lines 162 and 173 say `UNEXECUTED` (*verified*). An unrun check, not a defect; the STEER ranks it Low under V2-F6.

**B1-3: Low, SPOT-CHECK-OK.** `run.py:720` `"label code is wrong", invalidates_seal=True)`. Removing the flag leaves all 86 tests passing (*measured*). The comment at `test_harness.py:520` points to ":839", but the halt is at `:846-850`.

**B1-4: Low, SPOT-CHECK-OK.** `run.py:760` `halt("controls", "the data file does not match the one the gates checked", None, next_step=redo)`. Dropping `NO_COPY` at `:742` or at `:950` leaves all 86 passing. Dropping it at `:832` makes one test fail (*measured*).

**B1-5: Low, SPOT-CHECK-OK.** `run.py:1122` `if state["next_k"] > 0:`. The resume path never type-checks `next_k`. Reaching that path needs both the state file and its ledger row resealed (`:1003`, *inference*).

**B1-6: Low, SPOT-CHECK-OK.** `cl4-patch-manifest-v3.json:44` `"source_copy": "/tmp/fidelity-v2-pass2-audit-UBeeiA",`. Log 01 line 10 does say `UNCHECKABLE` (*verified*).

**V2 closures (re-verified):**
- **F1 CLOSED.** `other_py = "3.11.2" if self.R.runtime_versions()["python"] == "3.12.10" else "3.12.10"` appears at `test_harness.py:556` and `:1193`, and `"torch": "0.0.0"` at `:1187` (*verified*). On 3.12.10 the suite passes and starts no unmocked run (*measured*).
- **F2 CLOSED.** `run.py:286-288` lets only an `archive` row, or a `halt` row with `invalidates_seal is True`, invalidate a seal. The field is written at `:421-422`, and only `:720`, `:832` and `:850` pass it. `guard_ladder` (`:633`), the wrong-k halt (`:766`) and `_io_failure` (`:439`) leave seals intact (*verified*). Reverting `last_ledger` to V2 fails 3 tests (*measured*).
- **F3 CLOSED in code.** `run.py:985` `state, disk = read_verified_json(state_name, "ladder")`. Re-adding the second hash fails `test_ladder_state_is_read_and_fingerprinted_once` (*measured*). On the controls side, the open item is B1-1.
- **F4 CLOSED.** `NO_COPY` is defined at `run.py:87` and appended at `:742`, `:832` and `:950` (*verified*).
- **F6 `bool` CLOSED.** `run.py:1046` `if isinstance(next_k, bool) or not isinstance(next_k, int)`. Removing the guard fails `test_finished_ladder_rechecks_metrics_and_every_checkpoint` (*measured*).

**Deferred: still Low and non-blocking.**
- **V2-F5.** `_passed` (`run.py:1407-1411`) still ignores `versions` and `gates_sha256`. A version drift halts later at `:931` or `:936`, so the error fails closed. The pre-cliffs check (`:1353-1355`) still does not recheck the data (*verified*).
- **V2-F6.** `load_checkpoint` still hashes the file at `:1201` and then reopens it with `torch.load` at `:1212`. Its short window falls under the run lock (*inference*). `_assert_ladder_gate_halt` still matches on the substring `"gates"` (`test_harness.py:1058`). On Windows I measured, in a venv: the full suite, `peak_mb` = 178.4 MB, and `lstat`/`fstat` `st_dev`/`st_ino` equality on C: and E:.

## Not Checked
- Every council voice here is an Anthropic Claude same-family model (Sonnet 5.5 / Opus 5.5) spawned by a Claude Opus 5.5 Referee session, so this is not cross-model review; the V1/V2 rounds had cross-model history (Codex) that this V3 round does not repeat.
- Windows rejection of file symlinks and FIFOs (this host lacks the symlink privilege).
- The owner's `C:\MarbleGp\tools\python312`, CUDA, the live controls and ladder, and the full-scale b=24 run.
- Re-running the Linux suite (I only read log 20), and the `evidence.jsonl` chain.
- Concurrent races, cross-process locking, `tools/council.mjs check`.

## SQ distortion log
- `[sacral-insecurity]`: I re-ran log 05 myself and got `Ran 86 tests`, `OK (skipped=1)`, with test names identical to Linux `_lin.names`.
- `[solar-projection]`: I kept "the test is weak" separate from "the code is wrong" when setting severity.

| ID | Raised | Verdict | Final | file:line |
|---|---|---|---|---|
| B1-1 | Medium | DOWNGRADED | Low | test_harness.py:1330 |
| B1-2 | Medium | DOWNGRADED | Low | test_harness.py:315 |
| B1-3 | Low | SPOT-CHECK-OK | Low | run.py:720 |
| B1-4 | Low | SPOT-CHECK-OK | Low | run.py:760 |
| B1-5 | Low | SPOT-CHECK-OK | Low | run.py:1122 |
| B1-6 | Low | SPOT-CHECK-OK | Low | cl4-patch-manifest-v3.json:44 |

Set A raw 0 High / 2 Medium / 4 Low; post-refutation 0 High / 0 Medium / 6 Low.
