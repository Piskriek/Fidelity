<!-- Recovered verbatim from the session record (hand-back message at transcript line 4431, 2026-11-28T10:05:25.544Z UTC). Reader launched at line 4393 as "Code council CH1: owner words, pass 8". Written by the lead session for council CH2 #1 (P9: reports on disk). -->

CH1 owner-words review, code council pass 8 (Lens Set B). Full report written to C:\Fidelity\experiments\chaos-horizon\council\CH1-owner-words.md. Owner words were taken only from council\owner_words_pass8.md; no .jsonl opened; read-only.

1. What holds
- BRIEF.md:340-342 (go-ahead) matches the owner_words block at transcript line 1448 byte for byte.
- BRIEF.md:343-347 (k set and ordering) matches the line 3285 block. The "Go with" and "Finish CE5's ... then run the controls and ladder" sentences are accurate; the cuts remove only text outside them.
- BRIEF.md:28-33 quotes "ok then change the target?" accurately, tagged [reading].
- No controls or ladder ran under current code 8520831d: no controls row with that hash in results_ledger.jsonl; the last attempt (ledger line 20, commands.log:22) refused with "nothing changed".
- run.py:880-922 refuses controls without --shuffle-k; run.py:74-82 records the k=1 change.
- Earlier k=16 PASS rows run without the owner's word (ledger lines 5, 7, 13-19) are disclosed (BRIEF.md:369-390, disposition CD1).
- Owner's "proper NaN halt": FloatingPointError raised at chaos_models.py:117-118, 160-161, 176-177, caught at run.py:949-952.
- Data-file archiving and k-set data-hash check: run.py:390-391, 898, 602.
- N = 6x35 + 26 = 236, alpha 8.47e-5 (run.py:625-628) match BRIEF §6.

2. Findings
| # | Sev | file:line | Record says | Owner said (verbatim, cuts marked) | Fix |
|---|---|---|---|---|---|
| 1 | Medium | BRIEF.md:255-257 (§7 Order) | Step (2) gates and controls before (3) councils | "get your two clean council passes, and then run the controls and ladder." (line 3285 block) | Reorder §7: prepare, councils to two clean passes, controls, ladder. |
| 2 | Medium | run.py:923-946 (main, all path); ledger | No code or ledger check for council passes before controls; operator-enforced only | Same as #1 | Add a council_pass ledger row per pass and refuse controls until two clean rows exist, or state in §7 that it is operator-enforced. |
| 3 | Medium | BRIEF.md:351-361 (§10); ledger line 22 | Owner's reasoning: "Claude's own table shows k=8,12,20 all have 0% clean false alarms". Brief later says 0% is logistic only and the set does not raise catch rate at any single k; corrections written after the decision | "Zero extra false-alarm penalty"; "A subtle data-leak ... can hide at smaller (`k = 8, 12`) or larger (`k = 20`) multi-pair groupings and stay completely invisible at `k = 16`." | Put the two corrections to the owner as one question before controls run; keep or change the set on that basis. |
| 4 | Medium | BRIEF.md:242, 362-365, 388; disposition.md:133 | KEEP/PRUNE rule and "Landauer log" credited to "owner intuition #08"; k-set idea to "Gemini's package #07" | Not in owner_words_pass8.md; unverifiable | Add those owner messages verbatim with paired question to the record, or mark "[unverified]". |
| 5 | Medium | BRIEF.md:340-344 (§10) | Paired question for the 1448 go-ahead quoted as "Go ahead: build the harness, run checks and controls, then the b = 24 run on C:?"; 3285 pair "Which k set should the shuffle control use?" | Lead message before 1448 ends "The chaos experiment is ready to build once you say go." with no such question; lead message before 3285 absent | Quote the actual lead sentence, or tag the pairing [reading]. |
| 6 | Medium | run.py:563; BRIEF.md §10 ("A halt means look, not leak.") | Halt pre-labelled as a probable false alarm | No owner words; can hide a real leak | Reword: a halt is a failed check; it may be a leak or a false alarm; change nothing until the cause is recorded. |
| 7 | Low | results_ledger.jsonl:22 | owner_words "thank you claude, love you: [pasted] Go with ..."; decided_utc_approx 09:25Z | Transcript line 3285 stamped 09:22:42.177Z; cut marker "[pasted]" not "[…]" | Use "[…]" and the transcript time. Meaning unchanged. |
| 8 | Low | BRIEF.md:57 (§0, D: row) | "the owner's rule keeps D: free of locks" | The rule is in global CLAUDE.md, not owner chat; chat said "most of what you need is on d:" (line 364 block) | Cite CLAUDE.md; tag "the run stays on C:" as [reading] that the owner accepted it. |
| 9 | Low | results\commands.log:26 | "harnessackfill_ledger.py" / "harnessackfill_ledger2.py" | Scripts are harness\backfill_ledger*.py (commands.log:19) | Append a correction line (append-only file). |

3. NOT CHECKED
- No .jsonl transcript opened, by rule. Owner words only from owner_words_pass8.md.
- First-brief message ("now please use the skill to realise/prove...") is excluded from the extract by design; BRIEF §0 quotes of it are unverified.
- Lead messages before 1448 and 3285 other than those in the extract, and the owner's "i think gemini has the answer" message, are absent (finding 5).
- Owner intuition #07 and #08 text absent (finding 4).
- results\shuffle_sweep_b24.json not opened; the 0/0/2/0% figures rely on the brief's citation.
- chaos_models.py checked only for the three isfinite raises; A1 non-finite path not checked.
- Unit tests, gates and harness numerics not run or checked beyond the lines cited.
- Council-process claims in disposition.md checked only where they state owner words.
