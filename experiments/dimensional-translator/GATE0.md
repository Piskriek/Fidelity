# Dimensional Translator — Gate 0 (seam discovery, read-only)

2026-11-28, about 09:20 SAST (UTC+2). Source: GitHub `Piskriek/Fidelity` `main` at 4c5730e5 (no local checkout has these
files, see `..\chaos-horizon\BRIEF.md` G8). Two fresh readers did the first pass (`..\chaos-horizon\council\T1-engine-seam.md`,
`T2-producer-seam.md`); the lines below were re-checked by me at the cited `file:line`. No files in the repo were changed.

## Scope note

The owner's brief lists a "Reduced-Round Cipher Probe" as producer 1. That producer is the same work a safety check
stopped earlier in this session, so it is left out. The chaos-horizon map (`..\chaos-horizon\`) takes its place: it has a
whole trajectory, an exact 1-bit differential (flipping bit j of φ changes the orbit's label from step j − 2 on), and an
exactly computed Order → Transition → Noise ladder for calibration.

## What the engine accepts today (verified)

| Item | file:line | Finding |
| :--- | :--- | :--- |
| Only external input | `apps/fractal-engine/src/stream/FractalStreamBridge.ts:33` | `fetch('/api/bridge/status')`, 1 s timeout; no WebSocket, no file, no URL parameter |
| Cadence | `FractalStreamBridge.ts:28` | At most every 3 s |
| Fields read | `FractalStreamBridge.ts:38-39` | `parts_up` ("12/12" → `parseInt`, NaN not guarded) and `tv.power.our_input_active`. No schema check |
| **Invented values** | `FractalStreamBridge.ts:40-41` | On a real reply, coherence and loss are **hard-coded** 0.96 / 0.02; the payload cannot set them |
| **"Connected" while simulating** | `FractalStreamBridge.ts:44-53` | With no reply it simulates a sine stream and still sets `connected: true` (`:48`) |
| What reaches the rungs | `FractalStreamBridge.ts:60-61`; `main.ts:109-128` | Only two harness slots (x[14], x[12]); rungs read the 12-field `SovereignTelemetry` from `harness.step` |
| Telemetry type | `src/rungs/RungTypes.ts:5-18` | 12 fields; rungs ignore unknown fields (`IRungNode.update`, `:25`) |
| Who builds `parts_up` | `packages/triad-369/src/density_bridge.mjs:97, :147` | The status producer; the route that serves it was not traced |
| Tests | `apps/fractal-engine/package.json:6-10` | No test script and no test files for the engine |
| Run | `package.json:7`, `vite.config.ts:24` | `vite --port 5195`; no proxy entry |

## What the producer side offers (verified)

| Item | file:line | Finding |
| :--- | :--- | :--- |
| `arena_fractal_bridge.mjs` | `:37`, `:169-215` | HTTP on 127.0.0.1:5196; routes `/api/tetra/status`, `/query`, `/arena_recv`; 404 lists them. Its `tetrahedral-holon-v2` shape is **not** what the engine reads (T2) |
| `bridge_paths.mjs` | `arena_fractal_bridge.mjs:12` | Imported; exists on `main` (T2 said "absent": that was my partial download) |
| Triad tests | `packages/triad-369/test/` | About 18 test files exist on `main` (T2 said none: same download gap). None covers `arena_fractal_bridge.mjs` |
| Evidence labels | `packages/triad-369/src/evidence.mjs` | `measured` / `symbolic` / `not_measured` with freshness; a new payload should carry these (T2) |
| `fidelity_fractal.py` | `:28-32`, `:1031-1046` | One-shot JSON (seed / regrow / cycle), no step or time fields. A regrow result is an ordered list of rung layers, so it could be a "trajectory" of the reduce → regrow ladder itself |
| Streaming | — | Nothing in the fetched files streams (no WebSocket or server-sent events) |

## Smallest clean seam `[bridge — for the owner to choose]`

1. **Static snapshot file (smallest):** the Python producer writes one `trajectory-snapshot-v1` JSON into
   `apps/fractal-engine/public/`; a new `TrajectoryLens` module fetches it once and draws it. No change to the harness,
   the bridge, the rungs or any server route, so existing behaviour cannot break. No live streaming.
2. **One new GET route on `arena_fractal_bridge.mjs`** (before its 404 at `:214`), plus a fetch beside `pollBridge`.
   Live updates, but touches untested server code and needs CORS (T2).
3. **An optional field on `SovereignTelemetry`** (`RungTypes.ts:5-18`) for rungs to read. Most integrated, and most risk.

Whichever is chosen, the lens should first stop showing invented numbers as real: mark the simulated branch as not
connected and stop hard-coding coherence and loss (`FractalStreamBridge.ts:40-48`). That is the translator's own rule
("a lens never invents structure") applied to the engine it lives in.

## Calibration controls available now (from `..\chaos-horizon\gate0\bayes_exact.log`)

| Control | Steps (k − b) | Exact best-possible accuracy |
| :--- | :--- | :--- |
| Order | ≤ −8 | ≥ 99.67 % |
| Transition | −2 … +5 | 89.50 % → 50.55 % |
| Noise | +20 | 50.00 % |

The confirmation question for this brief comes after the chaos-horizon go-ahead (one question at a time).

## Owner intuition #01 — "white light and absorption lines" (received 2026-11-28 09:31 SAST (UTC+2)) `[proposal, unexecuted]`

- **White light = many probes, not one.** The chaos-horizon label-shuffle control halted at 69.8 % on a single shuffle;
  the many-shuffle measurement (`..\chaos-horizon\results\shuffle_null_b24.json`) is the full-spectrum version.
- **Absorption spectrum, exact form:** at step k the label uses only bits k+1 and k+2 of φ; every lower bit has been
  shifted out. The true spectrum is two sharp lines moving one lane per step.
- **Absorption spectrum, measurable form (one metric):** for a trained learner, flip input bit j of x̂ (j = 1..b) and
  count how often its prediction changes. Calibration: Order rungs (k ≤ b − 8), Transition (b − 2 … b + 5), Noise
  (k = b + 20, must be flat). The ladder saves B's and C2's chosen model per k, so this needs no retraining.
- Cipher and hash parts of the packet are out of scope (same safety limit as before).

## Owner intuition #02 (from Gemini) — "steering by truth-invariants" (received 2026-11-28 09:48 SAST (UTC+2)) `[proposal, unexecuted]`

- **Already visible in chaos-horizon:** the harness halted on a failed control instead of widening the band; the fix came
  from measuring 200 shuffles, and the halted record is kept (`results\controls_b24.halted-1.json`). That is the
  "anti-denial" rule in practice.
- **Invariant vs horizon forecasting, in the ladder:** C1 learns the one-step rule (the local invariant) and iterates it;
  B learns each k-step answer directly. The ladder measures which lasts longer against the exact ceiling.
- **Seams for the 3-policy prototype** (truth-invariant / control-clamped / denial, identical seeded shocks):
  `apps/fractal-engine/src/harness/SovereignHarness.ts` has a precision floor (`:125`) and a coherence clamp (`:136`)
  (T1 report; not re-read for this note); `D:\fidelity-twin\packages\triad-369\src\light_being_kernel.mjs` is the
  Light Being kernel (read-only reference). A separate experiment folder would keep it apart from chaos-horizon.

## Owner intuition #03 (from Gemini) — "orthogonal decoupling" (received 2026-11-28 10:07 SAST (UTC+2)) `[proposal, unexecuted]`

- Extends #02's sandbox to four policies on identical seeded shocks: retaliatory, rigidly clamped, orthogonal-neutral,
  and a passive/caving negative control. Measures: oscillation energy, recovery time, share of state bandwidth hijacked,
  and core-invariant corruption (the passive control must show it).
- Already practised in chaos-horizon: gates and controls **detect and log** (halt with the reason) without altering
  data or a learner; the planted-leak self-test (council CA5, 2026-11-28) proves detection works without coupling to
  what is detected.
- Belongs in the same separate steering experiment as #02 (one folder, one harness).

## Owner intuition #04 (from Gemini) — "light × vessel: (R, M, T) transfer operator" (received 2026-11-28 10:27 SAST (UTC+2)) `[proposal, unexecuted]`

- Three-medium calibration without any cipher target:
  - **Diffuse (matte, high R):** chaos map at k ≥ b + 20, exactly 50 % (`..\chaos-horizon\gate0\bayes_exact.log`).
  - **Crystal (high T):** chaos map at small k: a one-bit perturbation of φ passes through as an exact bit shift.
  - **Metallic (high M):** Codex's bounded-store runtime (`tools/fidelity_runtime.py`, `execute_plan`, unpushed branch):
    rejects an out-of-bounds transition with the state unchanged. Usable once the owner pulls that branch.
- First step is a numeric (R, M, T) table with the 3-medium control (halt if the diffuse reference shows high M or T
  beyond 3σ). Shader binding comes after; whether the engine's rungs use three.js physical materials
  (`roughness` / `metalness` / `transmission`) is **not checked**.

## Owner intuition #05 (from Gemini) — "plasma frequency gate, filaments, conservation-locked emission" (received 2026-11-28 10:30 SAST (UTC+2)) `[proposal, unexecuted]`

- **Already measured as a cutoff in chaos-horizon:** at step k the label alternates over ~2^(k+1) bands; with b bits of
  input the bands are transmitted (learnable) up to k ≈ b and reflected (chance) beyond k ≈ b + 5. The exact Bayes curve
  (`..\chaos-horizon\gate0\bayes_exact.log`) is that cutoff sweep, including the edge shape (the excess over chance
  halves per step past b + 3). The input precision b plays the role of ω_p.
- Filaments (adaptive conductance with decay), conservation-locked emission and the anti-runaway burst control belong in
  the separate headless steering/graph prototype with #02 and #03; no existing graph seam was checked for this note.

## Owner intuition #06 (from Gemini) — "magnetic containment and gravitational coherence" (received 2026-11-28 10:32 SAST (UTC+2)) `[proposal, unexecuted]`

- Completes the ladder #01–#06; its first-step rule ("one small headless benchmark whose negative controls pass before
  layering") is met by chaos-horizon, which stands in for the cipher aquarium.
- #02, #03, #05 and #06 form one separate headless steering sandbox: skew-symmetric zero-work steering (vᵀJv = 0, checked
  over 10,000+ steps with a symplectic integrator), orbital coherence with soft-core bounds, and the three controls
  (zero-work identity, zero-mass straight lines, collapse-vs-escape sweep). Possible seam, **not checked**: the
  fractal-engine `SovereignHarness.ts` physics step.

## Owner intuition #07 (from Gemini) — "prime spectroscopy and the critical spine" (received 2026-11-28 10:40 SAST (UTC+2)) `[proposal, unexecuted]`

- **Feasible locally, no download:** `mpmath.zetazero(n)` (mpmath 1.3.0 in the MarbleGp Python) returned 14.13472514,
  21.02203964, 25.01085758 and 143.1118458 for n = 1, 2, 3, 50, all with real part 0.5, in 1.0 s (probe, 2026-11-28).
  The first 200 zeros are numerically verified to lie on the critical line, so the proposed calibration (ψ(x) from the
  explicit formula improving with K = 5, 25, 100, 200; GUE vs Poisson vs comb spacing) does **not** depend on the
  Riemann Hypothesis being proven.
- **Not verified:** the packet's statement that the Riemann Hypothesis received a formal Lean verification in
  November 2026 is beyond my knowledge and is not needed for anything proposed here.
- The noise control should use a seeded PRNG (the packet's SHA-256 option is out of scope, as before).
- Possible link to chaos-horizon `[inference]`: the level-spacing diagnostic could classify a learner's per-k decision
  boundaries (coupled structure vs noise), but nothing has been measured.

## Owner intuition #08 (from Gemini) — "the return path" (received 2026-11-28 10:56 SAST (UTC+2)) — **adopted**

- In chaos-horizon: `results\results_ledger.jsonl` (append-only, every gate, control, halt, crash and finished ladder;
  history backfilled and marked), `--fresh` archives instead of deleting, and a KEEP / PRUNE / INCONCLUSIVE rule for the
  Fidelity candidates C1 and C2 against the plain baseline B, written before any ladder result exists (brief §6).
- The "return evidence package" (what survived, what died cleanly, one unexplained residual) follows the ladder.
  The first residual candidate (identical trainings differing across processes) is now **explained**: the probes built
  models with unseeded starting weights; with seeding, results are identical with 4 or 1 threads and across processes
  (`..\chaos-horizon\results\determinism_probe2.log`, council CE1). A new residual will come from the ladder.
