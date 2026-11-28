# A3 cross-file consistency review of BRIEF.md (lens: cited facts)

Scope: `C:\Fidelity\experiments\chaos-horizon\BRIEF.md` (133 lines, read-only). Checked against the scratchpad copy of `fidelity-main-4c5730e5` (`tools\fidelity_fractal.py`, `tools\test_fidelity_fractal.py`, `tools\test_fidelity_model_adapter.py`, `docs\FIDELITY_AI_MODE.md`) and `D:\fidelity-twin\packages\triad-369\src\light_being_kernel.mjs`. Read-only commands and `C:\MarbleGp\tools\python312\python.exe -I -B` for arithmetic only. No tests run, no probes, no git, no network.

## Verified (matches source)
- BRIEF:31 imports at `fidelity_fractal.py:9-26`, all stdlib. Commands `seed/reduce/regrow/cycle/arena-reasoner` at `:1065-1082`.
- BRIEF:32 `:45` FLOAT_NAMES; `:268` response template with `four_floats` set to None; `:960-962` validator accepts a value or null; kernel line 13 quote is exact; FIDELITY_AI_MODE.md:159 mentions null.
- BRIEF:33 `test_fidelity_fractal.py:213` is the test that uses `'[' * 2000`. Test count: 23 + 5 = 28 `def test_` across the two `test_fidelity*.py` files, so "27 of 28" matches the discover pattern.
- BRIEF:34 `_json_loads` at `:89-95`; it catches `RecursionError` at `:94`. The file has no JSON depth bound (`MAX_FRACTAL_DEPTH = 4` at `:33` is fractal depth) and sets no recursion limit.
- BRIEF:113 schema `fidelity-invariant-card-v1` at `fidelity_fractal.py:28`.
- BRIEF:30 (G8): `fidelity_fractal.py` is absent from `C:\Fidelity\tools` and `D:\fidelity-repo\tools`; `D:\fidelity-repo` HEAD is `claude/ematrix-depth`, as stated.
- BRIEF:107: `C:\Fidelity` is not a git repo, matching the environment.
- BRIEF:27, :29 (G5, G7): dist-info shows torch 2.5.1+cpu, numpy 2.5.4, mpmath 1.3.0; no sklearn or scipy; both venv `pyvenv.cfg` files point to the MarbleGp Python 3.12.10.
- Arithmetic: σ = 0.1953% (:101); z for one-sided p < 1e-4 gives 50.726%, i.e. "about 50.73%" (:101); 200 × 1e-4 = 2% (:103); 200 × 80 = 16,000 (:60); 10 × 2 + 1 = 21 (:45); 2^16 = 65,536 matches the test split (:76, :101); 06:31 UTC = 08:31 SAST (:19).
- §3 bit rule (:58), checked by hand: frac(2^k φ) lies in (¼, ¾) exactly when bits k+1 and k+2 differ. Correct.
- Section reference "§5" at :68 points to the oracle row (:89). The b − 2 ceiling is stated the same at :68 and :89. C35 at :15 and :116 is consistent. P9 at :111 is within the skill's P1–P14 range.

## Findings

| # | severity | BRIEF line | source line | finding | fix |
| :--- | :--- | :--- | :--- | :--- | :--- |
| 1 | Medium | :34, :126 | `fidelity_fractal.py:89-95` | The "depth 2,000 parses on this Python" result comes from one live probe on one build. §8 item 5 then says the bug "only shows on some Python builds", which is a cross-build claim with no second build. The file sets no recursion limit, so the outcome depends on the interpreter's default. | Mark the build claim `[inference]` or "one build probed", and drop "some Python builds" until a second build is tested. |
| 2 | Low | :32 | `fidelity_fractal.py:268`, `:960-962` | "The Four Floats are `null` placeholders" describes a response template that asks the model to fill the floats (use null where unknown). The validator accepts a value or null. "Placeholders" suggests stored values. | Reword: "the response template asks for null where unknown (`:268`); the validator accepts a value or null (`:960-962`)". |
| 3 | Low | :81 vs :101-102 | none (arithmetic only) | Two stop bars: controls halt above 50% + 3σ (≈50.59%), the ladder's cliff is p < 1e-4 (≈50.73%). The arithmetic is right, but the brief does not say why controls use the looser bar. | State the choice, or use one bar for both. |
| 4 | Low | :103 | none | "keeps the chance of any false 'above chance' result near 2%": 200 × 1e-4 = 0.02 is a union-bound ceiling, and the two-consecutive rule is not in that count. | Write "at most about 2%". |
| 5 | Low | :131 | none (this council is 5 voices) | §9 says "6 voices (3 builders, 3 opposers)". Not a source fact. The council prompt I received says 5 voices. | Owner to confirm the intended count and align both. |
| 6 | Low | :36 vs `FIDELITY_AI_MODE.md:159` | `FIDELITY_AI_MODE.md:159` | Two different arena branches are named: BRIEF's Codex branch `arena/7d2ade3a-fidelity`, and the handover's `arena/dfcfb02d-fidelity`. Not a contradiction, but a reader could conflate them. | Add one line saying they are different sessions. |

## Not checked / not checkable by me
- BRIEF:19-29 and :23-25 hardware, GPU, Node/npm versions, the `torch` CPU timing (G1-G4, G6) and `torch` import time: live machine probes.
- BRIEF:33 test outcome (27 of 28) and runtime (101.9 s): not run. I counted test definitions only.
- BRIEF:34 depth probes (2,000 / 10,000 / 100,000 / 1,000,000): live probes.
- BRIEF:27 "no GPU in use", BRIEF:29 venv contents (numpy plus opencv): not checked.
- BRIEF:30 claim that the twin has no fractal tools: `D:\fidelity-twin\tools` was empty or absent in my listing; I did not search the rest of the tree.
- BRIEF:36-48 (Codex branch, its test counts, `+717 −107`, `+5 −4`, `fidelity_runtime.py`, workbench port 8765, `setup_fidelity_local_model.py:143-144`, Qwen3 weights): not in the frozen input and not in any checkout I could open.
- BRIEF:0-11 owner quotes and the "Cipher Reader" history: no record in the frozen input.
- sq-distortion-check checks C18, P9, C35: I saw only the skill listing (C1-C35, P1-P14), not the check definitions.
- BRIEF:60 "0 mismatches" label check, §4 split hashing, §5 model predictions: results of runs, not checkable from files.
- The `[inference]` and `[estimate]` labels were not evaluated for correctness.
