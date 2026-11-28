# CI3 cross-file consistency, pass 9 (Set A), chaos-horizon

Reader: CI3. Scope: BRIEF.md against harness code, unit tests, results records, ledger, council disposition and reports. Times UTC. Code hash recomputed read-only at 10:38:40Z: `1bd6693cb21147dafe28c008c84d0e587496dada411c927962f895bc8152a894`, equal to the gates record, run record, ledger row (10:29:24Z) and unit_tests.log line 1. No file under harness\ or results\ was written. No process was started that outlived its command.

## 1. What holds

- **N and alpha.** N = 6×(b+11) + 26 = 236 (run.py:707). alpha = min(1e-4, 0.02/N) = 8.4746e-5 (run.py:708), shown as 8.47e-5 in BRIEF.md:233 and 427. One shuffle k gives N = 221, alpha 9.05e-5 (BRIEF.md:232).
- **26 checks.** Four shuffle k × 5 learners + 5 beyond + 1 memoriser = 26. Planted rows are excluded (run.py:582-615). The print line "controls: ALL PASS (%d checks ...)" is at run.py:636, matching BRIEF.md:279.
- **Binomial thresholds** (recomputed exactly at n = 65,536): first significant count above half is 504 at 8.4746e-5, 502 at 9.05e-5, 499 at 1e-4. Matches BRIEF.md:248 and test_harness.py:93-96.
- **k ranges.** Gate 1 k_max = min(b+20, 280, 62) = 44 (run.py:384; gates JSON `k_max` 44). Gate 2 and cliffs k_max = b+10 = 34 (run.py:475). Gate 4 at k = b−8 = 16 (run.py:501; gates JSON `k` 16). Gate 4b and beyond at b+20 = 44 (run.py:505, 582, 609). Shuffle k accepted in 1..b+10 (run.py:993). "censored above 34" at run.py:936 (BRIEF.md:245).
- **Seeds.** Offsets +1 (run.py:383), +2 and +4 (run.py:413, 417), +5 for the 5% copy (run.py:610). Shuffle streams `[seed,3,k]` and `[seed,4,k]` (run.py:587-588). Default seed 20261128 (run.py:5).
- **Splits and sampling.** N_BITS = 299 and `random.Random(seed)` (chaos_data.py:21, 101). Edges 4/7 and 5/7 (chaos_data.py:26). Quotas 131072 / 32768 / 65536 in the gates record and in BRIEF.md:143-144. 262,144 draws; cell overlap 0 (gates JSON gate3).
- **Gate values** (gates_b24_s20261128.json against BRIEF.md:153-162): gate 1 1000 samples, 45,000 checked, 0 mismatches; gate 1b 2000 samples, 400,000 scan, 1,403 cases, 10 recomputed, 0 mismatches; gate 2 max |z| 2.059 / 2.865 / 2.843 (BRIEF "2.06 / 2.87 / 2.84"); gate 4 0.99628; gate 4b 0.501007, z 0.36. Code constants match: near_factor 100 (run.py:409), MP_PREC 400 (chaos_data.py:25).
- **Tests.** 43 `def test_` methods (test_harness.py), unit_tests.log "Ran 43 tests ... OK", RunControl class has 16 (test_harness.py:256 onward).
- **Exit codes and statuses.** Exit 2, 3, 4 at run.py:65, 168, 264, 282, 934; statuses running/ok/done/halted/paused/stopped/crashed at run.py:253, 258, 957, 931, 1105, 1112.
- **CSV columns.** run.py:70-71 is identical, in order, to BRIEF.md:225.
- **Models.** WIDTHS (16,32,64,128), RATES (1e-3,3e-3,1e-2), STEPS 4000, BATCH 256, default 64 / 3e-3 (chaos_models.py:15-19). L-BFGS max_iter 200 (chaos_models.py:102). B and C1 candidate counts 12; C2 12 at k=0 then 3 (chaos_models.py:185-197; run.py:896). A1 bits 4..b (run.py:864). Memoriser k 10 (run.py:605).
- **Verdict rule** KEEP d≥2, PRUNE d≤0, else INCONCLUSIVE; censored gives INCONCLUSIVE (run.py:641-658) matches BRIEF.md:252-260. Cliff logic (run.py:910-920) matches "second quiet rung" (BRIEF.md:246).
- **Ledger.** 34 rows, 21 with `logged_afterwards` (11 + 8 + 2, disposition.md:136, 156, 198), none with code_sha256. Event names run.py writes: gates, controls, halt, archive, crash, ladder_start, pause, ladder DONE, killed, k_set_reused, stop. All match BRIEF except the "kill" wording (see F4).
- **Pass-8 table.** Raw 9 / 11 / 14 / 8 (sum 42) equals CH1 (9 rows), CH2 (11), CH3 (14 F-rows), CH4-live (8). Kept H/M 2 / 1 / 0 / 2 (sum 5). CH1's six Mediums are dispositioned as 2 kept, 3 downgraded, 1 refuted. CH3's five Mediums (F1, F5, F6, F7, F9) are the downgraded set. CH4's two Highs are kept.
- **Other pass totals recomputed from report rows:** pass 1 47 (A1 15, A2 11, A3 6, A4 6, A5 9); pass 2 65 (12, 19, 24, 10); code pass 1 67 (15, 9, 21, 15, 7); pass 2 code 14/10/16/6; pass 3 15/8/17/11/4; pass 4 9/13/13/5; pass 5 11/9/14/10/6; pass 6 10/11/10/3; pass 7 47 with 9 kept H/M (4/1/4/0/0). All match disposition.md.
- **Bayes table** (BRIEF.md:122-124) equals the b=24 section of gate0\bayes_exact.log at all 13 offsets, to the stated rounding. b=16 agrees within 0.12 point (BRIEF.md:126).
- **Records against brief text.** shuffle_sweep_b24.json (200 shuffles per k) gives outside-band shares 0.525, 0.55, 0.375, 0, 0, 0.02, 0 (BRIEF.md:188). shuffle_mechanism2 gives 200/200 above at 50.10% and 0/200 at 49.69% (BRIEF.md:179-181). shuffle_null2 max |z| 3.08 over 50 (BRIEF.md:172). shuffle_null gives B 59.0% (7/8), C2 52.9% (7/8), C1 52.1% (4/8, SD 8.9, range 42.7-73.3) (BRIEF.md:182-184).
- **Owner decision and correction.** owner_decision row (09:29:06Z) and correction row (10:27:26Z) agree with BRIEF.md:379-390 and the decided_utc 09:22:42Z.

## 2. Findings

| # | severity | file:line | finding | evidence | fix |
| :--- | :--- | :--- | :--- | :--- | :--- |
| F1 | Low | council/disposition.md:45-53 | The "After the go-ahead" section has two header rows and a stray text block, so the table reads as two broken tables. | Lines 47-48 and 52-53 both carry the "When / What happened" header. | Delete the first header block and keep one header. |
| F2 | Low | council/disposition.md:98 (CB3 row) vs council/CB3-operator.md:35-37 | The disposition names two High findings for CB3. The report has three High rows: 1 prefix glob, 2 `--phase all` reset, 3 council gate not enforced by code or command. Row 3 gets no disposition, although BRIEF.md:273-275 says the lead session keeps that gate. The raw count 16 is correct (3 High, 8 Medium, 5 Low). | CB3-operator.md rows 35-50. | Add a note to the CB3 row: High 3 is held by the lead per BRIEF §7. |
| F3 | Low | council/reports/CB3.md:18 vs BRIEF.md:368-369 | The copy in reports\ is the 18-line hand-back. It says the 16-row table is "in the report file", but that table exists only in council\CB3-operator.md. BRIEF says every reader's report is on disk in reports\<ID>.md. | reports/CB3.md has 18 lines and no table; CB3-operator.md has 16 rows. | Copy the table into reports\CB3.md, or change BRIEF.md:368-369 and reports/CB3.md:18 to point to CB3-operator.md. |
| F4 | Low | BRIEF.md:225 vs harness/run.py:1066 and results_ledger.jsonl | BRIEF:225 lists the ledger event "kill". run.py writes "killed" (BRIEF:297-298 also says "killed"). The ledger also holds refusal (1), diagnostic (8), correction (1) and owner_decision (2) rows that BRIEF:225 omits. run.py never writes those four: its only mentions are comments at run.py:79 and 87. They come from backfill_ledger*.py or hand appends. | `grep -o 'ledger_append("[a-z_]*"'` on run.py gives 11 event names, none of the four. | Change "kill" to "killed" and say the four other events are written by backfill or by hand, with their source. |

No High or Medium finding survived. Every count and constant in BRIEF.md that I could check against code or records agrees.

## 3. NOT CHECKED

- Pass-1 "distinct kept High/Medium after merging duplicates: 14" (disposition.md:8). I did not merge the 47 pass-1 findings by hand.
- Per-reader kept counts for pass 1 (A1-A5), pass 2 (B1-B4) and pass 3 (CC1-CC5), beyond the raw totals. The H/M tally by grep covered passes 4-8 and CA1-CA5 only.
- BRIEF.md:218 timings (18.5 s, 18.3 s, 19.9 s) and the "about 10 minutes" controls estimate (BRIEF.md:277). Neither is in a saved record.
- The brief's owner quotes and the owner_words_pass8.md transcription (owner-words domain, not this lens).
- The Codex branch and the G-numbered gate-0 facts (BRIEF.md §1-2).
- I did not run the harness, its tests, or any probe. The 43-test result is taken from unit_tests.log, not re-run.
- The pass9_diff.txt contents (the diff reader's domain).
- Timestamps in the brief's council sections (for example 07:19:44Z and 09:12:52Z) were not matched to the session transcript, which I did not open.
