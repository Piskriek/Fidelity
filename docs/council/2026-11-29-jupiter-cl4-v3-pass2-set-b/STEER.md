# STEER — Jupiter CL4 #1 V3 Pre-Flight Council Pass #2 (Lens Set B + `P11` Adjudication)

**Timestamp:** `2026-11-29 16:23 UTC` / `2026-11-29 18:23 SAST (UTC+2)`
**Role (`P10`):** Independent Referee on Sol, review branch `claude/jupiter-cl4-v3-council`. Frozen inputs are identical to Pass #1 (see `../2026-11-29-jupiter-cl4-v3-pass1-set-a/STEER.md` and `sol-step1/`). Subagent 2 (`O1`) worked independently of Subagent 1 and was told not to read the Pass #1 directory.

## Vector

**Pass #2 (Lens Set B) is CLEAN after `P11`: `0 High / 0 Medium` confirmed. Together with Pass #1 (Set A), this gives two consecutive clean passes with different lens sets (`ΔBugs == 0`, `ΔL_meta < 0`): CONVERGED for the V3 pre-flight code gate.**

- **Dual count (`P2`):** raw `0 H / 2 M / 4 L` (O1) → confirmed `0 H / 0 M / 6 L` (B1, the adjudicator).
- **What the attack could not break (*measured* by O1 on this Windows host):**
  - `invalidates_seal`: the "exactly `True`" test rejected `1`, `"true"`, a missing key, the wrong phase and another `b`, and survived a JSON round-trip and the archive → halt → PASS ordering.
  - `ladder_state`: a single `os.open` on resume.
  - Windows primitives: `O_BINARY` present; `lstat`/`fstat` `st_dev`/`st_ino` equal and non-zero on C: and E:; `NUL` rejected; `"a+b"` append correct with a torn line and a CRLF ledger; `peak_mb` finite (~178 MB); the `msvcrt` lock refuses a second holder.
- **Downgrades the Referee re-read at `file:line`:**
  - `O1-1` (Medium → Low):
    - The test `test_harness.py:1314-1330` stubs `_passed` and `phase_ladder` (`:1326-1327`), so its "one under-lock read" claim is narrower than its name. In the real flow phase selection re-reads controls (`run.py:1540`).
    - Production still fails closed: `phase_ladder` re-verifies the controls digest against the ledger seal (`run.py:888, 895-896`).
    - So this is a test overclaim, not a defect.
  - `O1-2` (Medium → Low): the hash-then-reopen of the data npz (`run.py:758/949` → `:569`) and checkpoints (`:1201` → `:1212`) is untouched by any V3 hunk. It is the class V2 Pass #2 already ranked Low (`V2-F5`/`V2-F6`), and it sits inside the run lock.
- **`[reading]` that could flip the verdict:** if the owner rules that a regression test which cannot detect a revert of its own fix (`B1-1`, `O1-1`) is a **Medium** "misleading seam", then `ΔBugs = 2` and the verdict is NOT CONVERGED.

## First step

Owner decision (one question): accept the Low reading of `B1-1`/`O1-1`, or overrule it. **Settled:** the owner accepted it at `2026-11-29 16:29 UTC` / `18:29 SAST (UTC+2)`; see `LANDED.md` § "Owner ruling".

- **If accepted:** V3 has cleared the code gate. The next gate is operational and not a Referee task: the symlink-privileged Windows run and the owner's own interpreter (see "The check that settles it").
- **If overruled:** a builder session cuts a V4 test-only patch for `test_harness.py:1314-1330`, and Passes A + B re-run on it.

## Forbidden until verified

- No edits from this Referee to `claude/chaos-horizon`, Claude's PR, `arena/7d2ade3a-fidelity`, or laptop state.
- No live controls sweep, no production `b = 24` ladder, no Janus, until the owner has seen this verdict and these unexecuted checks are measured:
  - Windows file-symlink/FIFO rejection (`test_sha256_and_json_reader_reject_symlink_and_fifo` skipped on Sol);
  - the owner's target interpreter (`C:\MarbleGp\tools\python312` absent on Sol);
  - a CUDA torch build (Sol used `torch 2.5.1+cpu`).
- Do not treat the 6+6 Low items as blocking, and do not fold them into V3 silently. Any V4 is a new frozen patch with its own manifest.

## The check that settles it

1. `python -I -B -m unittest discover -s experiments/chaos-horizon/harness -v` on the V3-applied pinned copy gives `Ran 86 tests … OK` with **0 skipped**. Run it on Windows with symlink privilege and on the owner's target interpreter.
2. `node tools/council.mjs check` on both `2026-11-29-jupiter-cl4-v3-pass1-set-a` and `2026-11-29-jupiter-cl4-v3-pass2-set-b` exits `0`.
