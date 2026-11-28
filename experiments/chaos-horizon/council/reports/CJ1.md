# CJ1: owner-word alignment and goalposts (code pass 10, Lens Set B)

Reader CJ1. Sources: `council\owner_words_pass8.md` (the only owner-word source), `BRIEF.md`, `results\results_ledger.jsonl`, `harness\run.py`, `harness\chaos_models.py`, `harness\chaos_data.py`. Read only; no process started; nothing written except this file.

## What holds

- BRIEF.md:396-398 (go-ahead quote) is verbatim against owner_words_pass8.md:41.
- BRIEF.md:400-403 (k-set quotes, with `[…]` cuts) match owner_words_pass8.md:47-66. The "Finish CE5's live tests ... run the controls and ladder." sentence is word for word.
- BRIEF.md:31 "reword the prompt so its safe and then continue" matches owner_words_pass8.md:22. BRIEF.md:33 "ok then change the target?" matches owner_words_pass8.md:28.
- Pairing: the go-ahead question (07:19:44Z) and reply (07:21Z) are at owner_words_pass8.md:157 and :41. The k-set question (09:12:52Z, owner_words:160) and reply (09:22:42Z, owner_words:47) are paired in BRIEF.md:399-400.
- Ledger row 22 quotes the reply correctly; row 32 corrects its time to 09:22:42Z and its `[pasted]` marker to `[…]` by appending, not rewriting.
- Owner order: BRIEF.md:272-278 (harness, gates, two clean councils, controls, ladder) matches the order in the pasted reply (owner_words:50-54). BRIEF.md:276-278 says the council gate is kept by the lead session, not by the code.
- Verdict rule: run.py:679-680 (KEEP d>=2, PRUNE d<=0, else INCONCLUSIVE; censored gives INCONCLUSIVE) matches BRIEF.md:259-263. The "rule is unchanged" line (BRIEF.md:263) holds on the record I read.
- Cliff rule: run.py:944-952 (two consecutive quiet rungs, p >= alpha, stop after the second) matches BRIEF.md:246-250.
- alpha = min(1e-4, 0.02/N) with N = 6(b+11) + 26 = 236 gives 8.47e-5 (run.py:718-719; BRIEF.md:234-237, 251).
- Gate and control bands: gate 2 at 4 SE (run.py:509), gate 4 at 0.99 (run.py:528), gate 4b and the controls band at 3 SE (run.py:532, :641). All match BRIEF.md:158-163.
- Models: chaos_models.py:15-19 (widths, rates, 4000 steps, batch 256, default 64 / 3e-3); warm start uses 3 candidates (chaos_models.py:189-197); A1 bits 4..b (run.py:898). All match BRIEF.md:222 and §5a.
- Splits and quotas: chaos_data.py:26 (4/7, 5/7); run.py:394 (2^17, 2^15, 2^16). Match BRIEF.md:142-144.
- Shuffle k range 1..b+10 (run.py:1048) and kmax = b+10 (run.py:499, :712) match BRIEF.md:232-233. The "censored above 34" string matches.

## Findings

| # | Severity | File:line | Finding | Evidence | Fix |
|---|---|---|---|---|---|
| 1 | Medium | BRIEF.md:420-423; owner_words_pass8.md:157-160 | An owner message is cited but missing from the record: "i think gemini has the answer, with love :". The owner's replies to the 08:39 and 08:55 questions are also absent. The extract says it holds the owner's steering messages. This is CH1 finding 4/5, still open. | owner_words lists owner messages only at lines 4, 140, 306, 318, 364, 1448, 3285. The BRIEF names the missing one. | Add the message verbatim with its paired question. Otherwise mark "[unverified: not in extract]". |
| 2 | Medium | BRIEF.md:255-256, 437, 451; council\disposition.md:137 | The verdict rule and the ledger design are credited to "owner intuition #08" and quoted as "license to falsify". §11 (line 451) then reads "No (owner intuition #08)", so the goalpost is treated as the owner's decision. No such owner words exist in the record. | grep of owner_words_pass8.md finds no "intuition", "license to falsify" or "Landauer". The source is GATE0.md:138, which is outside the record. | Mark it "[unverified]". Ask the owner to confirm the KEEP/PRUNE rule before the ladder. Do not say "owner" until confirmed. |
| 3 | Medium | BRIEF.md:405-410 | "the owner's choice stands" is stated as fact. No owner reply to the two corrections is recorded. The owner chose at 09:22:42Z relying on "Claude's own table shows k = 8, 12, 20 all have 0% clean false alarms" (owner_words:54). The brief's own correction (BRIEF.md:405-407) says those figures are logistic-only and that the 26-check false-halt risk is about 7%. | Corrections sent at 09:22:55Z and 09:41:06Z (lead messages, not in record). | Write "no reply recorded". Put the corrected figures to the owner in one question before the controls run. |
| 4 | Low | results_ledger.jsonl lines 5, 7, 14, 17, 19; BRIEF.md:167-192, 429 | Controls PASS rows were run with k = 16, which the lead chose after the k = 1 halt. The row says "shuffle moved to k = 16 without the owner". The halt rule says not to change k to make a check pass. | Disclosed in BRIEF.md:185-190 and §11. Superseded by the owner's 09:22 choice. | None needed. Keep the disclosure. |
| 5 | Low | BRIEF.md:30, :48, :65 | Quoted owner words from the excluded first brief ("now please use the skill to realise/prove...", "no old beliefs", "push the frontier") cannot be checked. | owner_words_pass8.md:3-5 says the first brief is excluded. | Mark "[unverified: first brief not in extract]". |
| 6 | Low | BRIEF.md:61 | "most of what you need is on d:" drops the owner's leading `@"D:/"` line without a `[…]` mark. | owner_words_pass8.md:34-35. | Prefix `[…]`. |
| 7 | Low | BRIEF.md:34-35 | "That was a yes to the chaos-horizon target" treats a question as a yes. The owner's words are "ok then change the target?". | owner_words_pass8.md:28. Tagged [reading], but stated as fact. | Write "[reading] possibly a yes; not confirmed". |
| 8 | Low | BRIEF.md:402-403; §11 | The owner's named fix "k-set data-hash check" is not mapped to code. | Nearest checks: data_sha256 at run.py:571, :709; frozen block at run.py:715-721. | Add a [reading] row in §11 mapping it. |

## Not checked

- Owner messages and lead messages outside owner_words_pass8.md. I did not open any transcript (.jsonl), as the brief requires. The two correction replies (09:22:55Z, 09:41:06Z) were not verified.
- Whether the owner has replied since 09:41Z.
- Full disposition history. I grepped for KEEP, rule, alpha and "owner"; I did not read every reader report.
- Gate 1 sample range, the 2.06/2.87/2.84 z values, and the probe logs.
- Whether the controls-band code path (run.py:641 band value) is the same expression used in the halt logic beyond the printed line.
- I did not run run.py or the unit tests, and made no git or network calls.
