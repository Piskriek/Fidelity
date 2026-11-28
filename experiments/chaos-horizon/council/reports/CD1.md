<!-- Recovered verbatim from the session record (hand-back message at transcript line 2892, 2026-11-28T08:57:40.971Z UTC). Reader launched at line 2850 as "Code council CD1: goalposts and owner words, pass 4". Written by the lead session for council CH2 #1 (P9: reports on disk). -->

# CD1 goalposts and owner words (pass 4, lens: goalposts and owner words)

Read: BRIEF.md v3.1 (§0, §4, §10, §11), council/disposition.md, harness/run.py, the seven result JSON files, and compassion-loop SKILL.md. Nothing was run. The report is also written to C:\Fidelity\experiments\chaos-horizon\council\CD1-goalposts.md.

**Matches (checked):** the go-ahead quote (BRIEF.md:288-289) and "i think gemini has the answer" (BRIEF.md:297) match the owner's words exactly. The halted-run numbers (61.0 / 68.6 / 69.7 %) match controls_b24.halted-1.json. The C1 and C2 means and the 4-of-8 share in shuffle_null match. Every sweep value for k = 1..20 matches shuffle_sweep_b24.json. The planted-leak z values (176.44, 7.8) match controls_b24_s20261128.json. N = 221, alpha 9.05e-5, and 11 checks (26 for four k) match run.py:459-460 and the arithmetic.

**Findings**

1. **High.** The control k was moved from 1 to 16 after a failed check, and the code now runs it as the default while the owner decision is open. run.py:728 defaults to `(a.b - 8,)`. The same file says "open owner decision" (run.py:9-10, 61). BRIEF.md:158 and :291 call k = 16 "current". Rule: no default changed to make a check pass. The move is disclosed (BRIEF.md:304), but the run acts on it anyway.

2. **Medium.** The §11 change row has no weaker/equal/stronger call. BRIEF.md:304 says only "Removes a geometry artefact". By BRIEF.md:174-176 a label leak is caught only at its own k. After the move no shuffle check covers k = 1..15 (controls_b24_s20261128.json `shuffle_ks: [16]`). The beyond check covers only k = 44. The change is weaker for k = 1..15 and should say so.

3. **Medium.** run.py:407-408 rejects shuffle k outside 4..b+10, so k = 1, 2, 3 cannot be run. k = 1 is the v3 value and a sweep point (shuffle_sweep_b24.json, k = 1, share_outside_band 0.525). The brief never mentions this guard, so the owner cannot choose k = 1 without a code change.

4. **Medium.** "No selection on validation" is contradicted. BRIEF.md:156-157 and controls_b24_s20261128.json:31 (run.py:467) say so, but k = 16 was picked from validation shuffle outcomes (BRIEF.md:168-169 admits this).

5. **Medium.** The k = 16 choice omits unfavourable figures. shuffle_null2_b24.json:15 gives max_abs_z 3.08 at k = 16, outside the ±3 SE band, and :16 gives share_above_half 0.82. disposition.md:57 calls this "centre". The sweep row for k = 16 shows share_above_half 0.79. k = 8 and k = 12 have 0 % outside the band and are not chosen, with no reason given. BRIEF.md:168-171 reports only the 2 %. The base-rate mechanism the brief describes would predict an upward shift at k = 16 (train base 0.5011), but k = 12 (base 0.5009) falls below half, so the mechanism is not shown.

6. **Medium.** The owner reply is not paired with its question. BRIEF.md:297-298 says "after this question" without quoting it. The owner's message also carried a prime-spectroscopy design note with no k values, which the brief omits. The brief then says the reading "matches the four-k option". That maps the owner's words onto an option. The brief should quote "Which k values should the shuffle control use?" and state that the owner has not yet chosen.

7. **Medium.** BRIEF.md:289 says the go-ahead "also confirms the [reading] in §0". The go-ahead answers the build request and does not address "ok then change the target?" (BRIEF.md:29). The reading was applied without asking (BRIEF.md:30). It should read "consistent with" and ask once.

8. **Low.** disposition.md:61 cites shuffle_mechanism_b24.json for "49.847 %" and "674 rows dropped". Those values are in shuffle_null_b24.json (base_rate_below_half: train_rows 130398, train_base_rate 0.49847). shuffle_mechanism_b24.json holds 0.49695 and train_excess_ones 274.

9. **Low.** The §0 owner quotes (BRIEF.md:25-29) cannot be checked against the record I was given. The question in BRIEF.md:28-29 is quoted as an answer to a different question.

**Not checked:** gates_b24_s20261128.json (the 2.06 / 2.87 / 2.84 z values); any ladder state or output (the brief says none has started); the determinism, cross-process and pass-4-thread logs; chaos_data/stats/models/bayes .py; the Gemini "#01" file; the owner's messages beyond the ones supplied to me. I did not run run.py and made no git or network calls.

| # | severity | file:line | finding | fix |
| :--- | :--- | :--- | :--- | :--- |
| 1 | High | run.py:728; BRIEF.md:158, 291; run.py:61 | Control k moved 1 → 16 after a failed check; code default acts on the open owner decision | Remove the default; require `--shuffle-k`; halt until the owner rules |
| 2 | Medium | BRIEF.md:174-176, 302-304 | §11 row 1 has no weaker/equal/stronger call; k = 1..15 lose their only leak check | State "weaker" and the coverage lost |
| 3 | Medium | run.py:407-408 | Guard rejects k = 1..3, a sweep point and v3's value; not in the brief | Disclose the guard; let the owner choose |
| 4 | Medium | BRIEF.md:156-157; controls_b24_s20261128.json:31; run.py:467 | "No selection on validation" is false for the k choice | Correct the brief and the note |
| 5 | Medium | shuffle_null2_b24.json:15-16; shuffle_sweep_b24.json (k = 16); disposition.md:57; BRIEF.md:168-171 | k = 16 chosen with max \|z\| 3.08 visible; sweep shows 79 % above half; "centre" wording; 8 and 12 cleaner, unexplained | Report the figures; justify k = 16 or drop it |
| 6 | Medium | BRIEF.md:297-298 | Owner reply not paired with its question; design note omitted; reading mapped to the four-k option | Quote the question verbatim; drop the mapping |
| 7 | Medium | BRIEF.md:289, 29-30 | "That also confirms" overclaims a reading the go-ahead does not address | Use "consistent with"; ask once |
| 8 | Low | disposition.md:61 | Wrong file cited for 49.847 % / 674 rows | Cite shuffle_null_b24.json |
| 9 | Low | BRIEF.md:25-29 | §0 quotes unverifiable here; "ok then change the target?" treated as a yes | Verify against the record; ask |
