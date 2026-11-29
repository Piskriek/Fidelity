# O3 — Adversarial Boundary & Cross-Platform Stress Probe (`F6–F11`)

**Timestamp:** `2026-11-29 13:18 UTC` / `2026-11-29 15:18 SAST (UTC+2)`
**Context disclosure (`P10`):** Independent Referee #2 session (`arena/3e6b4a54-fidelity`); Lens Set B angles share this session context.
**Thesis to defend:** Cross-version, serialization, memory telemetry, resume-checkpoint, and `--phase all` boundaries around `F6–F11` harbor platform-specific or edge-case breaks missed by Linux-only synthetic tests.

## Thesis

Auditing `F6–F11` across v2-patched `run.py` (`52f45c30...`), `test_harness.py` (`e306b58d...`), and `.gitattributes` (`c66027f4...`) confirms solid remediation on `F7` (uniform `OSError` guards + `ledger_unreadable_note()`), `F8` (`peak_mb()` POSIX `getrusage` live-probed at `24.06 MiB` on Linux, finite `> 1.0`), `F9` (`allow_nan=False` verified safe across all legitimate JSON producers, strict UTF-8/NUL `metrics_rows_kept`, `results/** -text`), and `F11` (`verify_checkpoint_hashes`, `verify_finished_metrics`, `load_checkpoint` `OSError` guard, `finish_late` single-read). However, it uncovers **1 High** target-platform failure (`V2-F1`: hardcoded `python="3.12.10"` at `test_harness.py:431,1040` breaks on Windows `Python 3.12.10`) and **3 Low** residual items: `V2-F4` (confirms Pass #1 Low: omitted `no_copy` at `run.py:824-825`, plus `:734-735,943`), `V2-F5` (`--phase all` `_passed()` omits `versions` & `gates_sha256`—fail-closed late halt, not a bypass), and `V2-F6` (`isinstance(next_k, int)` accepts `bool` at `:1042`; `load_checkpoint:1197->1208` still opens `.pt` twice; Windows runtime `UNEXECUTED`).

## Findings

| ID | Severity | `file:line` (v2-patched) | Verbatim Evidence & Boundary Probe | Concrete Check / Fix |
| :--- | :--- | :--- | :--- | :--- |
| O3-1 | **High (`V2-F1`)** | `test_harness.py:428-434, 1039-1044`; `14-v2-initial-full-suite.log:695-700,723-728` | **Deterministic test failure on target Windows `Python 3.12.10`:** Both `test_prepare_gate_python_version_mismatch_halts_controls` (`:431`) and `test_gates_seal_versions_and_missing_fields` (`:1040`) hardcode `"python": "3.12.10"`. On the Sol rig (`Python 3.12.10`), `runtime_versions()["python"] == "3.12.10"`, so neither test halts; `:433` launches ~6 min of unmocked controls and fails, and `:1043` launches an unmocked `--phase ladder` and fails. Note `run.py:703,743,925,929` version checks themselves are correct! | Compute `other_py = "3.11.2" if self.R.runtime_versions()["python"] == "3.12.10" else "3.12.10"` in both tests (and test `"torch": "0.0.0"` too). |
| O3-2 | **Low (`V2-F4` — confirms Pass #1 Low)** | `run.py:824-825` (also `:734-735, 943`) | `run.py:824-825` reads `"restore the matching gates record and rerun controls with the same --shuffle-k; do not replace results_ledger.jsonl"`, omitting the `no_copy` stop-and-escalate guardrail (`:878-879`). Same omission on `:734-735` and `:943`. | Append `no_copy` (module-level constant) consistently to `:734-735`, `:824-825`, and `:943`, and add a synthetic test for the `:820-825` mid-controls gate-change halt. |
| O3-3 | **Low (`V2-F5`)** | `run.py:1403-1407, 1531-1537` | Under `--phase all`, `_passed(f"gates_{T}.json", code_sha256=..., data_sha256=...)` and `_passed(f"controls_{T}.json", ...)` do not pass `versions=runtime_versions()` or `gates_sha256`. A version-mismatched or resealed-gate mismatch skips `prepare`/`controls` and halts fail-closed inside `phase_controls:743` or `phase_ladder:904,925` (not a bypass; late halt). | Optionally pass `versions=runtime_versions()` (and `gates_sha256`) into `_passed` checks in `main:1531-1536`, or keep fail-closed late halt explicitly documented. |
| O3-4 | **Low (`V2-F6`)** | `run.py:1042, 1197, 1208` | (a) `verify_finished_metrics:1042` checks `not isinstance(next_k, int) or next_k < 1` (`bool` is an `int` subclass in Python; harmless on sealed state, cleaner as `isinstance(next_k, bool) or not isinstance(next_k, int)`). (b) `load_checkpoint:1197` hashes `path(name)`, then `:1208` calls `torch.load(path(name), weights_only=True)` (2nd open; minor residual TOCTOU on `.pt` files). | Tighten `:1042` bool guard; optionally pass `io.BytesIO(raw)` from a single `_open_regular_binary` read into `torch.load(..., weights_only=True)`. |
| O3-5 | **Info (Verified Clean — `F7`, `F8`, `F9`, `F11`)** | `run.py:183,239-263,290-308,345,494-522,1010-1059`; `.gitattributes:1-2` | Verified: (a) `[PROBE 1]` `peak_mb()` on Linux = `24.06 MiB` (`finite=True, >1=True`), non-vacuous test at `test_harness.py:295-298`; (b) exhaustive caller scan confirms zero legitimate `run.py` paths pass `NaN`/`Inf` to `json_bytes`/`ledger_append` (`allow_nan=False` safe; CSV `write_row` formats strings); (c) `verify_checkpoint_hashes` validates every checkpoint in `state["checkpoints"]` including `b_mlp_*` with filename traversal guard (`:1019`) and `verify_finished_metrics` runs before `finish_late`. | Run full unittest suite on target Windows `Python 3.12.10` after fixing `V2-F1` and `V2-F2`. |

## Not Checked

- Real Windows `Python 3.12.10` execution of Win32 `GetProcessMemoryInfo` (`peak_mb`), `os.lstat`/`os.fstat`, and `unittest discover` (`UNEXECUTED`).
- `chaos_data.py`, `chaos_bayes.py`, `chaos_models.py`, `chaos_stats.py` (verified untouched by V2 patch).

## SQ distortion log

`Check 4`/`Check 5`/`Check 8` (boundary & platform probes verified line-by-line), `Check 12` (Linux `peak_mb` executed live = `24.06 MiB`; Windows runtime explicitly labeled `UNEXECUTED`), `P11` (explicit concessions on closed `F7–F9`, `F11`).
