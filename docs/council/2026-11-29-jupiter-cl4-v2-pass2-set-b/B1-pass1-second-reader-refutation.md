# B1 — `P11` Second-Reader Refutation of V2 Pass #1 (Set A)

**Timestamp:** `2026-11-29 13:18 UTC` / `2026-11-29 15:18 SAST (UTC+2)`
**Context disclosure (`P10`):** This Referee #2 session (`arena/3e6b4a54-fidelity`) is independent of the V2 patch author (`arena/7d2ade3a-fidelity` @ `8b97b127`) and V2 Pass #1 (`arena/1b088993-fidelity` @ `6d9ab34d`); all 6 Lens Set B reports inside Pass #2 share this Referee #2 context.
**Frozen inputs verified:** V2 patch SHA-256 `325eecac8d89a423125f1b346c36230978e940d022bc9a3ea04e29c1e086bbc0` applied cleanly to `9411d34`; V2 Pass #1 `docs/council/2026-11-29-jupiter-cl4-v2-pass1-set-a/` (9 files).

## Thesis

Auditing every claim in V2 Pass #1 (`6d9ab34d`: `A1–A5`, `STEER.md`, `LANDED.md`) against exact post-patch `file:line` in `/tmp/cl4-v2-audit` **REFUTES** Pass #1's headline finding of `0 High / 0 Medium / 1 Low` and its claims that `F3`, `F5`, and `F10` are fully closed. Specifically, Pass #1 missed **2 High** defects—(1) `V2-F1`: hardcoded `python="3.12.10"` in `test_harness.py:431,1040` breaks deterministically on the target Windows `Python 3.12.10` machine and launches unmocked controls/ladder compute, and (2) `V2-F2`: `last_ledger` (`run.py:272-287`) invalidates untouched passing `gates`/`controls` seals on any non-destructive `guard_ladder` or k-set `halt` (`run.py:618-634,758-762`), bricking resumption of a paused ladder—plus **1 Medium** defect (`V2-F3`: residual read-vs-hash TOCTOU split on `ladder_state_{T}.json` at `run.py:978->996`). Pass #1's Low finding at `run.py:824-825` (`F6` residual), its `F1`/`F2`/`F4`/`F7–F9`/`F11` closures, and its honest `nofit` / single-context `P10` disclosure are **CONFIRMED**.

## Findings

| ID | Pass #1 Claim (`6d9ab34d`) | Exact v2-Patched `file:line` + Verbatim Quote | Verdict (`P11`) | Second-Reader Evidence & Impact |
| :--- | :--- | :--- | :--- | :--- |
| P1-01 | `STEER.md`, `A3`: `0 High / 0 Medium` | `test_harness.py:431,1040`; `run.py:280-286,978,996` | **REFUTED** | Pass #2 proves **2 High** (`V2-F1`, `V2-F2`) + **1 Medium** (`V2-F3`) + **3 Low** (`V2-F4..F6`). |
| P1-02 | `A3` row 10: `Closed F10` (`test_harness.py:428-434, 1027-1044`) | `test_harness.py:431` `r["versions"].update(python="3.12.10")`; `:1040` `"python": "3.12.10"` | **REFUTED (High `V2-F1`)** | `run.py` checks work, but hardcoding `"3.12.10"` matches target Windows `Python 3.12.10`, causing both tests to skip the halt and launch unmocked controls (~350s) and an unmocked ladder. |
| P1-03 | `A3` row 6: `Closed F5` (`run.py:272-287`) | `run.py:281-285` `r.get("event") in ("archive", "halt") and r.get("phase") in invalidating_phases` | **REFUTED (High `V2-F2`)** | Any pre-archive non-destructive `halt("prepare"| "controls")` (e.g., `guard_ladder:626`, `k-set:759`) sets `last_ledger(...)` to `None`, bricking an untouched paused ladder despite `guard_ladder:631` (`"to resume it unchanged: --phase ladder"`). Proved live in `O2`. |
| P1-04 | `A2`, `A3` row 4: `Closed F3` (`run.py:211-228,820-825,1348-1355`) | `run.py:978` `state = read_json(state_name)` vs `:996` `disk = sha256_or_halt(path(state_name), ...)` | **PARTIALLY REFUTED (Medium `V2-F3`)** | `controls`/`gates`/`cliffs` are single-read verified and `write_json` SHAs reused, but `ladder_state` still has a 2-open read-vs-hash split (`:978` discards SHA; `:996` re-hashes disk), as does `main:1524-1525`. |
| P1-05 | `A1–A3`, `STEER.md`: Low F6 omission at `run.py:824-825` | `run.py:824-825` `"restore the matching gates record and rerun controls with the same --shuffle-k; do not replace results_ledger.jsonl"` | **CONFIRMED (Low `V2-F4`)** | Verbatim match; omits `no_copy` stop-and-escalate guardrail (also absent at `:734-735` and `:943`). |
| P1-06 | `A3` rows 2, 3, 5, 7–9, 11: `F1`, `F2`, `F4`, `F7–F9`, `F11` closed | `run.py:123-146,183,239-263,290-308,345,494-522,897-934,1010-1059,1372`; `.gitattributes:1-2` | **CONFIRMED** | Verified verbatim and via pure-Python Linux probes (`peak_mb=24.06 MiB`, FIFO rejected in `0.01ms`, symlink & `/dev/zero` rejected, `O_BINARY` present). Note `V2-F6` Low edge notes in `O3`. |
| P1-07 | `ROUND.json`, `A5`, `LANDED.md`: `nofit` + same-context `P10` disclosure | `ROUND.json:7`; `LANDED.md:6` `Status: nofit` | **CONFIRMED** | Pass #1 accurately refrained from claiming convergence or gate clearance. |

## Not Checked

- Execution of full 81-test `unittest` suite inside this sandbox (`UNEXECUTED` — `numpy`, `torch`, `mpmath` not installed; standalone pure-Python probes executed for `_open_regular_binary`, `sha256_file`, `peak_mb`, and `last_ledger`).
- Windows 11 / `Python 3.12.10` live execution of Win32 `GetProcessMemoryInfo` and `os.lstat`/`os.fstat` (`UNEXECUTED`).

## SQ distortion log

`P1` (every Pass #1 claim checked verbatim against `/tmp/cl4-v2-audit` lines), `P10` (cross-session independence vs intra-session lens disclosure stated explicitly), `P11` (3 Pass #1 closures refuted with code + executable proofs; 4 claims confirmed without inflation).
