# Chaos Horizon — Fidelity reduce → regrow learning experiment (brief v3.1)

Status (2026-11-28 ~16:00 SAST (UTC+2), **paused at the owner's request until 2026-11-29 afternoon; see `RESUME.md`**):
**go-ahead given; the owner sent a drafted reply choosing the shuffle k set
8, 12, 16, 20, which I read as the owner's choice `[reading]` (§10); harness built; gates pass; code-council passes 1–11
fixed in, pass 12 recorded with one fix pending; the controls and the ladder run after two clean council passes in a row.** Every change made after the go-ahead is listed in §11. Outcomes go into the
append-only `results\results_ledger.jsonl`; outcomes from before it existed were added afterwards and marked, including
two runs whose files had been deleted by earlier code (§7).
Written 2026-11-28 by Claude (Opus 5.5) in the `C:\Fidelity` session, skill `sq-distortion-check` v9.6. `BRIEF.v1.md` is
kept; v2, v3 and v3 with patches were edited in place and not kept as files (changes in `council\disposition.md`, §11).

## In plain words

A chaotic rule (`x → 4x(1−x)`) forgets one bit of its starting point at every step. We give computer models a starting
number with limited precision and ask: "after k steps, is the value above one half?" At some step every model loses any
edge we can detect over a coin flip. We measure **where each model loses it**, and compare that with the **best that is
possible at all**, which we computed exactly. The Fidelity question `[proposal]`: does a model that first learns the
one-step rule and then grows the horizon (reduce → regrow) last longer than a plain model?

Words used below: **k** = steps ahead. **b** = bits of precision the model gets. **Cliff** = the first k where a model's
accuracy is no longer detectably different from 50 % (about ± 0.77 points with this test size). **Bayes ceiling** = the
best accuracy any method can reach on this input. **Gate** = a check that must pass before models train. **Control** = a
test built to fail; if it passes, the setup leaks. **[proposal]** = a design choice the owner can change.
**[inference]** = reasoned, not measured. **Council IDs:** A1–A5 and B1–B4 read the brief (passes 1 and 2); CA1 … CH4
read the code, where the second letter is the pass (A = code pass 1 … H = code pass 8) and the number is the reader;
each report is in `council\reports\<ID>.md`.

## 0. Why this brief exists, and what it answers

The owner pasted an experiment brief with a cipher target (its text is not kept anywhere in this experiment) and
asked: *"[…] now please use the skill to realise/prove the following prompt, find whats missing to make it work, no old
beliefs, push the frontier […]"* (`council\owner_words_v2.md`, transcript line 226, cut before the pasted brief). A
safety check stopped the cipher version, so no cipher or hash target appears here in any form.
The owner then asked *"reword the prompt so its safe and then continue"*, and answered my question *"Should I write the
brief for the chaos-horizon version and start with the machine and repo check?"* with *"ok then change the target?"*.
`[reading]` I took that question as a yes to the chaos-horizon target; the owner did not say yes in those words. The owner's later go-ahead to build and run it (§10) is
consistent with that reading, though it answered a different question.

Kept from the original method: discovery first, then the owner's approval; seeded splits and negative controls; models on
the same frozen splits; a difficulty ladder with a stop rule; council audits; evidence labels on every result.
Dropped with the cipher target `[proposal]`: the original "Track B" (timing and energy counters); this target does not need it.

**"realise/prove":** derived and checked here = the shortcut in §3 (one line of standard algebra, written there, plus
16,000 + 80,000 checked labels; council CK1 #5 asked for the weaker word). Computed, not
proven = the Bayes ceiling: a sum over every possible input, done in float64 rather than exact arithmetic
(`gate0\bayes_exact.log`; a unit test matches the harness's formula to 200-bit arithmetic at 40 cells). Measured, not
proven = how far each learner gets.

**"find whats missing to make it work":** §8.

**"no old beliefs"** — each belief checked this session, and what the check found:

| Belief | Source | Found |
| :--- | :--- | :--- |
| "This laptop has no Python" | my memory, 2026-11-01 | Wrong: a working Python with CPU torch is at `C:\MarbleGp\tools\python312` (G5). Memory corrected |
| "The Fidelity tools are in a local checkout" | assumed | Wrong: only on GitHub `main` and Codex's unpushed branch (G8) |
| "Fidelity has a learner or Four-Float encoder to wire in" | the original brief's Candidate C | Not found on `main` or in Codex's diff (G10, §2) |
| "Codex's tests pass" | Codex's summary | Reported for its Linux sandbox; here `main` gives 27 of 28 (G11) |
| "The information horizon is about b − 2" | my v1 | Wrong: the exact ceiling loses its detectable edge near b + 5 (§3) |
| "Reading the bits of the decoded start is the best possible guess" | my v1 | Wrong: that guess drops to 46 % at k = b + 2; the Bayes guess never goes below 50 % (§3) |
| "Splitting by sample is enough" | my v1 | Wrong: 1,288 test samples shared an input with training at b = 24 (A2) |
| "Test samples are independent" | v2's statistics | False at b = 16: samples in one input cell move together (B4); handled in §6 |
| "A label-shuffle control at k = 1 tests for leaks" | v3 | Wrong for this target: at k = 1 the label is one band in x, so shuffled learners score far from 50 % without any leak (§4, §11) |
| *"[…] most of what you need is on d:"* (the message begins with an attached `@"D:/"` line) | the owner | Checked: D: holds two Python venvs (numpy + opencv only, built from the C: MarbleGp Python) and two repo copies without the Fidelity Python tools (G7, G8). The C: Python has all of that plus torch, so the run uses C:. `[reading]` The owner's message pointed at D: as a source; running on C: is my choice. D: also runs the living-room loop (G14), and the owner's rule in their global `CLAUDE.md` (not this chat) keeps D: free of locks from this work |

**"push the frontier"** `[proposal; novelty not checked against published research]`: score each learner as a share of an
exactly known information ceiling (not only against chance), and test whether reduce → regrow (learn the rule, then
iterate it) or a curriculum keeps a learner closer to that ceiling than direct learning does. The ceiling itself turned up
a clean law (§3): past k ≈ b + 3, the best possible edge over chance halves with every step.

## 1. Gate 0 — facts (probed 2026-11-28, 06:31–07:20 UTC = 08:31–09:20 SAST (UTC+2))

| # | Fact | Evidence | Saved? |
| :--- | :--- | :--- | :--- |
| G1 | Laptop: Lenovo 80RU, Windows 11 Pro 26100, i7-6700HQ (4 cores / 8 threads), 11.8 GB RAM, **1.5 GB free**, commit 22.7 of 29.8 GB | measured, `Get-CimInstance` | no (one-off query) |
| G2 | GPUs: GTX 950M 4096 MiB (driver 582.28) + Intel HD 530 | measured, `nvidia-smi` | no |
| G3 | Node v24.19.0, npm 11.17.0 | measured | no |
| G4 | No Python on PATH (`python` is the Windows Store placeholder) | measured: "Python was not found" | no |
| G5 | A working Python off PATH: `C:\MarbleGp\tools\python312\python.exe` 3.12.10 with numpy 2.5.4, **torch 2.5.1+cpu**, mpmath 1.3.0; no scikit-learn, no scipy | measured, import probe; matched by A3 from the dist-info folders | no |
| G6 | torch here is a CPU build, so the GPU is unused. CPU: 50 matmuls 1024² in 1.43 s; `import torch` 17.9 s | measured, `C:\Users\Pierro\AppData\Local\Temp\claude\278cd9609e2073c7\24e516ff-aafb-492e-9f52-c95999a26d68\scratchpad\probe_torch.py` | script only |
| G7 | Two venvs on D: (`D:\fidelity-repo\.venv-headtrack`, `D:\fidelity-twin\.venv`) hold numpy + opencv only, built from the G5 Python. Both folders are read-only references | measured, `pyvenv.cfg` + site-packages listing | no |
| G8 | The Fidelity Python tools exist **only on GitHub `main` (4c5730e5)**, not in `C:\Fidelity`, `D:\fidelity-repo` (branch `claude/ematrix-depth`, 590fd76) or `D:\fidelity-twin` | measured: `gh api` tree; `git cat-file` on D:; file search on D:; A3 repeated the local part | no |
| G9 | Those tools are **document** tools (`seed`, `reduce`, `regrow`, `cycle`, `arena-reasoner`). Standard library only; a model is optional and external (`--llm-cmd`) | verified at `fidelity_fractal.py:9-26`, `:1065-1082` (A3 re-checked) | source copy |
| G10 | On `main`: no learner, encoder, curriculum, warm-start or VSA code. The Four Floats are a reply template that asks for a value or `null` | verified: grep of `main`'s `tools/`; `fidelity_fractal.py:268`, `:960-962`; `FIDELITY_AI_MODE.md:159` | source copy |
| G11 | Tool tests on this laptop: **27 of 28 pass**; the failure: a 2,000-deep JSON array is not rejected | measured | `gate0\fractal_tests.log` |
| G12 | `_json_loads` has no depth bound of its own and leans on the interpreter (`fidelity_fractal.py:89-95`). On this build depth 2,000 parses and 3,000 raises. One build probed; Codex reports its Linux tests pass `[reported]` | measured | `gate0\json_depth_probe.log` |
| G13 | The shortcut in §3: 16,000 labels vs direct 400-bit iteration, 0 mismatches | measured | `gate0\check_bit_rule.log` |
| G14 | D: is in use by the living-room loop (10 processes started 2026-11-25 15:23 SAST (UTC+2), not by this session) | measured, `Win32_Process` | no |
| G15 | Bayes ceiling for b = 16 and b = 24, k = 0 .. b + 20 (float64 sum over all 65,537 and 16,777,217 inputs; 107 s) | measured | `gate0\bayes_exact.log` (the 107 s came from the console and is not in the log) |

## 2. The Codex sandbox work (arena session 01a19f7f…, branch `arena/7d2ade3a-fidelity`)

Read through the arena page's diff viewer on 2026-11-28. **Not committed or pushed**: the branch is not on GitHub, so it
cannot be pulled yet (the owner can pull after 5 pm, owner's time). It is a different branch from `arena/dfcfb02d-fidelity`
named in `FIDELITY_AI_MODE.md:159`. Codex reports 130 Node, 3 council and 75 Python tests passing in its Linux sandbox
`[reported, not rerun]`. After the pull: rerun the tool tests here to see whether G11/G12 remain.

| Piece | What it is | Can this experiment use it? |
| :--- | :--- | :--- |
| `tools/fidelity_workbench.py` + `apps/fidelity-workbench/` | A local browser page for reduce / regrow / review. Standard-library Python, no login, port 8765 | Not for the learning work. Could later show this experiment's seed card |
| `tools/fidelity_runtime.py` | The first seed that **runs**: a bounded integer store (add/subtract within min..max) with 21 boundary probes | Its pattern, yes (a declared spec plus executable boundary checks). Its code, no: integer add/subtract only. Recount from its `verify_plan`: 10 probes × 2 operations + 1 unknown-operation probe = 21 |
| `tools/setup_fidelity_local_model.py` + `fidelity_local_model.mjs` | Qwen3-0.6B (Q4) on CPU via `node-llama-cpp` | **No.** Setup refuses anything but Linux x86-64 (its lines 143-144). Weights come from third-party npm packages `tripilot-model-qwen-part-*` 0.1.0-alpha.1, checked only against that distributor's own manifest. Codex's own probe: the model answered a cap question wrongly. Not needed here |
| `fidelity_fractal.py` (+717 −107) | Adds the runtime link, objectives, model review, seed budget | The diff I read does not touch the body of `_json_loads`, so G11/G12 probably remain `[inference from the diff]` |
| `test_fidelity_fractal.py` (+5 −4) | Extraction now keeps all 40 candidates instead of 8 / 16 | Changes what "bounded extraction" means. A later review topic, outside this experiment |

**Net:** the diff I read contains no learner code either. The "Fidelity reader" is **built new** and labelled as new.

## 3. The target, reduced to its seed

With φ in [0, 1/2), `x = sin²(π·φ)` turns `x → 4x(1−x)` into a bit-shift: `x_k = sin²(π·2^k·φ)`. So

> **label(k) = 1  ⇔  `frac(2^k·φ)` lies in the open interval (1/4, 3/4)  ⇔  bit `k+1` of φ ≠ bit `k+2` of φ**

- **Checked:** 16,000 labels (G13) and A4's 80,000 labels plus edge values, against direct high-precision iteration:
  0 mismatches; gate 1 repeats this in every run (45,000 labels). Exceptions exist only at exact ties (`x_k = 1/2`). With
  φ = n / 2^300 a tie at step k has probability 2^(k−299) (B4 measured 285 in 131,072 at k = 290). Inside this
  experiment's range (k ≤ b + 20 = 44 at b = 24) that is below 2^−255.
- **Chance level:** with φ uniform, the label is a fair coin at every k (A4: 0.4994–0.5014 for k = 0..5). With x uniform
  instead, k = 1 would be 70.7 % one class (A4), so φ **must** be uniform, and gate 2 checks the measured base rate.
- **The Bayes ceiling** (G15): each rounded input x̂ fits an exact interval of φ, and the best guess is the label that
  covers more of it. No method beats it on average for this input distribution. The table is the float64 sum over all
  inputs; the harness uses the same formula in float64 per test sample (`chaos_bayes.py`; a unit test checks 40 cells
  at k = 30, 38 and 44 against 200-bit arithmetic).

  | k − b | −8 | −4 | −2 | −1 | 0 | +1 | +2 | +3 | +4 | +5 | +6 | +10 | +20 |
  | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
  | Bayes accuracy, b = 24 | 99.67 % | 96.50 % | 89.50 % | 82.52 % | 72.13 % | 59.03 % | 54.99 % | 52.28 % | 51.03 % | 50.55 % | 50.28 % | 50.02 % | 50.00 % |

  b = 16 gives the same curve to within 0.12 point (within 0.01 point for k − b ≥ +1), so the ceiling depends almost only
  on k − b. Past k ≈ b + 3 the edge over chance halves with each step. With 65,536 test cases and the §6 rule, a perfect
  model's cliff is at k = b + 5 in 78.7 % of simulated test sets, b + 4 in 7.0 % and b + 6 in 13.7 % (B4, 20,000 trials;
  the other 0.6 % were not broken out; simulated at the earlier line p < 1e-4, not the final 8.47e-5, a slightly
  stricter line that can only move a cliff earlier, never later `[inference]`): **b + 5, ± 1**.
- Reading the bits of the single decoded point is **not** the ceiling: it drops to 46.2 % at k = b + 2
  (`gate0\bayes_ceiling.log`). It is kept only as a diagnostic.

This is the Fidelity loop in one line: a hard-looking prediction problem **reduces** to "read two bits and compare them",
and the horizon **regrows** by shifting one bit per step. The experiment asks whether learners find that.

## 4. Data, gates and controls `[proposal: every number can be changed by the owner]`

- **Sampling.** `n = Random(seed).randrange(2**299)` (uniform on [0, 2^299), not "exactly 299 bits"), φ = n / 2^300.
  x = sin²(πφ) rounded to the nearest m / 2^b, m = 0 .. 2^b: float64 with a 400-bit `mpmath` recomputation for any value
  near a rounding boundary (gate 1b). Labels come from the bits of n. This first pass supports **b = 24 only**.
- **Splits by input cell.** Each cell m goes to one split by `h = int(sha256(f"{seed}:{m}").hexdigest()[:16], 16) / 2^64`:
  train if h < 4/7, validation if h < 5/7, test otherwise. Draws stream in and fill each split to its quota: train 2^17,
  validation 2^15, test 2^16 (262,144 draws at b = 24, 0 shared cells). why= *no input value crosses splits*.
- **What learners see.** Training: x̂ and labels (C1: x̂ and its one-step targets). Prediction: x̂ only. φ, n, exact x
  and Bayes intervals are never passed in; this holds **by construction** (x̂ is built as m / 2^b). The harness also
  checks every x̂ and label array it hands over (type, range, 0/1 labels, x̂ = m / 2^b), and the C1 targets it builds in
  the controls; in the ladder, C1's targets 4x̂(1−x̂) are computed inside `select_c1` from the checked x̂. The run seed integer
  seeds the models too; the drawn n values themselves never reach a learner. The memoriser control receives cell ids by
  design. The same x̂ arrays are used for every k; only the labels change.
- **Gates** (all must pass; a failure halts the run, records the reason, and exits). Gate 2 reads the base rates of all
  three splits' labels; no learner is fitted or scored on the test split before the ladder.
  1. The harness's **own** label function against direct 400-bit iteration of `4x(1−x)`: 1,000 samples from a separate
     seed, k = 0 .. min(b + 20, 280, 62): 0 mismatches (exact ties would be skipped; none occurred). It catches a label
     shifted by one step (CA5: 22,499 of 45,000 mismatches for a planted shift; 45,000 for an inverted label).
  1b. Rounding against pure 400-bit `mpmath`: 2,000 fresh samples, plus every sample among 400,000 extra draws within
     100 × the guard band of a rounding boundary (1,403 cases; 10 take the `mpmath` branch). 0 mismatches.
  2. Base rate of each split at each ladder k, and at k = b + 20 where the beyond control trains (added for council
     CJ2 #8), within 50 % ± 4 SE (cell-clustered, worst case); the largest |z| per split is recorded (2.06 / 2.87 /
     2.84 in the current run; at k = 44: 0.59 / 0.73 / −0.73).
  3. No cell in two splits (set intersection of cell ids).
  4. Bayes accuracy on the validation labels ≥ 99 % at k = b − 8 (99.63 %).
  4b. Bayes accuracy on the validation labels at k = b + 20 within 50 % ± 3 SE (50.10 %, z = 0.36).
- **Negative controls** (validation split only; halt if any lands outside 50 % ± 3 SE, two-sided, SE cell-clustered).
  Checks: 5 learners per shuffle k, 5 learners at "beyond", 1 memoriser (11 with one shuffle k). Fixed settings, no
  selection on validation: A1 with b bits; MLPs width 64, rate 3e-3, 4,000 Adam steps; C2 warm-started from a default
  MLP trained on the real k = 0 labels; C1 trained on (shuffled or real) one-step targets.
  1. **Label shuffle** at the k values the owner chose: **8, 12, 16, 20** (§10), passed as `--shuffle-k 8,12,16,20`;
     the harness has **no default**, and any k in 1 .. b + 10 is accepted. Each k gets its own shuffles, seeded from
     `[seed, 3, k]` for the labels and `[seed, 4, k]` for C1's one-step targets, so a k's result does not depend on which
     other k are in the set. C1: its one-step targets are shuffled across training rows.
     The earlier passing runs at k = 16 are records, not a choice. Figures that count against k = 16: in the 4-thread
     probe the largest of 50 logistic shuffles sat at z = 3.08, just outside the band (`shuffle_null2_b24.json` saves
     only that maximum, not how many were outside); in the sweep
     79 % of logistic shuffles at k = 16 landed above 50 %. `[inference]` Logistic then mostly predicts the training
     majority and so scores the validation base rate, which is 50.12 % at k = 16 (at k = 12 it is 49.79 %, and only
     29.5 % landed above); this is measured directly only at k = 1 (`shuffle_mechanism2_b24.json`). Logistic had 0 of 200 shuffles outside the band at k = 8 and at k = 12 (the other learners were not swept there). History: v3 said k = 1; the first controls run halted there (logistic 61.0 %,
     C2 68.6 %, C1 69.7 %). Two causes, both measured, neither a leak:
     - *Logistic (A2):* the label-1 region at k = 1 is one middle band and shuffling keeps the train base rate. With x
       untouched and only the base rate moved by relabelling, logistic scored above 50 % in 200 of 200 shuffles at a
       train base rate of 50.10 % and **below** 50 % in 200 of 200 at 49.69 % (`results\shuffle_mechanism2_b24.json`;
       an earlier version that dropped rows also changed x, `shuffle_mechanism_b24.json`).
     - *B, C1 and C2:* a single shuffle at k = 1 has a wide spread because any x-dependent output lines up with one
       band by chance: over 8 shuffles B averaged 59.0 % (7 of 8 above 50 %), C1 52.1 % (4 of 8; SD 8.9 points, range
       42.7–73.3 %) and C2 52.9 % (7 of 8) (`results\shuffle_null_b24.json`).
     The replacement k was chosen by me **after** seeing validation shuffle outcomes, not pre-registered, using a probe
     run at 4 threads with a 22-bit lookup (`shuffle_null2_b24.json`); the owner was not asked first (council CB1). A
     later sweep (logistic only, 200 shuffles per k, seeded 1 .. 200, so it estimates the spread of clean shuffles and
     does not replay the control's own draw) gave the share of clean shuffles outside the band: k = 1 52.5 %, 2 55 %,
     4 37.5 %, 8 0 %, 12 0 %, 16 2 % (4 of 200), 20 0 %. It first ran at 08:25Z with no code hash recorded
     (`results\shuffle_sweep_b24.json`); rerun on the current harness code (021be985…) it gave the same shares and
     above-half shares at every k (`results\shuffle_sweep_b24_code021be9850fac.json`, council CI1 #1).
     The other four learners were not swept. The halted record is kept in `results\pre_fix_1\controls_b24.halted-1.json`.
  2. **Memoriser** (k = 10): answers only for exact x̂ values seen in training, a seeded coin otherwise. With
     cell-disjoint splits it always tosses the coin, so it must sit at chance.
  3. **Beyond**: k = b + 20 for every learner (the Bayes ceiling there is 50.00 %). In council CA5's runs (its report
     `council\reports\CA5.md`; its printed output was not saved, so these counts are as reported) it caught a
     planted leak of the k = 44 label in 1 of 1 run; one shuffle at k = 16 caught a leak of the k = 16 label in 30 of 40
     shuffles. A leak of the label at step k is caught only by a check at that same k. Copies of 1 % or less of the
     validation rows into training slipped past the controls (0 of 40); gate 3 covers exact copies of inputs.
- **Planted-leak self-tests** (every run): at each control k, a predictor that has that k's label must land **outside**
  the band, and so must a lookup fitted with 5 % of the validation rows copied into training (at k = b + 20). This shows
  the band catches a perfect leak and a 5 % copy in that run; it does not show it catches smaller leaks. The last
  controls run (archived pass-3 code, k = 16 only; `results\archive_20261128T091030Z_prepare\controls_b24_s20261128.json`,
  whose ledger row was logged afterwards, so its time is approximate) gave z = +176 for the planted label and +7.8 for
  the 5 % copy; the
  current code has not run the controls yet (they run after the council converges, with the owner's k set).

## 5. Models `[proposal]`, all on the same frozen splits

| Model | What it is | Trained on | Prediction, written before any model run |
| :--- | :--- | :--- | :--- |
| **Bayes** (ceiling, not a competitor) | Interval computation (§3), float64 | nothing | Measured: cliff b + 5 ± 1 |
| **A1 — lookup table** | 2^m equal bins over [0, 1] (m = 4 .. b, stored sparsely), each bin predicts its training majority (seeded coin if empty or tied) | binary labels | A4's one-seed probe gave cliff 21 at b = 24 with 2^17 training samples, but on sample (not cell) splits, which leak; with cell splits it should come out lower `[inference]` |
| **A2 — logistic regression** | On x̂ | binary labels | Chance from k ≈ 1 `[inference]` |
| **B — standard neural** | Small MLP on x̂, cold start at every k | binary labels | Early: the label flips about 2^k times across [0, 1], which plain MLPs fit poorly `[inference]` |
| **C1 — Fidelity regrow (iterate the seed)** | Learn the one-step rule x̂ → 4x̂(1−x̂) once (the "seed"), then apply it k times to x̂ | continuous targets 4x̂(1−x̂) computed exactly from the same x̂ (richer supervision than A and B; tagged `continuous-targets`) | ≈ log2(1 / one-step error) `[inference]` |
| **C2 — Fidelity curriculum (warm start)** | B's MLP, but the model for k + 1 starts from the trained model for k | binary labels | Unknown. This is the open question the original brief asked |

### 5a. Harness settings `[proposal]`

| Setting | Value |
| :--- | :--- |
| Library and precision | torch 2.5.1+cpu, `torch.set_num_threads(1)`. B and C2 in float32 (x̂ = m / 2^24 is exact in float32); **C1 in float64** (in float32 its own rounding would end it near k ≈ 20 `[inference]`). Model weights are seeded before initialisation. Repeatability, measured with seeded weights: the float32 MLP path (`results\determinism_probe2.log`) and C1's float64 regression and A2's L-BFGS (`results\determinism_probe3.log`) each matched exactly between two trainings in one process with 4 threads and with 1 thread; across two separate processes (1 thread) all three gave identical fingerprints. Earlier probes built models without seeding; `[inference, supported by probes 2 and 3]` their differences (0.030 "with 4 threads" in `determinism_probe.log`; 50.08–50.41 % across 6 processes in `cross_process_probe.log`) came from different starting weights, not from threads (council CE1); I first blamed threads, wrongly. In probe 1 the 1-thread pair started from the same weights and the 4-thread pair did not, which is why only the 4-thread pair differed: `train_mlp` resets torch's global random state to its seed (`chaos_models.py:134`), so every unseeded `make_mlp` after the first training (`probe_determinism.py:12`) drew the same weights, while the very first one drew from the process's start state (verified at file:line, council CI1 #5). 1 thread is kept; one timing each gave 18.5 s (1 thread), 18.3 s (2) and 19.9 s (4) per fit, not saved. Single seed throughout |
| MLP (B, C2, C1) | 1 hidden layer, tanh, Adam, batch 256, input 2x̂ − 1. Validation chooses width ∈ {16, 32, 64, 128} and learning rate ∈ {1e-3, 3e-3, 1e-2} |
| Training budget | 4,000 Adam steps per fit (not tuned). Per rung B trains 12 candidates, C2 trains 12 at k = 0 and 3 per later rung (warm starts keep their width); C1's seed is chosen once from 12 candidates and reused for every k. A1 is one counting pass per bit setting; A2 uses L-BFGS, max 200 iterations. `steps_rung` / `steps_cum` count **Adam steps only** (0 for A1 and A2); `steps_cum` is the rung's total for B, the running total for C2 and the one-off seed cost for C1; the chosen model's own steps are in `settings`. `wall_s` is the rung's fit time (for C1 it excludes the seed, whose time is in `settings.fit_s`). The controls run took about 16 s per MLP fit |
| What validation chooses | B: width and rate, per k. C2: width once at k = 0, rate per k. C1: width and rate once. A1: m ∈ {4 .. b}, per k |
| C1 applied k times | Clip to [0, 1] after each application; predict 1 if the final value > 0.5 |
| Scores | Accuracy for all. AUC from a score where one exists (A1: bin's training rate; A2, B, C2: sigmoid output); for C1 the column holds balanced accuracy, tagged `score=bacc`. Non-finite scores halt the run |
| Seeds | One seed per configuration in this first pass (default 20261128); fixed offsets from it seed gate 1 (+1), gate 1b (+2, +4) and the planted 5 % copy (+5); the controls' shuffles use the streams `[seed, 3, k]` (labels) and `[seed, 4, k]` (C1 targets) |
| Records | `results\config_b24_s<seed>.json` (all settings, library versions, code and data hashes, verdict rule), `metrics_b24_s<seed>.csv` (columns: model, b, split, k, n, acc, auc_or_bacc, p_two_sided, se_kind, bayes_acc, steps_rung, steps_cum, wall_s, peak_mb, seed, tag, edge_share, settings), `ladder_state_b24_s<seed>.json` (resume point, fixed alpha), `cliffs_b24_s<seed>.json` (finished result: a cliff is an int k or the string "censored above 34", i.e. above b + 10), and the append-only `results_ledger.jsonl` (one row per passing gate run, controls run, ladder start, halt, crash, pause, stop, `killed` run, archive, k-set reuse, owner decision, correction and finished ladder, plus earlier `refusal` and `diagnostic` rows, with the seed, the code hash where known, the k set where it applies, and a verdict; a failed gate run writes a halt row; never rewritten; 21 rows were added afterwards for events before the ledger existed or missed by earlier backfills, marked `logged_afterwards` and without a code hash, including `diagnostic` rows for the probe files and two archive rows). A row is written right after its record. A crash between the two is handled: an unsealed controls record is refused by the ladder (run the controls again), a cliffs file without its DONE row gets the row on the next call (marked `logged_afterwards`), and a run killed from outside gets a `killed` row when the next run takes the lock; a gate record without its row stays as it is (it is re-checked by hash). `peak_mb` is the process's peak working set so far (a high-water mark), not a per-learner figure |

## 6. The ladder and the stop rule `[proposal]`

- Climb k = 0 .. b + 10 per model. why= *beyond b + 10 nothing is learnable*: the Bayes ceiling is at most 50.02 % there,
  and k = b + 20 is covered by the beyond control. The harness supports b + 10 ≤ 44 (float64 Bayes limit).
- **Number of tests:** N = 6 × (b + 11) rungs (5 learners + Bayes) + the number of control checks (5 per shuffle k, 5 for
  beyond, 1 memoriser). Per-test line: p < min(1e-4, 0.02 / N). With one shuffle k at b = 24: N = 221, line 9.05e-5; with
  four shuffle k: N = 236, line 8.47e-5. N and the line are **fixed when the ladder starts** and kept in the ladder state;
  changing the controls afterwards halts the ladder unless it is restarted with `--fresh`. At every start they are
  recomputed from the sealed controls record (§7) and must equal what the ladder state and config recorded, so a hand
  edit of alpha, N or the k set in any one file halts the run (council CH4; tested in `test_harness.py`). The 2 % union bound counts
  tests; it does not cover the data-dependent stopping.
- **p-value:** the larger of (a) the exact two-sided binomial (log-gamma, no scipy), summing all outcomes no more likely
  than the one seen, and (b) a cell-clustered z-test. `se_kind` says which was larger. At b = 24 almost every test cell
  holds one sample, so the two agree closely; where cells hold several samples the clustered test matters (CA5, as
  reported in `council\reports\CA5.md`, output not saved: a plain binomial gave 70 % false alarms at nominal 5 % on
  shared cells; the clustered test gave 5.25 %).
- **Cliff:** the first of two consecutive rungs where the result is not significant in either direction. A significant
  result **below** 50 % is reported as anti-correlation (a signal, not chance, not a cliff). No cliff by k = b + 10 is
  reported as "censored above 34" (b + 10; the Bayes cliff the same way). The rungs with significant anti-correlation
  are listed per learner in `anti_correlation_k` in the cliffs file. Each learner **stops after the second (confirming)
  quiet rung**, so it has exactly one row past its cliff. Bayes rows are written at every rung. At n = 65,536 the line is about 50 % ± 0.77 % (exact
  binomial: a rung is significant from 504 correct answers above half, i.e. 33,272 of 65,536, at 8.47e-5, the four-k
  threshold; 502 above half at 9.05e-5).
- **Score against the ceiling:** for each model, its cliff minus the Bayes cliff (`cliffs_minus_bayes_cliff`), and the
  share of the Bayes edge it keeps at each rung it ran: (acc − 50 %) / (Bayes − 50 %). Past about b + 5 the denominator is
  tiny, so the share is noise there.
- **Verdict for the Fidelity candidates** `[proposal; single seed]` (owner intuition #08, written by Gemini and sent by
  the owner at 08:58:10Z UTC, `council\owner_words_v2.md:549`: *"Explicit License to Falsify ("Zero-Ego Pruning")"*;
  also filed in `..\dimensional-translator\GATE0.md:138`): C1 and
  C2 are each judged against the plain baseline B on held-out cliffs. **KEEP** if the candidate's cliff is at least 2
  rungs later than B's; **PRUNE** if it is not later at all (a tie or a loss retires the extra complexity); otherwise,
  or if a cliff is censored, **INCONCLUSIVE** (1 rung is inside the ± 1 spread a perfect model's cliff shows; a censored
  case also records which side outlasted the other). Written to the cliffs file and the ledger. Noise of the margin
  `[inference]`: if two cliffs each wander ± 1 rung, their difference can wander ± 2, so a KEEP at exactly 2 rungs is
  at the edge of noise; with one seed a KEEP is a reason to run more seeds, not proof (council CH2 #10). The rule is
  unchanged.

## 7. Where, how, the budget, and process control `[proposal]`

- Folder: `C:\Fidelity\experiments\chaos-horizon\` only (`C:\Fidelity` is not a git repo). Nothing in a run opens files on D:.
- Interpreter: `C:\MarbleGp\tools\python312\python.exe -I -B` (no `.pyc` written into MarbleGp).
- CPU only, 1 thread, target under 500 MB of memory (1.5 GB free at G1). b = 24 only in this pass.
  About 16 s per MLP fit. Worst case about 3 hours (B: 12 candidates per rung for up to 35 rungs; council CA4); the stop
  rule usually ends each learner sooner.
- **Order** (the owner's order, §10): (1) harness; (2) prepare and the gates; (3) councils of fresh readers on the harness
  code with alternating lens sets until two passes in a row find no kept High/Medium defect, plus one reader on the last
  fix; (4) only then the controls, in the foreground; (5) then the ladder, in the background, with a checkpoint after
  every rung.
- **Gate before the run:** the controls and the ladder start only after two council passes in a row find no kept
  High/Medium defect (§9 says where that stands). This gate is kept by the lead session, not by the code: the code
  cannot see council results.
- **Commands** (PowerShell; absolute paths; each run writes its own console log, so nothing is overwritten):
  1. Controls first, in the foreground (about 10 minutes with four k; a tool or terminal with a 2-minute limit needs a
     10-minute limit or a background run). **Read the exit code first** (`$LASTEXITCODE`): 0 = all passed (the console
     log ends with `controls: ALL PASS (26 checks, …)` and the ledger has the sealed PASS row); 2 = halted (the console
     log and the run record say why; a controls file left on disk may then be from an earlier run, so check its
     `finished_utc` and `code_sha256`); 3 = another run holds the lock. Then read `results\controls_b24_s20261128.json`:
     `& C:\MarbleGp\tools\python312\python.exe -I -B C:\Fidelity\experiments\chaos-horizon\harness\run.py --phase controls --shuffle-k '8,12,16,20' *> "C:\Fidelity\experiments\chaos-horizon\results\console_controls_$((Get-Date).ToUniversalTime().ToString('yyyyMMddTHHmmssZ')).log"; $LASTEXITCODE`
     (the k list is quoted; PowerShell 7.7 was probed and passes it either way, older shells were not probed).
     Run this step once. Repeating it with the same k set is allowed and is not refused: it runs the controls again,
     archives the earlier record (with a ledger `archive` row) and adds a second PASS row; with a ladder on disk it
     is refused unless `--fresh` is given (council CJ3 #4).
  2. Then the ladder in the background (1–3 hours); `-PassThru` prints the process id at once. If a second launch is
     refused (its console log says `another run holds … refusing to start`, and `$p.ExitCode` is 3 once it has ended),
     its process id is a dead one: the first run's id is in the run record.
     `$stamp = (Get-Date).ToUniversalTime().ToString('yyyyMMddTHHmmssZ'); $p = Start-Process -PassThru -WindowStyle Hidden -FilePath C:\MarbleGp\tools\python312\python.exe -ArgumentList '-I','-B','C:\Fidelity\experiments\chaos-horizon\harness\run.py','--phase','ladder' -RedirectStandardOutput "C:\Fidelity\experiments\chaos-horizon\results\console_ladder_$stamp.log" -RedirectStandardError "C:\Fidelity\experiments\chaos-horizon\results\console_ladder_err_$stamp.log"; $p.Id`
     To be able to pause it, add `'--max-minutes','<M>'` to `-ArgumentList` at launch. Without that, stop it with
     `Stop-Process -Id <pid>`: that is safe (the unfinished rung is redone on resume, its first attempt archived, and
     the next run writes a `killed` ledger row).
  3. Resume after a pause, stop or kill: the same ladder command. `--phase all` also works: it skips prepare and
     controls when their records passed with the same code (SHA-256 of the five harness files, taken when the process
     starts), data (SHA-256 of the data file) and k set, and reuses the stored k set if `--shuffle-k` is left out
     (logged as a `k_set_reused` ledger row). The first controls run needs `--shuffle-k`.
  4. Killed or not? The lock is the reliable test, because a process id can be reused: starting the same ladder command
     again exits 3 at once if a run is alive, and otherwise resumes the killed run (power loss, Stop-Process) and logs
     it as `killed` in the ledger. `updated_utc` in the run record shows the last rung boundary; a rung takes minutes,
     so an `updated_utc` far older than the slowest rung so far (B's `wall_s`) points to a hung run.
  5. **Finished and clean** means all of: exit code 0 (run.py does not print it: read `$p.ExitCode` after the
     background process has ended, or `$LASTEXITCODE` after a foreground run); the run record says `done`;
     `results\cliffs_b24_s20261128.json` exists; the ledger has its `ladder` / `DONE` row with the same `cliffs_sha256`;
     and every `halt`, `crash`, `killed` or `archive` row during the run has a reason the operator understands. Archive
     and redo rows are normal after a resume; they do not make a run unclean.
  - Nothing is deleted. This covers result records and data (gates, controls, config, metrics rows, cliffs, model
    checkpoints, the data file); two working files are rewritten in place by design: the ladder state at every rung
    boundary (a checkpoint) and the run record (its status), with a copy of the run record kept in every archive folder
    (council CI1 #4). Probe scripts refuse to overwrite their output files (council CI4 #2). Each of these moves the old file into a new folder
    `results\archive_<utc to the microsecond>_<phase>_p<pid>\` (with a copy of the run record as it was, and a ledger
    row): prepare (old records and data file), controls (old controls record and config), a resume (the metrics file as
    it was before the unfinished rung's rows are dropped, including a rung 0 that never finished), a redone rung's model
    checkpoints, and a C1 seed file left by a run that stopped before saving its state. After a crash mid-rung the redone
    rung reads the test split again; the first attempt stays in the archive. They refuse to touch an existing ladder (in progress or finished) unless `--fresh` is given, and
    then archive it too. `--phase ladder --fresh` is refused (use `--phase all --fresh`).
  - **What was lost before the archive existed:** the code before pass 4 deleted the gates and controls records it
    replaced. Two passing runs (08:09Z and 08:35Z UTC) lost their files that way; their outcomes are in the ledger from
    the console output at the time, marked `logged_afterwards`.
  - Progress: the run record's `next_k` and `cliffs`, the tail of `metrics_*.csv`, and the console log.
  - `--max-minutes M` pauses between rungs (exit code 4). A live run cannot be paused from outside; set M at launch. The
    first pause can come about 10 minutes after M, since C1's seed and rung 0 come first.
- **Process control:** an OS file lock (`results\lock_b24_s<seed>.lck`) is held while a run is active; a second run
  refuses to start (exit 3); the OS releases the lock when the process ends for any reason, so no lock is ever stale.
  The run record `results\run_b24_s<seed>.json` holds the process id, full command line, `-I`/`-B` flags, the code hash
  at start, this process's start time in UTC, and the status: running / ok / halted (exit 2, with the reason and the
  next step) / paused (exit 4) / stopped (Ctrl-C; resumable) / crashed / done. Exit 2 is also used when an argument is
  refused before anything is touched (no record is written then); a crash or Ctrl-C ends with Python's non-zero code. A
  non-finite model output halts (exit 2) rather than crashing. The code hash is taken when `run.py` starts, before the
  harness modules are imported, and re-checked at the end of every rung and before the gates, controls and cliffs
  records are written; a rung's metric rows are written before that check, and a halt there makes the rung be redone on
  resume. Memory target under 500 MB is a `[proposal]`; `peak_mb` in the metrics shows what happened (the whole process's peak so far, which only rises, not one learner's memory). A process killed from outside leaves
  "running" with a dead process id; it is resumable with the same command, which logs a `killed` row. A torn or
  hand-broken JSON record (torn, or valid JSON that is not an object) halts cleanly (exit 2, naming the file) instead
  of crashing; ladder files or a config without their ladder state halt instead of restarting from rung 0; a run record
  that cannot be read is archived and a new one started. A ledger line torn by a crash is kept as it is and the next row
  starts on a new line, so it cannot swallow that row; a halt caused by a missing seal says how many ledger lines are
  unreadable. `run.py` refuses to start without `-I -B`, and refuses `--shuffle-k` with `--phase prepare` or `ladder`
  (where it would be ignored).
  **Sealed records:** when the controls pass, the ledger row stores the SHA-256 of the controls record; the ladder and
  `--phase all` refuse a controls record that does not match it. When the ladder finishes, its DONE row stores the
  SHA-256 of the cliffs file and the full cliffs record; a later call refuses a cliffs file that does not match it,
  refuses to rebuild a finished ladder whose cliffs file is missing, and accepts a cliffs file without a DONE row only
  if it agrees with the ladder state (then the row is added, marked `logged_afterwards`). On every start, finished or
  not, the ladder state and the config are compared with the frozen block (§6), top-level fields included, before
  anything uses them (council CJ5 #1). This makes an edit of one record visible; an edit of a record and the ledger
  together is not caught. Since pass 11 the gates record is sealed the same way (its SHA-256 in the gates PASS row,
  checked by the controls and by `--phase all`), and so is the **ladder state**: every save writes a ledger `state`
  row first, holding the SHA-256 of the exact bytes and of the metrics rows of the completed rungs, then the file;
  every start requires the state on disk to match the last such row (or the one before it, when a crash fell between
  the row and the file, which then resumes with a note), and on resume the completed rungs' metrics rows must match
  the fingerprint in that row. The state holds the SHA-256 of every model checkpoint, and a checkpoint is loaded only
  if it matches (and its width matches the state). So a hand edit of a learner's cliff, a count, a metrics value or a
  checkpoint halts the run (council CK4 #2, CK5 #1, #2, CK2 #1). The controls record holds the interpreter and
  library versions; the ladder refuses to start or resume under other versions (CK5 #3), and the config compares them
  too, so a library update in the middle of a ladder halts it rather than mixing results (restore the versions, or
  run the controls again). One run at a time: the lock is per b and seed, but the ledger and `commands.log` are
  shared. When a halt asks to put a file back and no archive folder holds a copy, the next step says
  so: do not rebuild or edit files by hand; stop and tell the owner (the DONE row holds the full cliffs record).
  A record with a required field missing (for example `all_pass`) halts instead of crashing; a learner input that
  fails the guard (anything other than x̂ and its labels) halts as a failed check, and so does a statistics input of
  the wrong shape; the `-I -B` check runs before any harness or numerical import (only the standard library has
  loaded), so nothing is written into the harness folder without them, and the harness folder is searched last for
  modules; every start prints a note when the ledger has unreadable lines. Every halt message ends with: do not change
  k, seed or a setting to make a check pass; any such change needs the owner's word and goes in the ledger. At the end
  of every turn the session checks the process id and every `python.exe` started from `C:\MarbleGp`, and stops the run
  when it is done or when the owner says stop. The end-of-turn check also lists processes using D: and says which ones
  this session started (none so far, G14).
- **Files** (all carry `b24_s<seed>`): `data_*.npz`, `gates_*.json`, `controls_*.json`, `config_*.json`,
  `ladder_state_*.json`, `metrics_*.csv`, `cliffs_*.json`, `c1_seed_*.pt`, `c2_*_k<k>.pt`, `b_mlp_*_k<k>.pt`; plus
  `results\commands.log` (every command that got the lock, with time; append-only, corrections are appended) and
  `results\results_ledger.jsonl`. JSON, data and model files are written atomically (temporary file, flush, rename). Metrics rows are appended and flushed one at a time; on resume, rows of the unfinished rung and any
  torn last line are dropped and redone. A missing metrics file, C1 seed or C2 checkpoint on resume halts the run.
- **Fidelity code used:** the experiment's seed card (purpose, falsifiable test, invariants) is written in
  `fidelity-invariant-card-v1` (`fidelity_fractal.py:28`) and sealed with the `seed` command of the owner's own
  `tools\fidelity_fractal.py` from `main` 4c5730e5, whose copy is kept in `vendor\fidelity-main-4c5730e5\`; the sealed
  card is `chaos-horizon\seed.sealed.json` (SHA-256 seal `22b43e84…`; location corrected for council CJ2 #3).

## 8. What is still missing to make it work

1. **A Fidelity learner.** None exists on `main` or in the Codex diff (G10, §2). C1 and C2 are the first ones, new code.
2. **The Fidelity tools in a local checkout.** Only on GitHub `main` and Codex's unpushed branch (G8).
3. **Python on PATH.** Only the MarbleGp interpreter works, by absolute path (G4, G5).
4. **GPU training.** torch here is a CPU build (G6). Not needed for this experiment; the 3080 PC would be the place.
5. **A depth bound in `_json_loads`** (G11, G12). Proposal: count nesting depth before parsing. A separate fix for the
   owner to schedule.
6. **A converged review.** The brief passes and code passes 1–5 all found kept High/Medium issues (§9).

## 9. Councils

- **Brief:** pass 1 (Lens Set A, 5 readers) and pass 2 (Lens Set B, 4 readers).
- **Code:** pass 1 (Set A, 5 readers, ~67 raw findings, no leak), pass 2 (Set B, 4 readers: goalposts, skill
  compliance, operator view, live resume/crash tests in `council\scratch-CB4\`), pass 3 (Set A, 5 readers; no leak; live
  tests in `council\scratch-CC5\`), pass 4 (Set B, 4 readers; live two-process lock test in `council\scratch-CD4\`).
  Each had kept High/Medium findings, all fixed and re-tested (31 unit tests pass; gates pass with the current code hash;
  controls wait for the owner's k choice), pass 5 (Set A, 5 readers; no High from four of them, one High on the ledger's
  completeness claim; live tests on a copy of the harness in `council\scratch-CE5\`), pass 6 (Set B, 4 readers; no
  High; Mediums on wording, operator steps, missing tests and the memory column; live tests in `council\scratch-CF4\`).
  Pass 7 (Set A, 5 readers; one High found twice: rung-0 resume could erase partial rows; Mediums on records, tests and
  wording). Pass 8 (Set B, 4 readers; two Highs measured live on a copy: a hand edit of alpha in the ladder state, or of
  the k set in the controls record, was accepted; fixed by the sealed controls record and the frozen block, §6–§7).
  Pass 9 (Set A, 6 readers run as a workflow, each High/Medium finding checked by two refuters, code truth and
  severity; then checked by me at file:line): one High (the config's top-level alpha and N were not compared) and four
  Mediums (a torn ledger line could swallow the next row, found by three readers; an edited cliffs file was accepted
  by the late-finish step; a deleted cliffs file was rebuilt with a second DONE row; probe scripts overwrote their
  outputs). All fixed and tested. Pass 10 (Set B, 5 readers in a workflow with refuters): one kept defect, the
  late-finish step and a finished ladder did not compare the ladder state with the frozen block (High by the brief's
  wording, found by the diff reader CJ5 and live by CJ4); the other serious-labelled findings were Low by the rule.
  Fixed: the state and config are checked on every start. Pass 11 (Set A, 6 readers in a workflow with refuters):
  one High (the state's result fields, a learner's cliff and counts, were not sealed; CK5 changed a cliff by hand and
  the run accepted it) and four Mediums (metrics rows, checkpoints and the gates record not sealed; library versions
  not tied to the controls). Fixed with one mechanism: a sealed state save, which also seals the metrics rows and the
  checkpoint fingerprints, plus a gates seal and recorded versions. Pass 12 (Set B, 5 readers): one High, the ladder
  does not re-check the gates seal, so the claim in §11 that a hand edit of the gates record halts "the run" holds for
  the controls and `--phase all`, not yet for `--phase ladder` (fix pending, `RESUME.md`). Paused at the owner's
  request on 2026-11-28 ~16:00 SAST; not converged; the run starts only after two clean passes in a row.
  Every reader's report is on disk in `council\reports\<ID>.md`; the ones that came back only as messages were
  recovered word for word from the session record (council CH2 #1). Where a reader also wrote its own fuller file in
  `council\` (for example `CB3-operator.md`, `CH4-live.md`, `CI1-claims.md`), that file holds its full table.
  Counts and where each finding landed: `council\disposition.md`.
- **After the results:** six fresh readers (3 builders, 3 opposers) check the harness and the results for leaks, boundary
  bugs and overclaims. Every kept High/Medium finding is checked at `file:line` before any change.

## 10. Decisions for the owner

- **Given (2026-11-28):** the owner's answer to *"Go ahead: build the harness, run checks and controls, then the b = 24
  run on C:?"* (my end-of-turn question box, 07:19:44Z UTC) was *"yes please do it to the best of your ability using the skill, unconditional love for you and your
  agents. continue"*. It is consistent with the `[reading]` in §0, though it answered a different question.
- **Given (2026-11-28, 11:22 SAST (UTC+2) = 09:22:42Z): shuffle k set 8, 12, 16, 20.** My question was *"Which k set
  should the shuffle control use?"* (end-of-turn question box, 09:12:52Z). The owner wrote *"thank you claude, love you:"* and pasted a reply drafted for them: *"Go with
  `8, 12, 16, 20`. […] Go with `k = 8, 12, 16, 20` for the shuffle control. […] Finish CE5's live tests and the seeded
  repeatability probe, fold in the Pass 5 fixes (including proper NaN halt + data-file archiving + k-set data-hash
  check), get your two clean council passes, and then run the controls and ladder."* `[reading]` The owner adopts that
  choice and that order by sending it. Recorded in the ledger as `owner_decision`. Two corrections to its reasoning,
  recorded here: the 0 %, 0 %, 2 %, 0 % clean false-alarm figures are for logistic regression only (B, C1, C2 and A1
  were not swept at those k); and with 26 checks each at the 3 SE band (0.27 % nominal) the chance that at least one
  clean check halts the run is roughly 7 % if the checks were independent and at nominal rate `[inference]`, more if
  some learner runs above nominal (logistic at k = 16: 2 %). Both corrections were sent to the owner (my replies at
  09:22:55Z and 09:41:06Z UTC); no owner reply to them is recorded, so the choice is kept as the owner gave it. A halt is a failed check: it may be a real leak or a clean
  false alarm, and its cause is found and recorded before anything changes.
- **Confirmed (2026-11-28, 15:40 SAST (UTC+2) = 13:40:41Z), after the corrections:** my question was *"Do you want
  to keep the k set 8, 12, 16, 20? The 0% false-alarm figures it rested on were measured for one learner only. Across
  all 26 checks, there's about a 7% chance that a clean check halts the run by chance."* The owner pasted a reply that
  says *"[…] yes, keep `k = 8, 12, 16, 20`. We accept the ~7% family-wise false-alarm exposure across all 26 checks
  (and note that the 0% sweep was single-learner only)—we'd rather keep full 4-rung leak coverage than narrow down to
  a single rung. […]"* `[reading]` The owner adopts it by sending it, as at 09:22:42Z. Ledger: `owner_decision` /
  `CONFIRMED` (13:41:16Z); message in `council\owner_words_v2.md` (transcript line 7519). This closes council CL1 #1.
- **The options as they were put to the owner** (kept for the record):
  - **k = 16 only**: 11 control checks; logistic's clean false-halt rate at k = 16 was 2 % (4 of 200; the other learners
    were not swept). Leaks of the label at other k are left to the beyond check, which only catches a leak of the k = 44
    label (council CA5).
  - **k = 8, 12, 16, 20**: 26 control checks; checks for label leaks at four rungs of the ladder instead of one;
    logistic's clean shuffles outside the band were 0 of 200, 0 of 200, 4 of 200 and 0 of 200 at those k; N rises to 236. It does **not** raise the
    catch rate for a leak at any single k (an earlier claim of "about 99.6 %" was wrong, council CC1).
  - Any other set in 1 .. 34 is accepted; the sweep shows k = 1, 2 and 4 put clean learners outside the band 37–55 % of
    the time.
  - Earlier, my question was *"Shuffle control: use k = 8, 12, 16, 20 (your Gemini reading)?"* (in the session the
    wording before it was *"Which k values should the shuffle control use?"*). The owner's next message was *"i think
    gemini has the answer, with love  :"*, followed by Gemini's intuition package #07 (prime spectroscopy), which does
    not mention k values (`council\owner_words_v2.md`, transcript line 2675). That message was not treated as a choice; the owner's later message (above) made it.

## 11. Changes after the go-ahead (complete list; details in `council\disposition.md`)

| Change | Because a check failed? | Effect on the check | Evidence |
| :--- | :--- | :--- | :--- |
| Shuffle control k = 1 → b − 8 in earlier runs; now **no default** (owner decides) | Yes (controls halted 09:33 SAST) | v3's k = 1 check did not test for leaks (geometry artefact). A check at k = 16 alone covers label leaks at that one rung only, so leaks at k = 1..15 have no shuffle check; per-k planted-leak checks added | `shuffle_null*`, `shuffle_mechanism*`, `shuffle_sweep` |
| 4 threads → 1; seeded model initialisation | Partly (C2 control varied between runs) | The variation came from unseeded starting weights, not threads (seeded probe: identical with 4 and 1 threads and across processes); seeding fixed it; 1 thread kept at no cost | `determinism_probe2.log`, CB4, CE1 |
| Gate 4 on validation instead of test; gate 4b added | No (council) | Fewer test reads; one more check | CA1, CA2, CA3, CB2 |
| N = 6 × (b + 11) + control checks; alpha = min(1e-4, 0.02 / N), fixed at ladder start | No (council) | Slightly stricter; cannot drift mid-ladder | CA2, CA3, CC2, CC5 |
| A1 bits 4..22 → 4..b, sparse table | No (council) | Matches the brief | CA3 |
| Planted-leak self-tests at every control k and a 5 % split copy | No (council) | Shows the band catches a perfect leak and a 5 % copy in each run | CA5, CB1 |
| Gate 1b near-boundary scan | No (council) | Exercises the rounding fallback | CA1 |
| Code and data SHA-256 in gates, controls, config and run record; code hash taken at process start and re-checked before each record; controls check the gates' hash; ladder halts if they differ | No (council) | A record from other code or data is refused, and an edit during a run halts it | CC4, CC1, CD2 |
| Archive instead of delete (records, old data file, run-record copy); append-only `results_ledger.jsonl` with pause and stop rows; argument checks before the lock | No (council CD3, CD4, CE1–CE5; owner intuition #08) | No result can be erased by a command from now on (two earlier runs lost their files before this; see §7); a bad or missing k changes nothing | CD3, CD4, CE2–CE5 |
| Non-finite model output halts (exit 2) instead of crashing; resume messages name a code or data change | No (council CE3, CE5) | The check behaves as the brief says | CE3, CE5 |
| A crash during prepare (08:34Z UTC: a numpy boolean in the gate-4b printout) → `chaos_stats.se_half` returns a plain float | Yes (the run crashed) | No effect on any number; the crash is in the ledger | ledger, CB4 |
| Changing the k set after a passing controls run needs `--fresh`; each k-set reuse is logged; dropped resume rows and orphan seed files are archived; archives are logged in the ledger | No (council CF1, CF2, CF3) | Owner decisions cannot be bypassed silently; no row is erased | CF1, CF2, CF3 |
| `peak_mb` column fixed (it was always 0: a Windows handle was truncated) | No (council CF4, measured) | The memory column is real; no other number changes | CF4 |
| End-to-end unit tests: pause and resume, NaN halt, refusals that change nothing, verdict rule, peak memory, a crash in rung 0 then resume, k-set reuse and phase skipping, the k-set change guard and the code-change refusal; after pass 8 also an edited controls k set, an edited frozen alpha, a torn and a missing ladder state, a killed run and a late finish; after pass 9 also a torn ledger line, an unreadable run record, a broken controls record, a config edit, a foreign controls record and an edited or deleted cliffs file; after pass 10 also a state edit after the finish, a start without `-B` (in a temporary copy), a missing record before the lock, a torn seal row, an input-guard failure, k-set reuse refused when the data file changed and record edits on a paused ladder; after pass 11 also edits of a cliff, a metrics value and a checkpoint, a crash between a state row and its file, the gates seal, a library-version change, broken ledger bytes and the statistics shape checks (31 run-control tests of 59) | No (council CF2, CG1, CG3) | The run-control claims are tested in code, not only by council probes | CF2, CG1, CG3 |
| Rung-0 resume and redone-rung checkpoints are archived; a finished-but-unrecorded run does not run an extra rung; code hash taken before imports; correct message when a passing controls record exists; ledger rows for the two earlier archives | No (council CG1–CG4) | "Nothing is deleted" now holds on every resume path | CG1, CG2, CG3, CG4 |
| Controls record sealed in the ledger (SHA-256 at PASS) and refused by the ladder and `--phase all` if it differs; alpha, N, k set and the controls/code/data hashes recomputed at every ladder start and compared with the ladder state and config | No (council CH4 #1, #2, measured live on a copy) | "Fixed when the ladder starts" now holds against a hand edit of any one record; no number changes | CH4, `test_harness.py` |
| Torn or hand-broken JSON records halt cleanly (exit 2); ladder files without their state halt instead of restarting from rung 0; a killed run gets a `killed` ledger row; a cliffs file without its DONE row gets one; `--b` other than 24 refused before the lock; gates and controls checked for their b and seed; AUC with one class halts; harness modules imported at start and the code hash re-checked after the imports | No (council CH2–CH4) | Clean refusals instead of tracebacks or silent restarts; the ledger records kills and late finishes; no number changes | CH2, CH3, CH4 |
| The ladder state sealed at every save (a ledger `state` row with the SHA-256 of its bytes and of the completed rungs' metrics rows, written before the file); every checkpoint's SHA-256 kept in the sealed state and checked on load; the gates record sealed in its PASS row; the interpreter and library versions recorded by the controls and required by the ladder; statistics shape errors halt; the harness folder searched last for modules | No (council CK1–CK6, workflow pass 11 with refuters; CK5 measured the cliff and metrics edits live) | A hand edit of a cliff, a count, a metrics row, a checkpoint or the gates record now halts the run; a crash between a state row and its file still resumes; no number changes | CK2, CK4, CK5 |
| The ladder state and config compared with the frozen block on every start, also after the finish and before the late-finish step; the DONE row holds the full cliffs record; halts that ask for an archive copy say what to do when there is none; the code hash re-checked before the cliffs record; a missing data file, a missing `all_pass` field and an input-guard failure halt instead of crashing; gate 2 also checks k = b + 20; the `-I -B` check runs before any import; unreadable ledger lines are reported at each start | No (council CJ1–CJ5, workflow pass 10 with refuters; CJ4's live attacks on a copy) | "A hand edit of any one file halts the run" now holds after the finish too; gate 2's maxima are unchanged (k = 44 within 0.73 SE); no number changes | CJ3, CJ4, CJ5 |
| The owner's three named fixes, mapped `[reading]`: "proper NaN halt" = a non-finite output raises and halts (`chaos_models.py` finite checks, `run.py` FloatingPointError → halt); "data-file archiving" = prepare archives the old data file; "k-set data-hash check" = reusing the stored k set needs the data file's SHA-256 to match the controls record | Owner's instruction (§10) | Each is in the code and tested (NaN halt, archive, reuse tests in `test_harness.py`) | §10, council CJ1 #8 |
| The config's top-level alpha, N, k set and hashes compared with the frozen block; the cliffs file sealed by its DONE row (an edited one halts, a deleted one is not rebuilt, a late one is checked against the state first); a torn ledger line cannot swallow the next row; probe scripts never overwrite their outputs; wrong-shape JSON halts cleanly; `-I -B` enforced; `--shuffle-k` refused where it would be ignored; a reused k set re-checked under the lock | No (council CI1–CI6, workflow pass 9 with refuters) | "Fixed when the ladder starts" and "nothing is deleted" hold on the paths pass 9 found; no number changes | CI2, CI4, CI5, CI6 |
| Logistic shuffle sweep rerun on the current code with its code and data hashes | No (council CI1 #1: the first sweep recorded no code hash) | Same shares at every k as the first sweep, so the figures behind the owner's k choice hold for this code | `shuffle_sweep_b24_code021be9850fac.json` |
| §7 order matches the owner's order (councils before the controls); halt wording made neutral; operator steps (exit code first, quoted k list, stopping a run, a clean-finish checklist) | No (council CH1, CH3) | The plan says what the owner asked; no number changes | CH1, CH3 |
| Shuffle k set 8, 12, 16, 20 | Owner's decision | Label-leak checks at four rungs; N = 236, alpha 8.47e-5 | §10 |
| Exit 4 for paused, status "stopped" for Ctrl-C, halt messages with the next step and the no-goalpost rule, log written after the lock | No (council) | Clearer operation; no effect on numbers | CD3 |
| Verdict rule for C1 / C2 against B (KEEP / PRUNE / INCONCLUSIVE) | No (owner intuition #08) | Written before any ladder result exists | §6 |
| Process control: OS file lock, crash status, pause, atomic writes, resume rules, `--fresh` guard on prepare and controls, exact-name file matching, NaN guards | No (council) | Safer runs; no effect on numbers | CA4, CB3, CB4, CC2, CC4, CC5 |
| `--shuffle-k 8,12,16,20` (plain k values) replaces `--shuffle-k-offsets` | No (council: the negative-offset form broke on the command line) | Same choice, safer syntax | CC5 |
