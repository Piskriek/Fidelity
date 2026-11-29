# O1 — Adversarial Attack on `F1`, `F2`, and `F3` (Recovery Strings, Gates Payload, TOCTOU)

**Timestamp:** `2026-11-29 13:18 UTC` / `2026-11-29 15:18 SAST (UTC+2)`
**Context disclosure (`P10`):** Independent Referee #2 session (`arena/3e6b4a54-fidelity`); Lens Set B angles share this session context.
**Thesis to defend:** Despite V2's `read_verified_json` refactor, residual TOCTOU read-vs-hash splits and incomplete pre-`cliffs` checks persist alongside any remaining `F1`/`F2` bypasses.

## Thesis

Hostile line-by-line inspection of v2-patched `run.py` (`52f45c30...`) confirms that **`F1` and `F2` are genuinely closed**: zero recovery strings anywhere in `run.py` instruct replacing or putting back `results_ledger.jsonl` (every ledger-related `next_step` explicitly forbids replacing it), and `phase_ladder:897-934` strictly rejects sealed `gates` JSON where `all_pass` is `"true"` (string), `1` (int), `False`, or missing (`is not True`), or where `b`, `seed`, `code_sha256`, `data_sha256`, or `versions` mismatch. On **`F3`**, V2 fixed `controls` (`:882`), `gates` (`:727,897`), `cliffs` (`:1372`), `phase_controls` pinning (`:820-828`), and `write_json` digest reuse (`:707,837,1356`), **but missed one concrete Medium TOCTOU read-vs-hash split on `ladder_state_{T}.json` (`run.py:978 -> 996`)** plus a minor pre-lock split at `main:1524-1525` and unverified `data_sha` pre-`cliffs` (`:1349-1355`).

## Findings

| ID | Severity | `file:line` (v2-patched `run.py`) | Verbatim Evidence & Attack Vector | Concrete Check / Fix |
| :--- | :--- | :--- | :--- | :--- |
| O1-1 | **Medium (`V2-F3`)** | `run.py:977-996`, `1524-1525` | **Residual read-vs-hash TOCTOU split on `ladder_state_{T}.json`:** Line 978 calls `state = read_json(state_name)` (which calls `read_verified_json` and **discards the SHA-256** at `:236`), checks `state["frozen"]`, then line 996 calls `disk = sha256_or_halt(path(state_name), ...)` — a second disk open! A swap between `:978` and `:996` validates one file's SHA against `saves[-2:]` while executing on a different parsed `state` dict. Same 2-open pattern at `main:1524-1525` (`controls_sealed(a.b, a.seed)` then `read_json(ctl_now)`). | At `:978`, replace `state = read_json(state_name)` with `state, disk = read_verified_json(state_name, "ladder")` and delete the redundant `:996` `sha256_or_halt` call. Reuse `read_verified_json` at `main:1524-1525`. |
| O1-2 | **Low (`V2-F5`)** | `run.py:1349-1356` | **Pre-`cliffs` recheck scope & unused bindings:** Lines `1349-1351` execute `controls_now, controls_sha_now = read_verified_json(controls_name, "ladder")` and `gates_now, gates_sha_now = read_verified_json(gates_name, "ladder")`, checking `controls_sha_now != controls_sha or gates_sha_now != gates_sha`. `controls_now`/`gates_now` are unused, and `data_{T}.npz` (`data_sha`) is not re-hashed pre-`cliffs` (though `load_data` already loaded arrays into RAM at `:1102`). | Rename unused bindings to `_` and optionally re-verify `data_sha` (fast on 4 MiB `.npz`) before sealing `DONE`. |
| O1-3 | **Info (Conceded Closed — `F1`)** | `run.py:259,418,734-735,824-825,893-894,902-903` | Exhaustive grep of all 1,580 lines of v2-patched `run.py` confirms **0** instructions telling an operator to overwrite or restore `results_ledger.jsonl`; every ledger-touching halt explicitly states `"without replacing results_ledger.jsonl"` / `"never replace results_ledger.jsonl"` / `"do not replace results_ledger.jsonl"`. | `F1` closed (only `F6` `no_copy` omission at `:824-825` remains as Low `V2-F4`). |
| O1-4 | **Info (Conceded Closed — `F2`)** | `run.py:897-934`; `test_harness.py:462-475` | Probed every bypass payload against `phase_ladder`: `all_pass="true"` (`"true" is not True` -> True -> halt), `all_pass=1` (`1 is not True` -> True -> halt; Python `is` rejects int `1`), missing/`False` (`is not True` -> halt); `b`/`seed` (`:909`), `code_sha256` (`:918`), `data_sha256` (`:921`), `versions` (`:929`) all enforce exact equality -> exit 2. | `F2` closed; optionally add `"true"` and `1` cases to `test_ladder_rejects_sealed_gates_without_all_pass` (`:462-475`). |
| O1-5 | **Info (Conceded Closed — `write_json` digests)** | `run.py:707,837,845,1356,1359` | All three sealed producers (`gates_sha = write_json(...)`, `controls_sha = write_json(...)`, `cliffs_sha = write_json(...)`) now pass the exact in-memory digest to `ledger_append` instead of re-hashing disk. | Digest reuse clean. |

## Not Checked

- Concurrent multi-process race stress tests on `ladder_state_{T}.json` (`UNEXECUTED` — missing `numpy`/`torch`/`mpmath`).

## SQ distortion log

`P1` (exact line citations in v2-patched `run.py`), `P11` (explicit concessions closing `F1`, `F2`, and `write_json` reuse; residual `F3` scoped strictly to verified `:978->996` and `:1524-1525` double-reads).
