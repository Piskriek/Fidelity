# T1 engine seam: what apps/fractal-engine accepts and how it reaches the screen

Base: `C:\Users\Pierro\AppData\Local\Temp\claude\278cd9609e2073c7\24e516ff-aafb-492e-9f52-c95999a26d68\scratchpad\fidelity-main-4c5730e5\apps\fractal-engine\` (abbreviated `FE\` below). All 16 listed files were read. No code was run.

## 1. Inputs accepted from outside

There is one payload path: a polled GET.

- `FE\src\stream\FractalStreamBridge.ts:28` throttles polling to 3000 ms (early return before any write).
- `:33` fetches `/api/bridge/status` with a 1000 ms timeout. No WebSocket, postMessage, file read, or URL parameter exists in these files.
- `:35` calls `res.json()`. There is no schema check.
- Fields read: `data.parts_up` (`:38`, expects a string like `"12/12"`, then `parseInt` of the part before `/`; NaN is not guarded) and `data.tv?.power?.our_input_active ?? true` (`:39`).
- The ok branch hard-codes `coherence: 0.96` and `loss: 0.02` (`:40-41`). The payload does not set either value.
- A null or non-ok response, or a throw inside the try, falls back to a simulated sine stream (`:43-53`, time from `performance.now()` at `:27`). A throw is swallowed silently (`:55-57`) and the previous status is kept.
- Non-finite values: parseInt can give NaN in `daemonsUp` (`:38`). Nothing in these files reads `daemonsUp`, `tvInputActive` or `connected`, so NaN cannot reach a rung or the harness from the payload.
- Writes into the harness (`:60-61`): `x[14] = 0.5 + coherence*0.5` and `x[12] = max(0.1, 0.35 - loss)`. These run after each non-throttled poll.
- Not in these files: the server that serves `/api/bridge/status`. `FE\vite.config.ts:23-25` has no proxy entry.
- Keyboard, mouse and touch input (`FE\src\camera\FractalCameraController.ts:174-207`, `:220-277`) is user input, not payload.
- Hard-coded data: harness priors `SovereignHarness.ts:38-49`; bridge defaults `FractalStreamBridge.ts:16-22`; attractor `main.ts:112-116`; Rung4 nodes `Rung4Assembly.ts:21-26`; Rung7 nodes `Rung7Gateway.ts:96-104`, time-driven at `:166-172`.

## 2. Routing to rungs and camera

Frame loop (`FE\src\main.ts`): `:109` pollBridge (not awaited), `:117` `harness.step`, `:120` focus = q + (0, 0.5, 0), `:123` camera update, `:126-128` every rung `update(time, dt, telemetry)`.

Telemetry type: `FE\src\rungs\RungTypes.ts:5-18`. Reads by rung:

| Rung | Fields read (file:line) |
|---|---|
| R1 Atoms | thermalJoules (`Rung1Atoms.ts:74`) |
| R2 Parts | p[2] (`Rung2Parts.ts:65`), xi[2] (`:71`) |
| R3 Vessel | q (`Rung3Vessel.ts:76`), xi and q (`:79`), coherence (`:83`, `:87`), strainJoules (`:92`) |
| R4 Assembly | reserveJoules (`Rung4Assembly.ts:119`), coherence (`:135`) |
| R5 World | fourFloats[2] Lx (`Rung5World.ts:94`) |
| R6 Space | coherence (`Rung6Space.ts:131`) |
| R7 Gateway | fourFloats[2] (`Rung7Gateway.ts:137`, `:200`), fourFloats[1] Vtx (`:138`), coherence (`:139`, `:143`) |

Not read by any rung: awareness, distortion, lyapunovFTLE, graduated (HUD only, `main.ts:151-154`), fourFloats[0] Pxd, fourFloats[3] Aq.

Bridge reach: the bridge's values reach rungs only through x[12] and x[14], which become fourFloats[0] and [2] (`SovereignHarness.ts:156`). Only R5 and R7 glow respond.

Camera: keys 1-7 call `setRung` (`FractalCameraController.ts:203-205`, `:150-157`); arrows step zoom by 0.166 (`:159-166`); wheel (`:212-217`) and pinch (`:266-273`) change target zoom. Zoom eases at min(1, 6dt) (`:296`), yaw and pitch at 8dt (`:297-298`). Distance = 10^(6.8 - zoom*8.15) (`:306-309`). Rung active thresholds `:330-337`. Cross-fade alpha = 1 - |zoom - anchor|/0.28 (`:342-345`). Auto-tour oscillates zoom (`:285-289`).

## 3. SovereignHarness and tests

`FE\src\harness\SovereignHarness.ts` is runtime physics only: a pure step, `:55-163`. Its only runtime guards are clamps: awareness `:64-65`, omega floor `:97`, h_IK floor `:106`, Pi floor `:125`, coherence clamp `:136`. There are no asserts, throws or NaN checks. `step` never writes x[12-15] (only `reset` `:38-41` and the bridge `:60-61` do) and never writes x[21] (distortion stays 0).

Tests: none. `FE\package.json:6-10` has no test script, and no test file exists under `apps\fractal-engine`.

## 4. Dependencies and run

- `FE\package.json:2-5`: name, type module. No dependencies are declared in this file.
- Scripts `:7-9`: `dev` = `vite --port 5195`, `build` = `vite build`, `preview`.
- `FE\vite.config.ts:1` imports `vite`. Aliases to `../../packages/*` at `:9-20` (packages not in this copy). No source file read imports an `@hm` package.
- Imports of `three` appear in `RungTypes.ts:1` and each rung file (first line).
- Port 5195: `vite.config.ts:24`, `package.json:7`.
- Entry: `index.html:101` loads `src/main.ts`. CSS `index.html:8`, `main.ts:13`. Mount `index.html:11`, `main.ts:16-17`. All HUD ids in `main.ts:71-81` exist in `index.html`.

## 5. Smallest seam for a per-step payload (ordered per-step states plus per-step numbers)

Option A, playback at the frame loop (smallest touch).
- Touch `FE\src\main.ts:117`: replace `harness.step(...)` with a player that returns a `SovereignTelemetry` (`RungTypes.ts:5-18`) built from the payload's next step.
- Rungs unchanged, since they read only the same type.
- Could break: all 12 fields must be finite, including the 3-tuples and the 4-tuple. A NaN q moves the focus and camera (`main.ts:120`, `FractalCameraController.ts:322-327`). Bypassing `harness.step` freezes `graduated` and the x[] state.

Option B, optional field on the telemetry type.
- Add `readonly steps?: ...` to `RungTypes.ts:5-18`, filled by the producer (`SovereignHarness.ts:149-162` or a new producer).
- Rungs ignore unknown fields (`IRungNode.update`, `RungTypes.ts:25`).
- Could break: a required field breaks the literal at `SovereignHarness.ts:149`. Needs a reader (Option A or C) to act on it.

Option C, bridge carries the list.
- Add a field to `ExternalBridgeStatus` (`FractalStreamBridge.ts:6-12`) and fill it in both `pollBridge` branches (`:36-42` and `:47-53`), since status is replaced whole.
- Could break: the 3 s poll cadence (`:28`) is far slower than the frame loop, so a per-step list needs a buffer. The 1000 ms timeout (`:33`) limits payload size.

Not recommended: x[0..23] (`SovereignHarness.ts:9`). Too few slots, and the ODE uses most of them.

## What I did NOT check
- The root `package.json`, `packages/`, and whether `three` and `vite` resolve.
- Any server for `/api/bridge/status`, and what the Vite dev server returns for it.
- `style.css`, git history, other apps, the built bundle.
- Runtime behaviour: nothing was run, no browser, no tests.

| item | file:line | finding |
|---|---|---|
| External input | FractalStreamBridge.ts:33 | Only GET `/api/bridge/status`, 1000 ms timeout |
| Poll cadence | FractalStreamBridge.ts:28 | 3000 ms, early return before writes |
| Parsed fields | FractalStreamBridge.ts:38-39 | `parts_up` (string), `tv.power.our_input_active`; no validation |
| Coherence/loss | FractalStreamBridge.ts:40-41 | Hard-coded on ok branch; payload ignores them |
| Harness injection | FractalStreamBridge.ts:60-61 | Writes x[14] and x[12] only |
| Payload reaches rungs | main.ts:117, 126-128 | Only via SovereignTelemetry; bridge affects R5/R7 glow only |
| Telemetry type | RungTypes.ts:5-18 | 12 fields; four unused by rungs |
| Camera rung switch | FractalCameraController.ts:150-157, 203-205 | Keys 1-7 set target zoom |
| Harness guards | SovereignHarness.ts:64-136 | Clamps only; no asserts or NaN checks |
| Tests | package.json:6-10 | No test script; no test files |
| Run | package.json:7; vite.config.ts:24 | `vite --port 5195` |
| Dependencies | package.json:2-11 | None declared; `three` and `vite` imported |
