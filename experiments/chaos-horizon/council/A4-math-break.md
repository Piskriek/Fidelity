# A4 math break probe: chaos-horizon BRIEF.md sections 3-6

Scope: `C:\Fidelity\experiments\chaos-horizon\BRIEF.md` lines 55-103, read-only. Interpreter `C:\MarbleGp\tools\python312\python.exe -I -B`. Scripts in `C:\Fidelity\experiments\chaos-horizon\council\scratch-A4\` (check_bits.py, ceiling_exact.py, lookup_cliff.py, stats_check.py, mc_recheck.py). Every run exited normally; no process left running.

## Findings

**1. Bit rule holds, except at exact ties (Low). BRIEF:58.**
`check_bits.py`: 1000 random 300-bit phi x k=0..79 gives 80,000 labels, 0 mismatches. Edge phi = 0, 2^-300, 1/2-2^-300, 1/2-2^-100: 0 mismatches. Identity x_k = sin^2(pi 2^k phi) holds to 1.5e-97. Mismatches occur only when frac(2^k phi) = 1/4 or 3/4 exactly, so x_k = 0.5 exactly, e.g. phi = 1/8 at k=1 gives `(1, 1, 0, '0.5')`. At that tie the strict `>` depends on mpmath rounding. Since phi < 1/2, bit 1 is always 0, so k=0 reduces to bit 2 (x_0 > 1/2 iff phi > 1/4): consistent.

**2. "Exactly 50%" holds only for the arcsine (natural) law. Medium. BRIEF:64-65.**
`stats_check.py`, 200,000 samples per row. P(x_k > 1/2), k = 0..5:
- phi uniform (arcsine law): 0.5007, 0.5014, 0.5002, 0.4998, 0.4997, 0.4994
- x_0 uniform on [0,1): 0.5003, **0.7072**, 0.5423, 0.5101, 0.5017, 0.4992

The brief's wording is correct, but a default uniform-x sampler would give a 70.7% majority-class baseline at k=1, so a learner would look good for free. Fix: sample phi uniform on [0,1/2) and report the measured baseline on the frozen test split. Rounding: labels come from exact phi, so the base rate is unchanged. Share of Bayes error mass from x < 0.01 (`ceiling_exact.py`, err_share column) is 0.06-0.35, so rounding near 0 and 1 has little effect on the ceiling. 300-bit integers are exact for k <= 298.

**3. "No method beats chance beyond k ~ b-2" is off. High. BRIEF:67-68, 89.**
`ceiling_exact.py` integrates exactly over all 2^b cells of rounded x (no sampling). Bayes = best possible function of rounded x under uniform phi. Point = brief's oracle O (decode phi from rounded x, read bits).
- b=16 Bayes: k=10 98.82%, k=14 89.49%, k=17 59.04%, k=20 51.03%, k=21 50.55%, k=22 50.28%
- b=16 point: k=14 89.19%, k=18 46.33%, k=20 49.57%
- b=24 Bayes: the same curve shifted by 8 (k=28 51.03%, k=29 50.55%)
- Cliff at the 50.73% threshold, two consecutive failures: Bayes b=16 at k=21, point b=16 at k=20. So the cliff is about b+4 to b+5, not b-2 (14). At k = b-2 the limit still gives about 89%.
- Negative control holds: k = b+20 gives exactly 50.0000% for both oracles (b=16, k=36; b=24, k=44).

The point oracle O falls below 50% at k=18 because one decoded phi-hat predicts a label that is anti-correlated across its cell, so O is not the ceiling; Bayes is.
Monte Carlo check (`ceiling_exact.py` MC, `mc_recheck.py`, 65,536 exact 300-bit phi): k=14 0.14 sigma, k=18 -0.19 sigma, k=20 +3.09 sigma on the first seed. Reseeds at k=20 gave -0.05 and -0.87 sigma, so the 3.09 was a sampling fluctuation. No bug found.

**4. Lookup-table cliff prediction is off. Medium. BRIEF:90.**
`lookup_cliff.py`: b=24, train 2^17, validation 2^15, test 2^16, equal-width x bins, m chosen on validation. Test accuracy: k=10 96.36%, k=15 73.50%, k=17 59.86%, k=19 52.91%, k=20 51.33%, k=21 50.07%, k=22 49.90%. Rule cliff = 21. The prediction "log2(train) - a few", about 12-15, is too low; the measured value is about log2(N) + 3 to 4. Caveats: one split, one seed; at k >= 21 the validation-chosen m is noise (m=2 at k=21); at k=19-20 the empty-bin fraction is 0.89 yet accuracy still clears the threshold.

**5. Statistics hold, with a test-count caveat. Low. BRIEF:101-103.**
`stats_check.py`: sigma = sqrt(0.25/65536) = 0.1953% (matches). One-sided p < 1e-4: normal approximation 50.726%; exact binomial smallest count 33245 = 50.728% (matches "about 50.73%"). 3-sigma gate = 50.586%. Family-wise: 200 tests gives 1.98% (union bound 2.00%); 400 tests gives 3.92%; 474 gives 4.63%. The brief's "about 200 tests" holds only if the count is enforced: the ladder times 6 models times b in {16, 24, 32} can exceed it.

**6. Other (Low).** The brief's "16,000 labels" run was not repeated (I ran 80,000 plus edges). b=32 exact integration is infeasible (2^32 cells, MemoryError), so b = 16 and 24 only.

## Not checked
- Models A-logistic, B (MLP), C1, C2; only the oracle and the lookup table were simulated.
- Nearest-rounding only; floor/truncation not tested.
- Phi-window beyond k = 30 at b = 16 (only k = 36), and the k >= 299 regime.
- Whether the harness's two-consecutive rule and test-set reuse across k are implemented as written (no harness code exists yet).
- Significance of population accuracies near 50.5% on a single 65,536 test set (power is low).

## Table

| # | severity | BRIEF line | finding | measured evidence | fix |
| :-- | :-- | :-- | :-- | :-- | :-- |
| 1 | High | 67-68, 89 | "ceiling ~ b-2" is wrong; cliff is b+4 to b+5; O is below the true ceiling | `ceiling_exact.py`: b=16 Bayes cliff k=21, point k=20; b=24 cliff 28-29; k=14 still 89% | Replace with exact table; use Bayes as ceiling; keep b+20 control (passes at 50.0000%) |
| 2 | Medium | 64-65 | "exactly 50%" only under arcsine law; uniform-x gives 70.7% at k=1 | `stats_check.py`: 0.7072 vs 0.5014 at k=1 | Sample phi uniform on [0,1/2); assert the measured baseline |
| 3 | Medium | 90 | Lookup cliff "log2(N) - few" wrong; measured about log2(N)+3 | `lookup_cliff.py`: k=20 51.33%, cliff 21 | Predict about log2(N)+3; note single-seed status |
| 4 | Medium | 58 | Bit rule fails only at exact ties x_k = 1/2 | `check_bits.py`: phi=1/8 k=1 mismatch, 80,000 random labels 0 mismatches | Define as open interval (1/4, 3/4) on integers |
| 5 | Low | 101-103 | sigma and p<1e-4 threshold correct; FWER 2% needs <= 200 tests | `stats_check.py`: 50.726/50.728%; 474 tests gives 4.6% | Count tests in harness; assert <= 200 or Bonferroni |
| 6 | Low | 67 | Rounding near 0 and 1 changes ceiling little; base rate unchanged | err_share 0.06-0.35 in `ceiling_exact.py` | None needed; note in harness |
