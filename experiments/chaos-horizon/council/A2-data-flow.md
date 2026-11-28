# A2 - end-to-end data flow and leakage (BRIEF.md, frozen)

Probes (read-only, scratch only): `council\scratch-A2\probe_flow.py`, `council\scratch-A2\probe_memorizer.py`, run with `C:\MarbleGp\tools\python312\python.exe -I -B`. Float64 phi, so k above about 45 is not measured.

**Measured**

1. Rounded-x collisions across splits (2^17 train, 2^15 val, 2^16 test): b=16 has 52,514 distinct train cells from 131,072 draws, and 55,874 of 65,536 test samples share a cell with train. b=24: 1,288 test samples share a cell with train, 665 val, 408 test-val. b=32: 8.
2. A pure lookup on the exact rounded-x cell, built from train and scored on test: b=24 gives 0.509 (k=1), 0.511 (k=5), 0.509 (k=10); b=16 gives about 0.92. Shuffled-label lookup gives 0.49-0.50. The L101 threshold is about 0.5073.
3. Oracle (arcsin of rounded x, then XOR of bits): b=24 is 1.000 for k=0-14, 0.891 at k=22, 0.706 at k=24, 0.464 at k=26, then about 0.50 to k=40. b=16: 0.708 at k=16, 0.463 at k=18. The label rule checks out at k=0.

**Findings**

| # | severity | BRIEF line | finding | suggested fix |
|---|---|---|---|---|
| 1 | High | 77-78, 82 | Cross-split cell collisions leak. The exact-cell lookup beats chance at b=24 (0.509-0.511, above the L101 threshold) and reaches about 0.92 at b=16. The shuffle control (L82) returns chance for this lookup, so the control passes while the leak is live. | Split by rounded-x cell, not by sample: give each cell to one split, drop colliding draws, log the counts. Add a memorizer control that must sit at 50% before any model runs. |
| 2 | High | 77-78 | b=16 cannot meet the split rule: only 65,536 cells exist, and 2^17 train draws already give 52.5k distinct cells. The "b = 16 later" run fails by construction. | Shrink train for b=16 or split by cell (see 1); state the b=16 sizes. |
| 3 | Medium | 68, 89 | The written ceiling "about b-2" is wrong. Measured oracle cliff is about b+1 to b+2 (b=24: 0.706 at k=24, 0.464 at k=26), so a learner working at b-1 would look suspicious. The oracle is a point estimate, not the Bayes limit, and the limit varies with phi. | Replace "b-2" with the measured oracle cliff, labelled oracle-specific and phi-averaged. |
| 4 | Medium | 99, 101 | The test is one-sided. The oracle dips to 0.464 (b=24, k=26) and 0.463 (b=16, k=18). A one-sided rule calls that "chance" and misses a signal a learner could flip (0.536). Mechanism not diagnosed. | Use a two-sided p-value for the cliff; report below-chance cells separately. |
| 5 | Medium | 85, 92-93, 109 | Fairness: C2 accumulates compute over earlier rungs, and C1 gets continuous next-state targets from the exact map. Neither is counted in "same CPU budget". | Count cumulative compute for C2; list each model's supervision (binary label, continuous target, exact or rounded). |
| 6 | Medium | 92 | C1 targets come from the exact map. The brief does not say whether C1's input is rounded or exact x. | Use rounded x as input and exact next state as target, and say so. |
| 7 | Medium | 90-93, 99 | Only A's bin size is said to use validation. Nothing says validation alone chooses hyperparameters for B, C1 and C2. | Add: validation chooses all hyperparameters; test is read once per rung; no refit on test. |
| 8 | Low | 75 | phi = N/2^300 has zero bits past 300, so labels near k=298 are constant. Not reached by the ladder. | Guard: k + 2 <= 290. |
| 9 | Low | 66, 90 | The brief does not say learners see only (rounded x, k), never phi, seeds or label columns. | Specify the learner-visible arrays and a test that no phi column is present. |
| 10 | Low | 90 | Model A's final table: the brief does not say whether it is refit on train plus validation before test. | State: no refit; test uses the train-only table. |
| 11 | Low | 79-80 | No oracle gate. The oracle is about 1.000 for k=0 to 10 (measured), so it would catch a shifted label. | Gate: oracle accuracy above 0.99 for k=0..b-8 before any model runs. |

**Not checked**: harness code (none written); the 400-bit mpmath path and rounding ties; the MLP, lookup, C1 and C2 code and seeds; the exact stop-rule code; the Bayes bound; the mechanism of the oracle dip; phi beyond 53 bits.
