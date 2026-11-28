# CA3 cross-file consistency review (BRIEF.md §4, §5, §5a, §6, §7 vs harness)

Read-only. Read BRIEF.md and harness `chaos_data.py`, `chaos_stats.py`, `chaos_bayes.py`, `chaos_models.py`, `run.py`. No run, no install, no network. Bash used only for `ls` and `wc`.

**Matches (no finding):** n = randrange(2^299), φ = n/2^300 (chaos_data.py:19-20, :30); label bits k+1 vs k+2 (chaos_data.py:58-71, index arithmetic checked); split hash and 4/7, 5/7 edges (chaos_data.py:25, :74-76); quotas 2^17/2^15/2^16 (run.py:105-106); gate 2 k = 0..b+10, ±4 SE (run.py:172-183); gate 4 at k = b−8, ≥ 0.99 (run.py:192-196); control band ±3 SE, shuffle at b−8 and beyond at b+20 (run.py:218-219, :244); widths, rates, 4000 steps, batch 256, tanh, one hidden layer, Adam, manual seed (chaos_models.py:15-18, :115-130); float32 for B/C2, float64 for C1 (chaos_models.py:174, run.py:262); validation choices (A1 per k, B per k, C2 width at k=0 then rate, C1 once; chaos_models.py:168-197); C1 clip and > 0.5 (chaos_models.py:150-161); exact binomial p (chaos_stats.py:9-28); N = 190 and alpha = 1e-4 at b=24 (run.py:292-293); cliff and anti-correlation (run.py:405-415); edge share (run.py:306).

## Findings (BRIEF line numbers are the file's own)

| # | severity | BRIEF line | code file:line | mismatch | fix |
| :--- | :--- | :--- | :--- | :--- | :--- |
| 1 | High | 160, 173 | chaos_models.py:19; run.py:361 | A1 bits capped at 22. Brief says m ∈ {4..b} = 4..24 at b=24. Changes the A1 measured number. | Remove cap (2^24 counters x2 ≈ 256 MB, inside 500 MB budget), or amend brief and label it. |
| 2 | Medium | 133-134, 139, 141 | run.py:174-181, :192-196, :216 | Brief says halted runs read no test data and test is read after controls. Code computes gate 2 and gate 4 on test labels in prepare, and controls load test arrays. Gate 4 needs test labels, so the brief contradicts itself. | Move test-based gates after controls, or name the exception in brief. |
| 3 | Medium | 175-176 | run.py:305-310, :386 | C1 balanced accuracy has no `bacc` tag. Every row is tagged "measured-heldout"; no "single-seed" tag. | Tag rows "measured-heldout, single-seed" and mark bacc rows. |
| 4 | Medium | 185-188 | chaos_stats.py:51-55 | Brief: exact p at b=24, cluster only where cells hold several samples. Code always takes max(exact, cluster); se_kind follows the larger. Numerically tiny at b=24, but the tag can read "cluster". | Use exact at b=24, or amend brief to say max. |
| 5 | Medium | 183-184 | run.py:292-293, :343-352 | N = 190 excludes Bayes, yet alpha is applied to the Bayes cliff (35 more tests). Full family is 225; alpha would be ≈ 8.9e-5, not 1e-4. | Count Bayes in N, or state the Bayes cliff is descriptive. |
| 6 | Medium | 143, 151-152, 183 | run.py:244-266 | Brief says 15 control checks (3 x 5). Code runs 11: shuffle x5, beyond x5, memoriser x1. Brief gives no memoriser k; code uses k = 10 (run.py:264). Changes the "4 %" false-halt estimate. | Amend brief to 11 checks and k = 10, or run memoriser per learner. |
| 7 | Medium | 141-153 | run.py:20, :232, :269-270, :234-236 | Brief names no fixed control settings. Code: A1 22 bits, MLP width 64, rate 3e-3, 4000 steps; C2 control warm-starts from a model trained on real k = 0 labels. | Add these settings to brief §4. |
| 8 | Medium | 172-173 | chaos_models.py:168-197; run.py:380, :385 | Brief: C1 seed is "one fit of S steps" but width and rate are chosen once by validation. Code trains 12 fits for C1 and 12 per rung for B and C2, yet logs steps_rung = steps_cum = 4000. Compute is understated. | Define steps per fit or total; log total fits. |
| 9 | Medium | 199 vs 170 | run.py:212, :283 | §7 says 4 threads; §5a says 1. Code uses 1 (follows §5a). | Change brief line 199 to 1 thread. |
| 10 | Medium | 192 | run.py:425-431 | Brief asks cliff minus Bayes cliff. Code outputs cliff minus b (run.py:427) only. | Add cliff minus Bayes cliff to cliffs output. |
| 11 | Medium | 176-177 | run.py:295, :300, :432 | No `results/config.json` written. Names differ: metrics.csv vs metrics_b24.csv, ckpt_k.json vs ladder_state_b24.json, cliffs.json vs cliffs_b24.json. | Write config.json with seed and settings; align names. |
| 12 | Low | 177 | run.py:34-35, :343 | Extra CSV columns edge_share and settings; Bayes rows in the same CSV. | Amend brief column list. |
| 13 | Low | 172 | run.py:308-310 | "Fit seconds for all" not written; only wall_s (includes selection; C1 excludes its seed fit). | Add fit_seconds column. |
| 14 | Low | 136, 181 | run.py:121, :291; chaos_bayes.py:10 | Gate 1 k silently capped at 62; ladder assertion is min(280, 44, 62), not 280. Fails for b ≥ 35. No effect at b=24. | Note limits in brief §6. |
| 15 | Low | 135-138 | run.py:120, :148, :220, :146-153, :201 | Seed offsets (+1, +2, +3) not in brief. Gate 1b is in all_pass but not in the brief's four gates. | Add 1b and offsets to brief §4. |
| 16 | Low | 124 | chaos_data.py:42-50 | Brief: x in mpmath at 400 bits. Code: float64, mpmath only near rounding boundaries (guard max(1e-6, 2^b·1e-12)). My estimate: float64 error ≈ 1e-8 scaled vs guard ≈ 1.7e-5 at b=24, so counts unchanged; gate 1b checks it. | Reword brief line 124. |
| 17 | Low | 137-138 | run.py:188-190; chaos_stats.py:58-63 | Gate 3 is a set-overlap check, not a hash check. Gate 2 SE is worst-case (perfect sharing), not "cell-clustered" as worded. Same at b=24. | Reword brief. |
| 18 | Low | 133-134 | run.py:204 | Halt detail holds pass flags only, not the numbers the brief asks for. | Put gate numbers in detail. |
| 19 | Low | 181 | run.py:355-356, :422 | Each learner stops at its cliff; loop ends early. Brief says climb 0..b+10 per model. No effect on alpha. | Amend brief §6 wording. |
| 20 | Low | 160, 175 | chaos_models.py:55-58, :74; chaos_bayes.py:35 | Tie rules not in brief: A1 ties to seeded coin; Bayes ties predict 0. | Add to brief. |
| 21 | Low | 166-171 | chaos_models.py:92, :95, :109 | Input scaling 2x−1 and strong_wolfe line search not in brief. | Add to brief §5a. |

**Code with no brief rule:** gate 1b, seed offsets, memoriser k, control settings, tie rules, input scaling (rows 7, 15, 20, 21). **Brief rule with no code:** config.json, bacc/single-seed tags, cliff minus Bayes cliff, fit seconds (rows 10-13). No count mismatch at b=24 for quotas, widths, rates, steps, batch or threads in §5a.

## Not checked
- Did not run or execute the harness; no numerical claim (B4, G15, cliff prediction) was verified.
- Did not read `test_harness.py`, `probe_*.py`, `unit_tests.log`, `results/`, `vendor/`, `BRIEF.v1.md`, `seed-card.json` or `council/` other than this report.
- Did not check torch or mpmath library behaviour (e.g. mpmath.nint tie rule, LBFGS max_iter semantics).
- Did not check the §5 "Early" and "A4" predictions or the gate0 logs.
- Did not check whether the `results/` files match the current code (the harness was edited at 09:54, results at 09:56).
