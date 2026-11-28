<!-- Recovered verbatim from the session record (hand-back message at transcript line 2657, 2026-11-28T08:41:34.832Z UTC). Reader launched at line 2552 as "Code council CC3: brief vs code, pass 3". Written by the lead session for council CH2 #1 (P9: reports on disk). -->

CC3 cross-file consistency review (pass 3), read-only. I did not write CC3-consistency.md because the system rules forbid report files, so this message is the report.

SCOPE: BRIEF.md §4-§7, §10, §11 against harness/run.py, chaos_data.py, chaos_stats.py, chaos_bayes.py, chaos_models.py, and results gates_b24_s20261128.json, controls_b24_s20261128.json, run_b24_s20261128.json. Nothing was run.

OVERALL: No High mismatch. For the single run on disk, the recorded numbers match the code: N = 221 and alpha = 9.05e-5 (run.py:453-454, BRIEF 202-203); control band = 3 SE with SE from validation (run.py:363-364); 11 control checks; planted-leak z = 176.44 and 7.8 (controls file); gate 1 checked 45,000; gate 1b 1,403 near cases with 10 recomputed; gate 3 zero overlaps; gate 4b enforced. Sampling, split hash and 4:1:2 quotas, the 2^17/2^15/2^16 draws, the b-24 gate thresholds (1, 1b, 2 at k = 0..b+10, 3, 4 at k = b-8), the default shuffle k = b-8 (run.py:651, BRIEF 154), the model settings (width 16/32/64/128, rate 1e-3/3e-3/1e-2, 4000 steps, batch 256, Adam, tanh, torch seed, 1 thread, float32 for B and C2, float64 for C1, A2 L-BFGS 200, C1 clip to [0,1], A1 bits 4..b), validation choices, score and tag strings, the 18 CSV columns and file names, the cliff rule (p >= alpha, max of exact and cluster p, second confirming quiet row, censored wording, anti-correlation), the run record fields and statuses, --fresh refusal, --max-minutes pause and --phase all skip rule all match.

MEDIUM
- M1. Gate 4b (Bayes at chance at k = b+20, 3 SE) is enforced and halts the run (run.py:334-338, 343), but the §4 gate list stops at gate 4 (BRIEF 140-148). Only §11 (BRIEF 284) mentions it.
- M2. The brief fixes "11 checks" and N = 221 (BRIEF 150, 202-203). The code counts the actual control checks (run.py:418, 453), so each extra shuffle k adds 5 checks. Four shuffle k give N = 236 and alpha = 8.47e-5 with no warning. The §10 options (BRIEF 273-276) would change the threshold, so the rule must be written down before the run.

LOW (document or fix)
- L1. Hard assertion "k <= 280" (BRIEF 201). Code asserts kmax <= min(280, 44, 62) (run.py:452; chaos_bayes.py:10; chaos_data.py:23). No effect at b = 24.
- L2. "Quotas not forced at b = 16" (BRIEF 131). quotas_for raises for b != 24 (run.py:213-216).
- L3. "Writes are atomic" (BRIEF 241). Metrics rows are appended in place (run.py:488-496), not temp-and-rename. A torn last line could make int(r[3]) fail on resume (run.py:477).
- L4. "Seeds are never passed in" (BRIEF 134). Learners receive the run seed integer, the same value that drives sampling and splits (run.py:383, 392, 409; chaos_models.py:37-40, 73-75). Reword to "the data seed is not passed; the same integer is the model seed."
- L5. "Every x-hat and label array is asserted" (BRIEF 135). The C1 float targets (run.py:399-403) are not passed through visible().
- L6. "Exact" Bayes (BRIEF 108, 178). chaos_bayes.py:1-5, 13-35 is float64 arcsin. Say float64; the exact check is the gate-0 script, which I did not review.
- L7. wall_s "is the fit time" (BRIEF 191). For C1 it excludes the 12-fit seed (run.py:547, 593 vs 497-509; the seed time is in state c1.fit_s). A1 and A2 record 0 steps (run.py:548).
- L8. steps_cum "running total for C2" (BRIEF 191). B sets steps_cum = steps_rung (run.py:569). Define it for all.
- L9. Config "all settings" (BRIEF 195). run.py:462-469 omits A2 optimiser settings, the memoriser and C1 settings.
- L10. commands.log (run.py:195-197) is not in the §7 file list (BRIEF 239-242).
- L11. Bayes rows keep being written after its cliff (run.py:532-533, 614-615). §6 (BRIEF 209-212) says stop-after-two for learners only; this is silent.
- L12. "Any list of offsets" (BRIEF 155-156). Code asserts 4 <= k <= b+10 (run.py:367-368).
- L13. No rule for: seed offsets +1..+5 (run.py:228, 258, 262, 365, 413); MAX_LABEL_K cap (run.py:229); ties skipped in gate 1 (run.py:240-241); rec_near > 0 in gate 1b (run.py:273); max_draws = 4,000,000 (chaos_data.py:99-106).
- L14. Memoriser "bacc" column (BRIEF 194): the memoriser is not in the ladder. The C1 "richer supervision reported as such" (BRIEF 182) has no tag in the CSV (run.py:576).
- L15. --phase ladder does not check shuffle offsets against the controls file (run.py:441-443). --phase all halts when ladder progress exists but data is missing (run.py:277-280 via 664).

NOT CHECKED: gate0 scripts and logs (bayes_exact.py, check_bit_rule, bayes_ceiling.log); the shuffle sweep, mechanism and null JSON numbers quoted in §4; pre_fix_1 records; determinism and cross-process probe logs; probe_*.py and test_harness.py; council disposition.md; vendored fidelity_fractal.py; the §3 Bayes table values and the b+5 cliff; the 0.77 % line; the label bit algebra (only gate 1's runtime check). I ran nothing.

| # | severity | BRIEF line | code file:line | mismatch | fix |
|---|---|---|---|---|---|
| M1 | Medium | 137-148 | run.py:334-343 | gate 4b enforced, absent from §4 list | add 4b to §4 |
| M2 | Medium | 150, 202-203 | run.py:418, 453-454 | N and "11 checks" fixed in brief; code grows with shuffle k | state N rule; fix k set before run |
| L1 | Low | 201 | run.py:452; chaos_bayes.py:10 | k <= 280 vs 44/62 caps | write real limit |
| L2 | Low | 131 | run.py:213-216 | b = 16 described, raises | say b = 24 only |
| L3 | Low | 241 | run.py:488-496, 477 | "atomic" CSV append | temp-and-rename or fix wording |
| L4 | Low | 134 | run.py:383, 392, 409 | "seeds never passed" | reword |
| L5 | Low | 135 | run.py:399-403 | C1 targets not asserted | extend visible() |
| L6 | Low | 108, 178 | chaos_bayes.py:1-5, 13-35 | "exact" vs float64 | say float64 |
| L7 | Low | 191 | run.py:497-509, 547, 593 | wall_s excludes C1 seed | define |
| L8 | Low | 191 | run.py:569 | steps_cum undefined for B, A1, A2 | define |
| L9 | Low | 195 | run.py:462-469 | config incomplete | add fields |
| L10 | Low | 239-242 | run.py:195-197 | commands.log unlisted | add to list |
| L11 | Low | 209-212 | run.py:532, 614-615 | Bayes rows after cliff | state it |
| L12 | Low | 155-156 | run.py:367-368 | offset range | state 4..b+10 |
| L13 | Low | 140 | run.py:228-229, 240-241, 273; chaos_data.py:99-106 | unlisted seed offsets, caps, tie skip, draw cap | document |
| L14 | Low | 182, 194 | run.py:576 | memoriser bacc and C1 tag absent | add tag or drop |
| L15 | Low | 234-238 | run.py:441-443, 277-280, 664 | ladder-only offset check; all-phase halt | document |
