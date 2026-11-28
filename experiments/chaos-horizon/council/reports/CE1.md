<!-- Recovered verbatim from the session record (hand-back message at transcript line 3231, 2026-11-28T09:19:05.471Z UTC). Reader launched at line 3119 as "Code council CE1: claims, pass 5". Written by the lead session for council CH2 #1 (P9: reports on disk). -->

CE1 claim-strength review (pass 5), read-only. Files: C:\Fidelity\experiments\chaos-horizon\BRIEF.md, harness\run.py, harness\backfill_ledger.py, harness\probe_determinism.py, harness\probe_cross_process.py, results\ (gates, run, ledger, commands.log, shuffle_*.json, probe logs, archive_20261128T091030Z_prepare\, pre_fix_1\), gate0\bayes_exact.log, harness\unit_tests.log. I did not write CE1-claims.md (read-only rule).

HOLDS
- No default k: run.py:829-837 exits 2 without --shuffle-k for controls; the k set is validated (run.py:822, parse_shuffle_ks 797-810) before the lock (run.py:825) and before any file. BRIEF:307-318 consistent.
- Verdict rule: run.py:525-539 matches BRIEF:237-241 (KEEP >=2, PRUNE <=0, else INCONCLUSIVE; censored -> INCONCLUSIVE).
- Ladder size: n_tests = 6*35 + controls (run.py:577); alpha = min(1e-4, 0.02/N) (run.py:580). 221 -> 9.05e-5 and 236 with 26 checks match BRIEF:222, 312-316.
- Stop after second quiet rung: run.py:~667-669 skips learners with a cliff; cliff = first of two quiet rungs (run.py:~745-755). Matches BRIEF:229-231.
- Ledger writes use mode "a" only (run.py:143, backfill_ledger.py:40). Eleven backfilled rows exist (results_ledger.jsonl) and their times match file mtimes (stat: gates 07:30:57.67Z, halted 07:33:35Z, pass-4threads 07:50:41Z, controls 07:56:34Z, shuffle_null 07:42:21Z, mechanism2 08:47:10Z).
- k = 16 figures (BRIEF:163-167): sweep k16 share_above_half 0.79, val base rate 0.5012, outside band 0.02 (4 of 200); k12 base 0.4979, share 0.295; shuffle_null2 A2 k16 max_abs_z 3.0800 over 50 shuffles. All hold.
- Bayes table BRIEF:119 matches gate0\bayes_exact.log for all 13 b=24 columns (e.g. k-b=0 0.721299, +1 0.590323).
- Gate numbers BRIEF:147-155 match gates_b24 (2.059/2.865/2.843; 1,403 cases; 10 mpmath; 99.63%; 50.10%, z 0.36). Planted z 176.44 and 7.80 match the archived controls log.
- Stop on Ctrl-C: run.py:860-863 writes status "stopped". Exit 3 (run.py:206) and exit 4 (run.py:764) hold.
- Shuffle-mechanism figures BRIEF:170-172 match shuffle_mechanism2_b24.json (train base 50.105% and 49.695%, 1.0 and 0.0 shares).

FINDINGS
1. HIGH. BRIEF:5-6 "every outcome, including halts, is in the append-only ledger"; BRIEF:338 "No result can be erased by a command". The ledger holds only 11 backfilled rows (pre_fix_1 and diagnostics) plus the 09:10 gates row. Not in the ledger: (a) the 08:09 and 08:35 gates/controls outputs, erased by the old prepare (commands.log 08:34:17Z and 08:50:38Z "removed 3 files"); (b) the controls PASS from the 08:50:53Z run, k=16, all_pass true, 11 checks, finished 08:52:47Z (archive controls_b24 json). Its command line has no --shuffle-k, so it ran on the old b-8 default ([inference]). Also no ledger row for paused (run.py:764) or Ctrl-C (run.py:860-863). The BRIEF never discloses the erasures.
2. MEDIUM. BRIEF:338 and §7 "nothing is deleted". archive() moves files (run.py:221-233), but data_b24_s20261128.npz is overwritten in place by prepare (run.py:362, then replace) and is not in DERIVED (run.py:50). The rerun at 09:10:30Z has the same data_sha256 (3f66...), so no content changed.
3. MEDIUM. run.py:14 and BRIEF:267 "halted (exit 2, with the reason...)". Exit 2 is also used for refused arguments (run.py:804-808, 835-837) with no run record. Crash and Ctrl-C re-raise (run.py:866-875), so their exit codes are not in the 0/2/3/4 list.
4. MEDIUM. BRIEF:337 and §7 "code hash re-checked before each record". Ladder rows are written (run.py:739) before code_unchanged (run.py:755) in the same rung. Resume drops unfinished-rung rows, so the risk is bounded. Say "before each rung's state write".
5. MEDIUM. BRIEF:166 "because logistic then predicts the training majority and scores the validation base rate" is stated as fact for k=16. The constant-majority mechanism is measured only at k=1 (shuffle_mechanism2_b24.json, constant_majority_acc 0.5015). Label it [inference] at k=16.
6. MEDIUM. BRIEF:207 "the last two separate-process controls runs, after seeded initialisation, gave identical values". No surviving record shows two such runs; only one archived controls file exists (08:52:47Z). Cannot be verified.
7. MEDIUM. BRIEF:207 "with 1 thread they matched" (determinism_probe.log, 0.000e+00). harness\probe_determinism.py and probe_cross_process.py call make_mlp without seed (chaos_models.py:123 default None), so the probe does not exercise the seeded path that BRIEF:207 says the harness uses.
8. LOW. BRIEF:173-175 cites C1 (52.1%, 4 of 8) and C2 (52.9%) from shuffle_null_b24.json, but omits B_mlp from the same file (8 shuffles, mean 0.590, share 0.875). Report all four.
9. LOW. backfill_ledger.py:3 says "finished times or modification times"; the code uses mtime only (lines 12, 27, 33, 38). The values matched finished_utc where checked.
10. LOW. BRIEF:214 and :230-231 "censored above b + 10"; run.py writes f"censored above {kmax}", i.e. "censored above 34" (run.py:~777).
11. LOW. run.py:226 names archive folders to the second; two archives in the same second and phase would overwrite each other (replace_retry).

NOT CHECKED
- Owner quotes in BRIEF §0 and §10 (lines 307-309, 320-322): no chat transcript in my read set. Gemini package #07 not read.
- b=16 Bayes curve ("within 0.12 point"): did not read the b=16 section of gate0\bayes_exact.log.
- BRIEF §3/§6 B4 figures (78.7/7.0/13.7 %), CA5 figures ("1 of 1", "30 of 40"), the "about 9 points" spread, the "0 of 40" copy result, disposition.md counts.
- "502 above half at 9.05e-5": I did not finish an exact binomial sum; a normal approximation (z about 3.92) gives two-sided p near 9e-5, consistent but not checked exactly.
- Internals of chaos_data, chaos_models, chaos_stats; test_harness.py beyond unit_tests.log (31 OK, matches BRIEF:299).
- No runs, no git, no network, no installs.

| # | severity | file:line | claim | finding | fix |
|---|---|---|---|---|---|
| 1 | High | BRIEF.md:5-6, :338; run.py:143 | Every outcome incl. halts is in the append-only ledger; no result erased | 08:09/08:35 gates+controls erased (commands.log 08:34:17Z, 08:50:38Z); 08:50:53Z controls PASS k=16 (archive, all_pass) has no ledger row; pause and Ctrl-C write no ledger row | Disclose erasures and the unlogged PASS; ledger pause/stop rows |
| 2 | Medium | BRIEF.md:338, §7; run.py:50, :362 | Nothing is deleted | data npz overwritten in place, not archived (same sha) | Say so, or archive data npz |
| 3 | Medium | run.py:14; BRIEF.md:267 | Exit 2 = halted, reason in run record | refusals exit 2 with no record; crash/Ctrl-C codes unlisted | Document exit 2 refusals and other codes |
| 4 | Medium | BRIEF.md:337; run.py:739, :755 | Code hash re-checked before each record | ladder rows written before the rung's check | "before each rung's state write" |
| 5 | Medium | BRIEF.md:166 | Logistic predicts training majority, scores base rate | measured at k=1 only | Mark [inference] at k=16 |
| 6 | Medium | BRIEF.md:207 | Two post-seed controls runs gave identical values | no surviving record | Cite or remove |
| 7 | Medium | BRIEF.md:207; probe_determinism.py, probe_cross_process.py; chaos_models.py:123 | Repeatability (1 thread matched) | probes use unseeded make_mlp, not the harness path | Rerun via seeded path or label |
| 8 | Low | BRIEF.md:173-175; shuffle_null_b24.json | C1/C2 over 8 shuffles | B_mlp (0.590) omitted from same file | Report all learners |
| 9 | Low | backfill_ledger.py:3 | times = finished or mtime | mtime only | Fix docstring |
| 10 | Low | BRIEF.md:214, :230-231; run.py censored string | "censored above b + 10" | prints "censored above 34" | Align wording |
| 11 | Low | run.py:226 | archives never overwrite | same-second archives overwrite | Add suffix |
