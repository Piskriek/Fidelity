# CK3 cross-file consistency report (council pass 11, Lens Set A)

Reader: CK3. Lens: cross-file consistency of constants, counts, messages, rules and file names between BRIEF.md, the harness code, the tests, the records and council/disposition.md. Code hash checked: fbb253f8175c2911…c080 (recomputed from the five CODE_FILES; equals the unit-test log header and gates/ledger rows). Nothing was run except read-only Python with -I -B (stat helpers only). No writes to harness\ or results\.

## What holds (file:line)

- **N = 236, alpha = 8.47e-5.** run.py:734 gives (6)(b+11) + checks = 210 + 26 = 236; run.py:735 gives min(1e-4, 0.02/N) = 8.4746e-5. BRIEF.md:236-238 says the same, and the one-k value 221 / 9.05e-5 matches too. Recomputed.
- **26 control checks.** run.py:650 counts non-planted rows: 4 shuffle k x 5 learners + 5 beyond + 1 memoriser = 26. BRIEF.md:166 and 236 agree. The one-k value 11 (ledger rows 14/17/19) also agrees.
- **Quotas 2^17 / 2^15 / 2^16.** run.py:404; gates_b24_s20261128.json `data.quotas` and `data.sizes` match; 262,144 draws, 0 shared cells (gates json gate3).
- **k ranges.** Gate 1: run.py:418 gives k_max = min(b+20, 280, 62) = 44, matching BRIEF.md:155 and the gates json (`k_max` 44, 45,000 checked). Gate 2: run.py:509-510 gives 0..34 plus 44; the gates json says `k_range` [0,34], `also_k` [44]. Ladder kmax b+10 = 34 (run.py:509, 728). MAX_LABEL_K = 62 and MAX_BAYES_K = 44 are in chaos_data.py and chaos_bayes.py, matching BRIEF.md §3-§6.
- **Seeds and streams.** Gate 1 +1 (run.py:417), gate 1b +2 and +4 (run.py:447, 451), planted copy +5 (run.py:645), shuffle label and C1-target streams [seed,3,k] and [seed,4,k] (run.py:622-623). BRIEF.md:143-145 and 229 agree.
- **Exit codes.** run.py:16-18 docstring; halt exits 2 (run.py:293); lock exits 3 (run.py:311); pause exits 4 (run.py:1007). BRIEF.md:285-296, 328, 334-335 agree.
- **Run statuses.** running / ok / halted / paused / stopped / crashed / done are all written (run.py:287, 490, 561, 670, 1000, 1004, 1032, 1225, 1232). BRIEF.md:334 lists the same seven.
- **Ledger event names.** Code writes gates, controls, ladder_start, ladder (DONE), halt, crash, pause, stop, killed (run.py:1173), archive (run.py:343), k_set_reused (run.py:1191). Records also hold owner_decision, correction, refusal, diagnostic, which BRIEF.md:230 and §10 name. Ledger has 40 rows, all parse, 21 with logged_afterwards (rows 1-11, 13-20, 26, 27), matching BRIEF.md:230 and disposition/BRIEF "21 rows".
- **CSV columns.** run.py:75-76 is identical to the list in BRIEF.md:230.
- **File names.** data_, gates_, controls_, config_, ladder_state_, metrics_, cliffs_, c1_seed_, c2_<T>_k<k>.pt, b_mlp_<T>_k<k>.pt, run_, lock_, results_ledger.jsonl, commands.log match BRIEF.md:230 and 364-366.
- **Verdict rule.** run.py:676-693: KEEP if margin >= 2, PRUNE if <= 0, else INCONCLUSIVE; censored gives INCONCLUSIVE. Matches BRIEF.md:258-267.
- **Cliff rule.** Two consecutive quiet rungs (run.py:983-993); a learner stops after the confirming rung, so one row past the cliff (run.py:908-909, 931-932). Matches BRIEF.md:248-251.
- **Gate values.** gates_b24_s20261128.json vs BRIEF.md:154-164: max |z| 2.059 / 2.865 / 2.843 (2.06 / 2.87 / 2.84); at k = 44 0.59 / 0.73 / -0.73; gate 1b 1,403 cases and 10 recomputed; gate 4 k = 16, 0.99628 (99.63 %); gate 4b 0.50101, z 0.36. All agree.
- **Cliff thresholds.** I recomputed the exact two-sided binomial at n = 65,536: 504 above half is the first count significant at 8.4746e-5 (p = 8.37e-5); 502 is the first at 9.0498e-5 (p = 8.93e-5). BRIEF.md:252-254 is correct.
- **Shuffle records** (BRIEF.md:177-193, §10). shuffle_sweep_b24_code021be9850fac.json: shares outside band 52.5 / 55 / 37.5 / 0 / 0 / 2 / 0 % at k = 1, 2, 4, 8, 12, 16, 20; above-half 79 % at k = 16, 29.5 % at k = 12; val base rates 50.12 % and 49.79 %; max |z| 3.08 at k = 16. shuffle_null_b24.json: B 59.0 % (7 of 8), C1 52.1 % (4 of 8, SD 8.95, range 42.7-73.3), C2 52.9 % (7 of 8). shuffle_mechanism2_b24.json: 200 of 200 above at 50.10 %, 200 of 200 below at 49.69 %. All agree.
- **Bayes table** (BRIEF.md:123-125) matches gate0/bayes_exact.log b = 24 rows (99.67, 96.50, 89.50, 82.52, 72.13, 59.03, 54.99, 52.28, 51.03, 50.55, 50.28, 50.02, 50.00).
- **Unit tests.** unit_tests.log ends "Ran 55 tests ... OK" with 0 FAIL/ERROR. Class counts in test_harness.py: 6 + 2 + 28 + 4 + 8 + 5 + 2 = 55. The log's first line carries the current code hash.
- **Council counts, passes 8-10.** Pass 8 = 4 readers (CH1-CH4 in council\reports\ and CH1-owner-words, CH2-skill, CH3-operator, CH4-live in council\). Pass 9 = 6 readers (CI1-CI6, both places). Pass 10 = 5 readers (CJ1-CJ5 in reports\; CJ4-live.md and CJ4-attack_summary.jsonl in council\; the attack file has 75 lines, matching "75 attacks"). Raw counts 42 / 42 / 31 sum correctly (disposition.md:222-227, 252-256, 277-280). Kept H/M counts 5 / 7 (5 distinct) / 2 (1 distinct) match their tables.
- **Owner messages.** owner_words_v2.md has 20 "transcript line" headers, matching "all 20 owner messages" (BRIEF.md §0, disposition pass 10).
- **Next-step commands.** Every flag named in run.py next_step text exists in argparse (run.py:1099-1107: --phase, --shuffle-k, --fresh, --max-minutes). The results\archive_* folders the text refers to exist (9 folders).

## Findings

| # | severity | file:line | finding | evidence | fix |
| :--- | :--- | :--- | :--- | :--- | :--- |
| 1 | Low | BRIEF.md:461; council/disposition.md:282 | Run-control test count is wrong. Both say 27. The class has 28 test methods | test_harness.py:257 (class RunControl); awk count of `def test_` in that class = 28; unit_tests.log has 28 `RunControl.` lines; disposition.md:258 says 21 run-control at pass 9 and disposition.md:282 lists 7 new tests, so 21 + 7 = 28 | Change "27 run-control" to 28 at both places, and "54" at BRIEF.md:461 to 55 |
| 2 | Low | council/disposition.md:258 | Pass 9 test arithmetic: 43 tests after pass 8 (disposition.md:231) plus 5 = 48, but the list at lines 258-260 names six new tests | disposition.md:231, 258-260 | Reconcile the new-test list or the count |
| 3 | Low | council/disposition.md:225 | "all 44 earlier reports recovered" but council\reports\ holds 41 files for passes before pass 8 (A1-A5, B1-B4, CA1-CA5 … CG1-CG5) | `ls reports` counts: 41 matching prefixes; 57 files total | Change 44 to 41 (or name the other three) |
| 4 | Low | council/disposition.md:220 | Says reports\CH1…CH3 and "CH4-live.md" are in reports\. CH4-live.md is in council\ only; reports\ has CH4.md | ls council and council\reports | Write "council\CH4-live.md" |
| 5 | Low | council/disposition.md:265; council/disposition.md:238 | Refuter counts (14 for pass 10, 24 for pass 9) cannot be checked. Only council\reports\CJ1-refute-pass10.md exists | ls council\reports | Keep the refuter outputs, or say they were not saved |
| 6 | Low | BRIEF.md:259 | Cites owner_words_v2.md:548 for "Explicit License to Falsify". The heading is at line 549, and the message starts at line 524 (transcript line 2930) | grep -n "Zero-Ego" owner_words_v2.md -> 549; header 524 | Change to :549 (or cite transcript line 2930) |
| 7 | Low | BRIEF.md:357; harness/run.py:39 | Says the `-I -B` check runs "before any other import" (run.py:39 comment too). Stdlib imports at run.py:26-36 come first | run.py:26-36 vs check at run.py:38-42 | Write "before any harness import". Harmless: stdlib imports never write into harness\ |
| 8 | Low | harness/run.py:574, 576, 578, 584 | next_step says "rerun --phase prepare" without two facts: prepare archives controls_ and config_ (run.py:488-489, via DERIVED), so controls must run again; and prepare halts while a ladder exists unless --fresh (guard_ladder, run.py:465-481, called at run.py:485). Only line 581 mentions --fresh | run.py:465-489 | Make each text say "--phase all --shuffle-k <k set>" (and --fresh when a ladder exists) |
| 9 | Low | harness/test_harness.py:93-97 | The unit test pins 499 / 498 at 1e-4, not the brief's 504 at 8.47e-5 and 502 at 9.05e-5 (BRIEF.md:252-254). My recomputation confirms the brief, but no test pins it | test_harness.py:93-97; my check above | Add asserts at alpha = min(1e-4, 0.02/236) and 0.02/221 |

No High or Medium finding survived this lens. The constants, counts, exit codes, statuses, CSV columns, file names, verdict rule, gate values and shuffle records agree across the brief, code, tests and records.

## NOT CHECKED

- Brief §1 (G1-G15 facts), §2 (Codex diff), and §3 proof text (16,000 and 80,000 label checks). Only the Bayes table was compared with gate0 logs.
- The content of the probe_*.py scripts, and the gate0 *.py scripts beyond names.
- The refuter reports (pass 9 and pass 10) and the content of the council reports beyond counts, file names and headers.
- Transcript line numbers in owner_words_v2.md (they refer to the session, which I cannot read).
- dimensional-translator\GATE0.md:138 (file exists; content not read).
- The results\archive_* contents, the scratch-* folders, CJ4-live.md measured numbers, and the probe outputs other than the shuffle records.
- Unit tests and the harness were not re-run. I checked the log, its code-hash header and the recomputed hash only.
- No PowerShell command lines were checked for quoting or exit-code behaviour.
- Processes: none started except read-only Python -I -B checks, each run in the foreground and finished. No process is left running.
