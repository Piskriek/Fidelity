# STEER — Jupiter CL4 #1 V3 Pre-Flight Council Pass #1 (Lens Set A + `P11` Refutation)

**Timestamp:** `2026-11-29 16:23 UTC` / `2026-11-29 18:23 SAST (UTC+2)`
**Role (`P10`):** Independent Referee on Sol (RTX 3080, `PiskriekDesk`), review branch `claude/jupiter-cl4-v3-council` cut from the V2 Pass #2 commit `c835c23c`. No edits to `claude/chaos-horizon`, Claude's PR, `arena/7d2ade3a-fidelity`, or laptop state; no controls sweep, ladder or Janus run.
**Frozen inputs (verified fail-closed on this host, logs in `sol-step1/`):**
- `origin/arena/7d2ade3a-fidelity` @ `838714922d82ccc7db4a5866c03a547bbe588ee5`: `cl4-gates-seal-v3.patch` SHA-256 `e289e745…948d` **MATCH**; V1 `21372293…48b7` and V2 `325eecac…bc0` **MATCH**, each committed once and never modified (`a1482bb`, `8b97b12`, `8387149`).
- `evidence.jsonl`: **41** events, 0 chain errors, tip `1efc1ba0…ac0b` **MATCH**; every in-bundle artifact hash matches (2 event-33 records point at Linux `/tmp` staging paths outside the bundle: UNCHECKABLE, disclosed).
- `origin/arena/3e6b4a54-fidelity` @ `c835c23cab14e96e67e7f7fe65d3297f468394df` (V2 Pass #2 baseline).
- Fresh copy of pinned `9411d34`: 711/711 blobs verified on disk; `git apply --check --whitespace=warn` + apply PASS, no warnings; patched `run.py` `c23be1b7…`, `test_harness.py` `e68cf40b…`, `.gitattributes` `c66027f4…` equal the V3 manifest; `py_compile` PASS.
- **86-test suite on Windows 11 / CPython 3.12.10 (MSC v.1943 AMD64), numpy 2.1.3, torch 2.5.1+cpu, mpmath 1.3.0:** `Ran 86 tests in 14.948s — OK (skipped=1)`, exit 0 (`sol-step1/05-v3-windows-full-suite.log`). The test-name set is identical to Linux log 20. The skip is `test_sha256_and_json_reader_reject_symlink_and_fifo` ("symlink creation is not available on this platform", WinError 1314).

## Vector

**Pass #1 (Lens Set A) is CLEAN after `P11`: `0 High / 0 Medium` confirmed.**

- **Dual count (`P2`):** raw `0 H / 2 M / 4 L` (B1) → confirmed `0 H / 0 M / 6 L` (O1, the adjudicator).
- **V2 closures (confirmed by B1 and re-verified independently by O1):**
  - `V2-F1` CLOSED: `test_harness.py:556, :1193` derive `other_py` from the runtime; torch `0.0.0` kept at `:1187`.
  - `V2-F2` CLOSED: `run.py:285-288` invalidates only on archive or `invalidates_seal is True`; set only at `:720/:832/:850`; reverting `last_ledger` fails 3 tests.
  - `V2-F3` CLOSED in code: `run.py:985` single verified read; `run.py:1528` single verified read.
  - `V2-F4` CLOSED: `NO_COPY` at `run.py:87`, used at `:742/:832/:950`.
  - `V2-F6` bool subfix CLOSED: `run.py:1046`.
- **Downgrades the Referee re-read at `file:line`:**
  - `B1-1`: the controls-reuse test cannot detect a revert of `:1528`; the code is correct → Low, test gap.
  - `B1-2`: the Windows symlink/FIFO test is skipped → an unexecuted check (`L_meta`), not a defect.
- **Deferred `V2-F5` / `V2-F6` remainder:** still Low and non-blocking. They fail closed later: `run.py:931/936`, and `phase_ladder` re-verifies the seal at `:888-896`.

## First step

Owner decision, nothing for the Referee to build: accept or overrule the `[reading]` that test-only overclaims (`B1-1`, and Pass #2's `O1-1`) are **Low** rather than **Medium**. **Settled:** the owner accepted Low at `2026-11-29 16:29 UTC` / `18:29 SAST (UTC+2)`; see `LANDED.md` § "Owner ruling".

- **If accepted:** V3 meets the pre-flight code gate.
- **If overruled:** a builder session (not this Referee) cuts a small V4 test-only patch. It would count `sha256_or_halt` reads on `controls_*` in `test_harness.py:1314-1330` and run the test with the real `_passed`. Then both passes re-run.

## Forbidden until verified

- No edits from this Referee to `claude/chaos-horizon`, Claude's PR, `arena/7d2ade3a-fidelity`, `arena/3e6b4a54-fidelity`, or laptop state.
- No live controls sweep (`k = 8, 12, 16, 20`), no production `b = 24` ladder, no Janus, until the owner has seen this verdict and the remaining operational gates have cleared:
  - symlink/FIFO rejection on Windows with symlink privilege;
  - the owner's own interpreter (`C:\MarbleGp\tools\python312` is absent on Sol: `C:\MarbleGp` is a junction to a missing `E:\MarbleGp`);
  - a CUDA torch build.
- Do not rewrite V1/V2/V3 patches, manifests, or `evidence.jsonl` (no silent erasures). This round appended nothing to `evidence.jsonl`.

## The check that settles it

1. On Windows with symlink privilege (Developer Mode or an elevated shell), `python -I -B -m unittest discover -s experiments/chaos-horizon/harness -v` on the V3-applied copy reports `Ran 86 tests … OK` with **0 skipped**.
2. The same command passes on the owner's target interpreter.
3. `node tools/council.mjs check` exits `0` for both V3 round directories.
