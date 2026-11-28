<!-- Recovered verbatim from the session record (hand-back message at transcript line 3531, 2026-11-28T09:31:04.671Z UTC). Reader launched at line 3468 as "Code council CF1: goalposts and owner words, pass 6". Written by the lead session for council CH2 #1 (P9: reports on disk). -->

Lens: goalposts and owner words. Read-only. Read BRIEF.md, council\disposition.md, harness\run.py, results_ledger.jsonl (21 rows), determinism_probe.log, determinism_probe2.log, shuffle_sweep_b24.json. Did not run run.py, git, or network.

**No High defect found.** Checked and matching:
- The three owner quotes in BRIEF §10 (lines 318-337) match the words you gave me, character by character, including the double space in "with love  :". The go-ahead and gemini quotes are paired with their questions.
- Sweep figures match the JSON: k=1 52.5%, k=2 55%, k=4 37.5%, k=8 0%, k=12 0%, k=16 2% (max |z| 3.08), k=20 0%.
- N=236 and alpha 8.47e-5 for four k values are arithmetically right.
- run.py has no shuffle-k default (lines 864-866).
- "19 logged_afterwards rows" is correct (rows 1-11, 13-20).
- The 09:33 SAST halt, the 08:09/08:35 UTC deletions and the crash are disclosed in the ledger and in BRIEF §7.

Not checked: BRIEF §0 quotes (not in the text you gave me); chaos_models/stats/data/bayes .py; gate, control and metrics files; cross_process_probe.log; shuffle_null and mechanism logs; probe scripts; archive folders; commands.log.

| # | severity | file:line | finding | fix |
|---|---|---|---|---|
| 1 | Medium | BRIEF.md:321-324 | The k-set quote drops the owner's sequencing instruction (fold in pass-5 fixes, two clean passes, then controls and ladder). The question it answers ("Which k set should the shuffle control use?") is not recorded. Quotes have no [...] cuts. | Quote the full message with cuts marked, and pair it with its question. |
| 2 | Medium | results_ledger.jsonl (no row) | No ledger row records the owner's k-set decision. NO_GOALPOST (run.py:56-57) says any k change needs the owner's word and goes in the ledger. | Append an owner-decision row with the quoted words. |
| 3 | Medium | BRIEF.md:330-332 vs 324-325 | The 4-k option gives logistic's false-halt rate only and does not say the other four learners were never swept. The caveat is written after the decision block. With a 3-SE band, 26 clean checks give roughly a 7% chance of one halt if independent [inference, normal tail]. | State the unswept learners and the rough exposure in the options. Confirm the owner saw it, or sweep them before the ladder. |
| 4 | Medium | BRIEF.md:208, 344; determinism_probe.log:2 | "Unseeded weights, not threads" is asserted. probe1's 1-thread line shows zero difference between two trainings in one process, which unseeded init cannot produce. The probe script is not read, so the cause is unverified. probe2 supports only same-process 4 vs 1 thread and cross-process at 1 thread (determinism_probe2.log:2-5). | Cite probe2 as the evidence. Drop the causal claim for probe1 unless its script is seeded. |
| 5 | Medium | BRIEF.md:341-357 | The §11 "complete list" omits the numpy-bool crash (ledger row 15) and the chaos_stats.se_half fix (disposition CB4). The brief never mentions the crash. | Add the crash and fix as a row. |
| 6 | Medium | run.py:875-876, 460-461 | Controls can be rerun with a different k set without --fresh when no ladder exists. The prior controls record is archived. The ledger row records only the new k set, with no owner word. | Require a logged owner flag to change the k set after a passing controls record. |
| 7 | Low | run.py:449, 562 | Both cite determinism_probe.log (unseeded, superseded) for 1-thread repeatability. | Cite determinism_probe2.log. |
| 8 | Low | run.py:58-59 | Comment still says the k set is "an open owner decision" and mentions b-8. Stale. | Update the comment. |
| 9 | Low | run.py:852-855 | `--phase all` with no k silently reuses the stored k set. By design, but it is a default acting on an owner decision. | Log each reuse in the ledger. |
| 10 | Low | results_ledger.jsonl | probe2, the corrected repeatability evidence, has no ledger row. probe1 has row 6. | Add a diagnostic row. |

Open item: run.py:890 catches FloatingPointError, so the NaN halt in pass 5 depends on chaos_models.py raising it. I did not read that file.
