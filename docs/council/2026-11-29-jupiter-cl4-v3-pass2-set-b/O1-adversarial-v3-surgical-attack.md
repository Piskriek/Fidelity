# O1: Adversarial attack on V3's surgical changes (Lens Set B)

## Thesis

Thesis under test: "V3's four surgical changes introduce or leave at least one High/Medium defect". It is only partly forced. No High survived. `invalidates_seal` held against every ordering, type and JSON round-trip probe, and the single read of `ladder_state` holds at OS level. Two Medium defects survive: a test that proves "one verified read" only by stubbing `_passed`, and a hash-then-reopen of the data file and checkpoints that V3 left untouched. Four Low items follow. Tiers: *measured* (probes in `S\probes\O1\`), *verified at file:line*, *inference*, `[reading]`. Lines are in the V3-patched copy.

## Ranked findings

**O1-1, Medium, test_harness.py:1327.** `patch.object(self.R, "_passed", return_value=True):`
The test `test_all_reuses_controls_with_one_verified_under_lock_read` (:1314) asserts one `plan` read (:1329) only because `_passed` is stubbed, so main's real decision path never runs. *Measured*: with real `_passed` the same flow gives `plan reads: 2` (`p2c.py`). Gates and controls are opened 9 times before the ladder, 5 under the lock (`PROBE2a`, `p2_toctou.py`). Hash and parse use separate opens (`controls_sealed` run.py:1540, `_passed` run.py:1410). Containment is *measured*: a change between hash and parse ends at `PROBE2b exit 2`, because the ladder re-verifies. Fix: run the test with `_passed` real and assert the true count, or narrow its name.

**O1-2, Medium, run.py:772 and 1106.** `sp = load_data(b, seed)`
Hash-then-reopen survives (*verified at file:line*; the race itself is *inference*). The data npz is hashed at :758 and :949, then reopened by path (:569). Controls seal `gates["data_sha256"]`, not the bytes loaded, and the ladder's end check covers gates and controls but not data. Checkpoints repeat it: hash at :1201, then `blob = torch.load(path(name), weights_only=True)` at :1212. These are not V3 hunks, but V2-F3's closure covers only state and controls. Fix: read the bytes once, hash them, then load from those bytes.

**O1-3, Low, run.py:482.** `if not files:`
`invalidates_seal` is correct but redundant in production. Every marked halt (:720, :832, :850) follows an `archive()` that already invalidates the seal (:648, :770). *Measured* (`p3_ledger.py`): archive then an unmarked halt gives `controls=INVALID`. The marker matters only when `archive()` moved nothing (:482-483), for example after a hand-removed controls file, which no test covers. The tests (:490, :525) inject a PASS after the archive, an ordering production cannot produce, so they prove the flag is written and read, not that it is needed. Robustness is fine, *measured*: `1`, `"true"`, a missing key, `phase=ladder`, `phase=plan` and another `b` leave the seal valid. `True` invalidates and round-trips through disk JSON. Archive, halt, then PASS stays valid. The real owner ledger gives the same result under V2 and V3 logic.

**O1-4, Low, run.py:1477.** `all(isinstance(k, int) for k in stored)`
Bool hardening is inconsistent (*verified at file:line*). V3 rejects `next_k=True` only in the finished path (:1046); the resume path (:1122-1137) and this `shuffle_ks` check still accept `True`. The V3 test reaches the guard only by forging a ledger row. Fix: reject bool at all three sites.

**O1-5, Low, run.py:136.** `flags |= getattr(os, "O_BINARY", 0) | getattr(os, "O_NONBLOCK", 0)`
Windows, *measured*: `O_NOFOLLOW False`, `O_BINARY True`. Symlink creation failed (`WinError 1314`), so the symlink/FIFO branch is unexercised here (log :646). The only link defence is the pre-open `lstat`, and the append-create path (`before = None`, :132) has no identity check. The identity check holds: `lstat` and `fstat` return the same non-zero 64-bit `st_dev` and `st_ino` on C: and E:. `NUL` is rejected. The `"a+b"` append works (torn line plus append: 2 rows, 1 unreadable; CRLF ledger parses). `peak_mb` was 178.8 MB. The `msvcrt` lock refuses a second holder (exit 3) and frees after `kill`.

**O1-6, Low, run.py:742.** `"results_ledger.jsonl, or " + redo + NO_COPY)`
Operator wording (role-mirror). `NO_COPY` ends "(a DONE ledger row ... holds the full cliffs record)", yet it is appended to controls-phase halts (:742, :831) where no cliffs record exists. At :742 it follows "or rerun --phase prepare", which reads as contradictory. The shared reader step (:231) and 11 halts offering `--fresh` (for example :1101, :1124, :1193) carry no stop-and-tell-owner clause (AST count of 60 `halt` calls). Fix: a controls-specific suffix.

## Not Checked

- Every council voice here is an Anthropic Claude same-family model (Sonnet 5.5 / Opus 5.5) spawned by a Claude Opus 5.5 Referee session. This is not cross-model review, and V3 does not repeat the V1/V2 Codex round.
- Windows symlink and FIFO rejection (no privilege); `core.autocrlf` effects on raw-hashed `*.py`, which `.gitattributes` (`results/** -text`) does not cover `[reading]`; the `.gitattributes` effect itself (git forbidden).
- True concurrent-writer races (probes were deterministic), a live sweep or ladder, ReFS, network or FAT volumes, V2-F5 and V2-F6 closure, torn halt rows, and `ledger_append` OSError inside `halt` (read only).
- Referee's log: verified. Log :690-692 reads `Ran 86 tests`, `OK (skipped=1)`; the skip is `test_sha256_and_json_reader_reject_symlink_and_fifo`.

## SQ distortion log

- `[solar-projection]`: I tested the reachable production ordering, not only the test's injected one, so O1-3 is a concession.
- `[solar-control]`: quotes verbatim; unmeasured races labelled inference.

| ID | Severity | file:line | Status |
| :-- | :-- | :-- | :-- |
| O1-1 | Medium | test_harness.py:1327 | Confirmed (measured) |
| O1-2 | Medium | run.py:772, 1106, 1212 | Confirmed (file:line) |
| O1-3 | Low | run.py:482 | Confirmed (measured) |
| O1-4 | Low | run.py:1477 | Confirmed (file:line) |
| O1-5 | Low | run.py:136 | Partly unmeasured |
| O1-6 | Low | run.py:742 | Confirmed (file:line) |
