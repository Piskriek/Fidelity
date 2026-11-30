# Sol Phase 4 — morning brief for Pierro

Written 2026-11-30T04:12Z (06:12 SAST, UTC+2). Branch `claude/sol-phase4-evolution` in `E:\fidelity-sol-phase4`.
Full evidence: [`phase4-evidence.md`](phase4-evidence.md).

## Verdict & scoreboard

| Item | Result |
| :--- | :--- |
| Code built | the five pillars, strictly additive (10 new files, then a 4-file fix pass; no Phase 1–3 file changed) |
| Commits | `59ad1e0` build → `6b3a7c2` evidence → `0ee7798` fix pass → `df028b3` doc corrections → `c7f00a6` audit record → this brief |
| Tests | `unittest discover -v`: **340 tests** (265 prior + 75 new), `OK (skipped=1)`, exit 0, 0 warnings, 0 CR bytes. First run 52.3 s; after the fix pass 130.2 s (post-reboot) |
| Live experiment | **123 / 140** blind `claude -p` calls, all 4 blocks × 4 conditions, 984.8 s, no rate limit, clean exit |
| Independent Referee | first audit **FAIL** (0 High, 5 Medium, 3 Low; all verified, all resolved in one fix pass); diff-only re-check **FAIL** (**1 Medium + 1 Low still open**, recorded, not fixed, per the one-cycle rule) |
| `main` / external repos | not touched by this session: no commit on `main` since 2026-11-29; `E:\fidelity-sol-phase3` is clean at `48ff98b`; nothing was written to `E:\fidelity-janus-mvp`, `E:\fidelity-repo`, `F:\Repos\GolfManager2027` or `E:\GolfManager2027` |

## The honest experiment table (one run, 3 tasks per block, scored in-sample)

| condition | Plasticity P | Interference I | Forgetting F | Stability S | Final accuracy | HONEST_NULL | Mana |
|:--|--:|--:|--:|--:|--:|--:|:--|
| `frozen_seed` | 0.000 | 0.000 | 0.000 | 1.000 | 0.000 | 0 | n/a |
| `global_prompt_evolver` | 0.417 | 0.000 | 0.000 | 1.000 | 0.417 | 7 | n/a |
| `similarity_memory_bank` | **1.000** | 0.000 | 0.222 | 0.667 | 0.833 | 2 | n/a |
| `sol_evolution_loop` | 0.833 | 0.000 | **0.000** | **1.000** | 0.833 | 3 | Tier 0 throughout |

In plain words: **the similarity bank learned fastest and then forgot.** Block A fell from 100% to 33% once Block B's
look-alike rules were retrieved for it, which is the designed collision. **Sol learned a little less and forgot
nothing, but that is guaranteed by its design, not measured.** Each workflow has its own cartridge, so old memory
never changes. Sol and the bank **tie** on final accuracy. The global prompt never solved Block A, and its strategy
ended up as a Block-B text, a classic overwrite. Interference reads 0 for everyone only because the empty-memory
seed failed all 12 tasks (a floor effect). One task is worth 0.083 of final accuracy: these are illustrations, not
statistics.

## What actually happened overnight

- **A scar healed a task it never touched.** A1's first candidate rule (truncate cents; raise on duplicate ids) was
  refused because A1 still failed. It survived only as a Kintsugi scar, and A2 then passed on its first try with
  that scar as its only memory. Caveat: A2's hidden cases cannot tell truncation from half-down, so the verifier had
  a small gap there.
- **Healed and promoted:** half-down rounding (A3), banker's rounding (B3), three wire-protocol rules from one P1
  failure (these carried P2 and P3 on first attempt), and first-write-wins duplicates (S1, which carried S2 and S3).
- **The Chorus never dissented, and that is the lesson.** The opus Referee approved all four candidates, including
  two that quote hidden test values as examples ("1.015 -> 101", "2.345 -> 234"). It caught a blatant hard-coded rule
  in the Step 0 probe, but not this softer leak.
- **Where Sol struggled:** B1 and B2 stayed HONEST_NULL. One Tier-0 candidate fixed only the ordering convention,
  while each task also needed rounding and duplicate handling. Mana never reached Tier 1 (the longest streak was 2),
  so the earned second candidate never ran.
- **Infrastructure:** the CLI login had lapsed (every blind call failed until you signed in again), one global
  distiller call died with `stop_reason: tool_use` (likely max-turns), and the machine rebooted at 01:33:58 SAST in
  the middle of the first Referee run, which was then re-run.
- **The Referee earned its keep.** It found five real Medium issues in my own write-up and code: an overclaimed
  "only learner with zero forgetting", a cache-subsidised cost win, "expected outputs never leave the harness", an
  undisclosed scar channel, and a second-candidate path that could only replay the cache.

## Open blockers (after the one allowed fix cycle)

- **B1 (Medium):** in `sol/evolve.py:427-431`, a distiller output refused by `validate_rules`, or a failed distiller
  call, is not added to `refused`. So the next candidate can still be a byte-identical cache replay. The
  `distill_prompt` docstring and §9 overstate the fix. No effect on this run.
- **B2 (Low):** the refusal channel is tested only on the "target did not flip" path.

## Three forks for you to decide (nothing is auto-merged or started)

1. **Close B1/B2, then decide on a PR.** Make the next fix cycle a two-line change: append a refusal note in the
   `distill_refused` branch, plus loop tests for the sentinel, Chorus and refused paths. Then decide whether
   `claude/sol-phase4-evolution` becomes a PR (never to `main` without you).
2. **Make the result statistical.** The current stream is 12 tasks, one seed, scored in-sample. Add held-out cases
   per task (a split between selecting lessons and scoring them), more tasks per block and 3–5 seeds, and fix the
   cache attribution so cost is charged fairly. Mind the 140-call budget: that is several runs.
3. **Harden the Chorus.** Add a deterministic Voice A check that refuses a rule quoting any hidden-case input or
   expected value, and/or wake Voice C (local Ollama on the 3080, off tonight) as a second open-weight referee.
