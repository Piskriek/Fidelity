# Sol Phase 3 evidence: Mercury gateway, Sol CLI, Indra's Net

Branch `claude/sol-phase3-mercury`, built on Phase 2B `9fb8a77221b360c36275184eeb644e941eb73206`. Code commit
`d7c28b408d9b9562c47fdf156f0e27fbafea6af6`; evidence commit `cf41bbee8df0af955f25c5610573681b897395f8`; the surgical
fix for Seam #1 and Lows #2-#7 is the commit that adds the "Surgical fix" section below (parent `cf41bbe`). Every
timestamp below is labelled UTC or SAST (UTC+2).

## Surgical fix: Seam #1 (MEDIUM) and Lows #2-#7

| # | Where | Fix | Regression test(s) |
| :--- | :--- | :--- | :--- |
| 1 | `sol/cli.py` `_dependency_pointers`, `sol/planet.py` `resolve_pointer_graph` | `reduce` writes each `depends_on` pointer's `sha256` as the dependency's `core_checksum`, read from a file `mount_verified` (`verify_live` + Saturn read) has just proven. The resolver still runs `mount_verified` at every hop (full-file integrity, untracked/missing/tampered targets refused), still refuses `ren.cartridge_id != target_cartridge` and cycles (structure first), then compares the pointer to the target's verified `core_checksum`. Handoff `pointer_hashes` stay the exact file SHA-256 (`IndraLink.live_sha256`). `sol expand` now appends the permanent `kintsugi_regression` note on HONEST_NULL through `earth.expand.record_kintsugi_regression` (Pluto CAS, `expected_prior_sha256`), re-mounts to prove the note is last and `core_checksum` is unchanged, and records it in the run report; a failed note exits 1 and is reported, never swallowed | `SeamOneTest.test_jubilee_prune_of_a_dependency_keeps_dependents_valid`, `SeamOneTest.test_kintsugi_on_honest_null_keeps_dependents_valid`, `SeamOneTest.test_a_failed_kintsugi_is_reported_and_exits_1`, `IndraNetTest.test_cycle_with_matching_core_checksums_is_still_a_cycle`, `IndraNetTest.test_commentary_change_keeps_the_pointer_valid`, `IndraNetTest.test_evolved_sibling_core_makes_the_pointer_stale` |
| 2 | `sol/planet.py` `validate_planet_obj` | `source_repo` is refused if it equals, contains or sits inside the workspace root or any write directory (`cartridges_dir`, `vault_dir`, `reports_dir`, `ledger_path` parent), checked both ways | `PlanetSchemaTest.test_refusals` (`source_is_cartridges_dir`, `source_is_ws`, `source_inside_vault`, `source_is_ledger_dir`, `source_inside_ws_root`; a disjoint sibling is accepted) |
| 3 | `mercury/router.py` `OllamaAdapter.respond` | Test only: a valid JSON body one byte over `max_response_bytes` is refused with the read-cap message, the read asks for exactly cap + 1 bytes, and a body exactly at the cap is accepted | `OllamaAdapterTest.test_valid_json_body_over_max_response_bytes_is_refused` |
| 4 | `sol/cli.py` `expand_plan` | Test only: a verify_live-valid new version of the primary lands between `mount_ib` and `resolve_pointer_graph`; the mount-vs-Indra comparison refuses it and nothing is logged as a run | `MountRaceTest.test_cartridge_change_between_mount_and_indra_fails_closed` |
| 5 | `mercury/router.py` (`compose_worker_prompt`, `parse_file_blocks`, `make_ba`, `token_counter`, `load_manifest`), `sol/cli.py` `_check_outputs` | `allowed` goes to `_check_allowed(allowed)` unwrapped, so a bare `str` such as `"ab"` is refused instead of being split into `('a', 'b')`; Sol's own output check refuses a bare `str` too | `MultiFileParserTest.test_bare_string_allowed_is_refused_not_split`, `MountRaceTest` (Sol layer) |
| 6 | `mercury/router.py` `_check_informational`, `_check_context` | Informational manifest keys are type-exact: `prompt_bytes` and `prompt_tokens_estimate` positive non-bool ints, `free_headroom_ratio` a number in [0, 1], `context` an object (at most 64 keys) of strings or lists of strings (export enforces the same), `exported` exactly `{utc, sast}` non-empty strings. Documented: hash-bound keys are `run_id`, `ka`, `allowed_paths`, `prompt_sha256` and the binding (`cartridge_id`, `cartridge_sha256`, `core_checksum`, `pointer_hashes`, `field_fingerprint`, `texture`, `spectrum_sha256`); the rest are informational, never compared | `HandoffTest.test_informational_manifest_keys_are_type_checked` |
| 7 | `sol/cli.py` `cmd_status` | `lstat`-only check that `vault_dir` (and the other workspace dirs) exists and is a real directory, not a symlink or junction: missing or invalid is `DEGRADED` (exit 4), nothing is created. A junctioned vault is already refused earlier by `load_planet` (exit 1) | `StatusWorkspaceTest` (missing vault, a file in its place, a junctioned vault; zero-write tree snapshots) |

Behaviour change from #1, stated: `core_checksum` seals only `core_invariants`, not pointers. When `base`'s core
changes, `score` re-points and evolves, but `score`'s own core is unchanged, so `round` (which points at `score`)
stays `[unchanged]`; Indra's Net still re-verifies every hop on each resolve
(`SolReduceTest.test_changed_dependency_re_points_its_dependents`). Under the new rule 7 pre-existing Phase 3 tests
failed: 3 only through the `IndraNetTest.track` helper, which built file-SHA pointers (multi-hop chain, max-depth,
diamond), and 4 that asserted the old rule directly. The helper now returns `core_checksum`. The 4 were updated:
`test_reduce_all_orders_topologically_and_binds_pointers`, `test_changed_dependency_re_points_its_dependents`,
`test_full_lifecycle` (its HONEST_NULL now also appends a Kintsugi note, so the ledger ends `commentary_appended`,
`telemetry_recorded`) and `test_evolved_sibling_makes_the_pointer_stale` (split into the commentary-keeps-valid and
core-evolution-stales tests).

Mutation check (each fix reverted in turn, the named tests re-run, the file restored): unbounded `read()` (M12),
`>=` read-cap off-by-one, dropped mount-vs-Indra check (M17), file-SHA pointer in `reduce`, file-SHA compare in the
resolver, Kintsugi disabled, one-way containment, `tuple(allowed)` wrap, no informational check, no status dir check.
10 of 10 killed.

## What was added (strictly additive)

| File | Role |
| :--- | :--- |
| `mercury/router.py` | Typed `MercuryRequest`/`MercuryResponse` envelopes; the strict multi-file `=== FILE: <relpath> ===` parser; `HandoffAdapter`, `OllamaAdapter`, `FixtureAdapter` (NON-LIVE); `make_ba` into Earth's Mars staging |
| `sol/planet.py` | `planet.json` (`sol-planet-v1`) loader and validator; read-only source loading (`git cat-file` at a pinned commit, or guarded working files); `resolve_pointer_graph` (Indra's Net) |
| `sol/cli.py`, `sol/__main__.py` | `python -m sol init / reduce / expand / jubilee / status` |
| `tests/test_mercury_router.py`, `tests/test_sol_cli.py` | 58 new tests |

`git diff 9fb8a77 HEAD --stat` touches only these files plus this document. No file under `schemas/`, `neptune/`,
`pluto/`, `venus/`, `earth/`, `bob/`, `benchmarks/` or any existing test changed.

Guards reused, not re-implemented: `verify_live` + `read_verified_cartridge` agreement (`mount_ib`,
`sol.planet.mount_verified`), `archive_and_replace` with `expected_prior_sha256` (through `reduce_to_cartridge`),
Earth's Ma guard (`>= 30%` free headroom, which counts the mounted Indra's Net block), the Phase 2B `check_run_id`,
`handoff_ka_from_json`, `ka_for_handoff`, `ka_for_ollama`, `OllamaWorker.build_payload`/`extract`, `read_blob`,
`resolve_commit`, the pre-`expand` prompt-drift refusal, and Earth's NTFS-junction refusal for staging and promotion.

## Unit and integration suite (Check 12)

Surgical fix (Seam #1 + Lows #2-#7), same command and environment: `Ran 265 tests in 23.773s`, `OK (skipped=1)`,
exit 0, 0 lines containing "warning" (2026-11-29 21:21:05Z to 21:21:29Z UTC; 23:21:05 to 23:21:29 SAST). 265 = the
254 below + 11 new regression tests. The one skip is still the pre-existing POSIX-FIFO test.

Original code commit (`d7c28b4`). Command (Sol, Windows, Python 3.12.10, `TEMP=TMP=TMPDIR=E:\ClaudeTemp`, `PYTHONDONTWRITEBYTECODE=1`):

```text
"C:\Users\RAMPAGE\AppData\Local\Programs\Python\Python312\python.exe" -X utf8 -Werror::ResourceWarning -m unittest discover -s tests -t . -p "test_*.py" -v
```

Result on the code commit: `Ran 254 tests in 20.631s`, `OK (skipped=1)`, exit 0, 0 lines containing "warning"
(2026-11-29 20:52:12Z to 20:52:33Z UTC; 22:52:12 to 22:52:33 SAST). 254 = 196 Phase 1/2 tests + 58 Phase 3 tests.
The one skip is the pre-existing POSIX-FIFO test. CR bytes: 0 in every new file.

## Live read-only Indra's Net smoke v2 against GolfManager2027 (after the Seam #1 fix)

Same source pin (`F:\Repos\GolfManager2027` at `abbf4ce7ddeb38baa2c9ed27f41f8fa209800e00`, every byte from
`git cat-file blob`), same two targets declared boot-first, fresh workspace `E:\ClaudeTemp\sol-phase3-smoke-v2`
(outside this repo, not committed). Run 2026-11-29 21:22:16Z to 21:22:19Z UTC (23:22:16 to 23:22:19 SAST).

| cartridge_id | core_checksum | Cartridge file SHA-256 | Invariants |
| :--- | :--- | :--- | :--- |
| `gm27_career_travel` | `4d99bec57bd18a6700649b77cea34a59b4959ab086e042437645e7a47eceb79f` | `d838c1771227f909ab3ec629e03c66f0eeafb9a11ac37906c129e91f440e5deb` | 15 |
| `gm27_career_boot` | `3643989d16392d64801fd844baf35c1ef18df2a8b6663391102ec7d00e591827` | `62945699b5034a7708c8079f2bd1b799e58821677dca99133cb305d465156c22` | 6 |

Both `core_checksum` values equal the v1 run below; the file SHA-256 values differ because the files carry a fresh
`isnad` timestamp and, for boot, the new pointer value. The blob SHA-256 values (`travel.ts` `110d6695…a9acb`,
`career-travel.test.ts` `f47f8625…92810`, `boot.ts` `f21a1d42…6a948`) were re-derived with `git cat-file blob` and
match the reduce report.

Refreshed pointer evidence: `gm27_career_boot.pointers[0] = {target_cartridge: gm27_career_travel, relation:
depends_on, sha256: 4d99bec5…eb79f}`, which is `gm27_career_travel`'s `core_checksum` and is not its file SHA-256.
The resolver prints `pointer sha256 4d99bec5…eb79f == core_checksum; live file sha256 d838c177…5deb verified`, and Bob's
Jubilee reports `ok via core_checksum`. The handoff manifest still pins the exact file:
`pointer_hashes = [{source: gm27_career_boot, target: gm27_career_travel, sha256: d838c177…5deb}]`.

| Step | Exit | Result |
| :--- | :--- | :--- |
| `reduce --all` | 0 | order `gm27_career_travel -> gm27_career_boot`; a second `reduce --all` gave 2 `[unchanged]` |
| `status` | 0 | `verdict: OK`; workspace tree hash identical before and after (zero writes) |
| `expand --adapter handoff-export` (boot) | 0 | prompt `9abf835e…9b98`, 4464 bytes, about 1488 tokens, free headroom 0.9361; no model answered it |
| `jubilee` | 0 | `OK`, tracked 2, verified 2, missing 0, failed 0, pointers ok 1, flagged 0, pruned 0, `jubilee_completed` seq 3 |
| `status` (final) | 0 | `verdict: OK`, `jubilee: last OK at seq 3`; zero writes |

GolfManager2027 after the run: `HEAD` (`abbf4ce7…`), `git --no-optional-locks status --porcelain` (the same 28
entries of its own) and the `stat` of `.git/index`, `travel.ts` and `boot.ts` were identical to before.
`find -newermt 2026-11-29T21:22:16Z` (excluding `node_modules`) listed no file. An independent `sha256sum` of both cartridge files matches the table.

## Live read-only Indra's Net smoke against GolfManager2027 (v1, before the Seam #1 fix)

This run used the original file-SHA pointer rule; the v2 run above supersedes its pointer evidence.

Source: `F:\Repos\GolfManager2027` pinned at `abbf4ce7ddeb38baa2c9ed27f41f8fa209800e00` (the working tree had 28
uncommitted entries of its own; every source byte came from `git cat-file blob`, so none of them leaked in).
Workspace: `E:\ClaudeTemp\sol-phase3-smoke` (outside this repo, not committed). Run 2026-11-29 20:53:06Z to
20:57:51Z UTC (22:53:06 to 22:57:51 SAST).

Targets (declared boot-first on purpose; `reduce --all` ordered `gm27_career_travel -> gm27_career_boot`):

| cartridge_id | Sources (blob SHA-256) | core_checksum | Cartridge file SHA-256 | Invariants |
| :--- | :--- | :--- | :--- | :--- |
| `gm27_career_travel` | `src/game/golf/career/travel.ts` `110d6695…a9acb`, `tests/career-travel.test.ts` `f47f8625…92810` | `4d99bec57bd18a6700649b77cea34a59b4959ab086e042437645e7a47eceb79f` | `28afddf39627e36e8788bebc362c90e2f3d374a44eaf6827fb54b8807281bca4` | 15 |
| `gm27_career_boot` (`import … from './travel'`) | `src/game/golf/career/boot.ts` `f21a1d42…6a948` | `3643989d16392d64801fd844baf35c1ef18df2a8b6663391102ec7d00e591827` | `8c9aedd2be6c4f0af6450b56ee131181c3e1cc9cfa4ab7b9e55f45814a090b99` | 6 |

Pointer verification: `gm27_career_boot.pointers[0] = {target_cartridge: gm27_career_travel, relation: depends_on,
sha256: 28afddf3…81bca4}`, equal to an independent `sha256sum` of `gm27_career_travel.saturn.json`, to Bob's Jubilee
check (`ok via file_sha256`) and to the resolver's live hash. The three blob hashes were re-derived with
`git cat-file blob … | sha256sum` and match the reduce report. A second `reduce --all` reported both `[unchanged]`.

`sol status` (exit 0, `verdict: OK`): ledger chain OK; both cartridges `verify_live OK`; `indra gm27_career_boot: 1
verified link(s), 1 sibling(s)`; no telemetry yet. A file-tree hash of the workspace before and after `status` was
identical (zero writes).

`sol expand --adapter handoff-export` for `gm27_career_boot` (exit 0): prompt `0f4ed0ce…e8f9`, 4564 bytes, about 1522
tokens, free headroom 0.9360. The Spectrum held only `indra/gm27_career_boot.indra.json`; its one sibling entry has
exactly the keys `cartridge_id`, `core_checksum`, `core_invariants`; no raw `travel.ts` source is in the prompt. No
model answered this bundle (see Not checked).

`sol jubilee` (exit 0): `OK`, tracked 2, verified 2, missing 0, failed 0, pointers ok 1, flagged 0, pruned 0,
`jubilee_completed` seq 3. The final `sol status` (exit 0) shows the Jubilee at seq 3 and `verdict: OK`.

GolfManager2027 after the run: `HEAD`, `git --no-optional-locks status --porcelain` and the `stat` of `.git/index`,
`travel.ts` and `boot.ts` were identical to before, and `find -newermt 2026-11-29T20:53:06Z` (excluding
`node_modules`) listed no file.

## Design choices not fixed by the brief

1. Exit codes: `0` OK/PASS/EXPORTED, `1` refused or error, `2` usage (argparse), `3` HONEST_NULL, `4` DEGRADED.
2. A cartridge lives at `<cartridges_dir>/<cartridge_id>.saturn.json`, the same convention as Bob's `pointer_dir`.
3. Indra's Net pointers bind the dependency's verified `core_checksum` (Seam #1 fix; originally the live file
   SHA-256). Full-file integrity is still proven at every hop by `verify_live`, and handoff manifests still pin each
   sibling's exact file SHA-256. A commentary-only change (a Jubilee prune, a Kintsugi note) no longer stales
   dependents; a change to a sibling's core does, until `reduce --all` re-points them in dependency order.
4. The resolver checks graph structure (cycles) before hashes: `core_checksum` seals only `core_invariants`, so two
   cartridges can point at each other with matching hashes, and only the structural check refuses such a cycle.
5. `reduce --target X` reduces only X, and X's dependencies must already be live; `--all` reduces everything.
6. Sources and the Spectrum are copied into a scratch directory under `TEMP` and removed after each command.
7. Spectrum default: the Indra's Net block plus the target's `test_files`. Sources are withheld unless pinned with
   `--spectrum-file` (which must name a file the target declares).
8. The Fravashi Field is `output_set` + `lf_only` plus Earth's texture check. Sol has no invariant checks, so every
   invariant is reported as unchecked, never as verified.
9. `sol expand` records a permanent `kintsugi_regression` entry on HONEST_NULL (Seam #1 fix; originally disabled).
   It changes the cartridge's file SHA-256 but not its `core_checksum`, so dependents stay valid (choice 3).
10. Handoff: bundles go to `<reports_dir>/handoff/`. Consume needs `--run-id`, and it rebuilds `Ka` from the same
    flags as the export, which must match the manifest exactly (type-exact).
11. Flags beyond the brief: `init --commit`; `expand --run-id`, `--spectrum-file`, `--max-depth`, `--context-window`,
    `--max-output-tokens`, `--output-tokens`, `--model`, `--ollama-host`, `--num-ctx`, `--timeout-s`; and an optional
    `indra_max_depth` in `planet.json`.
12. `planet.json` holds only a full 40-hex commit. `init --commit` resolves a short SHA with a read-only `rev-parse`.
13. `--adapter ollama` always probes `/api/tags` first. An unreachable server or a missing model is refused (exit 1)
    with nothing logged.
14. `[reading]` The brief's "`earth.expand.run_expand`" is read as `earth.expand.expand` (`run_expand` exists only in
    `benchmarks/`).
15. One private name is imported: `earth.expand._TEXTURE_SUFFIXES`, so Earth stays the only texture table.
16. Mercury parser: any line starting with `=== FILE:` is treated as a header, so an output file cannot contain such
    a line. Header paths must match exactly. Allowed paths must be unique case-insensitively (NTFS).
17. `status` is DEGRADED for an absent or broken ledger, a missing or non-directory workspace dir (`vault_dir`
    included; checked with `lstat` only, never created), a target not reduced or failing `verify_live`, an invalid
    Indra's Net, or a tripped breaker. `jubilee` refuses to run (and never creates) a missing ledger.

## Not checked (P14)

- No live model run in Phase 3. Ollama was tested only with mocked openers. Handoff consume was tested only with
  hand-written fixture replies. The GM27 bundle was exported but no model answered it.
- The surgical fix's mutation check covered only the 10 mutants listed above, not a full mutation run.
- No council or fresh-reader review. The brief required a single agent, so the multi-agent council and the
  Coach/Referee separation in `sq-distortion-check` (P10) were not done. This work has only been reviewed by its
  author.
- Windows only. POSIX and macOS were not run. Symlinks are refused through the Phase 2B regular-file guard and
  `os.path.islink`, but the Phase 3 suite only creates junctions, not symlinks (no Developer Mode).
- Concurrency: two `sol` processes on one Planet were not tested. Ledger appends are locked (Phase 2B), but two
  reduces of one target racing each other were not exercised.
- Caps not exercised: `MAX_INDRA_NODES` (64), the Spectrum's 256 KiB cap, and graphs deeper than 3.
- The GM27 gate (tsc + node tests) is not part of Sol. Sol's Fravashi checks are structural only.
- Whether the extracted invariants mean anything was not judged; they remain review obligations.
- `git worktree add` wrote worktree metadata into the shared git directory of `E:\fidelity-janus-mvp`'s repository,
  which creating the worktree requires. No tracked file there changed.
