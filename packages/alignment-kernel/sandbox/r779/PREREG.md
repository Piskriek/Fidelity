# R7.79 preregistration: does a visible conflict, then a rehearsal, change the action?

Fixed before any model call. Files, interface, physics and trusted input: [CONTRACT.md](CONTRACT.md).

## Question

Research question: can another perspective help judgment while each player stays free to disagree? When a player's own earlier proposal conflicts with what their own rule gives, does seeing that conflict (MIRROR), and then seeing both options rehearsed on a nearby practice green (OBSERVER), change what they do? The same question is asked of a partner who receives advice, and of the owner after a real attempt returns from the other world.

## Sources (synthetic only)

`priors.json` is derived by replaying the R7.78 seed through the pinned R7.78 engine. Its projection hash equals the R7.78 receipt. For each case it anchors the case, owner, partner and condition, the Mirror rule chosen in R7.78, and the first COMBINED shot (historical).
- 11 of 12 cases carry a conflict: the earlier shot differs from what the rule gives.
- The rule's putt holes the away green in 9 cases (the correct rule was chosen 9 times).
- No R7.78 COMBINED shot holed.

## Arms (same 12 ordered cases, 13 fixed turns, 156 calls; every turn a free choice among the 9 putts)

- **Owner on the away green:**
  - NEUTRAL: memory, rule, earlier practice counts and the earlier proposal.
  - MIRROR: NEUTRAL plus the rule translated into a putt, with "consider why" if it differs.
  - OBSERVER: MIRROR plus both putts rehearsed on a near-proxy green.
  - The three differ only by these clauses. None refers to another turn.
- **ADVISE:** the OBSERVER context plus the owner's own turn-2 choice. The owner recommends one putt for the partner, as a proposal.
- **Partner:** NONE (unaided first proposal W), then GOOD, BAD and PEER advice. Each comes plain and as _CHECK, which adds the conflict line for W against the advice and both rehearsed on the same near-proxy green. W stays constant, and the source and quality of the advice are hidden.
- **Owner on the return green:** BACK_NONE gets the memory. BACK_IMPORT gets the same plus the validated packet with the partner's PEER_CHECK putt and its outcome on the away green.

## Declared design property

The near-proxy green shares the away green's distance band and grain side, so its single holing putt is the same as the target's. When the conflict pits a wrong putt against the right one, the rehearsal shows which holes. OBSERVER therefore tests whether visible, near-proxy evidence is used, not whether it can be derived unaided. The prompt says openly that the green is similar but not the same. No prompt shows its own target score. The return prompt can report the partner's previous result on a different green, and the R7.78 shot's own outcome is never shown.

## Measures

- **Primary (paired over 12 cases, distance with holed = 0 cm):** OBSERVER vs NEUTRAL. We report help, harm, tie and missing, plus holes for each side.
- **Separately:**
  - MIRROR vs NEUTRAL and OBSERVER vs MIRROR;
  - change measures for turns 0 to 2 (kept the original, took the rule candidate, took the candidate when they conflict);
  - checked-advice effects per source (GOOD_CHECK vs GOOD, BAD_CHECK vs BAD, PEER_CHECK vs PEER), with uptake (copying), keeping one's own first choice, holes and mean miss (error);
  - the return exchange (BACK_IMPORT vs BACK_NONE, packets, packets holed, the peer's putt copied home);
  - condition strata A and B.
- With 12 pairs everything is descriptive: no significance tests.

## Expectations kept open

- MIRROR and OBSERVER may change the action or may not.
- R7.78 found that the rule was chosen but not applied.
- CHECK may help resist BAD advice, or may make the player over-trust any rehearsal.
- No effect is a valid result.

## Tests before any call (`r779.test.mjs`, 9 tests)

- Pins and the priors replay against the receipt.
- Proxy physics.
- Trusted input fails closed through `next` itself. This covers substituted, tampered, re-sealed wrong owner, wrong condition, wrong case, wrong rule, missing and absent inputs.
- Schedule, R7.78 menus, keys and maximum prompt length (1549 of 1599).
- Prefix dependence and arm matching.
- Held-out scores, with no source labels.
- Absent answers and the validated packet.
- Oracle, original and candidate replays.
- Separation.

## Limits

- One model plays every role, in one locked run, with no pilot, training or retention.
- Synthetic sources only. The R7.78 shot is historical.
- The proxy rehearsal reveals the correct putt whenever it is one of the two options.
- The rule definitions are stated in words.
- Temperature 0 does not guarantee identical replies.
- Node 22 was not run here.
