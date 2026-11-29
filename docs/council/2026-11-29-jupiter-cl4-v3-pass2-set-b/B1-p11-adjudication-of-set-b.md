# B1 P11 Adjudication of Set B (V3 Pass 2)

## Thesis
Neither Set B Medium is a confirmed Medium defect in V3, so I rule both down to Low. O1-1's facts are correct (I measured 2 under-lock `plan` reads with the real `_passed`), but the split read sits in phase selection and the ladder re-verifies controls with one read before use, so it fails closed; the weakness is a test's name and scope. O1-2 restates items the V2 STEER already ranked Low (V2-F5 pre-cliffs data recheck; V2-F6 `load_checkpoint` hash-then-`torch.load`), plus the same-class data npz load, none touched by V3. All four Lows hold. I reject Set B's "V2-F3 PARTIAL" because it widens the scope (`[reading]`): the STEER scoped V2-F3 to the state read and to `main:1524-1525`, and both are fixed. Tiers: *measured* = my probes on copies in `S\probes\ADJ\` (venv 3.12.10, `-I -B`); *verified* = read at file:line in the V3 copy; *inference*.

## Ranked findings
**O1-1: Medium → Low, DOWNGRADED.** `test_harness.py:1327` `patch.object(self.R, "_passed", return_value=True):`. The quote and line are exact. I took the `_passed` stub out of a copy of the test. The run then records controls reads `[start, start, start, plan, plan]`, and the assertion at `:1330` fails with 2 plan reads against 1 expected (*measured*). The second read is `_passed` at `run.py:1540-1542` (`read_json`, `:1410`). It runs after `controls_sealed` has hashed the file through a separate open (`:342`). The reused-k block itself makes one verified read (`run.py:1528`). Contained: `phase_ladder` re-reads controls once (`run.py:888` `controls, controls_sha = read_verified_json(controls_name, "ladder")`) and halts on a seal mismatch at `:896` before using `shuffle_ks`; a wrongly chosen controls rerun is stopped by `guard_ladder` (`:633`). The lock is held throughout. The test claims more than it proves. Fix: rename the test or assert the real count. B1-1 in Set A is the sibling finding.

**O1-2: Medium → Low, DOWNGRADED.** `run.py:772` and `:1106` `sp = load_data(b, seed)`. The quote is exact. The data file is hashed at `:758` and `:949`, then reopened by path at `:569`. The end check at `:1353-1355` covers only gates and controls. Checkpoints are hashed at `:1201`, then loaded at `:1212` with `blob = torch.load(path(name), weights_only=True)` (*verified*). After `load_data` the bytes are in memory; the only risk is a swap in the short hash-to-open window by a writer outside the lock (*inference*; not raced). The STEER ranks this exact class Low (V2-F5 pre-cliffs data, V2-F6 checkpoint), and V3 did not change it. Non-blocking.

**O1-3: Low, SPOT-CHECK-OK.** `run.py:482` `if not files:`. Each halt that sets the flag (`:720`, `:832`, `:850`) comes after an `archive()` call (`:648`, `:770`), and that call writes its own `archive` row at `:496` (*verified*). Removing the flag at `:720` leaves all 86 tests passing. Removing it at `:832` or at `:850` makes one test fail (*measured*).

**O1-4: Low, SPOT-CHECK-OK.** `run.py:1477` `all(isinstance(k, int) for k in stored)`. `True` passes this check, and it also passes the resume path at `:1122` (*verified*). Exploiting either needs a record that has been resealed.

**O1-5: Low, SPOT-CHECK-OK.** `run.py:136` `flags |= getattr(os, "O_BINARY", 0) | getattr(os, "O_NONBLOCK", 0)`. Here `O_NOFOLLOW`/`O_NONBLOCK` are absent, `O_BINARY` present, symlink creation fails (WinError 1314). New, *measured*: the `lstat` branch (`:133-134`) refused existing `C:\Users\All Users` (directory symlink) and two junctions. `lstat` and `fstat` agree on non-zero `st_dev`/`st_ino` on C: and E:. `peak_mb` returned 178.4 MB. File symlinks and FIFOs are still not exercised.

**O1-6: Low, SPOT-CHECK-OK.** `run.py:742` `"results_ledger.jsonl, or " + redo + NO_COPY)`. Wording issue real; second site is `:832`, not `:831`. AST: 60 `halt` calls (matches); I count 10, not 11, literal `--fresh` halts lacking `NO_COPY`/"tell the owner" (definition may differ, `[reading]`).

**Check 12 (Windows log).** Log 05 records `Ran 86 tests` and `OK (skipped=1)` at `:690-692`, and the skip at `:646`. My own re-run gave `Ran 86 tests in 14.783s` and `OK (skipped=1)`, with the same skip and test names identical to Linux (*measured*).

## Not Checked
- Every council voice here is an Anthropic Claude same-family model (Sonnet 5.5 / Opus 5.5) spawned by a Claude Opus 5.5 Referee session, so this is not cross-model review; the V1/V2 rounds had cross-model history (Codex) that this V3 round does not repeat.
- An actual race between hash and load (O1-2), and Set B's `p2_toctou.py` PROBE2a count of 9 opens and PROBE2b exit 2 (I did not re-run them).
- Windows rejection of file symlinks and FIFOs, the owner's interpreter, CUDA, a live sweep or ladder, ReFS, FAT and network volumes.
- `core.autocrlf` and `.gitattributes` behaviour (git is forbidden), and `tools/council.mjs check`.

## SQ distortion log
- `[solar-projection]`: I accepted Set B's measured facts and disputed only their severity, citing the guarding lines `:888` and `:896`.
- `[reading]`: I held V2-F3 to the scope the STEER set, not the wider one Set B used.

| ID | Raised | Verdict | Final | file:line |
|---|---|---|---|---|
| O1-1 | Medium | DOWNGRADED | Low | test_harness.py:1327 |
| O1-2 | Medium | DOWNGRADED | Low | run.py:772 |
| O1-3 | Low | SPOT-CHECK-OK | Low | run.py:482 |
| O1-4 | Low | SPOT-CHECK-OK | Low | run.py:1477 |
| O1-5 | Low | SPOT-CHECK-OK | Low | run.py:136 |
| O1-6 | Low | SPOT-CHECK-OK | Low | run.py:742 |

Set B raw 0 High / 2 Medium / 4 Low; post-refutation 0 High / 0 Medium / 6 Low.
