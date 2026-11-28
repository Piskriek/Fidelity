# CK1 claim-strength review (council pass 11, Set A, lens: claim strength and evidence)

Reader: CK1. Code hash checked: fbb253f8175c2911… (recomputed with the run.py method; equal to gates, run record and unit log). Times: UTC unless marked SAST (UTC+2). Nothing was written to harness\ or results\; no process was started; the only Python runs were foreground, read-only computations (hash, binomial, sweep comparison).

## What holds (file:line)

- **Code hash.** Recomputed from the five harness files: fbb253f8175c291111442134812d00491d36eb543ba3bb649816d88a8be0c080. Equal to `results\gates_b24_s20261128.json` (code_sha256), `results\run_b24_s20261128.json`, `harness\unit_tests.log` line 1 (run 11:45:04Z), and the ledger's gates row (11:46:19Z). The .py mtimes shown by the shell are SAST: run.py 11:42:28Z, test_harness.py 11:42:52Z, chaos_stats.py 11:30:54Z, all before the 11:45 unit run and the 11:46 prepare. So the unit log describes the current files.
- **Gates** (`results\gates_b24_s20261128.json`): all_pass true. Gate 1: 45,000 checked, 0 mismatches. Gate 1b: 2,000 samples, 400,000 scan, 1,403 near-boundary cases, 10 recomputed, 0 mismatches. Gate 2 maxima 2.059 / 2.865 / 2.843 (BRIEF.md:161 says 2.06/2.87/2.84: correct). k=44 z 0.59 / 0.73 / −0.73 (BRIEF.md:161 correct). Gate 3: 0 overlap. Gate 4: 0.99628 at k=16 (BRIEF.md:163 correct). Gate 4b: 0.501007, z 0.36 (BRIEF.md:164 correct).
- **Bayes table** (BRIEF.md:125): all 13 b=24 cells match `gate0\bayes_exact.log` lines k=16…44. b=16 differs by ≤0.12 point (BRIEF.md:127 correct). Oracle 46.2% at k=b+2 matches `gate0\bayes_ceiling.log` (b=24, k=26: 0.4623), BRIEF.md:132.
- **Bit rule and gate-0 facts.** `gate0\check_bit_rule.log`: 16,000 labels, 0 mismatches (G13). `gate0\json_depth_probe.log`: depth 2000 parses, 3000 RecursionError (G12). `gate0\fractal_tests.log`: 28 run, 1 FAIL (G11 27/28).
- **Council figures.** B4.md:13 (78.7 / 7.0 / 13.7 % at b+5 / b+4 / b+6, 20,000 trials) and B4.md:17 (285 ties in 131,072 at k=290). A4.md:14 (uniform-phi baselines 0.4994–0.5014) and A4.md:17 (70.7% at k=1). CA5.md:25 (22,499 / 45,000 mismatches for shifted label; 45,000 inverted). CA5.md:16–22 (a2 30/40 at k=16; beyond 1/1; 1% and 0.5% copies 0/40). CA5.md:45 (naive 0.70 vs clustered 0.0525). A2.md:9 (1,288 test samples share a cell at b=24).
- **Binomial thresholds** (BRIEF.md:252–254), recomputed with exact two-sided binomial at n=65,536: first significant above-half count is 33,272 (504 above) at 8.47e-5 and 33,270 (502 above) at 9.05e-5. Both correct.
- **Alpha and N** (BRIEF.md:236–238): N = 6×35 + 26 = 236 and 210 + 11 = 221; 0.02/236 = 8.47e-5, 0.02/221 = 9.05e-5. Correct.
- **Shuffle sweep** (BRIEF.md:186–193): `results\shuffle_sweep_b24.json` and the `code021be9850fac` rerun are identical at every k (outside-band shares 52.5, 55, 37.5, 0, 0, 2, 0 % at k = 1, 2, 4, 8, 12, 16, 20; above-half 79 % at k=16, 29.5 % at k=12). Correct.
- **Shuffle null** (BRIEF.md:185–186): `results\shuffle_null_b24.json` gives B 59.02 % (7 of 8 above), C1 52.08 % (4 of 8, SD 8.95, range 42.74–73.28), C2 52.86 % (7 of 8). Correct.
- **Mechanism probes**: `results\shuffle_mechanism2_b24.json` 200/200 above at base 50.10 % and 0 above at 49.69 % (BRIEF.md:181–183). `results\shuffle_null2_b24.json` max |z| 3.08 over 50 logistic shuffles (BRIEF.md:174–178). Correct.
- **Determinism** (BRIEF.md:223): `determinism_probe.log` 2.977e-02 at 4 threads, 0 at 1 thread; probe2 and probe3 identical within and across processes. Correct.
- **Controls record, pass 3** (BRIEF.md:204–206): `results\archive_20261128T091030Z_prepare\controls_b24_s20261128.json` contains selftest planted_label z 176.44 and planted_copy5pct z 7.8 (k=44). Values hold; see finding 4 for the pointer and timestamp.
- **Ledger** (BRIEF.md:230): 40 rows, 21 with `logged_afterwards`. Correct. No controls PASS row under the current code. The owner_decision row (line 22) and its correction row (line 32) exist.
- **Append-only and nothing deleted** (BRIEF.md:314–316): backfill_ledger*.py open the ledger only in "a" mode. run.py has no os.remove, unlink or rmtree; it uses os.replace only for moves and atomic writes (run.py:145–149, 246, 494, 846–852). Holds.
- **Learner input guard** (BRIEF.md:147–151): run.py:380–400 checks x̂ = m / 2^b and 0/1 labels; all nine call sites (run.py:614–913) pass `cells`. "By construction" holds.
- **Split rule** (BRIEF.md:143–144): chaos_data.py:26 (4/7, 5/7) and :76 (sha256 of "seed:m"). Correct.
- **Exit codes and messages** (BRIEF.md:294–301, 359–360): halt exit 2 (run.py:293), lock exit 3 (run.py:311), pause exit 4 (run.py:1007); halt() appends NO_GOALPOST (run.py:286–292); controls PASS line format run.py:671 with 26 checks at 4 k (5×4 + 5 + 1).
- **Owner quotes, verbatim** in `council\owner_words_v2.md`: line 20 (§0 "realise/prove" sentence); 38 ("reword the prompt…"); 44 ("ok then change the target?"); 51 ("most of what you need is on d:"); 125 (§10 "yes please do it…"); 470 ("i think gemini has the answer, with love  :", entry at :467 = transcript line 2675); 549 ("Explicit License to Falsify…"); 577 ("thank you claude, love you:"); 580 and 591 ("Go with `8, 12, 16, 20`", "Go with `k = 8, 12, 16, 20`…"). The file holds 20 entries, as stated.
- **Council pass counts** (BRIEF.md:386–409): reader files exist with the stated sets and counts (CA1–5, CB1–4, CC1–5, CD1–4, CE1–5, CF1–4, CG1–5, CH1–4, CI1–6, CJ1–5). disposition.md:238–290 gives pass 9 as 5 distinct (1 High, 4 Medium) and pass 10 as 1 distinct High. Matches §9.
- **Tier labels** checked: §4 "by construction", §6 "[inference]" on the stricter-line cliff shift, §10 "~7 %" (1−(1−0.0027)^26 = 0.070, [inference]), and §3 "computed, not proven" for the Bayes sum are labelled at a tier that the evidence supports.

## Findings

| # | Severity | file:line | Finding | Evidence | Fix |
|---|---|---|---|---|---|
| 1 | Low | BRIEF.md:461 (§11 row) | "27 run-control tests of 54" is stale and conflicts with BRIEF.md §0 (55). | test_harness.py: 55 test methods; RunControl class has 28. unit_tests.log:358 "Ran 55 tests… OK". disposition.md pass-10 section says "55 of 55 (27 run-control)". commands.log 11:41:10Z says a data-hash test was added after the 11:38 run, which should have raised the total, not left it at 55. | Restate as 55 total / 28 run-control with the pass it refers to, and reconcile disposition.md's pass-10 count. |
| 2 | Low | BRIEF.md:357 (§7) | "the `-I -B` check runs before any other import" overclaims. | run.py:28–37 import argparse…datetime before the check at run.py:38; harness, numpy and mpmath imports come after (run.py:50+). The guarded write-path claim still holds. | Say "before any harness or numerical import". |
| 3 | Low | BRIEF.md:259 (§6) | Owner-word citation off by one. | Heading "### A. Explicit License to Falsify" is at owner_words_v2.md:549 (entry starts :524). The quote itself is verbatim. | Change `:548` to `:549`. |
| 4 | Low | BRIEF.md:204–206 (§4) | "The last controls run … gave z = +176 … +7.8" has no pointer, and the ledger row's time does not match its record. | Record is in results\archive_20261128T091030Z_prepare\controls_b24_s20261128.json (finished 08:52:47Z, code b0a3dffd…). Ledger line 19 is stamped 08:50:53Z (backfilled, logged_afterwards), about 2 minutes earlier. | Cite the archive path in §4 and note the row's time is backfilled. |
| 5 | Low | BRIEF.md:42 (§0) | "proven here = the shortcut in §3 (algebra…)" uses "proven" for an identity whose derivation is one sentence in §3 (BRIEF.md:108) and is not written out in any file. | Numeric support: check_bit_rule.log (16,000 labels, 0 mismatches) and A4.md identity check to 1.5e-97. The algebra is standard. | Write the one-line identity derivation in §3, or use "derived and checked". |

## NOT CHECKED

- Session transcripts (.jsonl) were not opened (instruction). So the transcript line numbers (226, 2675, 2930, 3285), the "byte for byte" extraction claim (owner_words_v2.md:3), the owner message timestamps, and the replies at 09:22:55Z and 09:41:06Z are not verified.
- Laptop and environment facts G1–G10, G14, the Codex branch, D: venv contents (G7/G8) and GitHub `main` were not checked.
- Did not run unit tests, run.py, the gates, controls, ladder or any probe. Stats were recomputed only from saved files.
- Timing figures (18.5 / 18.3 / 19.9 s, 107 s, "about 10 minutes") are stated as unsaved and were not checked.
- Only the specific council figures listed above were checked against their reports; the other reader reports, the CJ4 attack counts (75), and pass11_diff.txt were not checked.
- The ladder and late-finish code paths (run.py ~1025–1070), `_passed` (run.py:217), and the "archived pass-3 code" hash b0a3dffd… against a source snapshot were not verified.
- The CA5 "70 %" naive figure is taken from CA5.md:45 as reported; its output was not saved, so it was not reproduced.
