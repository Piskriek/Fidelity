# Sol Phase 6 — Fractal Meta-Cartridges, calibrated friction Chorus, merge pre-flight

> Generated programmatically by `benchmarks/fractal_scaling_benchmark.py` from `E:\ClaudeTemp\sol-phase6-bench-fix1\results.json`. No number is typed by hand.

## Provenance

| Item | Value |
| :--- | :--- |
| `commit_sha` | `0a1349e666540d186d4cf449ded63d7f2c604168` |
| `git_dirty` | `False` |
| `argv` | `python -X utf8 benchmarks/fractal_scaling_benchmark.py --mock --parts A,C --reuse-part-b E:\ClaudeTemp\sol-phase6-bench --out E:\ClaudeTemp\sol-phase6-bench-fix1 --doc docs/sol/phase6-evidence.md` |
| `python_version` | `3.12.10` |
| `claude_version` | `mock (no CLI call)` |
| `worker_model` | `claude-sonnet-5-5` |
| `referee_model` | `opus` |
| `router_model` | `claude-sonnet-5-5` |
| `ollama_model` | `qwen3.5:9b (mock, not called)` |
| `ollama_digest` | `None` |
| `ollama_version` | `None` |
| `out_dir` | `E:\ClaudeTemp\sol-phase6-bench-fix1` |
| `started_utc` | `2026-11-30T12:02:27Z` |
| `finished_utc` | `2026-11-30T12:03:33Z` |
| `finished_sast` | `2026-11-30 14:03:33 SAST (UTC+2)` |

## Claim strength (Check 15)

| Part | Claim strength | What it does NOT show |
| :--- | :--- | :--- |
| A — 60-cartridge scaling | **Deterministic, offline, reproducible** (fixture + hand-written cue lexicon; no model call) | Language-understanding routing quality: the lexicon is built from the fixture's own key phrases (a structural prior). Token counts are `estimate_tokens` = ceil(bytes/3) estimates, not a tokenizer. |
| B — live calibrated Chorus | **Single-seed live calibration check (n = 1)** | Any multi-seed or significance claim; any comparison is cross-run (different live draws), not paired. |
| C — merge pre-flight | **Read-only pre-flight at the recorded commit** | That a merge was performed (none was); conflicts that appear after later `origin/main` movement. |

## Part A — deterministic scaling proof (Claim strength: deterministic)

60 Skill Cartridges in 6 Meta-Cartridges; routing window 4096 tokens with 256 reserved output tokens; the Ma guard requires free headroom >= 0.30 (`earth.expand.check_ma_headroom`, exact integer form). 120 blind probes (2 per skill; variant B carries one deliberate cross-domain word).

| Mode | Mounted prompt tokens mean (min, max) | Free headroom mean (min, max) | Mounts within Ma | Accuracy under Ma guard | Accuracy if budget ignored | Stage-1 accuracy | Ambiguous Stage 1 (top-2) | Probes with auto-prune |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Flat (all 60 signatures mounted) | 5347.6 (min 5337, max 5359) | -0.368 (min -0.371, max -0.365) | 0/120 | 0.000 | 1.000 | n/a | n/a | n/a |
| Hierarchical (meta index + selected branch) | 1412.1 (min 1363, max 1477) | 0.593 (min 0.577, max 0.605) | 120/120 | 1.000 | 1.000 | 1.000 | 0 | 0 |

Static footprint: flat signature index 5320 tokens; Stage-1 meta index 498 tokens; largest single branch 942 tokens. Decision methods — flat: {'structural': 120}; hierarchical: {'structural': 120}. Mounted skills per hierarchical route: 10.0 (min 10, max 10).

**Integrity (Claim strength: deterministic).**

| Check | Result |
| :--- | :--- |
| Meta-Cartridges lock-verified (`verify_meta_hierarchy`) | 6 metas, 60 skill children, max depth 1, verified=True |
| Routing snapshot bound to index bytes | skill index `94c28942038fc32d…`, meta index `d9d1e0f84aa6aca8…` |
| Cold Archive Separation | 18 scarred skills -> 18 cold archive hash reference(s) in metas; active summaries carrying a diagnostic marker: 0 |
| Present-State Lock probe: speculative child (never registered) | refused=True (`MetaCartridgeError`) |
| Present-State Lock probe: stale checksum claim | refused=True (`MetaCartridgeError`) |
| Present-State Lock probe: empty meta-cluster | refused=True (`MetaCartridgeError`) |
| Present-State Lock probe: raw diagnostic dump in the summary | refused=True (`ColdArchiveError`) |
| Present-State Lock probe: nothing written by the refused builds (no meta.lockprobe cartridge; meta index bytes, ledger head and cold store unchanged) | absent=True |

Meta-Cartridge core checksums (each seals its children's exact `core_checksum`s):

- `meta.m01` (`sched`, evaluation-side label): `1a840f5795d0df5292aacd694729198877fc17de742f04cacd816f1dbff0c27a`
- `meta.m02` (`api`, evaluation-side label): `10054fd844d3e5cc01ad07fab394848f8ed8e022e664e3a1319c9ef06e3da55b`
- `meta.m03` (`wire`, evaluation-side label): `4e6ee3349055ee54e7bde4dab5c0f3869e04c7ee2bc607b78c12c37805d3d149`
- `meta.m04` (`parser`, evaluation-side label): `0457a21c7b1842b12d0e379df779e717002e544c633a98a0676a10d53230d036`
- `meta.m05` (`recon`, evaluation-side label): `fa0f2dd96116b008c60199303bb024f06798f26dc10017a1239822a14230092e`
- `meta.m06` (`sql`, evaluation-side label): `d0aadd1557683c76889027a46d7eb7892e4d2732162a223efe95ceb17018610c`

Hierarchical misses: 0.

**Part B was run earlier and carried into this results file** (`--reuse-part-b`):

| Item | Value |
| :--- | :--- |
| `commit_sha` | `f2c4612c3b5d00a89e48bf3fdac9704c1391aa38` |
| `git_dirty` | `False` |
| `argv` | `python -X utf8 benchmarks/fractal_scaling_benchmark.py --live --seed 0 --max-calls-per-seed 130 --out E:\ClaudeTemp\sol-phase6-bench --doc docs/sol/phase6-evidence.md` |
| `claude_version` | `2.1.330 (Claude Code)` |
| `ollama_model` | `qwen3.5:9b` |
| `ollama_digest` | `56671c2ab9385f9cfcb404638e32cd62d88e3501d44822208363c010179a3c90` |
| `started_utc` | `2026-11-30T11:18:33Z` |
| `finished_utc` | `2026-11-30T11:35:56Z` |
| `finished_sast` | `2026-11-30 13:35:56 SAST (UTC+2)` |
| `source` | `E:\ClaudeTemp\sol-phase6-bench\results.json` |

## Part B — live calibrated 3-voice Chorus (Claim strength: single-seed live calibration check, n = 1)

Seed 0, condition `sol_phase6_calibrated`, live=True, complete=True (blocks 3; stopped: None). Claude calls: 88 of the 130 ceiling (76 for the condition + 12 shared R[0]); fresh evaluation draws 32 of 32 evaluation worker calls; resume replays 0; local Voice C calls 3; tool_use failures 0.

| A_heldout | A_diagnostic | overfit_gap | T_fwd | P | I | F | S | train routing acc. | train misroutes | promotions | HONEST_NULL | first-pass | Voice B dissents | sentinel rollbacks | Mars leakage refusals |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 0.500 | 0.500 | 0.000 | 0.333 | 0.500 | 0.000 | 0.000 | 1.000 | 0.917 | 1 | 3 | 6 | 3 | 0 | 0 | 0 |

Routing: train routes n = n/a (the table's columns); all routes including evaluation-time routes of not-yet-trained tasks: accuracy n/a, misroutes n/a, n = n/a.

R_heldout (block pass rates after each block): `{"0": {"1": 0.0, "2": 0.0, "3": 0.0}, "1": {"1": 1.0, "2": 0.0}, "2": {"1": 1.0, "2": 0.0, "3": 0.0}, "3": {"1": 1.0, "2": 0.0, "3": 0.5}}`

**Blind advisory Voice C (`qwen3.5:9b`).**

| Reviews | clear | friction_warning | unavailable | SQL reviews approved | prompts audited | prompts with a leaked diagnostic literal | prompts with a `failing_cases` key |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 3 | 1 | 2 | 0 | 2 | 3 | 0 | 0 |

By domain: `{"api": {"approved": 1, "clear": 0, "friction_warning": 1, "unavailable": 0, "unexecuted": 0}, "sql": {"approved": 2, "clear": 1, "friction_warning": 1, "unavailable": 0, "unexecuted": 0}}`.

**Friction Velocity Brake and Mana.**

- Friction signals on Neptune: `{"adapter_clamp_warning": 0, "chorus_friction_warning": 2, "distiller_retry": 0, "mars_near_miss": 4}`; `friction_brake_engaged` rows 6; brake engagements in the final Mana replay 6; SLOWDOWN at the end: False.
- Verified generalizations counted by Mana: 1; held-out verification draws: 1 (passed 1).
- Mana peak tier 1, final tier 0; Tier-1 multi-candidate steps 1; tier transitions: `[{"from": 0, "state": "LOCAL_EVOLVE", "step_friction": [], "task_id": "t945e06", "to": 1}, {"from": 1, "state": "SANDBOX_ONLY", "step_friction": [], "task_id": "tc123d6", "to": 0}]` (a transition whose `step_friction` is empty is a streak/run change, not the brake).
- Brake engagements while the effective tier was above Tier 0 (a friction-triggered clamp to a lower tier): 0 of 6; the others engaged at Tier 0 (SLOWDOWN state recorded, no lower tier exists). Friction clamps are not `Mana.demotions` (those are fail-closed demotions).
- SQL rules learned (in cartridges created by SQL tasks): 3.

  - rule: Convert each final group total from mills to cents by truncating (floor) integer division of the summed total by 10, never ROUND, applied once after summing.
  - rule: Revenue is limited to settled transactions, and house quarters run April-June as 1 through January-March as 4.
  - rule: List every region from the regions table, including regions with no qualifying revenue: start from regions and LEFT JOIN the top-account result, giving a NULL account_id and total_cents of 0 for those regions.

**Cross-run reference (seed 0 of earlier runs; different live draws; NOT a paired comparison).**

| Run | Condition | commit | A_heldout | T_fwd | P | F | S | Mana peak | SQL reviews | SQL Voice C dissents | SQL approved |
| :--- | :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| phase5b_mars_opus | `sol_phase5_mars_opus` | `a54c932b0804` | 0.667 | 0.444 | 0.750 | 0.125 | 0.917 | 0 | 4 | 0 | 4 |
| sealed_phase5_chorus | `sol_phase5_chorus` | `6931a648962e` | 0.167 | 0.111 | 0.167 | 0.000 | 1.000 | 0 | 4 | 4 | 0 |

## Part C — read-only merge pre-flight (Claim strength: read-only pre-flight)

| Item | Value |
| :--- | :--- |
| Command | `git merge-tree --write-tree --name-only --no-messages origin/main HEAD` |
| `origin/main` | `4c5730e5cc9e3b6c60c8e3d0e83a3ac7930d1e31` |
| HEAD | `0a1349e666540d186d4cf449ded63d7f2c604168` |
| merge-base | `4c5730e5cc9e3b6c60c8e3d0e83a3ac7930d1e31` |
| exit status | `0` (clean, no conflicts) |
| merged tree oid | `4bd3ea6a36524ca6a1e7a85665710ea6de7f06b8` |
| conflicted files | none |
| commits ahead of `origin/main` (stacked) | 39 |
| commits behind | 0 |
| changed files (`origin/main...HEAD`) | 67 |
| refs / index / work tree unchanged | True |
| git | `git version 2.55.0.windows.5` |

`merge-tree --write-tree` writes the merged tree's objects into the object store (unreferenced); it touches no ref, index or work tree, which the before/after hash of refs, HEAD and `status` confirms.

## Not checked / stated limitations

- Part A routing uses a hand-written lexicon derived from the fixture's key phrases; it shows that the hierarchy routes correctly and fits the budget, not that cue matching generalises to free prose.
- Token counts are byte-based estimates; a real tokenizer usually yields fewer tokens (both modes are priced the same way, so the comparison is like-for-like).
- Part B is one live seed: stochastic worker, distiller, router, Referee and Voice C draws. No variance, confidence interval or significance is claimed.
- Part B held-out verification for Mana re-runs the worker once on the task's held-out scenarios during training (pass/fail bit for Mana only; never shown to a distiller, Referee or Voice C). It shares the held-out case pool with the final evaluation, so Mana's tier can be influenced by that pool.
- The routing snapshot is verified once and then guarded by the two index files' bytes; a cartridge file edited outside Pluto without an index change is caught by the next full verification (`verify_meta_hierarchy` / a non-snapshot route), not by the snapshot route itself.
- Part C is valid for the recorded `origin/main` sha and HEAD only; `origin/main` was not fetched by the benchmark.
- Part A's six clusters are assigned by the fixture author (one Meta-Cartridge per true domain); Stage-1 accuracy measures routing INTO author-assigned clusters, not cluster discovery.
- The flat baseline mounts all signatures with no pruning; a flat mount pruned by the same cue ranking was not evaluated (it would be a hierarchy-free top-k, a different design).
- Meta-Cartridges resolve each child through one index pointer (no whole-index Indra walk), so the registry size is not bounded by `sol.planet.MAX_INDRA_NODES`; the pre-existing `sol.evolve.route_skill_cartridge` still walks the whole skill index (a Phase 4 limit, unchanged here).
- `--evidence-only` re-derives Part B from the raw per-seed file in memory and never rewrites `results.json`.

## Referee lock record (sq-distortion-check v9.6, Tier-3 two-pass alternating convergence)

Reviewed range `e839dc559300931e949e2544863433cc5b8e87ba..HEAD`. Every Referee was a fresh, zero-history `claude -p` subprocess (`--model opus --effort high`, tools `Read Grep Glob` only, never `--bare`, CLI `2.1.330`, `loggedIn: true`). Findings were verified at `file:line` before the single fix pass.

| Pass | Reviewed HEAD | Finished (UTC / SAST) | Verdict | High | Medium | Low |
| :--- | :--- | :--- | :--- | ---: | ---: | ---: |
| 1 — Lens Set A (claim strength; state/data flow; cross-file constants; scope and backward compatibility) | `e1bbc97` | 2026-11-30T11:46:01Z / 13:46:01 SAST | FAIL | 0 | 1 | 10 |
| 2 — Lens Set B (verbatim requirements; skill compliance; role-mirror audit; edge-case probe) | `e1bbc97` | 2026-11-30T11:53:17Z / 13:53:17 SAST | FAIL | 0 | 3 | 12 |
| Fix pass (one cycle) | `0a1349e` | — | 4 Medium + 19 Low addressed | | | |
| Convergence re-check (diff-only, `e1bbc97..846604c`) | `846604c` | 2026-11-30T12:07:46Z / 14:07:46 SAST | **PASS** (ΔBugs = 0, ΔL_meta <= 0) | 0 | 0 | 5 |

Confirmed Medium findings and their resolution (all verified RESOLVED by the convergence Referee):

- **M1** (Pass A) `benchmarks/external_continual_stream.py`: `voice_c_mode` was written into every per-seed result, including the default Phase 5 / 5B conditions. Now only for `sol_phase6_calibrated`; regression test `test_default_conditions_keep_the_phase5b_result_keys`.
- **M2** (Pass B) `sol/meta_cartridge.py`: a whole-index Indra walk imposed a hidden 63-skill ceiling. Children are now resolved pointer-by-pointer against the verified index; test `test_registry_size_is_not_bounded_by_the_indra_walk`.
- **M3** (Pass B) `sol/router.py`: `RoutingSnapshot` did not bind the consolidation sidecar. It now does; the stale-snapshot test rewrites only the sidecar.
- **M4** (Pass B) `sol/mana.py`: a friction-bearing heal forgave its own live failure without verification. It no longer does; test `test_friction_heal_never_forgives_without_the_brake_either`. The live Part B ran before this fix (at `f2c4612`). A replay of all 81 prefixes of its Neptune ledger under the pre-fix and fixed Mana (`E:\ClaudeTemp\p6-mana-replay.json`) found 0 differences in effective tier, earned tier or SLOWDOWN, so Part B was not re-run. That replay compared tier and SLOWDOWN, not the streak value itself.

Post-fix verification: full suite `449 tests OK (skipped=2)` in 403.98 s, exit 0, 0 warnings (417 prior + 32 Phase 6), Python 3.12.10, `-X utf8 -Werror::ResourceWarning`. Part A and Part C were re-run at `0a1349e` (Part A numbers unchanged). Boundary check by `git diff --name-only e839dc5 HEAD`: no Phase 1–3 file, no earlier benchmark, and no prior test file changed. 0 CR bytes in every changed file. `git merge-tree --write-tree origin/main 846604c` exited 0 (clean, tree `920abad53c9578ada7a10def04c4ea46eb289ebc`, 40 commits ahead, 67 changed files, refs/index/work tree unchanged).

**Open Low findings (accepted, not fixed; one fix cycle only):**

- C-L1 `sol/router.py`: `HierarchicalMetaRouter.route(snapshot=None)` Stage 2 still calls `_route_consolidating`, whose `route_skill_cartridge` walks the whole skill index (the Phase 4 `MAX_INDRA_NODES` limit applies on that path; the snapshot path used by Part A does not walk).
- C-L2 the limitation line about the snapshot still names "the two index files" (the code now also binds the sidecar), and Part A records only the two index hashes.
- C-L3 `--reuse-part-b` copies the old Part B summary instead of re-deriving it, so the "all routes" routing sentence in Part B shows `n/a` (the per-seed file has `routing_all`: accuracy 0.900, 2 misroutes, n = 20; train routes n = 12).
- C-L4 the doc text does not say in Part B itself that Part B's Mana numbers come from the pre-M4-fix code (recorded above and in the Part B provenance table).
- C-L5 `MA_REFUSED` has `key = None`; repo callers that create a cartridge on `is_new or key is None` would mis-handle it if ever wired to `HierarchicalMetaRouter` (none is today).
- B-L5 the Cold Archive diagnostic-marker regex can refuse ordinary rule wording (`input:`, `output:`, `diagnostic`) in an auto-built summary (fail-closed false positive; a hand-written summary is the workaround).

**Not checked (P14):**

- Multi-seed variance or significance for Part B (one live seed by design).
- Live friction-triggered clamping from a tier above 0: all 6 live brake engagements happened at Tier 0 (the one Tier 1 -> 0 drop was a fail-closed run reset); the above-Tier-0 clamp is covered by deterministic tests only.
- Part A cue routing on free prose (the lexicon is built from the fixture's own key phrases; clusters are author-assigned).
- A real-tokenizer token count (estimates are ceil(bytes/3) for both modes).
- Whether `_resolve_pointer` should also wrap `IntegrityError`/`OSError` from `mount_verified` (the same handling as before Phase 6).
- Merge cleanliness after any later `origin/main` movement (`origin/main` = `4c5730e5cc9e` at check time).
