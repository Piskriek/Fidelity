# LANDED — Jupiter CL4 #1 V3 Pre-Flight Council Pass #1 (Lens Set A + `P11` Refutation)

**Timestamp:** `2026-11-29 16:23 UTC` / `2026-11-29 18:23 SAST (UTC+2)`
**Branch:** `claude/jupiter-cl4-v3-council` (from `c835c23c`)

Status: used

## News back

- **Verdict (`used`):** the frozen V3 patch (`e289e745…948d`, `arena/7d2ade3a-fidelity` @ `8387149`) is used as-is. Lens Set A plus `P11` refutation confirms `0 High / 0 Medium`, and no change to V3 is required by this pass.
- **Dual count (`P2`):**

  | Count | High | Medium | Low |
  | :--- | ---: | ---: | ---: |
  | raw (B1) | 0 | 2 | 4 |
  | confirmed (O1) | 0 | 0 | 6 |

- **Voices:**
  - `B1`: Subagent 1, Sonnet 5.5, effort high, 895 words.
  - `O1`: Subagent 3, Opus 5.5, effort high, 896 words. The same agent wrote Pass #2's `B1`.

  All voices are Anthropic Claude same-family models. This is not a cross-model review; V1/V2 had Codex cross-model history that this round does not repeat.
- **Executable evidence (`Check 12`, measured on Sol):** see `sol-step1/` (`SHA256SUMS.txt`).
  - Bundle and chain verification: PASS.
  - Apply check and `py_compile`: PASS.
  - Windows CPython 3.12.10 suite: `Ran 86 tests … OK (skipped=1)`, exit 0.
  - B1 re-ran the suite independently and got the same result. B1 also ran mutation probes: reverting `last_ledger`, the state single-read, or the bool guard each fails tests, but reverting the `:1528` controls single-read does not (`B1-1`, Low).
- **`ΔL_meta` vs V2 Pass #2:** decreased.
  - Now measured: Windows 3.12.10 suite execution, `O_BINARY`, NTFS `st_dev`/`st_ino` equality on C: and E:, `peak_mb` (~178 MB), the `msvcrt` lock refusing a second holder, `"a+b"` torn-line append.
  - Still unexecuted: Windows file-symlink/FIFO rejection, the owner's interpreter, CUDA, live controls/ladder (forbidden by design).
- **Low items (non-blocking, for any future hygiene patch):** `B1-1` test cannot catch a `:1528` revert; `B1-2` the symlink test skips without privilege; `B1-3` the `:720` flag is untested; `B1-4` `NO_COPY` at `:742/:950` is untested; `B1-5` `next_k` unvalidated on resume (`:1122`); `B1-6` the manifest cites a `/tmp` sandbox path.
- **Next round's ASK:** owner accepts or overrules the Low reading of the test-overclaim items (see STEER "First step"). Then the operational gates run in the STEER's order: symlink-privileged Windows run, the owner's interpreter, CUDA. Only after that come controls and the ladder.

## Owner ruling

**Recorded:** `2026-11-29 16:29 UTC` / `2026-11-29 18:29 SAST (UTC+2)`.

- The owner accepted the Low rating for `B1-1` and `O1-1`. The verbatim quote is in `../2026-11-29-jupiter-cl4-v3-pass2-set-b/LANDED.md` § "Owner ruling".
- The STEER "First step" is settled: no V4 test-only patch for this gate.
- `B1-1` stays a documented Low note, as does the Windows symlink-privilege skip (`B1-2`).
