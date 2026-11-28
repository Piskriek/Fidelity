# CA5 adversarial break probe: do the gates and controls catch broken harnesses?

Scope: read-only on `harness\`; scripts in `council\scratch-CA5\`; nothing written under `results\`; no MLP training; foreground runs only, none left running. Controls use the validation split only.

## Commands and measured output

- `test_harness.py`: `Ran 20 tests in 11.162s` / `OK` (second run 23.9 s, `OK`).
- `planted_leaks.py`: 40 seeded shuffles per leak at k = 1 and k = 16, one run at k = 44. Band +-0.008501 (se_half 0.002834, 3 SE).
- `planted_label_bug.py`: monkeypatched `cd.labels` into `run.gate1_labels`, 1000 samples.
- `stats_probe.py`: brute force n = 1..30; exact integer tail at n = 65,536; 2000 H0 reps with shared-coin cells.
- `val_base_rates.py`: validation base rate of label(k) only.

## Results

**Planted leaks (test 1).** Catches out of 40 shuffles (beyond: 1 run):

| leak | shuffle k=1 | shuffle k=16 | beyond k=44 |
|---|---|---|---|
| a1 top-64 memoriser | 0/40 | 0/40 | 0/1 |
| a2 top bits k+1, k+2 (carries label(k)) | 31/40 | 30/40 | 1/1 (acc 1.000) |
| a3 top 12-bit prefix | 14/40 | 0/40 | 0/1 |
| b fit on val labels | 40/40 | 40/40 | 1/1 (acc 0.989) |
| c 5 % of val copied into train | 40/40 (acc 0.525) | 40/40 | 1/1 |
| c 1 % or 0.5 % copied | 0/40 | 0/40 | 0/1 |
| clean A1 lookup | 0/40 | 0/40 | 0/1 |

Beyond at k = 44 is the only deterministic catch for a label-carrying leak; a single shuffle catches a2 about 75 % of the time. Moving shuffle from k = 1 to k = 16 loses no catch of a leak that carries label(k). The one lost catch, a3, is only a leak at k <= 10, so at k = 16 there is nothing to catch. Copies placed before the shuffle, so their labels get shuffled, give 0/10: correct.

**Planted label bug (test 2).** Gate 1 (`run.py:117-143`, comparison `run.py:136-138`) passes unpatched (0 / 45,000 mismatches), fails on label(k+1) (22,499 / 45,000) and on the complement (45,000 / 45,000).

**Stats (test 3).** `binom_two_sided_p` (`chaos_stats.py:14-28`) matches brute force on all 495 (n, k) pairs with n <= 30 (max abs error 9.5e-15). At n = 65,536 the first p < 1e-4 is at d = 499 in both exact and code; max relative error 3.1e-11 over d = 480..520. `cluster_z_p` / `test_vs_chance` (`chaos_stats.py:31-55`) are calibrated under H0 with shared cells: size 0.0525 / 0.0110 / 0.0010 at nominal 0.05 / 0.01 / 0.001. A naive binomial gives 0.70 at 0.05, so the cluster branch is needed. Power not measured.

**False halts.** `shuffle_null2_b24.json:13-16`: a clean logistic at k = 16 reached max_abs_z 3.080 in 50 shuffles, 1 of 50 outside the band (acc 0.50873 vs edge 0.50850). Estimated per-check false-halt rate about 2 % (very wide interval), not the 0.27 % behind the "about 4 %" at `BRIEF.md:143`.

**k change.** `BRIEF.md:145-150` moved the shuffle from k = 1 to k = b - 8 after the first halt. `probe_shuffle_null2.py:1-6` measured only k = 1 and k = 16, on validation labels, not pre-registered.

## Table

| # | severity | file:line | finding | measured evidence | fix |
|---|---|---|---|---|---|
| 1 | Medium | `run.py:244-256` | One shuffle catches a label-carrying leak only ~75 % of the time; beyond is the only deterministic catch | a2 31/40 (k=1), 30/40 (k=16); beyond 1/1 at acc 1.000 | Several permutations, report catch rate; name beyond as the primary leak detector; add a planted-leak self-test |
| 2 | Low | `run.py:244` | Shuffle at k=16 drops the a3 catch (14/40 to 0/40) | a3 has no label bits at k=16; a2 unchanged (31 to 30) | None; record in BRIEF |
| 3 | Medium | `run.py:188-189`, `run.py:218-226` | Split leaks of 1 % or less pass both controls (floor about 1.7 % of val) | 5 % copy 40/40 caught; 1 % and 0.5 % 0/40 | Exact copies are gate 3's job (`run.py:188-189`, read, not run); add a near-duplicate check; state the floor |
| 4 | Medium | `shuffle_null2_b24.json:13-16`, `run.py:219,226` | Clean logistic trips the k=16 3 SE band ~2 % of the time, not 0.27 % | max_abs_z 3.080; 1/50 outside; share above 0.5 = 0.82 | Measure the clean false-halt rate with more shuffles; keep "halt = look" |
| 5 | Medium | `BRIEF.md:145-150`; `probe_shuffle_null2.py:1-6` | k moved after a halt, from 2 values, chosen on validation labels, not pre-registered | probe covers k=1 and k=16 only | Pre-register the k set; log candidates in run.json |
| 6 | Low | `run.py:179` vs `run.py:226` | Gate 2 allows 4 SE, controls 3 SE: a base rate with \|z\| in (3,4) passes gate 2 and fails a shuffle at that k | val \|z\| <= 1.18 at k = 1,8,10,16,20,24,32,44 (no current halt) | Align bands or document |
| 7 | Low | `run.py:265-266`, `run.py:226` | A learner fit on val is caught at once, but one fit on val and scored on test is seen by no control | b caught 40/40, 40/40, 1/1; no test-split probe | Note in the gate list; out of control scope |
| 8 | Pass | `run.py:136-138` | Gate 1 catches off-by-one and complement label bugs | 22,499 and 45,000 mismatches; unpatched 0 | None |
| 9 | Pass | `chaos_stats.py:14-28` | Exact binomial equals brute force | 495 cases, max abs err 9.5e-15 | None |
| 10 | Pass | `chaos_stats.py:14-28` | n = 65,536 cutoff at d = 499 correct | exact and code agree; rel err 3.1e-11 | None |
| 11 | Pass | `chaos_stats.py:31-55` | Cluster z calibrated under shared cells | size 0.0525 / 0.0110 / 0.0010; naive 0.70 at 0.05 | None |

Unit tests: 20 / 20 OK.

## Not checked

- MLP and C1/C2 leaks (none trained; lookups only). Near-duplicate and test-split leaks. Cluster-test power (H0 only).
- Gate 3 was read, not run on planted overlap. Gate 4 and the ladder were not checked.
- The false-halt rate was measured for one learner and one k (1 of 50).
- `gates_b24.json` and the test-cell distinct counts were not inspected. `run.py` was not run.
- Three python.exe processes are running (PIDs 20352, 26252, 30492 and 6872 for blender-mcp, started 2026-11-27 by the desktop app). They are not mine and were left alone.
