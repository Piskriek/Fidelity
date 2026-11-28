# B4 adversarial break probe, BRIEF v2 (sections 3-6)

Runs: `C:\MarbleGp\tools\python312\python.exe -I -B <script>`, foreground, scripts in `council\scratch-B4\` (`b4lib.py`, `s1` to `s6c`). No network, installs or background processes. Splits and labels use a float64 phi (53-bit grid, labels exact for k <= 52); the 300-bit path was checked with mpmath only.

**Q1 Cell-disjoint splits (BRIEF.md:102-105).** b=24 reached 2^17 / 2^15 / 2^16 after 262,144 draws (under 10 s), 0 shared cells. b=16 with 229,376 draws and 60/15/25 gives train 137,897, val 34,582, test 56,897 (2^15.8, 13 % short of 2^16), 3.75 samples per cell (max 391). Cell splitting is unbiased in expectation, but the realised spread is wide: b=16, k=10 test Bayes over 10 seeds ranged 98.52 to 99.10 % (population 98.82 %). End cells are heavy: 403 draws at b=16, 25 at b=24. Seed 2026 put both end cells in train, so test had none (`s2_split.py`, `s1_bayes_exact.py`).

**Q2 Memoriser (BRIEF.md:115).** Cell-disjoint: 0.0000 % of test cells seen. At b=24 it is at chance (49.75 to 50.45 %). At b=16 it leaves the 3-sigma band (+-0.63 %) at k=4 (49.27 %) and k=12 (49.31 %), because its constant fallback scores the test base rate (Q5). Under a sample split it is clearly above chance (50.8 to 51.6 %, k <= 16), so the control has power only if the split is cell-disjoint. A nearest-seen-cell learner beats chance up to k=12 at b=24 (98.7 %) and k=10 at b=16 (95.4 %). That is legitimate generalisation, not a leak: it uses training pairs only, and the label is locally constant in x_hat at small k. At b=16, k=16 it scores 40.9 %, below chance, because adjacent cells alternate labels [inference] (`s3_memoriser.py`).

**Q3 Gate 4 (BRIEF.md:112).** Exact Bayes: b=16 k=8 99.78 %; b=24 k=16 99.67 %. Margins are adequate. But a label shifted by one step still passes (b=16: 99.45 %; b=24: 99.39 %). Only a two-step shift fails (98.82 %, 98.90 %).

**Q4 Stop rule (BRIEF.md:138-140).** Exact two-sided p < 1e-4 at n=65,536 starts at 499 / 65,536 = 0.7614 % (normal 0.7599 %), so "+- 0.76 %" is right. A perfect model's cliff over 20,000 trials: b=24 gives k=29 (b+5) in 78.7 %, b+4 in 7.0 %, b+6 in 13.7 %. b=16 gives the same spread around 21. So "about b+5" holds as the mode, with plus or minus one (`s4_stop_rule.py`).

**Q5 Base-rate gate (BRIEF.md:110).** With sigma from realised split size, b=24 gives 0 failures in 300 seeds. b=16 (60/15/25) fails the test split in 13 % (k=0), 18 % (k=1), 21 % (k=2), 18 % (k=8), 6 % (k=12), and any split in 29 to 36 % (`s5_baserate.py`). The implied SD of z is about 2.6, not 1. End cells explain only part of it: 17 of 156 seeds with no end cell in test still failed (`s5b_endcells.py`) [inference: clustering].

**Q6 k + 2 <= 290 (BRIEF.md:99, 136).** The bit limit is k <= 298 (bits k+1 and k+2 of 300), so 290 is conservative by 8, not off by one. The real limit is ties. For phi = n/2^300, frac(2^k phi) = 1/4 or 3/4 occurs with probability 2^(k-299): 285 in 131,072 at k=290 (predicted 256), 65,254 at k=298. All 14 mismatches between the bit rule and strict 1500-bit iteration over 40 samples are exact ties (`s6_bits_bound.py`, `s6b_precision.py`, `s6c_ties.py`). So "ties never arise" (BRIEF.md:77-78) is false, and gate 1 at k=290 expects about 2 mismatches per 1,000 samples. Separately, a literal 299-bit n gives phi in [1/4, 1/2): label 1 at k=0 in 2,000 of 2,000 samples.

**Not checked:** models A, B, C1, C2 (no harness exists), training cost and memory, b=32, gate 3 beyond my own split, gate 1 on the real harness, the 200-test cap across all models, block splits, labels above k=52 except via mpmath.

| # | severity | BRIEF line | finding | measured evidence | fix |
| :-- | :-- | :-- | :-- | :-- | :-- |
| 1 | High | 112 | One-step label shift passes gate 4 | b=16 k=8: 99.78 %, shifted 99.45 %; b=24 k=16: 99.67 %, shifted 99.39 % (`s1`) | Compare harness labels with the exact bit rule on sampled phi |
| 2 | High | 77-78, 109 | Ties arise; "never" is false; gate 1 fails at high k | 285/131,072 ties at k=290; 14/14 mismatches are ties (`s6c`) | Label on open interval, drop tie samples; run gate 1 only for k <= 280 |
| 3 | High | 99 | Literal 299-bit n gives 100 % base rate at k=0 | 2,000/2,000 label 1 (`s6_bits_bound`) | Specify n uniform on [0, 2^299) |
| 4 | High | 110, 105 | Base-rate gate fails a correct harness at b=16 | test 13-21 % (k <= 8), any split 29-36 %; b=24: 0 % (`s5`) | Cluster-aware SE (about 7x variance); 4 sigma for b=24 only |
| 5 | Medium | 113-115 | Exact memoriser trips control 2 at b=16 | k=4 49.27 %, k=12 49.31 %, band +-0.63 % (`s3`) | Seeded-coin fallback, or compare with test base rate |
| 6 | Medium | 115, 139-140 | Nearest-seen learner is legitimate; below-50 reads as "signal" | b=24 k=12 98.7 %; b=16 k=16 40.9 % (`s3`) | Name NN as baseline; define below-50 as anti-correlation; block split if unwanted |
| 7 | Medium | 105, 138-145 | b=16 test is 56,897, not 65,536; line moves to about 0.82 %; 290-rung ladder breaks 200-test cap | `s2`, `s4` | Fix test size or recompute line; count cap across models |
| 8 | Low | 136 | "k+2 <= 290" vs 300 bits; hard limit 298, tie-limited | `s6`, `s6c` | Set k <= 280 |
| 9 | Low | 139-140 | Perfect-model cliff spreads b+4 to b+6 (7 %, 79 %, 14 %) | `s4` | State cliff as +-1 |
| 10 | Low | 86-88 | Table within 0.1 pt of exact (b+5: 50.6 vs 50.55) | `s1` | Use exact values |
