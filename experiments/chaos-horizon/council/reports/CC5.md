<!-- Recovered verbatim from the session record (hand-back message at transcript line 2760, None UTC). Reader launched at line 2554 as "Code council CC5: break probe, pass 3". Written by the lead session for council CH2 #1 (P9: reports on disk). -->

CC5 break probe (pass 3, adversarial runtime). Drivers and outputs are in C:\Fidelity\experiments\chaos-horizon\council\scratch-CC5\ (common.py, t1_t2.py, t3.py, t4_t5.py, t6_crash.py; logs t3.out, t4_t5.out, t6.out, unit.out). Harness files were read only. Results folder untouched (I only copied from it). No git, network, installs or background jobs. Every run exited; no lock files left. I did NOT write CC5-break.md: the subagent rules forbid report .md files, so this message is the report.

Method: RESULTS was pointed at scratch-CC5\res. train_mlp was wrapped to steps=5; select_classifier and select_c1 were replaced with fakes (width 16, one candidate). Real build_dataset ran (4.5 s) and real gates ran and passed on the copied data. Caveat: the fakes mean the ladder numbers are not evidence; settings.steps still says 4000 in controls.

MEASURED, WORKS AS INTENDED (no finding):
- files_for (run.py:72-78): seed 2, seed 20 and seed 20261128 are scoped correctly; .tmp is excluded; b24 vs b2 is not confused.
- prepare without --fresh halts with exit 2, changes no files and releases the lock. With --fresh it deletes only seed 20261128's derived files; seed 2 and seed 20 dummies survive.
- --phase all skip: gates and controls are skipped with default offsets; the ladder pauses after rung 0 and resumes at k=1 with no repeated k=0 rows and select_c1 called once.
- Crash injected in C2 warm start at k=1: the run record is "crashed", resume logs "dropped 5 metrics rows of unfinished rung 1", there are zero duplicate (split,k,model) rows, and the rung-0 C2 checkpoint is reloaded.
- phase_controls(-16,-12,-8,-4): shuffle_ks [8,12,16,20], control_checks 26, shuffle_k_offsets recorded, one planted_label row per k (8,12,16,20,44) plus planted_copy5pct, deviations.control1_k present, all_pass True. Offsets outside 4..b+10 raise AssertionError.
- Stats guards raise ValueError as expected (se_half empty, cluster_z_p one cluster, empty). auc with one class gives nan. Lookup.predict before fit raises RuntimeError; fit on empty data then predict returns coin and 0.5.
- make_mlp(seed) and train_mlp(seed) are identical after other random draws.
- Unit tests: python312 -I -B test_harness.py: Ran 26 tests, OK.

FINDINGS:

1. Medium. run.py:651-655 (--shuffle-k-offsets). The brief's own command `--shuffle-k-offsets -16,-12,-8,-4` (space form) is rejected by argparse: "expected one argument", exit 2, before the lock is taken. Measured in t3.py run 1. The `=` form works (`--shuffle-k-offsets=-16,-12,-8,-4`). Single negative values like -8 work. Fix: use `nargs` or `type=str` with a documented `=` form, or add a parse-level test to the unit suite.

2. Medium. run.py:453-454, 456-460, 597, 623-626 (alpha and n_tests drift across a paused ladder). `n_tests` and `alpha` are recomputed from the current controls file on every invocation. The state file keeps the first values, and the decision at line 597 uses the recomputed alpha. Measured in t3.py 3B: controls rerun with offsets -16,-12,-8,-4 while the ladder was paused at rung 0. Afterwards ladder_state.alpha = 9.05e-5 and n_tests = 221 (rungs 0-1 used this), config n_tests 221, controls control_checks 26. The final cliffs file reports n_tests_planned 236 and alpha 8.47e-5, which is what rungs 2+ used. Nothing halts. run.py:666 lets `--phase all` rerun controls whenever the offsets differ, even with ladder progress on disk. Fix: store n_tests and alpha from the state and halt if controls' control_checks differs; or refuse a controls rerun when ladder_state exists unless --fresh.

3. Low. run.py:78 with run.py:282-284. files_for drops .tmp, so `prepare --fresh` never removes stale `*.tmp` of the same seed. Measured: gates_b24_s20261128.json.tmp survived --fresh. Fix: include .tmp for the matching tag in the fresh cleanup.

4. Low. chaos_stats.py:278-289 and chaos_models.py:117 and :158. NaN scores are ranked silently. auc([nan,.3,.9,.1],[1,0,1,0]) returns 1.0 (measured). A NaN logistic or MLP score gives a 0 prediction without any error, since `s > 0.5` is False for NaN. Not triggered in any measured run. Fix: assert np.isfinite(scores) in auc and in the predict paths.

NOT CHECKED: real 4000-step training and real select_* grids, so timings and the real ladder outcome are untested; concurrent two-process lock races (acquire_lock, run.py:150-176); pid_alive when OpenProcess is denied (run.py:141-147, it returns False so a live lock could be stolen); mid-write crash of write_json or the fsync path; the --max-minutes wall-clock pause in real time; gate 1 and 1b mpmath correctness beyond the copied run's pass; build_dataset's max_draws error path; Windows cross-process determinism. Note that the harness folder has a file changed at 10:46 (probe_shuffle_mechanism2.py) that I did not touch.
