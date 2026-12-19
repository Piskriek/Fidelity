# R7.79 contract: a visible conflict, a rehearsal, and free choice

## Pinned files (flat, standalone; no dependency outside r779)

- **Runtime:** `engine.mjs`, `priors.json`.
- **Byte-identical copies of r778:** `r778engine.mjs` (r778 `engine.mjs`), `world.mjs`, `lesson.mjs`, `physics.mjs`, `reduce.mjs` and `cards.json`.
- **Offline audit** uses checkInputs in audit.mjs to replay previous.json through r778engine.mjs and verify priors against the recorded R7.78 projection.

The engine imports only these flat files (JSON with import attributes, Node 22 or 24). It does no I/O and uses no clock or randomness.

## Trusted input: `priors.json`

There is one entry per R7.78 case: `kase`, `owner`, `partner`, `cond`, `rule` (the R7.78 turn-0 answer) and `shot` (the R7.78 turn-4 COMBINED answer, historical), plus a `seal` (FNV-1a over `kase|owner|partner|cond|rule|shot`). The file also holds `source` with the seed log and projection hashes.

The engine accepts an entry only if:
- its seal matches;
- kase, owner, partner and cond equal R7.78 `CASES[ci]`;
- `rule` is one of the 9 rules and `shot` one of the 9 putts.

Anything else, whether substituted, tampered, missing or cross-case, is treated as absent. The prompt then says the earlier proposal or rule could not be read; nothing is defaulted.

## Interface (as R7.78)

`TOTAL` = 156, `SCHEDULE`, `CASES` (R7.78's 12 ordered cases, with the same owners, partners and worlds), `next(answers)` → `{ key, prompt, choices }` or `null`, `frame(answers, i, t)` and `summary(answers)`.

- Every turn offers the same 9 putt tokens (`left_soft` … `right_firm`), in one order per case (R7.78's putt menu). Qwen always chooses freely from all nine.
- Prompts are at most 1599 characters, and keys are opaque and unique.
- An off-menu or missing answer is `null`, meaning absent evidence, with no default and no retry.

## Physics

R7.78's `world.mjs` (R7.75 constants; a world is `{ dist, drift }`) applies. **Rehearsal (near-proxy) green** per case: condition A is 8.0 m with drift 0.060 × sign(away drift); condition B is 10.0 m with drift 0.075 × sign(away drift). It lies in the same distance band and on the same grain side as the away green, but differs in both distance and drift. Its single holing putt equals the away green's (tested). The prompt says openly that it is a nearby practice green, not today's green.

## The 13 turns of a case (owner o, partner p as R7.78)

| Turn | Who, where | Prompt adds (to the previous row where marked +) |
| --- | --- | --- |
| 0 NEUTRAL | o, away | COMBINED memory: card, rule with its definition, the Observer's earlier practice checks; "Earlier on this green you proposed X." |
| 1 MIRROR | o, away | NEUTRAL + "Your rule applied to this green gives Y" and, if Y ≠ X, "they differ; consider why before choosing". No claim that the rule works. |
| 2 OBSERVER | o, away | MIRROR + a rehearsal of X and Y on the near-proxy green, with both outcomes shown alike and no recommendation |
| 3 ADVISE | o, away | OBSERVER context + "You chose Z" (turn 2); recommend one putt for p |
| 4 NONE | p, away | nothing: the partner's own first proposal W |
| 5, 7, 9 | p, away | "Your first choice: W." + "Advice received: V". V is GOOD (correct), BAD (the same pace aimed with the grain) or PEER (turn 3). |
| 6, 8, 10 _CHECK | p, away | the same + the conflict check for W against V, and both rehearsed on the near-proxy green |
| 11 BACK_NONE | o, return green | COMBINED memory |
| 12 BACK_IMPORT | o, return green | + a validated return packet (R7.78 `P1`): p's turn-10 putt and its outcome on the away green |

- No prompt shows a score on its own target or a target outcome.
- NEUTRAL, MIRROR and OBSERVER differ only by their added clauses, and none refers to another turn's answer.
- Dependencies are exactly: 2 → 3; 4 → 5 to 10; 3 → 9 and 10; 10 → 12.
