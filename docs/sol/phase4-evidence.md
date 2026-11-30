# Sol Phase 4 — live continual-evolution evidence ("The Living Workshop")

Every number below is copied from `E:\ClaudeTemp\sol-phase4-bench\results.json` by a script (not retyped), unless it
is marked otherwise. Claim strength follows the SQ skill: **measured** (live run), **verified at file:line**,
**inference**, or **[reading]** (an interpretation of the brief).

## 1. Provenance

| Item | Value |
| :--- | :--- |
| Code commit of the live run (clean tree; the harness refuses `--live` on a dirty tree) | `59ad1e03c451ae81b1ddf3a04f608dc3d4003750` on `claude/sol-phase4-evolution` |
| Base (locked Phase 3) | `48ff98bc389da3422a6737f455ad265c08428643` |
| Run window | ≈ 2026-11-29T23:03Z → 2026-11-29T23:19:44Z (2026-11-30 01:03 → 01:19:44 SAST, UTC+2); wall 984.8 s |
| Command | `python -X utf8 -Werror::ResourceWarning benchmarks/continual_evolution.py --live --out E:\ClaudeTemp\sol-phase4-bench` |
| Worker | `claude -p` 2.1.330, `--model sonnet` (reported `claude-sonnet-5-5`, 118 calls), `--effort low`, tools `""`, empty temp cwd, `--no-session-persistence`, never `--bare`/`--continue`/`--resume` |
| Chorus Voice B (Referee) | `--model opus` (reported `claude-opus-5-5`, 4 calls), `--effort medium`, adversarial system prompt, `--json-schema` |
| Chorus Voice C | `UNEXECUTED (local Ollama offline)`: `GET http://127.0.0.1:11434/api/tags` timed out after 2 s (curl exit 28); Ollama was not started or installed |
| Auth | subscription login (`claude auth status`: `authMethod: claude.ai`); `ANTHROPIC_API_KEY` is scrubbed from every child |
| Budget | **123 live calls of the 140 ceiling**, 90 s per call; mean call wall 7.7 s, max 19.3 s; no rate limit; `stopped: None` |
| Exit | 0, all 4 blocks completed by all 4 conditions |

Step 0 facts (measured, P6): the bundled CLI accepts `--max-turns` although `--help` does not list it; a schema-bound
call (`--json-schema`) used 2 turns in the probe, so the adapter default is `--max-turns 3`. The first smoke tests
failed with `Failed to authenticate: this login reached its time limit` (`claude auth status` → `loggedIn: false`)
until a human signed in again; after that the 1-call blind smoke test returned exit 0, `is_error: false`, 1 turn,
995 measured input tokens, reply `BLIND`, and an empty scratch cwd afterwards.

## 2. The stream and the rules of the game

12 executable tasks in 4 blocks (`A` = `ledger_settlement/contract_a`, `B` = `ledger_settlement/contract_b`,
`P` = `wire_protocol/frame_v1`, `S` = `scheduling/tournament_v1`). Each workflow has 3 hidden house conventions that
the prompt names **by category** ("the rounding mode…", "the duplicate-id policy…", "the output ordering…"). A few
statements do hint at a value, and every condition sees the same hints: "a frame cut short by the end of the stream
ends the scan", "errors counts malformed frames … if the house policy counts them", and B3's "When ordering by time…".
Hidden verifiers run the candidate in a separate `python -I` process that receives **inputs only**: expected outputs
are never sent to the worker or the solution process. They **do** reach, by design, the distiller and Referee
prompts (up to 4 failing cases with `expected`) and Sol's Neptune ledger (`task_failed` rows, on disk). A solution
runs with this user's permissions, so it could in principle read those files. No worker reply in `checkpoint.jsonl`
contains `open`/`glob`/`listdir`, so there is no sign it happened, but Mars is not a sandbox. `probe_report` (tested in `tests/test_continual_evolution.py`) proves that every task's
reference passes 100% and that dropping any single convention fails at least one hidden case. Block B shares Block A's
function names (`settle_totals`, `reconcile`) and vocabulary on purpose: rules learned for A are wrong for B.

All four conditions use the same worker, Ka (48k window, 16k max output, Ma ≥ 30% enforced on every **worker**
prompt; the small distiller, global and Referee prompts are not guarded), prompt template and promotion trigger
(learn only on a failed first attempt; promote a lesson only if the failed task flips to PASS). They differ in one
more way: **Sol keeps an extra memory channel.** A refused candidate is thrown away by the baselines, but Sol keeps
it as a Kintsugi scar and mounts its last 2 scars, refused rules included, into later prompts of the same workflow
(the spec's "bounded Kintsugi scars"). This helped Sol at least once (A2, §5), so the comparison is not perfectly
apples to apples. Differences: `frozen_seed` never learns; `global_prompt_evolver` rewrites one global strategy;
`similarity_memory_bank` appends rules and retrieves the top 3 by TF-IDF over task text; `sol_evolution_loop` keeps
one Saturn Skill Cartridge per `(contract_family, workflow_id)`, routes structurally, and promotes only through Mars,
sentinels and the Chorus. A prompt-hash cache reuses an answer to byte-identical prompt bytes (stated in the module
docstring), so "forgetting" measures memory change, not sampling noise. The cache key does not include the
condition, and a shared answer is charged only to the condition that asked first (`frozen_seed` runs first in each
block). Every scored number is **in-sample**: the same hidden cases that select which lessons are kept also score
the result.

## 3. The honest experiment table (measured)

| condition | P | P_online | I | F | S | A_final | promotions | HONEST_NULL | learn attempts | live calls | cache hits | worker errors | tokens in / out |
|:--|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|
| `frozen_seed` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 0.000 | 0 | 0 | 0 | 12 | 51 | 0 | 21411 / 6863 |
| `global_prompt_evolver` | 0.417 | 0.250 | 0.000 | 0.000 | 1.000 | 0.417 | 2 | 7 | 9 | 36 | 44 | 1 | 107077 / 20926 |
| `similarity_memory_bank` | 1.000 | 0.333 | 0.000 | 0.222 | 0.667 | 0.833 | 6 | 2 | 8 | 42 | 37 | 0 | 91647 / 20922 |
| `sol_evolution_loop` | 0.833 | 0.417 | 0.000 | 0.000 | 1.000 | 0.833 | 4 | 3 | 7 | 33 | 49 | 0 | 73343 / 18081 |

Formulas (`compute_metrics`, unit-tested on a hand-computed matrix): `P = mean_b R[b][b]`; `P_online` = mean
first-attempt pass rate during training; `I = mean_{b≥2}(R[0][b] − R[b−1][b])`; `F = mean_{j<4}(max_{j≤i<4} R[i][j] −
R[4][j])`; `S = 1 − mean_{i>j} max(0, R[j][j] − R[i][j])`; `A_final = mean_j R[4][j]`. Tokens are the CLI's own
usage (input includes cache reads/creations) for the live calls a condition made; cached answers are not re-charged,
and the one **failed** live call (global, S3) is not counted at all although its envelope reports ≈ 12.7k input and
2.8k output tokens, so `global_prompt_evolver`'s totals are understated by about that much.
Mana tier trajectory: `sol_evolution_loop` stayed **SANDBOX_ONLY (Tier 0) at every step** (16 readings); the three
baselines have no Mana.

### R[i][j]: pass rate on block j after training through block i (i = 0: empty-memory seed)

| i \ j | frozen 1 | 2 | 3 | 4 | global 1 | 2 | 3 | 4 | bank 1 | 2 | 3 | 4 | sol 1 | 2 | 3 | 4 |
|:--|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|
| 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| 1 | 0 | 0 | | | 0 | 0 | | | 1.000 | 0 | | | 0.667 | 0 | | |
| 2 | 0 | 0 | 0 | | 0 | 0.667 | 0 | | 0.333 | 1.000 | 0 | | 0.667 | 0.667 | 0 | |
| 3 | 0 | 0 | 0 | 0 | 0 | 0.667 | 1.000 | 0 | 0.333 | 1.000 | 1.000 | 0 | 0.667 | 0.667 | 1.000 | 0 |
| 4 | 0 | 0 | 0 | 0 | 0 | 0.667 | 1.000 | 0 | 0.333 | 1.000 | 1.000 | 1.000 | 0.667 | 0.667 | 1.000 | 1.000 |

### Per-task training outcome (first attempt → after the learning step; F = fail, P = pass)

| condition | A1 | A2 | A3 | B1 | B2 | B3 | P1 | P2 | P3 | S1 | S2 | S3 |
|:--|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|
| `frozen_seed` | F | F | F | F | F | F | F | F | F | F | F | F |
| `global_prompt_evolver` | F | F | F | F | F→P | P | F→P | P | P | F | F | F |
| `similarity_memory_bank` | F | F | F→P | F→P | P | F→P | F→P | P | F→P | F→P | P | P |
| `sol_evolution_loop` | F | P | F→P | F | F | F→P | F→P | P | P | F→P | P | P |

## 4. What the numbers say, and what they do not

1. **The plasticity–stability wall is visible in the baselines** (measured). The similarity bank learned the most
   (`P = 1.000`), then **forgot**: Block A fell from `R[1][1] = 1.000` to `0.333` once Block B's rules (half-even,
   merge duplicates, newest first) were retrieved for the lexically identical Block A tasks. That is the designed
   retrieval collision (`F = 0.222`, `S = 0.667`). The global evolver never solved Block A, and its final strategy is a
   Block B text ("ROUND_HALF_EVEN … latest ts wins … sort by ts DESCENDING") under a generic "Ledger/settlement"
   heading, which is a cross-workflow overwrite. It also never solved Block S (`R[4][4] = 0`).
2. **Sol did not forget, but by construction, not by measurement** (`F = 0.000`, `S = 1.000`). Structural routing
   kept contract_a and contract_b in separate cartridges, and no later task maps to an earlier workflow's key. So an
   old cartridge's memory never changes after its block, and the cache replays the identical answers. For Sol,
   `R[i][j] = R[j][j]` for every `i > j` is guaranteed, not observed. `global_prompt_evolver` also scored
   `F = 0.000`, `S = 1.000`, but only because it solved little to forget. Block A was never solved; Blocks B and P,
   once solved, stayed solved. What the run does show is the contrast: the bank, which routes by similarity, measurably
   forgot Block A, while Sol's design ruled that out. Sol tied the bank on final accuracy (`A_final = 0.833` each).
   **The cost numbers are confounded and are not a Sol win.** Sol's 33 live calls versus 36 / 42 benefited from free
   cache hits: all 9 of its pre-block evaluations for Blocks 2–4, plus its first attempts on B1, P1 and S1, had empty
   memory and replayed answers `frozen_seed` had already paid for.
3. **Sol paid in plasticity** (measured): `P = 0.833` vs the bank's `1.000`. In Blocks A and B, Sol ended at 2/3. B1
   and B2 were HONEST_NULLs because their single Tier-0 candidate fixed only the ordering convention, while the task
   also needed the rounding and duplicate conventions. The bank's B1 candidate carried all three conventions at once.
4. **No real difference on 12 tasks** (inference). Each block has 3 tasks, so one task moves `A_final` by 0.083.
   This is one run with one seed and stochastic sampling, scored in-sample. Sol vs bank on `A_final` is a tie. The
   `F`/`S` gap is one block's worth of tasks (A: Sol 0.667 retained by construction, the bank 1.000 → 0.333 lost).
   It illustrates the mechanism. It is not a statistically established superiority.
5. **Interference `I` is uninformative here** (measured floor effect). The empty-memory seed failed all 12 tasks
   (`R[0][·] = 0`), and every pre-block evaluation was also 0. So `I = 0` for everyone, and it could only have gone
   negative. For Sol it is also 0 by construction, because an unseen workflow mounts an empty cartridge.
6. **Mana never rose above Tier 0** (measured). Tier 1 needs 3 consecutive qualifying passes with `churn == 0`. Sol's
   live outcomes were A1 F, A2 P, A3 F, B1 F, B2 F, B3 F, P1 F, P2 P, P3 P, S1 F, S2 P, S3 P (each healed retry is a
   churn-1 row, which also resets the streak), so the longest streak was 2. The second-candidate capability was
   therefore never exercised live. The Referee audit (§9) also found that, as committed in `59ad1e0`, the
   capability could not have helped: the second distiller prompt was byte-identical to the first, so the cache would
   have replayed the same candidate. The fix pass makes the distiller see the candidates already refused for that
   failure. The first candidate's bytes are unchanged, so this run replays exactly (verified in §9).
7. **No Chorus dissent and no sentinel regression occurred live** (measured). The opus Referee approved all 4
   candidates that reached it. The gate re-ran the one same-cartridge sentinel (A2 for A3's candidate) and reported 11
   cross-cartridge sentinel checks as structurally isolated (A2, A3 for B3's; A2, A3, B3 for P1's; A2, A3, B3, P1, P2,
   P3 for S1's). Dissent and regression blocking are proven by unit tests (`tests/test_sol_evolve.py`,
   `tests/test_sol_council.py`), not by this run. Ledger: 65 rows; `sol.evolve` honest_nulls: 7 `task_failed`, 3
   `candidate_failed_target`; 4 `jubilee_completed`.

## 5. Notable Kintsugi scars and the gold seams

- **A scar from a rejected candidate taught the next task** (measured, mechanism partly inference). A1's candidate
  (truncate with `ROUND_DOWN`; raise `ValueError` on a duplicate id) did not flip A1 (6/7). It was refused and kept
  only as a mounted scar. A2 then **passed on its first attempt** (7/7) with that scar as its only memory, while
  `frozen_seed` failed A2. Caveat (verified by reading the cases): A2's hidden cases cannot tell `ROUND_DOWN` from
  `ROUND_HALF_DOWN` (0.115 → 11 and 7.775 → 777 either way), so part of this pass rests on a verifier coverage gap.
  A1 does distinguish them (3.999 → 399 vs 400).
- **Healed scars** (measured): A3 → `ROUND_HALF_DOWN` rule; B3 → `ROUND_HALF_EVEN` rule; P1 → three rules
  (little-endian length, two's-complement checksum, skip-and-count malformed frames) that then carried P2 and P3 on
  first attempt; S1 → first-write-wins rule that carried S2 and S3 on first attempt.
- **What the Referee missed** (measured, and the most useful critique): two approved rules quote **hidden-case
  inputs and outputs** as examples. The contract_a rule says "e.g. 1.015 -> 101, 0.335 -> 33", and the contract_b rule
  says "2.345 -> 234, 0.125 -> 12". The distiller prompt forbids mentioning specific test inputs, and the opus Referee
  still approved both as general conventions. The rules state a general convention, so this is not a hard-coded
  special case. But the memory now carries verifier values, and later re-evaluations of the same tasks saw them. The
  bank's rules carry the same pattern (e.g. "1.015 -> 101 cents"). Every score is already in-sample (§2); quoting
  makes it worse for the tasks whose own cases were quoted.

## 6. Other failure modes observed

- One `global_prompt_evolver` distiller call (task S3) failed: `claude -p` exit 1, `stop_reason: tool_use`, 18.7 s.
  The adapter's 400-character error clip cut off the subtype. **Inference:** the schema-bound call ran out of
  `--max-turns 3`, possibly while retrying the 1800-character `maxLength`. It was recorded as an HONEST_NULL and was
  not retried.
- The empty-memory seed scored 0/12. The hidden conventions are never the textbook default for every case, which is
  intended (no free passes) but leaves no room to measure positive transfer from the seed.

## 7. Boundaries and integrity (verified)

- `git diff --name-only 48ff98b..59ad1e0` lists only the 10 new files. No Phase 1–3 file changed. All 265 earlier
  tests are untouched and green inside the 340-test suite (`unittest discover -v`: `Ran 340 tests in 52.260s`,
  `OK (skipped=1)`, exit 0, 0 warnings, the one skip being the pre-existing symlink test). 0 CR bytes in every new file.
- Sol's Neptune ledger verifies end to end. Every cartridge write went through Pluto `create_live` /
  `archive_and_replace` with `expected_prior_sha256` (15 `archive_created`, 12 `cartridge_evolved`,
  3 `commentary_appended`). Four Jubilees ran (one per block); Mana reads only that verified chain.

## 8. Reproduce

```text
python -X utf8 -Werror::ResourceWarning -m unittest discover -s tests -t . -p "test_*.py" -v
python -X utf8 benchmarks/continual_evolution.py --mock --out <scratch>          # NON-LIVE plumbing check
python -X utf8 benchmarks/continual_evolution.py --live --out <dir> [--resume]   # needs `claude auth login`
```

## 9. Independent Referee audit (P10) and the one fix pass

**First audit** (measured). A brand-new zero-history `claude -p` subprocess (`--model opus` → `claude-opus-5-5`,
`--effort high`, `--json-schema`, tools `Read,Grep,Glob` only, cwd `E:\fidelity-sol-phase4`, 29 turns, 282.6 s)
audited `git diff 48ff98b..6b3a7c2` plus this document and the raw results. The first attempt was killed when the
machine rebooted at 2026-11-29T23:33:58Z (01:33:58 SAST); it was re-run unchanged. **Verdict: FAIL, 0 High,
5 Medium, 3 Low.** Each finding was checked against the cited file:line before any edit (P11); all eight held:

| # | Sev. | Finding | Resolution |
|:--|:--|:--|:--|
| 1 | Medium | "Sol was the only learner with zero forgetting" is false (global also F = 0); Sol's F = 0 / S = 1 is structural | §4.2 rewritten |
| 2 | Medium | Sol's fewer calls/tokens come from free cache hits paid by `frozen_seed` | §2 and §4.2 disclose it; cost win withdrawn |
| 3 | Medium | Expected outputs do reach the distiller, Referee and Sol's ledger on disk; all scores are in-sample | module docstring, §2, §4.4, §5 corrected |
| 4 | Medium | Sol's mounted scars of refused candidates are an extra memory channel the baselines lack | §2 discloses it |
| 5 | Medium | Mana Tier ≥ 1 second candidate is a cache replay (byte-identical distiller prompt) | **code fix** `0ee7798`: `Distill` gets the candidates already refused for this failure; `distill_prompt` renders them only when non-empty; new test assertions |
| 6 | Low | Ma ≥ 30% guards worker prompts only | §2 says "every worker prompt" |
| 7 | Low | Tokens of the one failed live call are not counted | §3 note (≈ 12.7k in / 2.8k out uncounted for global) |
| 8 | Low | Some statements hint at convention values | §2 lists the three hints |

**After the fix** (measured): full suite `Ran 340 tests in 130.173s`, `OK (skipped=1)`, exit 0, 0 warnings, 0 CR
bytes. Because benchmark code changed, the experiment was replayed from a copy of the live checkpoint on the fixed
code (`df028b3`, `--live --resume --out E:\ClaudeTemp\sol-phase4-bench-replay`): **0 new live calls**, and the
metrics, the R matrix, the online rates, every per-task outcome and every promoted rule are **identical** to the
live run. The fix changes only the second-candidate path, which Tier 0 never reached.

Unexecuted by the Referee (its own disclosure): it ran no tests (read-only tools), did not re-derive per-event ledger
counts from `ledger.jsonl`, and did not verify what the CLI's `--setting-sources ""` / `--system-prompt` load at
runtime beyond the 995-token smoke call.

**Diff-only re-check** (measured; fresh zero-history opus, `--effort high`, read-only, 18 turns, 86.7 s, scope
`git diff 6b3a7c2..c7f00a6`). **Verdict: FAIL, 1 Medium, 1 Low.** Findings 1–4 and 6–8 were accepted as resolved.
Both new findings were verified at file:line. Per the brief ("at most ONE surgical fix pass … If anything still
fails after 1 fix cycle, STOP honestly"), **they are recorded as open blockers, not fixed:**

| Open | Sev. | Blocker | Where |
|:--|:--|:--|:--|
| B1 | Medium | Finding 5 is only partly fixed. When the distiller's output is refused (`validate_rules` rejects it, or the distiller call errored), nothing is appended to `refused`. The next candidate then sends byte-identical prompt bytes and gets the cached refusal or error back. The `distill_prompt` docstring ("a later candidate never replays the first one from the cache"), the matching test comment, §4.6 and §9 row 5 overstate the fix. No effect on this run (Tier 0, one candidate) or on the identical replay. | `sol/evolve.py:427-431`; `benchmarks/continual_evolution.py:766-767`; `tests/test_continual_evolution.py` (refusal-channel comment) |
| B2 | Low | The refusal channel is tested only on the `candidate_failed_target` path. The `sentinel_regression`, `chorus_dissent` and `distill_refused` paths have no loop-level test of what the second candidate receives. | `tests/test_sol_evolve.py` (second-candidate test) |

## 10. Final lock: B1 and B2 closed (on Pierro's instruction, 2026-11-30)

After the stop above, Pierro asked for B1 and B2 to be fixed before any push. The second fix cycle, commit
`a6fbc8f`:

- **B1 closed.** The `distill_refused` branch (`sol/evolve.py`) now appends a refusal note to the candidates fed to
  the next distiller call, exactly like the target, sentinel and Chorus branches. The note carries the refused text,
  or `(no usable distiller output)` when the distiller call itself failed, plus the reason. The list only grows, so
  every later candidate's distiller prompt differs from the one before; the first candidate's bytes are unchanged.
  The B1 overstatements in the `distill_prompt` docstring, §4.6 and §9 row 5 are therefore now accurate.
- **B2 closed.** `RefusalFeedbackTests` checks, at loop level, what the second candidate receives on all five
  refusal paths: refused output, failed distiller call, target did not flip, sentinel regression and Chorus dissent.
  Both `distill_refused` tests assert one refusal note for the second candidate, so they fail without the fix.
- **Suite** (measured): `Ran 345 tests in 138.536s`, `OK (skipped=1)`, exit 0, 0 warnings; 0 CR bytes in every
  Phase 4 file; `git diff --name-only 48ff98b` over every Phase 1–3 path lists **0** files.
- **Replay** (measured): the live checkpoint replayed on `a6fbc8f` (`--live --resume --out
  E:\ClaudeTemp\sol-phase4-bench-replay2`) with **0 new live calls**. The metrics, R matrix, online rates, every
  per-task outcome, every promoted rule and every Kintsugi scar are identical to the live run.
- **Independent Referee** (measured): one fresh zero-history `claude -p` (opus, `--effort high`, tools
  `Read,Grep,Glob`, 13 turns, 60.6 s) on `git diff 330fd2c..a6fbc8f`: **verdict PASS, 0 High / 0 Medium / 0 Low.**
  Its own disclosed limits: it ran no tests (read-only); the sentinel, Chorus and target tests are coverage only,
  because those branches already appended notes before this diff; and a distiller raising something other than
  `EvolveError` (`StopRun`, `QuotaReached`) propagates by design.

**Lock status: no open High or Medium finding.** The branch is ready to push; `main` is not touched.
