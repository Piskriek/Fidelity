# Sol Phase 3 evidence: Mercury gateway, Sol CLI, Indra's Net

Branch `claude/sol-phase3-mercury`, built on Phase 2B `9fb8a77221b360c36275184eeb644e941eb73206`. Code commit
`d7c28b408d9b9562c47fdf156f0e27fbafea6af6`. Every timestamp below is labelled UTC or SAST (UTC+2).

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

Command (Sol, Windows, Python 3.12.10, `TEMP=TMP=TMPDIR=E:\ClaudeTemp`, `PYTHONDONTWRITEBYTECODE=1`):

```text
"C:\Users\RAMPAGE\AppData\Local\Programs\Python\Python312\python.exe" -X utf8 -Werror::ResourceWarning -m unittest discover -s tests -t . -p "test_*.py" -v
```

Result on the code commit: `Ran 254 tests in 20.631s`, `OK (skipped=1)`, exit 0, 0 lines containing "warning"
(2026-11-29 20:52:12Z to 20:52:33Z UTC; 22:52:12 to 22:52:33 SAST). 254 = 196 Phase 1/2 tests + 58 Phase 3 tests.
The one skip is the pre-existing POSIX-FIFO test. CR bytes: 0 in every new file.

## Live read-only Indra's Net smoke against GolfManager2027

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
3. Indra's Net pointers bind the dependency's live **file** SHA-256, as the brief asks. Bob's Jubilee also accepts a
   `core_checksum` match; the resolver does not. So any new version of a sibling, commentary included, makes its
   dependents' pointers stale until they are re-reduced; `reduce --all` does that in dependency order.
4. The resolver checks graph structure (cycles) before hashes: with file-hash pointers a real cycle can never carry
   matching hashes, so checking hashes first would hide every cycle behind a "mismatch".
5. `reduce --target X` reduces only X, and X's dependencies must already be live; `--all` reduces everything.
6. Sources and the Spectrum are copied into a scratch directory under `TEMP` and removed after each command.
7. Spectrum default: the Indra's Net block plus the target's `test_files`. Sources are withheld unless pinned with
   `--spectrum-file` (which must name a file the target declares).
8. The Fravashi Field is `output_set` + `lf_only` plus Earth's texture check. Sol has no invariant checks, so every
   invariant is reported as unchecked, never as verified.
9. `sol expand` does not record a Kintsugi entry on HONEST_NULL. That would change the cartridge's file SHA-256 and
   stale every dependent pointer (choice 3).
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
17. `status` is DEGRADED for an absent or broken ledger, a target not reduced or failing `verify_live`, an invalid
    Indra's Net, or a tripped breaker. `jubilee` refuses to run (and never creates) a missing ledger.

## Not checked (P14)

- No live model run in Phase 3. Ollama was tested only with mocked openers. Handoff consume was tested only with
  hand-written fixture replies. The GM27 bundle was exported but no model answered it.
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
