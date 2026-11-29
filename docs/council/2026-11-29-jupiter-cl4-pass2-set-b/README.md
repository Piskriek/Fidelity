# Council round 2026-11-29: jupiter-cl4-pass2-set-b

Target: Audit frozen Jupiter CL4 #1 pre-flight bundle (a1482bb) and cl4-gates-seal.patch against claude/chaos-horizon (9411d34) under Mode B Lens Set B and Pass #1 refutation

| Voice | Side | Lens or thesis | Report |
| :--- | :--- | :--- | :--- |
| B1 | builder | verbatim-spec-alignment | `B1-verbatim-spec-alignment.md` |
| B2 | builder | sq-distortion-v96-compliance | `B2-sq-distortion-v96-compliance.md` |
| B3 | builder | second-reader-refutation-convergence | `B3-second-reader-refutation-convergence.md` |
| O1 | opposer | toctou-symlink-seal-lifecycle | `O1-toctou-symlink-seal-lifecycle.md` |
| O2 | opposer | ledger-canonical-utf8-peakmb-nan | `O2-ledger-canonical-utf8-peakmb-nan.md` |
| O3 | opposer | boundary-checkpoint-crossversion-probe | `O3-boundary-checkpoint-crossversion-probe.md` |

Then `STEER.md` (the vector, the first step, what is forbidden until verified, the check that settles it) and `LANDED.md` (the news back: used, changed or nofit, with evidence).

`node tools/council.mjs check <this dir>` reports the round's health.
