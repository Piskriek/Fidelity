# STEER — Jupiter CL4 #1 V2 Pre-Flight Council Pass #2 (Lens Set B + `P11` Refutation)

**Timestamp:** `2026-11-29 13:19 UTC` / `2026-11-29 15:19 SAST (UTC+2)`
**Reviewer role & `P10` disclosure:** Independent Council Reviewer #2 (Referee-only, `P10`) on fixed session branch `arena/3e6b4a54-fidelity` (independent of V2 builder `arena/7d2ade3a-fidelity` @ `8b97b127` and V2 Pass #1 `arena/1b088993-fidelity` @ `6d9ab34d`; the 6 Lens Set B reports inside this Pass #2 round share this single Referee #2 context). Zero edits made to `claude/chaos-horizon`, Claude's PR, `arena/7d2ade3a-fidelity`, `arena/1b088993-fidelity`, or Janus.
**Frozen inputs verified bit-for-bit:**
- **V2 pre-flight bundle:** `origin/arena/7d2ade3a-fidelity` @ `8b97b127ce839eec6ec1dc09bdde22a1730f5249`
  - `cl4-gates-seal-v2.patch`: `71,317` B, SHA-256 `325eecac8d89a423125f1b346c36230978e940d022bc9a3ea04e29c1e086bbc0` (**MATCH**); `/tmp` `git apply --check --whitespace=warn` + `git apply` + `py_compile` pass, matching post-patch `run.py` (`52f45c30...`), `test_harness.py` (`e306b58d...`), `.gitattributes` (`c66027f4...`) bit-for-bit.
  - `cl4-gates-seal.patch` (V1): `10,504` B, SHA-256 `213722932ea89908f0a55dd071e0ef1edb699e28618aaa16a1760116941048b7` (**UNTOUCHED**).
  - `evidence.jsonl`: `39` events, `0` chain errors, tip `66871f1a4a136f92f56688d0bf73373b4ff25ff00894b62fdf1f77a22b7edc7a` (**MATCH**; `36/36` repo artifact refs verified).
- **V2 Pass #1 (Set A):** `origin/arena/1b088993-fidelity` @ `6d9ab34d37dd61ba9fde8b7403fd8bcfba3eac97` (`docs/council/2026-11-29-jupiter-cl4-v2-pass1-set-a/`, 9 files).
- **Pinned Chaos Horizon source:** `9411d34fb03633f402d756bf81927399bbfa2532`; **V1 Pass #2 baseline:** `07354315de58d21c7ee0724588d2d4415342834d`.

## Vector

**Two-Pass Multi-Lens Convergence (`ΔBugs == 0 && ΔL_meta <= 0`) is NOT ACHIEVED.**

V2 made substantial real progress (`F1`, `F2`, `F4` [Linux live-proved + Windows `O_BINARY` statically verified], `F7`, `F8`, `F9`, and `F11` are cleanly closed, and the 5 initial test failures in `14-v2-initial-full-suite.log` show zero weakening of `run.py` fail-closed invariants). However, `P11` Second-Reader Refutation of V2 Pass #1 (`6d9ab34d`) **REFUTES** Pass #1's claim of `0 High / 0 Medium` and confirms **2 High**, **1 Medium**, and **3 Low** defects (requiring a surgical V3 patch before re-running Set A + Set B):

1. **`V2-F1` (HIGH — `B1`, `B3`, `O3`):** `patched test_harness.py:428-434` (`:431`) and `test_harness.py:1039-1044` (`:1040`) — Both version-mismatch tests hardcode `python="3.12.10"`, which **matches** the owner's target Windows `Python 3.12.10` interpreter (`C:\MarbleGp\tools\python312\python.exe`). On Windows `3.12.10`, both tests deterministically fail and launch ~6 min of unmocked synthetic controls plus an unmocked `--phase ladder` run (the exact failure mode seen in reverse in `14-v2-initial-full-suite.log:695-700,723-728`).
2. **`V2-F2` (HIGH — `B1`, `O2`):** `patched run.py:272-287` (`last_ledger`) interacting with `guard_ladder` (`run.py:618-634`) and `phase_controls` (`run.py:758-762`) — `last_ledger` invalidates a prior `gates`/`controls` `PASS` seal on **any** later `event == "halt"` in `prepare` or `controls`, including non-destructive pre-archive refusals (`guard_ladder`, different `--shuffle-k`). Proved live via AST-extracted pure-Python probes (`[PROBE 3a/3b]`): accidentally running `--phase controls` or `--phase prepare` without `--fresh` returns `None` from `last_ledger`, permanently bricking resumption of an untouched multi-hour paused ladder directly contradicting `guard_ladder:631` (`"to resume it unchanged: --phase ladder"`).
3. **`V2-F3` (MEDIUM — `B1`, `O1`):** `patched run.py:978 -> 996` (and `main:1524-1525`) — Residual `F3` read-vs-hash TOCTOU split on `ladder_state_{T}.json`: `:978` calls `state = read_json(state_name)` (discarding the SHA from `read_verified_json`), then `:996` re-opens and re-hashes from disk (`sha256_or_halt`).
4. **`V2-F4` (LOW — confirms Pass #1 Low at `run.py:824-825`):** Missing `no_copy` stop-and-escalate guardrail at `patched run.py:824-825` (also `:734-735, 943`).
5. **`V2-F5` (LOW — `O1`, `O3`):** `--phase all` `_passed()` (`run.py:1531-1536`) omits `versions` and `gates_sha256` (fail-closed late halt, not a bypass); pre-`cliffs` (`run.py:1349-1355`) leaves `controls_now`/`gates_now` unused and omits `data_sha` recheck.
6. **`V2-F6` (LOW — `B3`, `O3`):** `verify_finished_metrics:1042` (`isinstance(next_k, int)` accepts `bool`); `load_checkpoint:1197->1208` hashes then re-opens via `torch.load`; `_assert_ladder_gate_halt:912` broadened substring to `"gates"`; live Windows `Python 3.12.10` verification of `_open_regular_binary` (`st_dev`/`st_ino`, `O_BINARY`, `"a+b"` CRT seek+read+write) and Win32 `peak_mb` remains `UNEXECUTED`.

## First step

In the builder's pre-flight branch (`arena/7d2ade3a-fidelity`, preserving V1 and V2 patches/manifests unchanged), cut a small, surgical **`cl4-gates-seal-v3.patch`** fixing `V2-F1`, `V2-F2`, `V2-F3`, and `V2-F4`:
1. **`V2-F1` (`test_harness.py:431, 1040`):** Replace hardcoded `"3.12.10"` with `other_py = "3.11.2" if self.R.runtime_versions()["python"] == "3.12.10" else "3.12.10"` (and retain a `"torch": "0.0.0"` check).
2. **`V2-F2` (`run.py:272-287, 410-416, 709, 822, 839`):** Narrow `last_ledger` invalidation so pre-archive non-destructive halts (`guard_ladder`, wrong `--shuffle-k`, read errors) do **NOT** invalidate untouched seals—invalidate on `event == "archive"` for `invalidating_phases` OR on `event == "halt"` only when `invalidates_seal=True` (passed strictly on post-archive / failing-artifact halts: `:709`, `:822`, `:839`). Add a regression test: pause ladder -> accidental `--phase controls` & `--phase prepare` (no `--fresh`) -> confirm `--phase ladder` still resumes cleanly!
3. **`V2-F3` (`run.py:978, 996, 1524-1525`):** Use `state, disk = read_verified_json(state_name, "ladder")` at `:978` (removing redundant `:996` `sha256_or_halt`), and single-read `controls` at `main:1524-1525`.
4. **`V2-F4` (`run.py:824-825, 734-735, 943`):** Extract module-level `NO_COPY` constant and append it to `:824-825` (plus `:734-735, 943`), with a unit test covering `:820-825`.

## Forbidden until verified

- **Do NOT edit `claude/chaos-horizon`, Claude's PR, `arena/7d2ade3a-fidelity`, or `arena/1b088993-fidelity`** from a Referee session (`P10`).
- **Do NOT run the live control sweep (`k = 8, 12, 16, 20`) or the production `b = 24` ladder** until `V2-F1`, `V2-F2`, `V2-F3` are fixed in V3, verified on Linux **and** target Windows `Python 3.12.10`, and cleared with `0 High / 0 Medium` by two consecutive independent Set A + Set B council passes.
- **Do NOT start Janus / Venus->Saturn->Earth implementation** (Sol Blueprint Sec 6.1 gates #1–#4, Creative Intuition Entry 002 Coherence-Before-Bandwidth Gate).
- **Do NOT delete or overwrite** V1 (`cl4-gates-seal.patch`) or V2 (`cl4-gates-seal-v2.patch`) or rewrite `evidence.jsonl` (Blueprint Sec 6.2 *No Silent Erasures*).

## The check that settles it

1. `cl4-gates-seal-v3.patch` applies cleanly to `9411d34` (`git apply --check --whitespace=warn` + `py_compile`), preserves V1/V2 untouched, and passes the expanded `python -I -B -m unittest discover -s experiments/chaos-horizon/harness -v` suite on **both** Linux `Python 3.11.2` **and** target Windows `Python 3.12.10` (proving `V2-F1` dynamic version mismatch, `V2-F2` paused-ladder survival after `guard_ladder`, `_open_regular_binary` NTFS `O_BINARY`/`st_dev`/`st_ino`, and Win32 `peak_mb`).
2. Two consecutive independent council passes on frozen V3 (Set A then Set B) confirm **`0` High and `0` Medium** defects (`ΔBugs == 0 && ΔL_meta <= 0`), and `node tools/council.mjs check` exits `0` (`HEALTHY (closed)`).
