# CD2 (pass 4), skill-compliance lens: chaos-horizon harness and records

Scope: `sq-distortion-check` v9.6 §2, §3.2, §5 against `harness\` (run.py, chaos_data.py, chaos_stats.py, chaos_bayes.py, chaos_models.py, test_harness.py, unit_tests.log), `results\` records, and BRIEF.md §4–§7. Read-only. My script is `council\scratch-CD2\cd2_checks.py` (run with `C:\MarbleGp\tools\python312\python.exe -I -B`).

## Verified (re-derived, not just read)

- Code hash `b0a3dffd…` recomputed from the five files: equals `gates` and `controls` records. Data hash `3f66b86d…` equals the file and the controls record.
- All five code files and test_harness.py were last written by 08:50:08Z; unit tests ran at 08:50:10Z, so the 29-pass log matches current code. Source has 29 `def test_`, matching the log.
- Gate 2 max |z| recomputed from the data file: train 2.059, val 2.865, test 2.843 (brief's "2.87" is 2.865 rounded). Gate 3 overlap 0. Distinct cells 128,746 / 32,174 / 64,412 match the record.
- Gate 4 Bayes val k=16 = 0.99627685546875 and 4b at k=44 = 0.501007080078125, both equal the JSON. Controls SE equals the record.
- Brief §6 "502 above half at 9.05e-5" and "499 at 1e-4" recomputed: both correct. N = 221 and N = 236 give the stated alphas.
- Process: PID 2872 (controls run) is not alive; no MarbleGp python process; `config_`, `ladder_state_`, `cliffs_` files absent, so the ladder has not started.

## Findings

Checks/laws marked met / partly / missed.

**Met:** Check 0 (purpose of gates and controls matches the brief); 1 (recount: 29 tests, 11 control checks); 2 (N and alpha arithmetic, run.py:509, :512); 3 (units, chaos_data.py:55-65); 4 (alpha floor fixed in ladder state, run.py:512, :515); 8 (boundaries: chaos_stats.py:22, chaos_data.py:77, run.py:676); 9 (CSV columns match brief §5a, run.py:46-47); P3 (run record stores pid and command, run.py:152-153); P5 (paths derived from `__file__`, run.py:33, :43); P9 (atomic writes, run.py:113-119; torn-row filter, run.py:535-551).

**Partly:** Check 5 (NaN guards present in chaos_models.py:117, :160, :176 and chaos_stats.py:73-74, but see L7); Check 11 (constants match, but labels are stale, see L6); Check 12 (see M6); Check 15 (see M4, L2); P7 (see L3); P13 (gates and controls were run for real; resume and crash paths were not rerun here); P14 (see M3, M5).

| # | severity | check or law | file:line | finding | fix |
|---|---|---|---|---|---|
| M1 | Medium | Check 9, P7 (hash seam) | run.py:393-397, :460 | `phase_controls` checks gates `all_pass` and data hash, but not `gates["code_sha256"]` against `code_hash()`. `--phase controls` after an edit can reuse gates from older code and record the new hash. | Add a `code_sha256` equality check next to :396. |
| M2 | Medium | Check 12 (executable evidence) | run.py:374, :460, :486 | `code_hash()` is computed when each record is written, not when the process started. An edit during a 2-minute controls run gets recorded as the code that ran. | Compute once at start of `main` and reuse for every record and comparison. |
| M3 | Medium | Check 5, P14 | run.py:398 before :406-408 | `clear_derived` deletes `controls_*` and `config_*` before the `--shuffle-k` range check. An invalid k removes a valid controls record, then halts. Read from code, not executed. | Move the k validation above line 398. |
| M4 | Medium | Check 15 (claim strength) | brief §11 row "Code and data SHA-256"; run.py:486 | The brief says records "cannot be reused with other code or data". M1 and M2 show that is overstated. | Narrow the wording, or fix M1 and M2 first. |
| M5 | Medium | P2, P14 (owner decision) | run.py:728 (default `a.b - 8`), :61 | The open owner decision (brief §10, `owner_decision: pending`) is operative by default, so a ladder started without a flag runs with k=16. | Make the ladder halt until `--shuffle-k` is passed explicitly after the owner decides. |
| M6 | Medium | Check 12 | commands.log:5; brief §5a | The determinism claim ("with 1 thread they matched") cites `probe_determinism.py`, which is in the scratchpad, not in the folder. The log exists, the script does not. | Copy the probe into the folder and cite its path. |
| L1 | Low | P4 | commands.log:5 | Placeholder timestamp `2026-11-28T08:0xZ (logged afterwards)`. | Write the real time, or mark "time unknown". |
| L2 | Low | Check 15 | BRIEF §0 and §3; test_harness.py:150-167 | "checked against 200-bit arithmetic up to k = 44" is 40 random cells at k = 30, 38, 44 only. | Say so. |
| L3 | Low | P7 (ripple) | run.py:363 and :728 | Two separate `b - 8` literals (gate 4 k and shuffle default). Changing one does not move the other. | One named constant. |
| L4 | Low | Check 5 | run.py:728 (`if a.shuffle_k`) | `--shuffle-k ""` silently uses the default. | Test `is not None` and fail on empty input. |
| L5 | Low | P3 | run.py:731 before :732 | A refused second run (exit 3) is still written to commands.log as a command. | Log after the lock, or label the entry "refused". |
| L6 | Low | Check 11 | chaos_data.py:1-3, chaos_models.py:1, run.py:52 | Code cites "brief v3 section N", but BRIEF.md is v3.1 edited in place. | Cite `BRIEF.md §N`. |
| L7 | Low | Check 5 | chaos_stats.py:77-78; run.py:560-562 | A one-class split returns NaN and writes `nan` with no guard. Not reachable at 65,536 test rows. | Raise on the test split. |

No High findings. The ladder has not started, so none of these has contaminated a result. M1, M2, M3 and M5 should be fixed before the ladder, and the brief's §11 wording changed (M4).

## Not checked

- Did not rerun run.py (forbidden); the prepare, controls and ladder phases were not executed, and the resume, crash, and lock paths were not re-probed (CC5 live tests not rerun).
- Did not recompute the control rows (about 2 minutes of training) or the `gate0\` logs (exact Bayes sum, bit-rule and ceiling logs) or the brief's B4 and CA5 numbers beyond the binomial thresholds.
- Did not check the other lens sets or run a second-reader refutation; this is one lens, not convergence.
- M1–M3 and M5 are read from code, not executed; I did not write a probe for them.
