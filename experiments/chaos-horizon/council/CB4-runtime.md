# CB4: adversarial runtime test of the ladder's process control

Scope: `harness/run.py` run for real (phase_ladder and main) with fast fakes for `select_classifier` and `select_c1`. Real `train_mlp` kept with `steps=5`. Real data, gates and controls copied from `results/` (read only). All outputs are under `council/scratch-CB4/` (`driver.py`, `r_full`, `r_pause`, `r_crash`, `r_missing`, `r_nocsv`, `r_lock`). Nothing was written to `results/`, no git, no network, nothing backgrounded. Every run exited (codes 0, 2, 3 as expected). Each run took 45 s or less.

## Measured results

| Test | Result | Evidence |
|---|---|---|
| 1 full run | PASS | status `done`; `cliffs_b24_s20261128.json` written; 66 CSV rows; 0 duplicate (model,k); 31 Bayes rows, k 0..30; cliffs A1 21, A2 3, B 0, C1 1, C2 0; bayes_cliff 29 |
| 2 pause/resume | PASS | run A (`--max-minutes 0.0001`): status `paused` after rung 0. Run B in a new process: `done`, 66 rows, keyset equal to full run, 0 duplicates, `select_c1` not refit (calls c1=0) |
| 3 crash mid-rung | PASS | A2_logistic raised at k=2 through `main()`: status `crashed`, reason "RuntimeError: injected crash in A2_logistic at k=2", lock file removed. Resume logged "dropped 2 metrics rows of unfinished rung 2", final 66 rows, 0 duplicates, keyset equal to full |
| 4 missing C2 checkpoint | PASS | deleted `c2_..._k0.pt`, resume: SystemExit 2, status `halted`, reason "refusing a silent cold start", CSV byte-identical, no rung-1 rows, no cold start |
| 5 lock | PASS | live pid lock: `main()` exit 3, lock kept. Dead pid lock: cleared, commands.log "removed stale lock ... pid 37444 not running", ladder then ran. Zero-byte lock: cleared as stale |
| 6 re-run finished | PASS | `phase_ladder` and `main()` on a finished folder: CSV, run record and cliffs SHA-256 unchanged, 0 fits |

Fake-model caveat: the fakes seed the model before init, so all values matched across runs (0 accuracy differences in 66 rows for pause, crash and missing-CSV folders). The real selectors do not, see finding 4.

## Findings

Severity: High = can destroy or silently corrupt results; Medium = wrong result or reproducibility claim under plausible use; Low = documentation or edge case.

| # | severity | run.py:line | finding | measured evidence | fix |
|---|---|---|---|---|---|
| 1 | High | 245-251 (`phase_prepare` deletes) | `--phase prepare` and `--phase all` delete every output for the same b and seed (`gates_`, `controls_`, `ladder_state_`, `metrics_`, `cliffs_`, `config_`, `c1_seed_`, `c2_`, `b_mlp_`) with no prompt or lock on finished results. Not executed (prepare is slow), so this is a code reading backed by a dry run of the same glob. | Dry run on finished `r_full`: the glob matches 11 files, including `cliffs_` and `metrics_`. Nothing removed. | Refuse when `cliffs_` or `metrics_` exist unless an explicit `--fresh` flag is given. |
| 2 | Medium | 437-439 (with 427-436) | If `ladder_state` has next_k > 0 but the metrics CSV is missing, the `elif` branch writes a new header and continues. Earlier rungs are lost with no log line. | Paused folder (next_k 1) with CSV deleted, resumed: CSV has 60 rows, min k = 1, versus 66 in full. The 6 rung-0 rows are gone. No commands.log entry. | Halt like the C2 check at 466-470 when next_k > 0 and the CSV is missing. |
| 3 | Medium | 129-143 (`acquire_lock`) | A lock file with no readable pid is treated as stale and removed (137-138, then 143). `os.open(O_EXCL)` at 129 creates the file empty, and the pid is written at 131. A second starter that lands in that gap removes the live lock and starts. | Zero-byte lock file: `main()` removed it, logged "pid None not running", and ran. The race window was not timed (not measured as a two-process race). | Write the lock through a temp file and an atomic rename, or treat an unreadable lock younger than N seconds as held. |
| 4 | Medium | 395 comment "bit-reproducible" with `chaos_models.py:177` and `:193` | Model init is not seeded before `make_mlp` (`train_mlp` seeds only after init, `chaos_models.py:124`). A resumed process has a different RNG history, so the init, and the fit, differ from an uninterrupted run. | Probe in two processes: first weights after 0 vs 1 prior `torch.rand` draws: [0.46492, -0.59353, 0.51843] vs [0.08082, -0.7842, 0.01407]. Real B and C2 fits not run (4000 steps each, too slow). | `torch.manual_seed(seed)` before `make_mlp` in `select_classifier` and `select_c1`, or drop the bit-reproducible claim. |
| 5 | Low | 546, 556, 581 | Each learner gets one row after its cliff: the confirming rung (cliff + 1) is written before the stop at 556. The rule text at 581 says "no rows exist after it". | Full run: A1 cliff 21, row at 22; A2 3/4; B 0/1; C1 1/2; C2 0/1. Exactly one row beyond each cliff. | Fix the 581 text to say "one confirming row", or skip the write on the confirming rung. Analysis should count it. |
| 6 | Low | 116-122 (`pid_alive`) | `GetExitCodeProcess` code 259 (STILL_ACTIVE) can also be a real exit code, so a dead process could look alive. Pid reuse is not checked. | Not tested (would need a process that exits with 259). | Also compare the process creation time against `started_utc` in the lock file. |

Passing checks, no finding: pause at 567-570 (test 2); crash cleanup via `finally` at 612-616 and the crash record at 609-611 (test 3); resume trim at 427-436 (drops only rung k rows, test 3); C2 halt at 466-470 (test 4); live-lock refusal at 139-141 (test 5); finished-run early return at 400-401 (test 6).

## Did not check

- Real learners, real 4000-step fits and the real speed of a rung.
- A true two-process race for the lock (finding 3 is from the stale rule, not timing).
- Power loss or kill -9 in the middle of `write_json` or of a CSV append (the CSV is appended without fsync; `write_json` is atomic via replace).
- `--phase prepare` and `--phase all` actually running (finding 1 is from code and a dry run).
- Corrupt (not missing) C2 or state files.
- Pid reuse on Windows.
- Other python.exe processes seen in `tasklist` afterwards: I started nothing in the background, but I did not inspect their command lines.

Files: driver `C:/Fidelity/experiments/chaos-horizon/council/scratch-CB4/driver.py`; outputs `C:/Fidelity/experiments/chaos-horizon/council/scratch-CB4/*.out`.
