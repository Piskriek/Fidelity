# B2 — Spec Alignment, Frozen Bit-for-Bit Verification & `sq-distortion-check` v9.6 Compliance

**Timestamp:** `2026-11-29 13:18 UTC` / `2026-11-29 15:18 SAST (UTC+2)`
**Context disclosure (`P10`):** Independent Referee #2 session (`arena/3e6b4a54-fidelity`); Lens Set B angles share this session context.
**Baseline docs verified:** Repo skills v9.6 (`.agents/skills/{sq-distortion-check,haiku-council,compassion-loop,reduce-regrow}/SKILL.md`), `docs/FIDELITY_AI_MODE.md`, `tools/council.mjs`; Drive `Sol Fractal AI Blueprint` Sec 6.1–6.2 and `Creative Intuition Skill` Sec 5 Entries 002–003.

## Thesis

Every frozen cryptographic input in `origin/arena/7d2ade3a-fidelity` @ `8b97b127ce839eec6ec1dc09bdde22a1730f5249` and `origin/arena/1b088993-fidelity` @ `6d9ab34d37dd61ba9fde8b7403fd8bcfba3eac97` verifies bit-for-bit: `cl4-gates-seal-v2.patch` (`71,317` B, `325eecac...`), untouched V1 `cl4-gates-seal.patch` (`10,504` B, `21372293...`), `evidence.jsonl` (39/39 events, 0 chain errors, tip `66871f1a...`, 36/36 repo artifact refs verified), and `/tmp/cl4-v2-audit` `git apply --check --whitespace=warn` + `py_compile` producing byte-identical post-patch `run.py` (`52f45c30...`), `test_harness.py` (`e306b58d...`), and `.gitattributes` (`c66027f4...`). Scope isolation obeys Blueprint Sec 6.1–6.2 and Creative Intuition Entries 002–003 (`applied_to_claude_branch_or_pr: false`, `real_controls_run: false`, `janus_work_run: false`). However, `sq-distortion-check` v9.6 compliance fails convergence (`ΔBugs != 0`) due to Check 5/8/12 defects (`V2-F1`, `V2-F2`, `V2-F3`).

## Findings

| ID | Severity | `file:line` / Check | Verbatim Evidence & Status | Concrete Check / Fix |
| :--- | :--- | :--- | :--- | :--- |
| B2-1 | **High (`Check 12`, `Check 5`)** | `test_harness.py:431,1040`; `cl4-patch-manifest-v2.json:80-108` | Manifest honestly scopes 81/81 `OK` to Linux `Python 3.11.2`, but hardcoded `python="3.12.10"` breaks both tests on the target Windows `Python 3.12.10` interpreter (`V2-F1`). | Compute mismatch dynamically from `runtime_versions()["python"]` before running Windows `3.12.10` verification. |
| B2-2 | **High (`Check 8`, Blueprint Sec 6.2)** | `run.py:272-287,618-634,758-762` | `last_ledger` invalidates untouched `PASS` seals on non-destructive guard halts (`V2-F2`), contradicting `guard_ladder:631` (`"to resume it unchanged: --phase ladder"`) and stranding paused multi-hour RTX 3080 ladder state. | Invalidate `PASS` seals only on actual supersession (`archive` for that phase or post-archive/failing-artifact `halt`, never pre-archive guard halts). |
| B2-3 | **Medium (`Check 3`, `Check 9`)** | `run.py:978,996,1524-1525` | `read_verified_json` is unused for `ladder_state_{T}.json` (`:978` calls `read_json`, `:996` re-hashes disk), leaving a residual read-vs-hash split (`V2-F3`). | Replace `:978,996` with `state, disk = read_verified_json(state_name, "ladder")`. |
| B2-4 | **Info (Verified — Checks 0–2, 6–7, 10–11, 13–15)** | `experiments/jupiter-preflight/*`; Blueprint Sec 6.1–6.2; Entries 002–003 | Exact bit-for-bit verification: V2 patch `325eecac8d89a423125f1b346c36230978e940d022bc9a3ea04e29c1e086bbc0` (`71,317` B), V1 patch untouched `21372293...`, 39-event journal tip `66871f1a4a136f92f56688d0bf73373b4ff25ff00894b62fdf1f77a22b7edc7a` (0 chain errors, 36/36 repo refs), `/tmp` `git apply --check --whitespace=warn` rc=0, `py_compile` rc=0, post-patch hashes exact. All Sec 6.1 gates remain closed (`real_controls_run: false`, `janus_work_run: false`). | Keep V1 untouched and Sec 6.1 gates closed until V3 clears Set A + Set B cleanly. |

### `sq-distortion-check` v9.6 Matrix (`P1–P14`, Checks `0–15`, `C1–C35`)

| Group | Status | Exact Scope Note |
| :--- | :--- | :--- |
| `P1–P14` | **CHECKED** | `P10` cross-session separation honored; `P11` refutation executed (`B1`); `P14` zero fabricated checks; `P4` UTC+SAST stamped. |
| Universal Checks `0–2, 6–7, 10–11, 13–15` | **PASS / `N/A`** | Recount exact (`39` events, `36` repo refs, `579` files, `81` logged tests, `9` Pass #1 files); Check `13` UI `N/A` (CLI harness). |
| Universal Checks `3, 4, 5, 8, 9` | **FINDINGS** | `V2-F1` (Check 5), `V2-F2` (Check 8), `V2-F3` (Check 3/9), `V2-F4..F6` (Low). |
| Universal Check `12` (Executable) | **PARTIAL / `UNEXECUTED`** | Executed: `/tmp` `git apply --check`, `py_compile`, 8 pure-Python function probes (`_open_regular_binary`, `sha256_file`, `peak_mb`, `last_ledger`), `node tools/council.mjs check`. `UNEXECUTED`: full 81-test `unittest` suite (no `numpy`/`torch`/`mpmath`) & Windows `3.12.10` runtime. |
| `C1–C35` | **APPLICABLE CHECKED; SIM `N/A`** | `C1–C3`, `C16–C19`, `C21`, `C23–C30` `N/A` (non-simulation CLI harness); `C4–C15`, `C20`/`C22` (NaN/memory), `C31–C35` (provenance/calibration) checked. |

## Not Checked

- Full 81-test `unittest` execution (`UNEXECUTED` — missing `numpy`, `torch`, `mpmath` in sandbox).
- Windows `Python 3.12.10` + RTX 3080 execution (`UNEXECUTED`, intentionally gated).

## SQ distortion log

`Check 1` (all 39 events, 36 repo refs, 3 post-patch files, 9 Pass #1 files recounted programmatically), `Check 12` (clear split between executed pure-Python probes vs `UNEXECUTED` torch/Windows suites), `C35` (non-sim `C`-items marked `N/A`).
