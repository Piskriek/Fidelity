# Chaos Horizon — Fidelity reduce → regrow learning experiment (brief v1)

Status: **Gate 0 done, waiting for the owner's go-ahead.** No experiment code is written yet.
Written 2026-11-28 by Claude (Opus 5.5) in the `C:\Fidelity` session. Skill: `sq-distortion-check` v9.6.

## 0. Why this brief exists

The owner asked for the "Cipher Reader" experiment. That version was stopped by a safety check and is not
continued in any form. The owner then answered my question *"Should I write the brief for the chaos-horizon
version and start with the machine and repo check?"* with: *"ok then change the target?"*
`[reading]` That is a yes to the chaos-horizon target.

Kept from the original brief: Gate 0 discovery first, then the owner's approval; seeded splits and negative
controls; three models on the same frozen splits; a difficulty ladder with a hard stop at chance; a council
audit; every result labelled by evidence strength (C35).
Dropped: every cipher and hash target, and the original "Track B" (timing and energy counters). Runtime and
memory are measured with ordinary clocks and process memory.

## 1. Gate 0 — verified facts (probed 2026-11-28, 06:31–07:40 UTC = 08:31–09:40 SAST (UTC+2))

| # | Fact | Evidence |
| :--- | :--- | :--- |
| G1 | Laptop: Lenovo 80RU, Windows 11 Pro 26100, i7-6700HQ (4 cores / 8 threads), 11.8 GB RAM, **1.5 GB free**, commit 22.7 of 29.8 GB | `Get-CimInstance` output, this session |
| G2 | GPUs: GTX 950M 4096 MiB (driver 582.28) + Intel HD 530 | `nvidia-smi` output |
| G3 | Node v24.19.0, npm 11.17.0 | `node --version`, `npm --version` |
| G4 | No Python on PATH (`python` is the Windows Store placeholder) | `python --version` → "Python was not found" |
| G5 | A working Python exists off PATH: `C:\MarbleGp\tools\python312\python.exe` 3.12.10, with numpy 2.5.4, **torch 2.5.1+cpu**, mpmath 1.3.0; no scikit-learn, no scipy | import probe; `torch.version.cuda` = None |
| G6 | The GPU cannot be used from this torch (CPU build). CPU: 50 matmuls 1024² in 1.43 s; torch import 17.9 s | probe script `scratchpad\probe_torch.py` |
| G7 | Two venvs on D: (`D:\fidelity-repo\.venv-headtrack`, `D:\fidelity-twin\.venv`) hold numpy + opencv only, built from the G5 Python. Both folders are read-only references | `pyvenv.cfg`, site-packages listing |
| G8 | The Fidelity Python tools (`tools/fidelity_fractal.py`, `fidelity_model_adapter.py`, `docs/FIDELITY_AI_MODE.md`) exist **only on GitHub `main` (4c5730e5)**. Not in `C:\Fidelity`, not in `D:\fidelity-repo` (branch `claude/ematrix-depth`, 590fd76), not in `D:\fidelity-twin` | `gh api` tree listing; `git cat-file` on D:; file search on D: |
| G9 | Those tools are stdlib-only **document** tools: `seed`, `reduce`, `regrow`, `cycle`, `arena-reasoner` | `fidelity_fractal.py:1065-1082`, imports at `:9-26` |
| G10 | There is **no learner, encoder, curriculum, warm-start or VSA code** in them. The Four Floats are `null` placeholders | `fidelity_fractal.py:45, 268, 960-962`; `FIDELITY_AI_MODE.md:159`; `D:\fidelity-twin\packages\triad-369\src\light_being_kernel.mjs:13` ("neither host computes a loss") |
| G11 | Their test suite on this laptop: **27 of 28 pass**. The one failure is real: a 2,000-deep JSON array is not rejected | `python -m unittest discover -s tools -p "test_fidelity*.py"`, 101.9 s; test at `test_fidelity_fractal.py:213` |
| G12 | Cause of G11: `_json_loads` relies on the interpreter's recursion limit instead of its own depth bound. On this Python, depth 2,000 parses and 10,000 raises | `fidelity_fractal.py:89-95`; depth probe 2000 / 10000 / 100000 / 1000000 |

## 2. The Codex sandbox work (arena session 01a19f7f…, branch `arena/7d2ade3a-fidelity`)

Read through the arena page's diff viewer on 2026-11-28. **Not committed or pushed**: the branch is not on GitHub,
so nothing can be pulled yet. Codex's own summary claims 130 Node, 3 council and 75 Python tests pass in its
Linux sandbox. **I did not run them** (claim strength: reported by the author, not verified).

| Piece | What it is | Can this experiment use it? |
| :--- | :--- | :--- |
| `tools/fidelity_workbench.py` + `apps/fidelity-workbench/` | A local browser page for reduce / regrow / review. Stdlib Python, no auth, port 8765 | Not for the learning work. Could later show the experiment's seed card |
| `tools/fidelity_runtime.py` | First **executable** seed: a bounded integer store (add/subtract within min..max), with 21 boundary probes | Its pattern, yes: a declared spec plus executable boundary checks. Its code, no: it only does integer add/subtract, not `4x(1−x)`. Recount: 10 probes × 2 operations + 1 unknown-op = 21, matching its guide |
| `tools/setup_fidelity_local_model.py` + `fidelity_local_model.mjs` | Qwen3-0.6B (Q4) on CPU via `node-llama-cpp` | **No.** Setup refuses anything but Linux x86-64 (`setup:143-144`). Weights come from third-party npm packages `tripilot-model-qwen-part-*` 0.1.0-alpha.1, checked only against that distributor's own manifest. Codex's own probe: the model answered a cap question wrongly. Not needed here |
| `fidelity_fractal.py` (+717 −107) | Adds the runtime link, objectives, model review, seed budget | The diff does not change the body of `_json_loads`, so G11/G12 most likely remain `[inference from the diff hunks]` |
| `test_fidelity_fractal.py` (+5 −4) | Extraction now keeps all 40 candidates instead of capping at 8 / 16 | Changes what "bounded extraction" means. A later review topic, outside this experiment |

**Net:** Codex's work confirms G10. No part of Fidelity, on `main` or on Codex's branch, learns anything yet.
The "Fidelity reader" has to be **built new** and labelled as new.

## 3. The target, reduced to its seed (verified)

The logistic map `x → 4x(1−x)` on `[0, 1]` is chaotic: each step loses one bit of what you knew about the start.
Writing `x = sin²(π·φ)` turns it into a bit-shift: `x_k = sin²(π·2^k·φ)`. So

> **`x_k > 1/2`  ⇔  bit `k+1` of φ ≠ bit `k+2` of φ**  (φ in binary, `φ = 0.b1 b2 b3 …`)

Checked: 16,000 labels (200 orbits, k = 0..79) against direct 400-bit `mpmath` iteration of `4x(1−x)`:
**0 mismatches** (measured, this session).

What follows from it:
- If the starting `x` is drawn from the map's natural distribution, φ is uniform and the bits are fair coins, so
  **chance is exactly 50 %** at every k. No guessing about the base rate.
- Labels come from exact integer bits of φ, never from float iteration, so the labels themselves cannot drift.
- If the model sees `x` rounded to **b bits**, it can know about b bits of φ, so **no method can beat chance
  beyond k ≈ b − 2** `[inference; the oracle model in §5 measures it]`. That gives every learner a known ceiling.

This is the Fidelity loop in one line: a hard-looking prediction problem **reduces** to "read two bits and XOR
them", and the horizon **regrows** by shifting one bit per step. The experiment asks whether learners find that.

## 4. Data and controls (Checks 1–8, C18)

- Sample φ as a random 300-bit integer (fixed seeds). Input: `x = sin²(πφ)` computed in `mpmath` at 400 bits,
  then rounded to **b bits** (main run b = 24; later b = 16 and 32 to test the ceiling moves with b).
- Splits: train 2^17, validation 2^15, held-out test 2^16. No φ and no rounded `x` may appear in two splits
  (checked by hashing, and the check fails closed).
- Test vectors before anything trains: the bit rule against direct `mpmath` iteration (as above), and the
  rounding against a reference.
- Negative controls, run **first**; the harness halts if either beats `50 % + 3σ`:
  1. **Label shuffle** at k = 1.
  2. **Beyond the information limit:** k = b + 20, where even the oracle must be at chance.

## 5. Models, all on the same frozen splits and the same CPU budget

| Model | What it is | Its predicted cliff, written down before any run |
| :--- | :--- | :--- |
| **O — oracle ceiling** (not a competitor) | Computes φ from the rounded `x` and XORs the two bits | ≈ b − 2. It measures the information limit; it learns nothing |
| **A — classical** | Lookup table on `x` in 2^m bins (m picked on validation); plus logistic regression on raw `x` | Table: limited by data, ≈ log2(train size) − a few. Logistic: chance from k ≈ 1 |
| **B — standard neural** | Small MLP on raw `x`, cold start at every k | Early. The label flips about 2^k times across `[0, 1]`, which plain MLPs fit poorly `[inference]` |
| **C1 — Fidelity regrow (iterate the seed)** | Learn the one-step map `x → x'` by regression (the "seed"), then predict k steps by applying it k times | ≈ log2(1 / one-step error) |
| **C2 — Fidelity curriculum (warm start)** | B's MLP, but the k + 1 model starts from the trained k model | Unknown. This is the open question the original brief asked |

The predicted cliffs are **inferences** and may be wrong. Writing them down first makes them falsifiable.

## 6. The ladder and the stop rule

- Climb k = 0, 1, 2, … per model. Record held-out accuracy, AUC, a one-sided binomial p-value against 50 %,
  wall time and peak memory.
- With 65,536 test cases, σ = 0.195 %. A model's **cliff** is the first k where accuracy fails `p < 1e-4`
  (about 50.73 %) on **two consecutive** k. Then that model stops climbing.
- About 200 tests in total, so p < 1e-4 keeps the chance of any false "above chance" result near 2 %.

## 7. Where, how, and the budget

- Folder: `C:\Fidelity\experiments\chaos-horizon\` (only this folder is written; `C:\Fidelity` is not a git repo).
- Interpreter: `C:\MarbleGp\tools\python312\python.exe -I -B` (no `.pyc` files written into MarbleGp).
- CPU only, 4 threads, target under 500 MB of memory (only 1.5 GB free). First pass: b = 24 only.
  Estimated 1–2 hours of CPU in total `[estimate, not measured]`, run in the background with checkpoints
  after every k (P9), so a stop loses at most one rung.
- The experiment's own seed card (purpose, falsifiable test, invariants) is written in Fidelity's
  `fidelity-invariant-card-v1` format and sealed with the real `fidelity_fractal.py seed` command from `main`,
  so the spec uses actual Fidelity code even though the learner is new.
- Outputs: `results/metrics.csv`, `results/cliffs.json`, `results/commands.log`, each result tagged
  measured-held-out, in-sample or inference (C35).
- Every process started here is stopped before the turn ends; nothing runs from or locks `D:`.

## 8. What is still missing (to make the original vision work)

1. **A Fidelity learner.** None exists on `main` or on Codex's branch (G10). C1 and C2 above are the first ones,
   and they are new code.
2. **The Fidelity tools in a local checkout.** They are only on GitHub `main` and on Codex's unpushed branch (G8).
3. **Python on PATH.** Only the MarbleGp interpreter works, by absolute path (G4, G5).
4. **GPU training.** torch here is a CPU build (G6). Not needed for this experiment.
5. **A depth bound in `_json_loads`.** A real bug that only shows on some Python builds (G11, G12). Fix it upstream.
6. **An independent second reader for the results.** The council in Phase 4 covers that; a Python subprocess does not.

## 9. Phase 4 — council audit after results

6 voices (3 builders, 3 opposers) on the harness and the results, each looking for leaks, boundary bugs and
overclaims; every kept High/Medium finding is checked at `file:line` before any change.
