# CH2 skill-compliance review (Lens Set B, pass 8)

Frozen code hash checked: 8520831d6ada65641cc7d65ab3e6ae737fe9833697a2e7c8ff21acaba8cb981b (recomputed read-only, UTC 10:00 run, matches gates record, ledger and run record). No process of this experiment is running (Get-Process: four python.exe, none from C:\MarbleGp). Nothing was run except read-only Python (`-I -B -c`, no files written).

## 1. What holds

- **Frozen code and P3/P9 state.** `results\run_b24_s20261128.json` status ok; no `os.remove`, `unlink` or `rmtree` in `harness\run.py` or `chaos_*.py` (grep; the only rmtree is the test's own temp folder, `test_harness.py:269`). Five prepare reruns produced the same data hash 3f66b86d… (ledger 09:10Z to 10:00Z), so the data is reproducible.
- **Bayes table (Check 11, 12).** BRIEF.md:118–120, b = 24 row, matches `gate0\bayes_exact.log` b = 24 block at 2 dp for all 13 values (k−b = −8 … +20). The b = 16 gap "within 0.12 point" holds (0.107 at k−b = −8).
- **Binomial thresholds (Check 12).** BRIEF.md:237–238: recomputed exact two-sided counts above half = 504 at alpha 8.47e-5 and 502 at 9.05e-5 (matches).
- **N and alpha (Check 2, 11).** `run.py:625–628`: N = 6 × 35 + 26 = 236, alpha = 0.02/236 = 8.47e-5; 221 for one k (BRIEF.md:224–238). Control count 26 = 5×4 + 5 + 1 matches `run.py:548`.
- **Shuffle numbers (Check 12).** BRIEF.md:182 (sweep 52.5 / 55 / 37.5 / 0 / 0 / 2 / 0 %, 4 of 200 at k = 16) matches `results\shuffle_sweep_b24.json`. BRIEF.md:177–178 (B 59.0 %, 7/8; C1 52.1 %, 4/8, SD 8.9, range 42.7–73.3; C2 52.9 %, 7/8) matches `shuffle_null_b24.json`. BRIEF.md:174–175 (200/200 at 50.10 % and 49.69 %) matches `shuffle_mechanism2_b24.json`.
- **Gate numbers (Check 11, 12).** BRIEF.md:154–157 vs `gates_b24_s20261128.json`: 2.06/2.87/2.84 (2.059/2.865/2.843), 99.63 %, 50.10 % z 0.36, overlap 0, 1,403 near cases and 10 recomputed, 45,000 label checks. All match.
- **Recounts (Check 1).** Unit tests 39 (unit_tests.log:113–115); RunControl tests 12 (log lines 27–102). Pass 1 raw 47 = 44 + 2 + 1 (disposition.md:8). Pass 7 raw 47 = 12+5+12+13+5; kept H/M 9 = 4+1+4+0+0 (disposition.md:192–200). Ledger rows with logged_afterwards = 21 = 11 + 8 + 2 (matches BRIEF.md:§5a).
- **Arithmetic (Check 2).** BRIEF.md:350–352: 1 − (1 − 0.0027)^26 = 6.8 %, stated as "roughly 7 %": holds.
- **Boundaries (Check 8).** Verdict rule `run.py:570–587` matches BRIEF §6 (d ≥ 2 KEEP, d ≤ 0 PRUNE, else INCONCLUSIVE, censored INCONCLUSIVE). Quiet is `p >= alpha` (`run.py:802`), so significant is `p < alpha`, as stated. Gate 2 and controls use inclusive bands (`run.py:421`, `:445`, `:503`), as stated.
- **Stats formulas (Check 5, 8).** `chaos_stats.py:14–28` (exact two-sided, p = 1 at n/2), `:31–45` (cluster z reduces to the normal case), `:60–67` (se_half guard), `:70–83` (average-rank AUC) are correct on reading. Bayes interval maths `chaos_bayes.py:13–35` is correct on reading and matches the exact sum.
- **Label identity (Check 15).** `chaos_data.py:5` agrees with the Bayes measure; `gate0\check_bit_rule.log` (16,000 labels, 0 mismatches) and A4-math-break.md:8 (80,000) support it.
- **NaN guards on learners (Check 5).** `chaos_models.py:117`, `:160`, `:176` raise on non-finite output; `run.py:285–303` (`visible`) checks dtype, range and x̂ = m / 2^b.
- **Gate 0 claims (Check 12).** G11 27 of 28 (`fractal_tests.log`: Ran 28, failures = 1), G12 depth 2,000 ok / 3,000 raises (`json_depth_probe.log`), G13 (above), and the 46.2 % bit-reading figure (`bayes_ceiling.log`, k = 26 = b + 2: 0.4623) all match.

## 2. Findings

| # | sev | check/law | file:line | finding | evidence | fix |
|---|---|---|---|---|---|---|
| 1 | Medium | P9, Check 12 | `council\` (listing); disposition.md:154, 165–208; BRIEF.md:332–333 | Reader reports for passes 3–7 are not on disk: only CC1, CD1, CD2 exist. CC2–5, CD3–4, CE1–5, CF1–4, CG1–5 (20 reports) survive only as summary rows. Kept counts for passes 5–7 cannot be re-checked at file:line, and the convergence claim rests on them. | `ls council\`; BRIEF admits "messages only" | Write each returned report into `council\` (from the messages) or label those counts "reported, not on disk" before pass 8 is counted as clean. |
| 2 | Low | Check 11, 15 | BRIEF.md:123–125 (cites B4-break-v2.md:11) | The cliff spread was simulated with p < 1e-4 (499 counts), not the ladder's alpha 8.47e-5 (504). The shares 78.7 + 7.0 + 13.7 = 99.4 %; the other 0.6 % is not reported. The ±1 claim is probably unchanged. | B4-break-v2.md:11 | Rerun at alpha 8.47e-5 or state the difference; list the remaining 0.6 %. |
| 3 | Low | Check 12 | BRIEF.md:167 ("one of 50 logistic shuffles sat at z = 3.08") | `shuffle_null2_b24.json` records only max |z| = 3.08 and share above half 0.82. The count "one of 50" is not on disk. The max being outside the band is supported. | results\shuffle_null2_b24.json, A2_logistic | Say "max z 3.08, outside the band" or save per-shuffle values. |
| 4 | Low | Check 12 | BRIEF.md:232; BRIEF.md:187 | The "70 % false alarms" and "5.25 %" (CA5) and "1 of 1 run" figures have no printed output on disk. council\CA5-break.md and scratch-CA5 hold only scripts. | Grep of council\ and scratch-CA5 | Save the output, or mark those figures UNSUPPORTED. |
| 5 | Low | Check 15 | BRIEF.md:39–40 ("proven here ... an exact sum over every possible input"); gate0\bayes_exact.py:7 | The ceiling is a float64 sum ("float64 throughout", bayes_exact.py:7). It is cross-checked against 200-bit at 40 cells (test_harness.py:154) and by Monte Carlo (bayes_ceiling.log). "Exact" and "proven" overstate it. | bayes_exact.py:7; test_harness.py:154 | "Computed in float64; checked at 40 cells against 200-bit arithmetic." |
| 6 | Low | Check 5 | chaos_stats.py:77–78; run.py:763, 767, 775, 797 | `auc` returns NaN silently when one class is absent, and NaN is written to the CSV without a halt. BRIEF.md:216 says non-finite scores halt. Practically unreachable on 65,536 test rows. | chaos_stats.py:77–78 | Raise FloatingPointError when pos == 0 or neg == 0. |
| 7 | Low | Check 12 | BRIEF.md:68–76 (G1–G8, G14 "Saved? no"); BRIEF.md:82 ("107 s"); BRIEF.md:211 (timings "not saved") | Rows are labelled "measured" with no retained output. G1 (1.5 GB free) underpins the 500 MB budget at BRIEF.md:252. The "107 s" has no record (bayes_exact.log has no timing). | gate0\bayes_exact.log header | Save the outputs or mark those rows UNSUPPORTED. |
| 8 | Low | Check 12 | harness\unit_tests.log:1 | The test log carries no code hash. Mtimes show run.py was written at 09:59:46.3Z, before the test run at 09:59:48Z, so the tests ran on the current code, but the log does not show it. | PowerShell LastWriteTimeUtc | Print the code hash in the test header. |
| 9 | Low | Check 1 | disposition.md:67 | "Raw 67 findings (CA1 15, CA2 9, CA3 21, CA4 15, CA5 7 plus 4 passes)". The parts already sum to 67; "plus 4 passes" is unexplained. | arithmetic | Delete the phrase. |
| 10 | Low | Check 8, 15 | BRIEF.md:243–246 (KEEP at 2 rungs) | A 2-rung margin between two cliffs, each quoted at ±1, is at the edge of noise, and the candidate and baseline share a test set. The verdict is tagged "single seed", which helps. | BRIEF.md:123–125 | State the expected noise of a difference, or require 3 rungs. |
| 11 | Low | P8 | BRIEF.md (whole, ~45 KB) | About 40 council IDs (CA5, CB1, CE3 …) and tags must be decoded by the owner, whose first language is not English (memory rule). | BRIEF.md:§9–§11 | Add a one-line key for the ID scheme near the top. |

## 3. NOT CHECKED

- Owner quotes (P1): BRIEF §0, §10 and the owner_decision ledger row were compared for internal consistency only. The transcript was not opened (rule), so the word-for-word match is unverified.
- Not run: `run.py`, `test_harness.py` (forbidden). No gate, control or ladder rerun. No numeric reproduction of B4, A4, CA5 beyond the cited numbers.
- `council\scratch-CE5`, `scratch-CF4`, `scratch-CG5` live-test outputs, `owner_words_pass8.md`, and the Codex branch (BRIEF §2, reported only) were not read.
- A2's "1,288 shared samples" (BRIEF §0 table) and the 80,000-label run's raw output in `scratch-A4` were not opened.
- fidelity_fractal.py line references (G9, G10) are on GitHub main, not on disk. Not checked.
- D: was not touched. Process check listed python.exe only; attribution of the four processes to the living-room loop was not checked.
