# CA2 — data flow and leakage (code council pass 1, Lens Set A)

Saved by the director from the reader's message (the reader did not write the file). Haiku reader, read-only; run.py not run.

**Verdict:** no learner-side leakage found. Verified clean: cell disjointness (`chaos_data.py:74-76`, `:113-119`; gate 3
`run.py:188-189`); learners receive only x_hat via `visible()` (`run.py:235-249`, `:337-339`); `top` bits stay in
`Split.top`; Bayes output never reaches a learner; all hyperparameters chosen on validation; test read once per model per
k; C2 warm start carries only validation-selected weights; cliff state machine checked exhaustively against the rule
"first quiet rung of the first consecutive pair": 8,190 patterns, 0 mismatches (`scratch-CA2\cliff_check.py`).

| # | Severity | file:line | Finding | Fix |
| :- | :- | :- | :- | :- |
| 1 | Medium | run.py:307-310, 335, 419-421 | Mid-rung restart appends duplicate CSV rows | Truncate CSV to k < next_k on resume, or write rows with the checkpoint |
| 2 | Medium | run.py:327-333, 388-393 | Missing C2 file on resume silently cold-starts and overwrites c2_width | Halt on missing file; never reassign c2_width after k = 0 |
| 3 | Low | run.py:292, 343-352 | Bayes rung tests not counted in N | n_tests += b + 11 |
| 4 | Low | run.py:343, 419-423 | Re-running a finished ladder adds a stray Bayes row | Exit if finished |
| 5 | Low | run.py:355-356 vs brief §6 | No rows after a model's cliff, against "share at each k" | Document |
| 6 | Low | run.py:174-183, 193-196 | Gates 2 and 4 read test labels; brief says a halt reads no test data | Fix text (no learner sees them) |
| 7 | Low | run.py:260-266, 316 | `visible()` not called on C1 targets, memoriser cells, select_c1 inputs | Add calls or fix text |
| 8 | Low | run.py:380, 399 | steps columns omit the candidate sweeps | Report candidates × steps |
| 9 | Low | run.py:238-243 | Control k changed after a validation-only halt | Keep the disclosure with the results |

Not checked: test_harness.py, probe scripts, any metrics output (none yet), torch determinism, the mpmath recompute branch.
