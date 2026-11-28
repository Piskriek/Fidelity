# T2 - Producer seam discovery (read-only, one lens)

Root R = `C:\Users\Pierro\AppData\Local\Temp\claude\278cd9609e2073c7\24e516ff-aafb-492e-9f52-c95999a26d68\scratchpad\fidelity-main-4c5730e5`. Paths below are relative to R.

## Headline

Nothing in this copy streams. No WebSocket, EventSource or `text/event-stream` appears anywhere (grep). The engine polls a path that no file here serves. A new trajectory payload needs a new route or file, not an existing stream.

## 1. `packages/triad-369/src/arena_fractal_bridge.mjs`

- **Transport:** HTTP (`node:http`) on `127.0.0.1:5196` (lines 37-38; env overrides). Also JSON files in `bridge/sync` via `writeAtomic` (54-68, 94, 126). Stdout only at startup (219).
- **Port 8791** receiver exists (223) but listens only when `ARENA_ENABLE_LEGACY_RECEIVER=1` (253-257).
- **Routes:** `GET /api/tetra/status` returns the holon (169-173). `POST /api/tetra/query` queues one inquiry (175-190, `dispatchTetraQuery` 131-151). `POST /api/tetra/arena_recv` is refused unless `ARENA_ALLOW_UNVERIFIED_CALLBACK=1` (192-196).
- **Schema:** `tetrahedral-holon-v2` (116). Nodes are `status: 'unverified'` (108). Twelve flows with `active: null` (110-114). `coherence: null` (119). All invariants `null` (122).
- **Frequency:** a `setInterval` every 5000 ms recomputes and rewrites `tetrahedral_holon.json` (260-264, 126). Each `/status` request does the same (170).
- **Consumer:** none in this copy. The header names the Node 1-4 bridge (2-3). `ARENA_NODE_BUS.md:123` points to `TRIAD_API.md`, which I did not check.
- **Link to `FractalStreamBridge.ts`:** none. The engine polls the relative path `/api/bridge/status` (`apps/fractal-engine/src/stream/FractalStreamBridge.ts:33`). That string appears nowhere else in the copy.
  - `parts_up` "n/m": engine reads it (`FractalStreamBridge.ts:38`). The holon has no such key (115-125). Incompatible.
  - `tv.power.our_input_active`: engine reads it (39). The bridge never emits it. Incompatible.
  - `coherence` and `loss`: engine uses constants 0.96 and 0.02 when connected (40-41), or simulated values (44-51). The bridge emits `coherence: null` (119). Incompatible.
  - Engine sets `connected: true` even on the simulated branch (48). Its status is not evidence.
- **Import risk:** line 12 imports `./bridge_paths.mjs`. That file is absent from the copy, so the bridge does not load from this copy.

## 2. `triad_mesh.mjs` and `evidence.mjs`

- **`evidence.mjs` labels:** `measured` (23, 32), `symbolic` (48), `not_measured` (51). `fileEvidence` takes the JSON `at` field or the mtime (9-15, 18-23). `commandEvidence` gives latency and age (27-32). `flow()` carries its evidence (36-37).
- **Freshness hazard:** `freshMs` has no default. If omitted, `freshMs/1000` is NaN and `fresh` is always false (22, 32).
- **Importers:** none in this copy. Grep for an import of `evidence`, `triad_mesh` or `arena_fractal_bridge` finds none.
- **`triad_mesh.mjs`:** does not import `evidence.mjs`. Probes SSH and `os` directly (64-66, 84-85). FTLE comes from a single latency value (116-117). Fallback FTLE 0.010 (249). Hard-coded `status: 'active'` and `'live'` bridges (240-311, 308-311). `ftle_independently_verified: true` set after one probe (201). Its own doc calls it experimental (`ARENA_NODE_BUS.md:117`).
- **Recommendation:** a new payload should label each value `measured` (with `at`, `age_seconds`, `fresh`), `symbolic`, or `not_measured`, and use `null` where nothing is defensible (`ARENA_NODE_BUS.md:79`). Do not copy the labels in `triad_mesh.mjs`.

## 3. `tools/fidelity_fractal.py`

- **Schemas:** `fidelity-invariant-card-v1` (28), `fidelity-fractal-seed-v1` (29), `-regrow-v1` (30), `-cycle-v1` (31), `fidelity-model-task-v1` (32). The Node-side request is `arena-reasoner-request-v1` (973).
- **Output is one-shot JSON:** written to stdout or an `--output` file, atomically via temp file and `os.replace` (1031-1046). Pretty-printed, `allow_nan=False` (1033). No socket or HTTP. Subprocess pipes only (121-187).
- **Seed core:** `schema, r0, r1, source, coverage` (632). Seal is SHA-256 and CRC-32, scoped "not authentication" (642-645).
- **No time, step or perturbation field** exists in any schema. Extracted numbers are candidates (312-330). Findings carry `computed_by_code` (912, 916), `status: review_required`, and `independent_model_review: not_established` (919-920). That label set differs from `evidence.mjs`.
- **CLI:** `seed`, `reduce`, `cycle`, `regrow`, `arena-reasoner` (1063-1083). No trajectory command.
- **Tests:** `tools/test_fidelity_fractal.py` (ENGINE at line 22). Relevant cases: output safety (342) and the Node-4 round trip (452).

## 4. Seam options

No existing transport fits a trajectory. The nearest is the `/api/tetra/status` pattern (169-173), which serves a file-backed JSON object.

**Option A (recommended): Python producer writes a file, Node serves it on one new route.**
- Python: new schema constant beside 28-31, new subcommand in argparse (1063-1083) and dispatch (1085-1106), output via `_write_result` (1031-1046). Keep `_ensure_output_distinct` (1026-1028) covering the new input.
- Node: new branch in the route block (169-190), before the 404 at 214-215. Update the route list at 215.
- Engine: new fetch next to `pollBridge` (`FractalStreamBridge.ts:26-62`). Keep the existing fallback separate.
- Risks: restore `bridge_paths.mjs` (line 12) first. The server is unauthenticated and loopback-only (38, 219). Browser cross-origin access needs `ARENA_BRIDGE_CORS_ORIGIN` (160). The engine's relative path is same-origin only, and the serving side is not in the copy.
- Tests: no JS tests exist for this code. Add Python cases beside 342 and 452.

**Option B: Node producer writes `bridge/sync` JSON (`writeAtomic`, 54-68), read by the same new route.**
- Risks: `ARENA_NODE_BUS.md:7` says anything committed to the bus is public git history. `ARENA_NODE_BUS.md:9` says the slots are single and overwritten. Per-step data should not go there. `writeAtomic` falls back to a non-atomic write after five failed renames (60-66).

**Option C: reuse `triad_telemetry.json`.** `syncLocalTriadTelemetry` keeps unknown keys (`...existing`, 78), so a key would survive. It is the same public, single-slot file as B. Not recommended.

## Not checked

- Did not run any code, and made no edits or git operations.
- Read `fidelity_fractal.py` only at the header, the output and CLI blocks (1-50, 900-1115), and grep hits elsewhere. Lines 50-900 are unread.
- Did not read `arena_node.mjs` beyond the signatures at 191 and 237.
- Did not open `test_fidelity_fractal.py` beyond the names and two cases.
- Did not check `TRIAD_API.md` or `density_bridge.mjs`. The latter is named in `docs/FIDELITY_AI_MODE.md:151` but is absent from the copy.
- Did not read `main.ts` beyond lines 100-115.
- `packages/triad-369/test/` does not exist in the copy.

## Table

| item | file:line | finding |
|---|---|---|
| Bridge transport and port | packages/triad-369/src/arena_fractal_bridge.mjs:37-38 | HTTP on 127.0.0.1:5196, unauthenticated |
| Legacy receiver | arena_fractal_bridge.mjs:253-257 | off unless env set |
| Holon schema and nulls | arena_fractal_bridge.mjs:116, 108, 110-114, 119, 122 | tetrahedral-holon-v2; coherence and invariants null |
| Refresh cadence | arena_fractal_bridge.mjs:260-264 | 5 s rewrite |
| Missing import | arena_fractal_bridge.mjs:12 | bridge_paths.mjs absent from copy |
| Engine poll path | apps/fractal-engine/src/stream/FractalStreamBridge.ts:33 | /api/bridge/status, no producer in copy |
| Field mismatch (parts_up) | FractalStreamBridge.ts:38 vs arena_fractal_bridge.mjs:115-125 | incompatible |
| Field mismatch (tv.power) | FractalStreamBridge.ts:39 | bridge never emits it |
| Simulated treated as connected | FractalStreamBridge.ts:48 | status not evidence |
| Evidence kinds | packages/triad-369/src/evidence.mjs:23, 32, 48, 51 | measured / symbolic / not_measured |
| Freshness default hazard | evidence.mjs:22, 32 | freshMs omitted gives fresh false |
| evidence.mjs importers | none in copy | unused by current code |
| Mesh labels | triad_mesh.mjs:201, 240-311, 249 | hard-coded live/active; fallback FTLE |
| Mesh evidence | triad_mesh.mjs:138 | verifiedAt without evidence object |
| Python schemas | tools/fidelity_fractal.py:28-32 | seed, regrow, cycle, model task |
| Python output | fidelity_fractal.py:1031-1046 | one-shot atomic JSON, no stream |
| Seed fields and seal | fidelity_fractal.py:632, 642-645 | no time or step fields |
| Python CLI | fidelity_fractal.py:1063-1083 | no trajectory command |
| Streaming transports in repo | whole copy | none found (WebSocket, EventSource, SSE) |
| Tests | tools/test_fidelity_fractal.py:342, 452 | Python only; no JS tests for these modules |
| Bus public and single-slot | docs/ARENA_NODE_BUS.md:7, 9 | per-step data should not go there |
