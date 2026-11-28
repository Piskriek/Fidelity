# CJ2 — skill compliance reader, pass 10 (Lens Set B)

Lens: `sq-distortion-check` v9.6 compliance (§2 P1–P14, §3.2 Checks 0–15). Read-only. Times UTC unless marked SAST (UTC+2). File mtimes here are SAST: `run.py` 13:05 and `test_harness.py` 13:06 SAST are 11:05Z and 11:06Z, before the 11:08Z log.

Scratch: `council\scratch-CJ2\`. Nothing written to `harness\` or `results\`. My one background job was stopped. No process I started is left running.

## Result

No High or Medium finding survived this lens. Eight Low findings (wording, record labels, hardening). One process I observed but did not start (F9).

## What holds

- **Tests (Checks 1, 12):** `test_harness.py` has 48 test methods in 7 classes; `RunControl` has 21. Names match `unit_tests.log`. Re-run on a `cmp`-identical copy (`scratch-CJ2\copy\harness`): Ran 48, OK.
- **Code hash:** recomputed `021be985…` (`run.py:43-49`). Matches `unit_tests.log` line 1, the gates ledger row (line 36), and `run_b24_s20261128.json`.
- **Gates (brief §4):** `gates_b24_s20261128.json` `all_pass: true`. Gate 1 45,000 checked, 0 mismatches; 1b 1,403 near cases, 10 mpmath; gate 2 max |z| 2.059/2.865/2.843; gate 3 overlap 0; gate 4 99.63 %; gate 4b 50.10 %, z 0.36.
- **Sweeps (§4, §10):** `shuffle_sweep_b24_code021be9850fac.json` gives outside-band 52.5/55/37.5/0/0/2/0 % at k = 1/2/4/8/12/16/20, and 79 % above half at k=16. `shuffle_null2_b24.json` max |z| 3.08 at k=16. `shuffle_null_b24.json` B 59.0 % (7/8), C1 52.1 % (range 42.7–73.3), C2 52.9 % (7/8). `shuffle_mechanism2_b24.json` 200/200 above at train base 50.10 %, 200/200 below at 49.69 %.
- **Records:** `pre_fix_1\controls_b24.halted-1.json` gives 61.0/68.6/69.7 %. `archive_20261128T091030Z_prepare\controls_b24_s20261128.json` gives planted z 176.44 and 5 % copy z 7.8.
- **Bayes ceiling:** `gate0\bayes_exact.log` b=24 rows match brief §3. Oracle 46.2 % at k=b+2 is `gate0\bayes_ceiling.log` line 29.
- **Threshold (Check 8):** read-only recount at n=65,536: first significant count 33,272 (alpha 8.47e-5) and 33,270 (9.05e-5), i.e. n/2 + 504 and + 502 (F4).
- **Constants (Check 11):** N = 6(b+11) + checks = 236 with four k; alpha 8.47e-5 (`run.py:718-719`). Seed offsets and streams (`run.py:407, 437, 441, 611-612, 634`). Grid 4×3 = 12, warm start 3 (`chaos_models.py:15-19, 185-197`). `train_mlp` seeds torch at `chaos_models.py:134`.
- **Verdict and boundaries (Check 8):** KEEP d≥2, PRUNE d≤0 (`run.py:680`). Controls band and gates inclusive (`run.py:509, 533, 594`). Quiet is p ≥ alpha (`run.py:882, 944`).
- **Guards (Check 5):** non-finite scores halt (`chaos_models.py:117, 160, 176`; `chaos_stats.py:73-78`). Shuffle-k range and format refused before the lock (`run.py:1039-1051`). Torn or wrong-shape JSON halts (`run.py:156-175`). `files_for` matches exact seed (`run.py:104-111`).
- **Seam (Check 9):** 18 CSV columns match `CSV_COLUMNS`; k is index 3 (`run.py:803`).
- **Probes (P9):** all five `probe_shuffle_*.py` open outputs with mode `"x"`.
- **Ledger:** 21 `logged_afterwards` rows (brief §5). No controls or ladder row for `021be985`, consistent with §0.
- **Pass 9 (Check 1):** raw 42 correct; distinct kept 5 (1 High, 4 Medium) correct; row count wrong (F1).
- **Stated scope:** CI5 #1 (two-file edit) is out of scope per brief §7.

## Findings

| # | Severity | File:line | Finding | Evidence | Fix |
| :-- | :-- | :-- | :-- | :-- | :-- |
| F1 | Low | `council\disposition.md:255` | "kept at High/Medium 8 rows", but the pass-9 table's kept column sums to 7 (CI2 2, CI4 2, CI5 2, CI6 1). | `disposition.md:240-253`; `reports\CI2.md` rows 1–2, `CI5.md` rows 1–3, `CI6.md` row 1 | Say 7 rows (5 distinct). |
| F2 | Low | `council\pass10_diff.txt:1-2` | Diff base is the pass-8 code (`1bd6693…`), so it includes the pass-9 fixes. Disposition calls the base "pass-9 code". | File header | Relabel the base. |
| F3 | Low | `BRIEF.md:356` | Says `seed.sealed.json` is in `vendor\`. It is at `chaos-horizon\seed.sealed.json` (seal `22b43e84…` confirmed there). | `ls`, grep | Correct the path. |
| F4 | Low | `BRIEF.md` §6, "504 above half" | Reads as a count of significant results; it is the offset of the first significant count. Value correct. | Recount above | Say "first significant count is n/2 + 504 (502 at 9.05e-5)". |
| F5 | Low | `run.py:1166-1169`, `visible()` at `run.py:374-388` | Only `FloatingPointError` becomes a halt. `ValueError`s from guards fall to `run.py:1179-1185` and are recorded as "crashed", not "halted". Results unchanged. | Code read | Catch at the halt, or state in brief §7. |
| F6 | Low | `chaos_stats.py:70-83` | `auc()` does not check that scores and labels match in length. Mismatch raises `IndexError` (crash). Not reachable from `run.py:905-939`. | Code read | Add a length check raising `FloatingPointError`. |
| F7 | Low | `chaos_stats.py:48-51` | `test_vs_chance()` does not check `correct` is 0/1 or matches `clusters`. Callers pass bool arrays (`run.py:877, 941`). | Code read | Add a guard. |
| F8 | Low | `run.py:509-514`, `606-625` | Gate 2 covers train/val/test base rates only up to k = b+10. The beyond control (k = 44) uses training labels whose base rate is never gated; gate 4b checks validation only (`run.py:529-533`). | Code read | Note the scope in brief §4, or add k = b+20 to gate 2. |
| F9 | Low (observed) | Process list, PID 23404 | `C:\MarbleGp\…\python.exe -I -B drive.py --phase controls --shuffle-k 8,12,16,20`, started from a bash in `council\scratch-CJ4` (another reader's scratch). Not in `harness\`; does not touch real `results\`. It is a controls run before the brief §7 gate. I did not start or stop it. | Process list; bash command text | Lead to confirm and stop it (P3). |

## NOT CHECKED

- A4/B4 figures (0.4994–0.5014, 78.7/7.0/13.7 %, 285-in-131,072) were located in reports, not recomputed.
- Owner quotes and the replies in brief §10. No `.jsonl` transcript opened.
- `chaos_data.py`, `chaos_bayes.py`, most of `chaos_models.py`: only the guards `run.py` calls were read.
- Pass-9 refuter outputs (24 agents) are not on disk; only the six CI reports were checked.
- Brief §7 PowerShell blocks not executed. No controls or ladder run.
- Who started PID 23404 and what is in `scratch-CJ4`.
- Ledger content beyond counts and the gates and controls rows examined.
