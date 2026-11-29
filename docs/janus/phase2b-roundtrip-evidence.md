# Janus Phase 2B: live GM27 round-trip evidence (handoff worker)

One live run of `benchmarks/golf_manager_roundtrip.py` (`--mode export-bundle`, then `--mode consume-response`)
against GolfManager2027's `src/game/golf/career/travel.ts`, with the reply produced by a brand-new external model
session. Sanitized: no local paths beyond the repo-relative ones, no reply text, no account details. Source of every
value below: the run report `reports/gm27-handoff-20261129T190704Z.json` and its `gemini_handoff_bundle.json`
manifest in the isolated bench workspace, read read-only on 2026-11-29.

## Provenance

| Item | Value |
| :--- | :--- |
| Run id | `gm27-handoff-20261129T190704Z` |
| Source repo commit | `GolfManager2027@abbf4ce7ddeb38baa2c9ed27f41f8fa209800e00` |
| Harness commit | `fidelity@b81999cfaaea3201ea9f4f1c4338a865c573979c` (`fidelity_dirty: false`) |
| Target | `src/game/golf/career/travel.ts`, pinned test `tests/career-travel.test.ts` (7 tests) |
| Pinned test sha256 | `f47f8625288cef358b180cbbf74d0cb778e2e44fab28738b6b33d9147a592810` |
| Pinned preload sha256 | `tests/setup-en-us.cjs` `ec5202e82ab5d894f24c33324fbecdc815165b40f8c7e0181e4ba51a9af29c78` |
| Cartridge `core_checksum` | `4d99bec57bd18a6700649b77cea34a59b4959ab086e042437645e7a47eceb79f` (15 `core_invariants`) |
| Cartridge file sha256 | `5d4cdd1a776dc98ff54c9e666aeb3510b7042d2b05c1d0e1ab39605cd0b52bd2` |
| Field fingerprint | `f1c54fd0155dfe3c5eb123f475c3a440ed6156a893cd797e69c6951a021a61fa` |
| Prompt sha256 | `3d447dc58a04aee73f2f76a76e7e656228b40b2234b23324dec916814a95e655` (9,080 bytes) |
| `reply.txt` sha256 | `963e0ea67622787b801935de482e2cdda1ea9f068eaba337e4f9633d6e1e0da0` (4,919 chars; the archived `responses/<run_id>.txt` hashes the same) |
| Rebuilt module sha256 | `9c03560b95efcb67de4fc76dae6647ba4e9f328e151d468df05971bed1058941` |
| Ka | window 1,048,576 (assumed), max output 65,536, `max_cost` 1.0, `timeout_s` 60.0 |
| Gate toolchain | TypeScript 5.9.3, esbuild 0.28.2, Node v22.23.2 (the source repo's own `node_modules`) |
| Exported | 2026-11-29T19:07:06Z (2026-11-29 21:07:06 SAST) |
| Consumed / reported | 2026-11-29T20:17:57Z (2026-11-29 22:17:57 SAST) |

## Verdict

| Check | Result |
| :--- | :--- |
| Verdict | **PASS** (end stage `ase`, 0 failures) |
| Control gate on the reference module | `tsc` 0 diagnostics; `node:test` 7/7 |
| `output_set` | PASS (only `src/game/golf/career/travel.ts` staged) |
| `purity` | PASS (no import/require/process/eval/timer use) |
| `tsc_strict` | PASS: 0 diagnostics (strict, `noUnusedLocals`, `noUnusedParameters`) |
| `pinned_node_tests` | PASS: `node:test` exit 0, 7 tests, 7 pass, 0 fail (pre-registered 7/7) |
| Invariants | 13/13 module invariants (API surface of the rebuilt module) + 2/2 structural (pinned test bytes, staged path); 0 unchecked |
| Bob guna | clarity **1.0000**, churn **0**, drag **4667.0** (3,027 prompt + 1,640 output tokens), `zero_delta` false |
| Breaker | not tripped (`continue`) |
| Jubilee | **OK** (ledger event seq 4) |
| Kintsugi | none (no HONEST_NULL) |
| Ma pre-flight | free headroom 0.9346 (>= 0.30 required) |

The `13 + 2` split is the Phase 2B referee Low #4 breakdown. The report at `b81999cf` predates that field and lists
the 15 invariant checks individually; the split was recomputed from those checks with the polish commit's
`invariant_breakdown`. The same commit's `check_run_id` and `handoff_ka_from_json` accept this run's manifest
unchanged (checked read-only).

## Not Checked

- **Ollama worker:** `UNEXECUTED` in this run. No local-model round trip is claimed.
- **Token counts:** both handoff counts are estimates, not measurements. The 3,027 prompt tokens are a
  conservative bytes/3 estimate, and the 1,640 output tokens are estimated too (`tokens_measured: false`;
  `--response-output-tokens` was not passed). The 1,048,576-token window is an assumption, not the external
  session's verified limit, so `drag` and the headroom ratio are only as exact as those estimates.
- **What was pasted:** the consume step checks the prompt it renders against the exported SHA-256. It cannot see
  what the operator pasted into the external session, or which model and version answered. The report records the
  worker only as `handoff reply (reply.txt)`; the operator reports it was a fresh Gemini session.
- **Platform:** the run was Windows only (Sol, Node v22.23.2). No Linux or macOS run, and no other Node major.
- **Containment:** Node 22's permission model limits file reads, child processes and worker threads. It does not
  restrict the network and is not a hostile-code sandbox. Model code only runs after `output_set` and lexical
  `purity` pass.
- **Repeatability:** one run, one reply. No variance across sessions or seeds is claimed.
