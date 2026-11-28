<!-- Recovered verbatim from the session record (hand-back message at transcript line 4557, 2026-11-28T10:11:27.323Z UTC). Reader launched at line 4394 as "Code council CH2: skill compliance, pass 8". Written by the lead session for council CH2 #1 (P9: reports on disk). -->

# CH2 skill-compliance review (Lens Set B, pass 8)

Report also written to C:\Fidelity\experiments\chaos-horizon\council\CH2-skill.md. Frozen code hash 8520831d6ada6564… recomputed read-only: matches the gates record, ledger and run record. No experiment process is running. Only read-only Python was run; nothing was written except the report.

## 1. What holds
- P3/P9: run record status ok; no os.remove/unlink/rmtree in run.py or chaos_*.py (grep); five prepare reruns gave the same data hash 3f66b86d… (ledger 09:10Z to 10:00Z).
- Bayes table BRIEF.md:118–120 matches gate0\bayes_exact.log (b = 24) at 2 dp, all 13 values; b = 16 gap within 0.12 pt.
- BRIEF.md:237–238: recomputed 504 at alpha 8.47e-5 and 502 at 9.05e-5 (matches).
- run.py:625–628: N = 6×35 + 26 = 236, alpha 8.47e-5; 221 for one k. Control count 26 matches run.py:548.
- Shuffle figures BRIEF.md:174–182 match shuffle_sweep_b24.json, shuffle_null_b24.json (8 shuffles: B 59.0 % 7/8; C1 52.1 % 4/8 SD 8.9 range 42.7–73.3; C2 52.9 % 7/8) and shuffle_mechanism2_b24.json (200/200 at 50.10 % and 49.69 %).
- Gate figures BRIEF.md:154–157 match gates_b24_s20261128.json (2.059/2.865/2.843; 99.63 %; 50.10 % z 0.36; overlap 0; 1,403/10; 45,000).
- Recounts: 39 unit tests, 12 RunControl (unit_tests.log); pass 1 raw 47 = 44+2+1; pass 7 raw 47 = 12+5+12+13+5, kept H/M 9 = 4+1+4+0+0 (disposition.md:8, 192–200); 21 logged_afterwards ledger rows = 11+8+2.
- Arithmetic: 1 − (1 − 0.0027)^26 = 6.8 %, "roughly 7 %" (BRIEF.md:350–352).
- Boundaries: verdict rule run.py:570–587 matches BRIEF §6; quiet is p >= alpha (run.py:802); inclusive bands run.py:421, 445, 503.
- Stats formulas chaos_stats.py:14–83 correct on reading; Bayes maths chaos_bayes.py:13–35 correct on reading.
- NaN guards: chaos_models.py:117, 160, 176; run.py:285–303.
- Gate 0: G11 27/28, G12 depth 2000 ok / 3000 raises, G13 16,000/0, 46.2 % at k = b+2 (bayes_ceiling.log 0.4623) all match.

## 2. Findings
| # | sev | check/law | file:line | finding | evidence | fix |
|---|---|---|---|---|---|---|
| 1 | Medium | P9, Check 12 | council\ listing; disposition.md:154, 165–208; BRIEF.md:332–333 | Reader reports for passes 3–7 are not on disk: only CC1, CD1, CD2 exist. 20 reports (CC2–5, CD3–4, CE1–5, CF1–4, CG1–5) survive only as summary rows, so pass 5–7 kept counts cannot be checked at file:line. | ls council\ | Write the returned reports into council\, or label those counts "reported, not on disk", before pass 8 counts as clean. |
| 2 | Low | Check 11, 15 | BRIEF.md:123–125 (B4-break-v2.md:11) | Cliff spread simulated at p < 1e-4 (499), not the ladder's 8.47e-5 (504); shares 78.7+7.0+13.7 = 99.4 %, the 0.6 % remainder unreported. | B4-break-v2.md:11 | Rerun at alpha 8.47e-5 or state the difference. |
| 3 | Low | Check 12 | BRIEF.md:167 | "one of 50 logistic shuffles sat at z = 3.08": the JSON holds only the max (3.08). The count is not on disk. | shuffle_null2_b24.json | Say "max z 3.08, outside the band", or save per-shuffle values. |
| 4 | Low | Check 12 | BRIEF.md:232, 187 | CA5 "70 % false alarms", "5.25 %", "1 of 1 run" have no printed output on disk (scratch-CA5 holds scripts only). | grep council\, scratch-CA5 | Save output or mark UNSUPPORTED. |
| 5 | Low | Check 15 | BRIEF.md:39–40; gate0\bayes_exact.py:7 | Ceiling is a float64 sum, not "exact" or "proven"; checked at 40 cells vs 200-bit (test_harness.py:154). | bayes_exact.py:7 | Say "computed in float64; checked at 40 cells". |
| 6 | Low | Check 5 | chaos_stats.py:77–78; run.py:763, 767, 775, 797 | auc returns NaN silently when one class is absent; BRIEF.md:216 says non-finite halts. Unreachable on 65,536 rows in practice. | chaos_stats.py:77–78 | Raise when pos == 0 or neg == 0. |
| 7 | Low | Check 12 | BRIEF.md:68–76, 82, 211, 252 | "measured" rows with no saved output (G1 1.5 GB underpins the 500 MB budget; G15 "107 s"; timings "not saved"). | bayes_exact.log has no timing | Save outputs or mark UNSUPPORTED. |
| 8 | Low | Check 12 | harness\unit_tests.log:1 | No code hash in the test log. Mtimes: run.py 09:59:46.3Z precedes tests at 09:59:48Z, so tests ran on current code, but the log does not show it. | LastWriteTimeUtc | Print the code hash in the test header. |
| 9 | Low | Check 1 | disposition.md:67 | "CA1 15, CA2 9, CA3 21, CA4 15, CA5 7 plus 4 passes" sums to 67 already; "plus 4 passes" unexplained. | arithmetic | Delete the phrase. |
| 10 | Low | Check 8, 15 | BRIEF.md:242–246 | KEEP at a 2-rung margin is at the edge of two ±1 cliffs' noise; tagged single seed. | BRIEF.md:123–125 | State the noise of a difference, or require 3 rungs. |
| 11 | Low | P8 | BRIEF.md (whole, ~45 KB) | About 40 council IDs and tags for an owner whose first language is not English. | BRIEF.md §9–§11 | Add a one-line key to the ID scheme near the top. |

## 3. NOT CHECKED
- Owner quotes (P1) in BRIEF §0, §10 and the owner_decision row were compared for consistency only; the transcript was not opened (rule).
- run.py and test_harness.py not run; no gate, control or ladder rerun; B4, A4, CA5 numbers checked only where cited.
- scratch-CE5, CF4, CG5 outputs, owner_words_pass8.md, the Codex branch (reported only), A2's "1,288 shared" claim, and the raw 80,000-label output in scratch-A4 were not opened.
- fidelity_fractal.py refs (G9, G10) are on GitHub main, not on disk.
- D: not touched; the four python.exe processes were listed but not attributed.
