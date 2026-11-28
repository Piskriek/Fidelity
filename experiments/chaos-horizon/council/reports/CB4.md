<!-- Recovered verbatim from the session record (hand-back message at transcript line 2337, 2026-11-28T08:30:30.250Z UTC). Reader launched at line 2181 as "Code council CB4: live resume and crash test". Written by the lead session for council CH2 #1 (P9: reports on disk). -->

CB4 runtime test done. Report written to C:/Fidelity/experiments/chaos-horizon/council/CB4-runtime.md. Driver and outputs are in C:/Fidelity/experiments/chaos-horizon/council/scratch-CB4/. Fakes replaced select_classifier and select_c1 (real train_mlp, steps=5). Nothing was written to results/. Every run was foreground, under 1 min, and exited with the expected code.

Tests (all PASS):
1. Full run: status done, cliffs file written, 66 CSV rows, 0 duplicate (model,k). Cliffs A1 21, A2 3, B 0, C1 1, C2 0, bayes 29.
2. Pause (separate process, max-minutes 0.0001) then resume: paused, then done with the same keyset as the full run (66/66).
3. Injected crash in A2_logistic at k=2 via main(): status crashed, lock removed. Resume dropped 2 rows of rung 2 and ended with 66 rows, no duplicates.
4. Deleted C2 checkpoint on resume: exit 2, status halted, CSV unchanged, no cold start.
5. Live lock: main() exit 3, lock kept. Dead-pid lock: cleared and run proceeded. Zero-byte lock: cleared as stale.
6. Re-run of a finished ladder: 0 fits, CSV/run record/cliffs hashes unchanged.

Findings:
- High, run.py:245-251: --phase prepare / --phase all deletes cliffs_, metrics_, ladder_state_ and c2_ for the same b/seed with no prompt. Dry run of the glob on a finished folder matched 11 files. Not executed. Fix: refuse unless an explicit fresh flag is given.
- Medium, run.py:437-439: missing metrics CSV on resume with next_k>0 silently rewrites the header. Measured 60 rows vs 66, rung-0 rows lost, no log. Fix: halt.
- Medium, run.py:129-143: a lock with no readable pid (for example, empty during the create-then-write gap at 129-131) is treated as stale and removed. Race not timed. Fix: atomic write or a grace period.
- Medium, run.py:395 "bit-reproducible" vs chaos_models.py:177: init is not seeded before make_mlp, so resumed real fits differ. Probe: first weights change with one prior RNG draw. Fakes masked this (values matched). Fix: seed before init.
- Low, run.py:546/556/581: each learner has one row after its cliff (the confirming rung), but the rule text says none. Fix the text or the write.
- Low, run.py:116-122: exit code 259 could look like a live pid.

Not checked: real learners and real timing, a true two-process lock race, kill -9 or power loss mid-write, prepare/all actually running, corrupt (not missing) files, pid reuse. Other python.exe processes seen in tasklist were not inspected; I started nothing in the background.
