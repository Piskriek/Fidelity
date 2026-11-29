# Council round 2026-11-29: jupiter-cl4-v2-pass2-set-b

Target: Referee-only V2 Pass #2 (Lens Set B + P11 Second-Reader Refutation) of frozen cl4-gates-seal-v2.patch (8b97b127) and V2 Pass #1 Set A (6d9ab34d) against pinned source 9411d34

| Voice | Side | Lens or thesis | Report |
| :--- | :--- | :--- | :--- |
| B1 | builder | pass1-second-reader-refutation | `B1-pass1-second-reader-refutation.md` |
| B2 | builder | spec-alignment-sq-v96-compliance | `B2-spec-alignment-sq-v96-compliance.md` |
| B3 | builder | anti-test-gaming-five-failures | `B3-anti-test-gaming-five-failures.md` |
| O1 | opposer | f1-f2-f3-toctou-payload-attack | `O1-f1-f2-f3-toctou-payload-attack.md` |
| O2 | opposer | f4-windows-binary-f5-ledger-attack | `O2-f4-windows-binary-f5-ledger-attack.md` |
| O3 | opposer | f6-f11-boundary-crossversion-probe | `O3-f6-f11-boundary-crossversion-probe.md` |

Then `STEER.md` (the vector, the first step, what is forbidden until verified, the check that settles it) and `LANDED.md` (the news back: used, changed or nofit, with evidence).

`node tools/council.mjs check <this dir>` reports the round's health.
