# B2 — `sq-distortion-check` v9.6 Compliance Audit (`P1–P14`, Checks `0–15`, `C1–C35`)

**Timestamp:** `2026-11-29 12:12 UTC` / `2026-11-29 14:12 SAST (UTC+2)`
**Frozen inputs verified:** `a1482bbfe604a796bc008201af15fcae95c1edc3` (`experiments/jupiter-preflight/*`), `9411d34fb03633f402d756bf81927399bbfa2532` (`experiments/chaos-horizon/*`).

## Thesis

Auditing the frozen pre-flight bundle and `cl4-gates-seal.patch` against canonical `.agents/skills/sq-distortion-check/SKILL.md` v9.6 shows strong provenance hygiene: `cl4-gates-seal.patch` SHA-256 (`213722932ea89908f0a55dd071e0ef1edb699e28618aaa16a1760116941048b7`, 10,504 B), the entire 36-event `evidence.jsonl` SHA-256 chain (0 chain errors, tip `bb903bf9c183fa960bb263e51c72a34e857d59ce11239509b48441f7f4b071bb`), all 30 repo-relative artifact SHA/byte refs, the 579-file `experiment-tree-manifest.json` recount, all 4 test logs (`59`, `7`, `1`, `67` OK), and independent `/tmp` `git apply --check` + `py_compile` (matching post-patch `run.py` `fc5da616...` and `test_harness.py` `056e07fc...`) all verify bit-for-bit. Compliance fails Two-Pass Convergence on three fronts: `P11`/`P14` (Pass #1 absent -> convergence blocked), Check 4/5/8 defects in the patch & adjacent `run.py` seams (details in `O1–O3`), and Check 12 (`UNEXECUTED` live test runs in this sandbox + vacuous Linux assertion in `test_peak_memory_is_measured`).

## Findings

| ID | Severity | `file:line` / Check | Verbatim Evidence & Status | Concrete Check / Fix |
| :--- | :--- | :--- | :--- | :--- |
| B2-1 | **BLOCKER (`P11`, `P14`)** | `evidence.jsonl:36`; `cl4-patch-manifest.json:37-44` | `independent_council_passes: 0`; `codex/jupiter-cl4-council-pass-1` @ `<PASS1_COMMIT_SHA>` absent on `origin`, PRs, disk, Drive. Convergence condition `ΔBugs == 0 && ΔL_meta <= 0` (`sq-distortion-check` v9.6) cannot be evaluated. | Publish Pass #1, execute `P11` refutation, remediate confirmed Pass #2 Mediums, then run clean Set A + Set B passes. |
| B2-2 | **Medium (Check 3, 5, 8)** | `cl4-gates-seal.patch:7-25` (patched `run.py:771-789`) | Check 3 (Seams): `controls` parsed at `754` vs hashed at `761` and `815`; `gates` hashed at `773` without parsing payload. Check 5 (Boundary): `sha256_file` (`run.py:120-125`) accepts symlinks/FIFOs. Check 8 (Ordering/Recovery): `next_step` at `:777` tells operator to restore `results_ledger.jsonl`, breaking append-only invariant (`run.py:269`). | Apply targeted fixes listed in `STEER.md` and add unit tests for FIFO/symlink, unparsed/missing `all_pass` in `gates`, and `null`/empty `gates_sha256`. |
| B2-3 | **Low (Check 4, 12)** | `test_harness.py:294-298`; `run-logs/12-patched-full-suite.log` | `test_peak_memory_is_measured` guards `self.assertTrue(mb > 1.0)` behind `if platform.system() == "Windows":`, executing 0 assertions on Linux (`Python 3.11.2`) while counted in `Ran 67 tests ... OK` (partial Check 12 blind spot on Linux). | Record Linux `peak_mb` test as skipped/Windows-only via `unittest.skipUnless` (or measure via `resource.getrusage` on POSIX) so `OK` never hides an unasserted test. |
| B2-4 | **Info (Verified — Checks 0, 1, 2, 6, 7, 9–11, 13–15)** | `experiments/jupiter-preflight/*`; `append_evidence.py:1-94` | Check 0 (`P1` why/scope): isolated pre-flight patch + evidence ledger. Check 1 (Recount): 36/36 chain events, 30/30 artifact refs, 579/579 files, 10,504 B patch, 67/67 logged tests exact. Check 2 (`P1` claim strength): `cl4-patch-manifest.json` honestly marks `real_controls_run: false`, `independent_council_passes: 0`. Check 6–7 (`P4`, `P6`): timestamps UTC+SAST, `append_evidence.py` uses `O_APPEND` + `flock`/`msvcrt` + `fsync` + `allow_nan=False`. Check 9–11, 13–15: no hidden deletions, no `main` or `claude/chaos-horizon` mutation. | Preserve chain and manifest invariants when cutting revised patch. |

### `sq-distortion-check` v9.6 Matrix (`P1–P14`, Checks `0–15`, `C1–C35`)

| Group | Status | Exact Scope Note |
| :--- | :--- | :--- |
| `P1–P10`, `P12–P13` | **CHECKED** | Static code/patch/manifest/chain verification complete; `B1-2` flags `P1`/`P2` recovery-string drift. |
| `P11`, `P14` | **BLOCKED / HONEST NULL** | Pass #1 absent (`P14`); internal Pass #2 second-reader refutation executed (`B3`). |
| Universal Checks `0–2, 6–7, 9–11, 13–15` | **PASS (Static)** | Exact SHA-256, 36-event chain, 579-file recount, `git apply --check`, `py_compile` verified. |
| Universal Checks `3, 4, 5, 8` | **FINDINGS** | Seams, boundaries, TOCTOU, stale PASS, unparsed `gates`, symlink/FIFO, `next_step` ledger guidance (`O1–O3`). |
| Universal Check `12` (Tests) | **UNEXECUTED (Runtime)** | Sandbox lacks `numpy`/`torch`/`mpmath`; pre-flight logs SHA-verified; `node tools/council.mjs check` executed. |
| `C1–C35` | **APPLICABLE CHECKED; SIM `N/A`** | Non-simulation audit: `C1–C3` (`N/A` game-client/sim loop), `C4–C15` (checked where applicable: data/seal/ledger/determinism seams), `C16–C30` (`N/A` GPU/physics/UI/audio/sim-only items; `C20`/`C22` NaN/memory telemetry checked via `peak_mb`), `C31–C35` (checked: provenance, honest calibration, no silent fallbacks). |

## Not Checked

- Live runtime execution of `python3 -I -B -m unittest discover -s experiments/chaos-horizon/harness` (`UNEXECUTED` — missing `numpy`, `torch`, `mpmath`).
- Windows 11 / Python `3.12.10` / RTX 3080 control sweep (`k=8,12,16,20`) and `b=24` ladder (`UNEXECUTED`, intentionally gated).
- Pass #1 Lens Set A reports (`BLOCKED`, absent).

## SQ distortion log

`Check 1` (all 36 events, 30 artifact refs, 579 files recounted programmatically), `Check 12` (unexecuted Python runtime explicitly marked `UNEXECUTED`, never inferred as passing), `C35` (simulation-only `C`-items explicitly marked `N/A`).
