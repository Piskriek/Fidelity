# B3 implementer report (role mirror), BRIEF.md v2

Read only `BRIEF.md`, as the programmer who writes the harness tomorrow. Biggest gaps: the sample-quota rule, step budget versus validation tuning, C1 inside the controls and ladder, the stop rule, and a 200-test threshold that clashes with the 1e-4 cliff rule. Counts: 13 High, 6 Medium, 2 Low.

| # | severity | BRIEF line | ambiguity | proposed wording |
| :-- | :-- | :-- | :-- | :-- |
| 1 | High | 99 | "random 299-bit integer" can mean exactly 299 bits. Then φ is in [¼, ½), k=0 label is always 1, and the base-rate gate fails. | `n = Random(seed).randrange(2**299)`: uniform on [0, 2^299), not "exactly 299 bits". |
| 2 | High | 102–105 | No rule for reaching quotas, no total draw count. "60/15/25" at b=16 may mean cells or samples. | Stream φ draws; route each by its x̂ split; stop a split when its quota fills; total draws capped at N_max in config. b=16 fractions apply to cell indices. |
| 3 | High | 102, 84 | Hash function and split thresholds not given. The x̂ domain is m/2^b for m = 0..2^b (2^b+1 values), not 2^b. | `h = sha256(f"{seed}:{m}")[:8] / 2^64`; train if h<0.60, val if h<0.75, else test. Domain m = 0..2^b. |
| 4 | High | 129 vs 131 | Validation chooses "steps", yet every k gets "the same training-step budget". | Steps fixed in config (S per rung) for B and C2; validation chooses only width, learning rate and bins. |
| 5 | High | 129 | Validation scope: once per model, or once per k? | A and C1: once per model at k=0. B and C2: separately per k; C2 keeps the k=0 width. |
| 6 | High | 125–127 | MLP width, depth, activation, optimiser, batch, init, search ranges absent. C2 needs one architecture across rungs. | One hidden layer, tanh, Adam, batch 256, width {16,32,64,128}, lr {1e-3,3e-3,1e-2}, `torch.manual_seed`. |
| 7 | High | 126, 131 | C1 seed: trained once or per k? Supervised on which x̂? "One-off cost" suggests once. | Seed trained once on train-split x̂ with targets 4x̂(1−x̂), same MLP family as B; reused for every k. |
| 8 | High | 126 | C1 output leaves [0,1] under repeated application; not specified. | Clip to [0,1] after each application; label = 1 if final x̂_k > 0.5, ties to 0. |
| 9 | High | 113–115 | Label-shuffle control has no meaning for C1, whose supervision is continuous. | C1: shuffle one-step targets across train rows. A, B, C2: shuffle training labels only; test labels never shuffled. |
| 10 | High | 113–117, 129–130 | Controls' split unstated. Running them on test uses the single test read. | All three controls run on validation; test is read only after every control passes. |
| 11 | High | 115 | Memoriser's prediction for an unseen x̂ undefined. | Seen x̂: training-majority label. Unseen: seeded fair coin. Cell-disjoint splits mean it always takes the coin. |
| 12 | High | 136 | AUC undefined for hard-label outputs (C1, memoriser). | A: train positive rate of bin. Logistic/MLP: sigmoid output. C1 and memoriser: no score, so the AUC column holds balanced accuracy, tagged `bacc`. |
| 13 | High | 139 vs 141–143 | Two thresholds: 1e-4 in the cliff rule, but 0.02/N once over 200 tests. N undefined; the ladder gives about 289 tests per model. | N = models × rungs, fixed in config before the run; threshold 0.02/N for all tests, including the cliff rule. 1e-4 applies only when N ≤ 200. The 0.76 % figure becomes illustrative. |
| 14 | High | 136, 139 | Stop rule: does the ladder stop at the cliff? What if no cliff by k = 288? Is a significant below-50 % rung a cliff? | Stop after two consecutive non-significant rungs; cliff = first of the pair. No pair by k = 288 gives "censored > 288". Significant rungs of either sign are not cliffs. |
| 15 | Medium | 136, 138, 144 | p-value method: exact or normal; two-sided by doubled tail or by summing P ≤ P_obs. σ = 0.195 % holds only for 65,536 cases. No scipy (G5). | Exact binomial via `math.comb` in log space, two-sided = sum of P(j) with P(j) ≤ P_obs. σ = 0.5/√n_test from each model's actual n. |
| 16 | Medium | 82–84, 112 | Bayes interval at edges and whether the gate-4 ceiling uses samples or exact sums. | x̂=0 → φ in [0, φ_hi); x̂=1 → φ in [φ_lo, ½); interior x in x̂ ± 2^−(b+1), clipped to [0,1]; φ = asin(√x)/π at 400 bits. Gate 4 uses exact interval measure per test cell. The 200k sample figure is diagnostic. |
| 17 | Medium | 109–111 | Gate 2: σ per split size, and which k are checked. Gate 1: which seed is "fresh". | Gate 2: σ = 0.5/√n_split with actual n, checked at every ladder k. Gate 1: its own seed G; k = 0..288; tie tolerance 2^−390, ties counted and excluded. |
| 18 | Medium | 99, 151 | One seed or several per configuration not stated. Cliffs from a single seed are not a distribution. | One seed per configuration in the first pass; all seeds listed in config; results tagged single-seed. |
| 19 | Medium | 131 | Step budget for A (lookup table, logistic) undefined. | A exempt: lookup is one pass; logistic is L-BFGS, max 200 iterations; report fit seconds. |
| 20 | Medium | 108, 153, 156–158 | Gate or control failure midway: what is written? "Finished" and checkpoint names undefined. | Failure: nonzero exit, `run.json` status "halted" with check and numbers, no metrics rows, no test read. Done: `cliffs.json` written and `run.json` status "done". Checkpoint `results\ckpt_k.json` after each rung. |
| 21 | Medium | 163 | `metrics.csv` columns and tag values undefined. | Columns: model,b,split,k,n,acc,auc_or_bacc,p_two_sided,bayes_acc,steps_rung,steps_cum,wall_s,peak_mb,seed,tag (tag ∈ measured-heldout, in-sample, inference). |
| 22 | Medium | 119, 107, 129 | Are x̂ arrays reused across k? Is k a learner input? "Checks the arrays" not defined. | Splits and x̂ fixed for all k; labels recomputed per k from φ bits; k is not a feature; each (model,k) fits separately. Assert int x̂, label ∈ {0,1}, no φ, x or seed fields. |
| 23 | Low | 136 | Cap "k+2 ≤ 290" against 300 bits; reason not given. | k ≤ 288, with one line on why 290. |
| 24 | Low | 150–151 | Library: torch CPU (G5/G6) or numpy? Threads not pinned. | torch 2.5.1+cpu, `set_num_threads(4)`, float32. |

**Not checked:** `gate0\` scripts and logs; the A1–A5 council reports (excluded by the brief); the A4 figures; whether 400-bit mpmath runs fast enough on this laptop; whether torch imports under `-I` from MarbleGp; the Bayes table values. Nothing was run; no git, network or installs.
