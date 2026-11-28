<!-- Recovered verbatim from the session record (hand-back message at transcript line 1905, 2026-11-28T08:00:54.195Z UTC). Reader launched at line 1818 as "Code council CA3: brief vs code constants". Written by the lead session for council CH2 #1 (P9: reports on disk). -->

CA3 cross-file consistency review (BRIEF.md §4, §5, §5a, §6, §7 vs harness). Full report written to C:/Fidelity/experiments/chaos-horizon/council/CA3-consistency.md. Read-only: only ls/wc and file reads; nothing run.

Matches (no finding): n = randrange(2^299) and φ = n/2^300; label bit rule (k+1 vs k+2); split hash and 4/7, 5/7 edges; quotas 2^17/2^15/2^16; gate 2 k = 0..b+10 at ±4 SE; gate 4 at k = b−8, ≥0.99; control band ±3 SE with shuffle at b−8 and beyond at b+20; widths, rates, 4000 steps, batch 256, tanh, 1 hidden layer, Adam; float32 for B/C2, float64 for C1; validation choices; C1 clip and >0.5; exact binomial p; N = 190 and alpha = 1e-4 at b=24; cliff rule; edge share.

Findings (BRIEF line / code file:line):
1. HIGH, BRIEF 160, 173 vs chaos_models.py:19 and run.py:361: A1 bits capped at 22; brief says m ∈ {4..b} (4..24 at b=24). Changes the A1 measured number. Fix: remove cap (about 256 MB, within the 500 MB budget) or amend brief.
2. MEDIUM, BRIEF 133-134, 139, 141 vs run.py:174-181, 192-196, 216: brief says test is read only after controls and halted runs read no test data; code computes gates 2 and 4 on test labels in prepare. Gate 4 needs test labels, so the brief contradicts itself.
3. MEDIUM, BRIEF 175-176 vs run.py:305-310, 386: no `bacc` tag for C1 balanced accuracy; no single-seed tag.
4. MEDIUM, BRIEF 185-188 vs chaos_stats.py:51-55: code always takes max(exact, cluster); brief says exact at b=24. Tiny numeric effect; se_kind tag can be wrong.
5. MEDIUM, BRIEF 183-184 vs run.py:292-293, 343-352: N excludes Bayes but alpha is applied to the Bayes cliff; family is 225, alpha would be about 8.9e-5.
6. MEDIUM, BRIEF 143, 151-152, 183 vs run.py:244-266: brief says 15 control checks; code runs 11 (memoriser once, k = 10, not in brief).
7. MEDIUM, BRIEF 141-153 vs run.py:20, 232, 269-270, 234-236: fixed control settings (A1 22 bits, width 64, rate 3e-3) not in brief; C2 control base trained on real k = 0 labels.
8. MEDIUM, BRIEF 172-173 vs chaos_models.py:168-197, run.py:380, 385: brief says one C1 fit of S steps but validation picks width and rate (12 fits); steps logged as 4000 regardless. Compute understated.
9. MEDIUM, BRIEF 199 vs 170: §7 says 4 threads, §5a says 1; code uses 1 (run.py:212, 283).
10. MEDIUM, BRIEF 192 vs run.py:425-431: no cliff-minus-Bayes-cliff output (only cliff minus b).
11. MEDIUM, BRIEF 176-177 vs run.py:295, 300, 432: no results/config.json; file names differ (metrics_b24.csv, ladder_state_b24.json, cliffs_b24.json).
12-21. LOW: extra CSV columns edge_share and settings (run.py:34-35); fit seconds not logged (run.py:308-310); gate 1 k cap 62 and ladder assertion min(280,44,62), fails for b ≥ 35 (run.py:121, 291); gate 1 seed offsets and gate 1b not in brief (run.py:120, 148, 220, 146-153); mpmath vs float64 fast path, my estimate says counts unchanged (chaos_data.py:42-50); gate 3 is overlap not hash, gate 2 SE is worst-case (run.py:188-190; chaos_stats.py:58-63); halt detail has pass flags, not numbers (run.py:204); ladder stops each learner at its cliff (run.py:355-356, 422); A1 and Bayes tie rules (chaos_models.py:55-58; chaos_bayes.py:35); input scaling 2x−1 and strong_wolfe (chaos_models.py:92, 95, 109).

Not checked: no execution; test_harness.py, probe_*.py, unit_tests.log, results/, vendor/, BRIEF.v1.md and council/ other than this report; torch/mpmath library behaviour; the §5 predictions and gate0 logs; whether results/ match the current code.
