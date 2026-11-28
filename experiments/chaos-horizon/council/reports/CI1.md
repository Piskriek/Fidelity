# CI1 claim-strength review (code pass 9, Lens Set A)

Reader CI1, lens: claim strength and evidence. Read BRIEF.md (all sections, focus §3–§7, §9–§11), harness code (run.py, chaos_stats.py, chaos_bayes.py, chaos_data.py, chaos_models.py), test_harness.py, unit_tests.log, results\ (gates, run record, ledger, commands.log, probe logs and JSON), gate0\, council\reports\ and council\CH4-live.md. Nothing in harness\ or results\ was written. No controls, ladder or prepare run. No process started except short inline `python -I -B` checks, each finished before the next call.

## What holds

- Code hash `1bd6693c…` recomputed from the five CODE_FILES (run.py:36-49, :114-132) equals BRIEF header §11, `run_b24_s20261128.json`, `gates_b24_s20261128.json` and the ledger gates PASS row at 10:29:24Z. No file in harness\ is newer than 10:23Z.
- "No controls or ladder has run": no `controls_b24_s20261128.json` in results\; no ledger controls PASS with code 1bd6 (5 PASS rows, none sealed).
- Tests: 43 run, OK (unit_tests.log tail); 16 RunControl tests (test_harness.py:256-571, matches §11). Pass-8 tests named in §11 appear with `... ok`: edited k set (log l.43), edited alpha (l.57), killed/late finish (l.101), torn state (l.173).
- Sealed controls: controls_sealed (run.py:192-198), ladder refusal (:673), `--phase all` refusal (:1030), seal written (:633-634). Frozen block (:704-745) recomputes N = 6×35 + 26 = 236 and alpha = 0.02/236 = 8.47e-5; one shuffle k gives N = 221, 9.05e-5. Both match §6.
- Killed row (run.py:1062-1072) and late-finish DONE row (:961-975) match §7. Torn-record halt is exit 2 (run.py:257-264), shown in unit log (l.39-40, l.167).
- Binomial line: recomputed exact two-sided p, deviation 504 at 8.47e-5 and 502 at 9.05e-5 (§4, §6) match.
- Gate values (gates json): gate1 1,000 samples, 45,000 checks, 0 mismatches; gate1b 1,403 near cases, 10 recomputed; max |z| 2.059 / 2.865 / 2.843; gate 4 0.9963; gate 4b 0.5010, z 0.36, band 0.0085.
- §3 Bayes table at b = 24 matches gate0\bayes_exact.log to 0.01 pt in every column. b = 16 differs by at most 0.12 pt, and by at most 0.01 pt for k−b ≥ +1.
- §4/§10 shuffle figures match results\shuffle_sweep_b24.json (52.5, 55, 37.5, 0, 0, 2, 0 %; val base 50.12 % at k = 16, 49.79 % at k = 12) and shuffle_null_b24.json (B 59.0 % 7/8; C1 52.1 % 4/8, SD 8.95, range 42.7–73.3 %; C2 52.9 % 7/8). shuffle_mechanism2 (200/200 both ways at 50.10 % and 49.69 %) matches. Halted-run values (61.0 / 68.6 / 69.7 %) match the ledger.
- Determinism (§5a): probe logs match (0.0298 with 4 threads, probe 1; 0 within and identical across processes, probes 2–3; cross-process range 50.08–50.41 % in cross_process_probe.log).
- Council figures: CA5 22,499/45,000 and 0 of 40 for 1 % copies match council\reports\CA5.md. B4 78.7 / 7.0 / 13.7 % matches B4 Q4. A4's 80,000 labels match.
- G11: fractal_tests.log has 28 tests, 1 FAIL, the deep-nesting subtest. G12: depth 2,000 parses, 3,000 raises (json_depth_probe.log).
- Ledger: 34 rows, 21 `logged_afterwards`, all without code hash (§7). Seal string `22b43e84` is in seed.sealed.json.
- §10 "roughly 7 %" clean-halt chance: 1 − (1 − 0.0027)^26 = 6.8 %, labelled [inference]. Holds.

## Findings

| # | Severity | file:line | Finding | Evidence | Fix |
| :-- | :-- | :-- | :-- | :-- | :-- |
| 1 | Medium | BRIEF.md:185-188 | The sweep is called "at the final settings". Nothing records that. The sweep has no code hash, and its ledger row is 08:25:19Z. Seeded init (determinism_probe2) came at 09:19Z, and code hash 1bd6 only from 10:22Z. The k = 16 "2 %" figure feeds the owner's k choice (§10). Logistic is probably unaffected because L-BFGS is deterministic (determinism_probe3) `[inference]`. | shuffle_sweep_b24.json (no hash); results_ledger.jsonl 08:25:19Z row; determinism_probe2.log header 09:19:49Z | Relabel as "earlier code, no hash recorded", or rerun the logistic sweep at 1bd6 (about 2 min, 17 s per k) before the controls and cite that file |
| 2 | Low | BRIEF.md:176-177 | "k = 8 and k = 12 had no shuffle outside the band" is stated as general. Only logistic was swept. B, C1, C2 and A1 were not run at 8 or 12. §10 corrects this, but the §4 sentence does not. | shuffle_sweep_b24.json rows k=8, 12 (200 logistic shuffles each); §10 text | Say "logistic: 0 of 200 at k = 8 and 12; other learners not run" |
| 3 | Low | BRIEF.md:368-369 | "Every reader's report is on disk in council\reports\<ID>.md" is not true for CH4. Its report is council\CH4-live.md, and reports\ has no CH4.md. | council\reports listing (CH1–CH3 only); disposition.md:218 names CH4-live.md | Copy to reports\CH4.md, or amend the sentence |
| 4 | Low | BRIEF.md:302-308, :418 | "Nothing is deleted" and "no result can be erased" hold for result records. Prepare and controls archive before rewriting (run.py:454, :559). But write_json overwrites in place (run.py:147-153), so ladder_state is replaced each rung and the run record is rewritten by run_state (:240-250). Only a copy of the run record is archived, and only in archive(). | run.py:147-153, :240-250, :297-312 | Say "result records" and name the state files that are overwritten |
| 5 | Low | BRIEF.md §5a (determinism row) | "I first blamed threads, wrongly" rests on probe 2, which is seeded. Probe 1 (unseeded) gave 0.000e+00 at 1 thread, and the brief does not explain that. The inference is labelled, so this is hardening only. | determinism_probe.log; probe_determinism.py; make_mlp (chaos_models.py:123-128) | One sentence on why the 1-thread probe-1 pair matched |

## NOT CHECKED

- B4 and A4 simulations were compared with their reports only; not re-run.
- Laptop and GitHub facts (G1–G10), the fidelity_fractal.py line references, and the Codex diff claims.
- disposition.md pass counts, the pass-8 "two Highs" wording, and the owner quotes (other lenses).
- pass9_diff.txt content; the 4-thread and 22-bit settings of shuffle_null2 (JSON does not record them).
- Wall-time and peak_mb claims; the "two passing runs lost files" claim only checked against commands.log and the ledger.
- Whether a failed gate writes a halt row (no failed gate in the ledger); D: locks; any live test.
