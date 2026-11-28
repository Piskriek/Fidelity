# CH1 owner-words review, code council pass 8 (Lens Set B)

Scope: owner's words taken only from `council\owner_words_pass8.md`. No `.jsonl` transcript opened. Read-only. Times UTC unless marked.

## 1. What holds

- BRIEF.md:340-342 (§10 go-ahead) matches the owner_words block at transcript line 1448 byte for byte.
- BRIEF.md:343-347 (§10 k-set) matches the owner_words block at transcript line 3285. The quoted "Go with" and "Finish CE5's ... and then run the controls and ladder" sentences are accurate; the `[…]` cuts remove only text outside them.
- BRIEF.md:28-32 quotes "ok then change the target?" and "reword the prompt..." accurately. The reading that it is a yes to the chaos target is tagged `[reading]` (BRIEF.md:32-33).
- Owner's ordering: no controls or ladder run under current code `8520831d…`. results_ledger.jsonl has no controls row with that hash. The last controls attempt (ledger line 20, commands.log:22) refused with "nothing changed".
- No default k: run.py:880-922 refuses controls without `--shuffle-k`. run.py:74-82 (`CONTROL1_DEVIATION`) records the k=1 change and that the k set was chosen after seeing outcomes.
- Earlier k=16 controls PASS rows that ran without the owner's word (ledger lines 5, 7, 13-19) are disclosed in the ledger notes, BRIEF.md:369-390 (§11 row 1), and disposition CD1.
- Owner's "proper NaN halt": FloatingPointError is raised at chaos_models.py:117-118, 160-161, 176-177 and caught at run.py:949-952.
- Owner's "data-file archiving" and "k-set data-hash check": run.py:390-391 and run.py:898, 602.
- N and alpha: run.py:625-628 gives 6 x 35 + 26 = 236 and alpha 8.47e-5, matching BRIEF.md §6.

## 2. Findings

| # | Sev | File:line | What the record says | What the owner said (verbatim, cuts marked) | Fix |
| :-- | :-- | :-- | :-- | :-- | :-- |
| 1 | Medium | BRIEF.md:255-257 (§7 Order) | Step (2) "gates and controls" comes before step (3) councils | "get your two clean council passes, and then run the controls and ladder." (line 3285 block) | Reorder §7 to prepare, then councils until two clean passes, then controls, then ladder. |
| 2 | Medium | run.py:923-946 (`main`, `all` path); ledger | Nothing in code or ledger checks for council passes before controls. The order is enforced by the operator only | Same as #1 | Add a `council_pass` ledger row per pass and refuse controls until two clean rows exist, or state in §7 that this is operator-enforced. |
| 3 | Medium | BRIEF.md:351-352 and 357-361 (§10); ledger line 22 | The owner's reasons rest on "Claude's own table shows k=8,12,20 all have 0% clean false alarms". The brief later says those 0% figures are logistic only, and that a k set does not raise catch rate at any single k. Both corrections are written after the decision | "Zero extra false-alarm penalty" and "A subtle data-leak ... can hide at smaller (`k = 8, 12`) or larger (`k = 20`) multi-pair groupings and stay completely invisible at `k = 16`." | Put the two corrections to the owner as one question before controls run. Quote the reply. Keep or change the set on that basis. |
| 4 | Medium | BRIEF.md:242, 362-365, 388; disposition.md:133 | The KEEP/PRUNE rule and "Landauer log" are credited to "owner intuition #08". The k-set idea is credited to "Gemini's intuition package #07" | Not in owner_words_pass8.md. Cannot verify | Add the owner's messages, verbatim and with their paired lead question, to owner_words_pass8.md, or mark them "[unverified: not in record extract]". |
| 5 | Medium | BRIEF.md:340-342 and 343-344 (§10) | The question paired with the 1448 go-ahead is quoted as "Go ahead: build the harness, run checks and controls, then the b = 24 run on C:?". The question paired with 3285 is "Which k set should the shuffle control use?" | The lead message before line 1448 ends "The chaos experiment is ready to build once you say go." and has no such question. The lead message before 3285 is not in the extract | Quote the lead's actual sentence, or mark the pairing `[reading]`. |
| 6 | Medium | run.py:563; BRIEF.md:§10 second bullet ("A halt means look, not leak.") | A halt is pre-labelled as a probable false alarm | No owner words. Pre-judging a halt can hide a real leak | Change to: "a halt is a failed check; look at the rows first, it may be a leak or a false alarm; change nothing until the cause is recorded." Tag any stance `[reading]`. |
| 7 | Low | results_ledger.jsonl:22 | `owner_words`: "thank you claude, love you: [pasted] Go with `8, 12, 16, 20`."; `decided_utc_approx` 09:25Z | Transcript line 3285 is stamped 09:22:42.177Z. The cut marker is "[pasted]", not "[…]" | Use "[…]" and the transcript time. Meaning unchanged. |
| 8 | Low | BRIEF.md:57 (§0, D: row) | "the owner's rule keeps D: free of locks" | The D: rule is in the global CLAUDE.md, not in the owner's chat. The chat said "most of what you need is on d:" (line 364 block). The go-ahead came after the lead said the run stays on C: | Cite CLAUDE.md for the rule. Tag "the run stays on C:" as `[reading]` that the owner accepted it. |
| 9 | Low | results\commands.log:26 | "harnessackfill_ledger.py" and "harnessackfill_ledger2.py" | The scripts are `harness\backfill_ledger*.py` (commands.log:19; disposition) | Append a correction line. The file is append-only. |

## 3. NOT CHECKED

- No `.jsonl` transcript was opened, by rule. Owner words come only from owner_words_pass8.md.
- The first-brief message ("now please use the skill to realise/prove...", "Cipher Reader") is excluded from the extract by design. The BRIEF §0 quotes of it are unverified.
- The lead messages before lines 1448 and 3285 (other than the ones in the extract) and the owner's "i think gemini has the answer" message are not in the extract. Finding #5 is about this gap.
- Owner intuition packages #07 and #08 are not in the extract (finding #4).
- I did not open `results\shuffle_sweep_b24.json` to check the 0/0/2/0% figures. I relied on the brief's citation.
- I did not check chaos_models.py beyond the three `isfinite` raises, and did not check the A1 path for non-finite output.
- I did not run the unit tests, the gates, or any harness code, and did not check numerical claims beyond the lines cited.
- I did not check fresh-reader or council-process claims in disposition.md beyond the owner-word statements.
