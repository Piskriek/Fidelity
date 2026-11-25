# Fidelity WoW: experimental local telemetry

This addon records a small rolling window of movement positions, cast intervals and observed interrupt events **only after explicit opt-in**. It is an experimental personal telemetry tool, not a validated anti-cheat system or a medical or ergonomic instrument. The thresholds in the JavaScript summaries are illustrative and uncalibrated: neither a flag nor an absence of flags proves cheating, human play, or compliance with any game's rules. No live-client compatibility or Blizzard policy certification is claimed.

## Install and use

Copy this directory to your WoW installation as `Interface/AddOns/FidelityWoW/` and enable it in the AddOns menu. Compatibility of the `.toc` interface versions and event APIs must be checked against your specific client. With the character logged in:

- `/fidelity optin` explicitly enables account-wide collection and starts a local session if sampling is enabled. This choice persists across logins.
- `/fidelity optout` stops collection, clears the current account export, the current character's telemetry and the addon's in-memory caches, and refreshes the HUD.
- `/fidelity enable` pauses or resumes sampling without revoking consent. A resumed segment is marked so analysis does not bridge the gap.
- `/fidelity toggle` shows or hides the HUD; `/fidelity audit` shows descriptive local observations, not a verification verdict.

A fresh rolling session begins on login or when opting in. Up to 100 positions, 100 movement events, 50 interrupts and 100 cast intervals are retained for that session. Long pauses are retained as intervals to prevent false transitions; a `false` entry marks a sampling pause. The local cadence calculation uses 50 ms bins for intervals between 200 and 3500 ms and requires at least five such intervals. It describes variability, not botting. Interrupts are matched to a previously observed cast from the same source; `reactionTimeMs` is an **event-to-event elapsed interval**, not a measurement of human perception or reaction. Normalized map positions lack zone dimensions; unavailable or invalid positions are not replaced with `(0,0)`. After a position has been recorded, a failed map read, a non-increasing timestamp, or a gap over 250 ms starts a new trajectory segment when positions resume, so the offline audit does not bridge it. The 250 ms guard is a conservative sampling rule for the nominal 20 Hz collector, not a calibrated movement threshold. The addon does **not** measure FTLE, bodily strain, coherence, or a player's identity as human.

## Consent and retention boundaries

Before opt-in the addon does not collect character/realm identity, session times, samples or combat events. Opt-out clears the in-memory account-wide export and the currently loaded character's telemetry, including older/unknown fields, and resets the cast/interrupt caches. It also clears a stale opt-out state when the addon loads. **WoW normally writes SavedVariables on logout or `/reload`**; opt-out cannot immediately erase files already on disk. Reload or log out to persist the cleared state. It cannot erase other characters' per-character files, prior backups, copied exports, version-control history or data already shared elsewhere; remove those separately if desired.

`FidelityWoW_Config` and `FidelityWoW_Export` are account-wide SavedVariables; `FidelityWoW_Telemetry` is per-character. The account file's opt-in controls the audit. The addon starts a fresh in-memory rolling session on each login, so copy or inspect a previous session's SavedVariables before its next overwrite if you want to retain it.

## Offline audit

With Node.js, after logging out or reloading to write the files:

```sh
npm run wow:audit -- "/path/to/WTF/Account/ACCOUNT/SavedVariables/FidelityWoW.lua"
```

Auto-discovery, when used without a path, selects only the newest **account** file in its listed Windows installation locations. Identity will be `null` unless the account file itself contains it or the caller explicitly supplies the matching character file:

```sh
npm run wow:audit -- "/path/to/WTF/Account/ACCOUNT/SavedVariables/FidelityWoW.lua" \
  --character-file "/path/to/WTF/Account/ACCOUNT/Realm/Character/SavedVariables/FidelityWoW.lua" \
  --map-scale-yards 1000,1200
```

Choose the character file belonging to the same account and session; the adapter cannot independently verify that association. `--map-scale-yards` is optional and accepts a positive single scale or `X,Y` dimensions in yards for the **same map**. Supply trustworthy zone dimensions; they are not derived from the addon or guessed. Without scale, normalized map positions report `insufficient_scale_metadata`. The adapter treats unmarked coordinates outside `[0,1]` as legacy yard inputs; it cannot verify their units or coordinate frame. Mark known yard points with `isYardScale = true`, and do not analyze ambiguous units. A change of map or sampling segment is not stitched together. The API accepts `auditSavedVariablesFile(pathOrLua, { mapScaleYards: 1000, characterFile: '/path/to/character/FidelityWoW.lua' })`. Parse errors and bad CLI options exit nonzero.

Audit schema `wow-syntropic-audit-v4` replaces the previous verification claims with `INSUFFICIENT_EVIDENCE`, `HEURISTIC_FLAGS`, and `NO_HEURISTIC_FLAGS`. A flag may be reported with partial evidence; a no-flags summary requires all three core checks. `evidence_score` and `evidence_coverage` report how many checks ran, **not** accuracy. `confidence` is `0` only as a legacy insufficient-evidence sentinel and otherwise `null`, because no confidence has been calibrated. `lyapunovFTLE` and `rotationBotting` are `null`; `kinematicDivergenceProxy` and `lowCadenceVariability` are descriptive heuristics. Results should not be used for enforcement.

The GTA/FPS profiles in `packages/triad-369/src/universal_anticheat.mjs` are similarly illustrative, with no real-world game validation. FPS trigger records require `confirmedTrigger: true`, while WoW interrupt records require `confirmedInterrupt: true`. Both use the same example 60/130 ms elapsed-interval bands; neither confirmation authenticates the source or proves causality. The GTA check assumes a 1,500 kg vehicle and a 600 kW engine by default, and cannot rule out unreported external forces. Unknown profiles are rejected rather than defaulted to WoW. Universal output schema is `syntropic-universal-audit-v3`; previous `VERIFIED_*` and cheating-attribution labels are intentionally no longer emitted.

For the synthetic JavaScript and mocked-addon regression suite, run `npm install` and then `npm test` from the repository root. The addon lifecycle and addon-to-adapter round-trip tests use the development-only Fengari Lua runtime, mocked WoW APIs, and a test serializer, not the client's SavedVariables writer. They are not a substitute for testing in a live client.
