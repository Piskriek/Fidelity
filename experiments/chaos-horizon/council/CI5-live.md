# CI5 - adversarial live break on a copy (pass 9, Lens Set A)

Reader: CI5. Scope: copies only, under `council\scratch-CI5\`. Every number comes from fake learners (`scratch-CI5\drive.py`: train steps 5 instead of 4000, one candidate per select). Real `results\` and `harness\` were not written. Driver and attack script: `scratch-CI5\drive.py`, `scratch-CI5\attack.py`; per-attack folders `scratch-CI5\w\<attack>\`. Harness hash checked as `1bd6693c...` at start.

## What holds (measured)

- Controls record edits halt before any ladder write. k set `[8,12]->[8,16]`, `all_pass=false`, `code_sha256` edited: exit 2, "controls record does not match the SHA-256 the ledger recorded" (or "controls did not pass"); no metrics, no archive (A1-A3, `run.py` `controls_sealed` ~L178-186, check at ~L686).
- A different k set on `--phase all` is refused: exit 2, "a passing controls record exists with a different shuffle k set" (A5).
- Frozen ladder settings: edits to ladder_state top-level alpha, frozen alpha, n_tests, config frozen k set, or any two-file combination that is not a full frozen match halt with exit 2 and no DONE row (B1, B2, B3, B5, B6; check at `run.py` ~L715-720 and ~L734).
- Torn or hand-broken JSON (truncated half) halts cleanly with exit 2 and a reason: controls, ladder_state, config, cliffs (C2, C5, C7, C10). Run record torn or bad bytes is archived and rebuilt, exit 0 (C8, C9, C12). Torn last ledger line skipped (C13).
- `ladder_state` deleted with progress present halts (D1). `--phase all --fresh` archives the old ladder files, including the metrics, checkpoints, config and controls (D2 archive folder).
- Hard kill (`TerminateProcess`, same as Stop-Process -Force) mid-rung (E1, E3 twice) and at the moment cliffs appear (E2): the killed run record stays `running`, resume reaches `done`, cliffs equal the uninterrupted reference, and metrics equal the reference in every full-length folder after ignoring `wall_s`, `peak_mb`, `fit_s` (12 full-length folders checked; no duplicate (model,k) rows anywhere). E2 back-filled the DONE row as `logged_afterwards` (`finish_late`).
- Harness code edited mid-run (F5) halts with "code changed while this run was going", nothing deleted; restoring the file resumes to the reference cliffs. Code edit after a pause (F6) halts on the next start, nothing changed.
- Wrong b or seed records (F1 gates, F2 controls, F3 renamed files with `--seed 999`) halt; data file with one byte appended halts (F4).
- No Python process from `scratch-CI5` survives (checked by command line; PIDs 34748, 12676 not running).

## Findings

| # | sev | file:line | finding | evidence | fix |
|---|---|---|---|---|---|
| 1 | High | `harness\run.py` `controls_sealed` (~L178-186) and the ledger row write (`controls`, ~L651) | The seal covers the controls file only. A two-file edit (controls `shuffle_ks` to `[8,16]` and the ledger's `controls_sha256` to match) passes: exit 0, ladder frozen k set becomes `[8,16]`, DONE row written. Unapproved k-set change gets through. The docstring says so, but the High rule covers it. | A4: exit 0, `status: done`, `ladder_start` frozen block with the new k set. | Seal the ledger as well: a hash chain over ledger rows, or store the controls hash in a second independent file that the ladder checks; halt on any mismatch. |
| 2 | Medium | `run.py` config write (~L740) and check (~L734) | Only `config["frozen"]` is compared. The top-level `alpha` and `n_tests` of `config_*.json` are written but never checked, so an edit to them changes the record with no halt. | B4: config top-level `alpha` 0.01, `n_tests` 5; exit 0, DONE; cliffs file still `alpha` 8.85e-05. | Compare the top-level fields to `frozen` too, or drop them from the record. |
| 3 | Medium | `run.py` ladder start, cliffs branch (~L953-957 `ledger_append("ladder","ladder","DONE")`) | Deleting `cliffs_*.json` after a finished ladder makes a rerun rebuild cliffs and append a second DONE row, silently. The second cliffs file has different bytes (`finished_utc`), so the first DONE row's `cliffs_sha256` no longer matches the file on disk. No archive, no halt. | D3: ledger has 2 DONE rows, `cliffs_sha256` e0ab2243... (10:36:07Z) and 5a8fa32b... (10:49:20Z); on-disk file is 5a8fa32b... Cliffs values identical. | When the state shows the ladder finished, halt on a missing cliffs file (or re-run finish_late only); never append a second DONE row. |
| 4 | Low | `run.py` `read_json` (~L157-166) and its docstring | The docstring says a hand-broken record "ends the run cleanly (exit 2), never a traceback". Valid JSON of the wrong shape (a list or null) raises AttributeError: exit 1, traceback, run record `crashed`. Nothing silent is written. | C3 (controls list), C4 (gates null), C6 (ladder_state list), C11 (cliffs list): exit 1, traceback, `status: crashed`. | Check `isinstance(obj, dict)` in `read_json` and halt with exit 2. |
| 5 | Low | `run.py` `ledger` rows and `run_b24*.json` | After a hard kill the run record stays `status: running` and the ledger has only a STARTED row (E1, E2, E3). Resume fixes it. Expected, but a monitor reading the run record would see a stale "running". | E1/E2/E3 after-kill reports. | Note in the runbook; optionally a "killed/stale" check on start. |

Notes, not harness defects: the metrics `settings` column records `adam_steps: 4000` (the real constant) even though the fakes ran 5 steps, so the settings column does not reflect fakes. First C1/C4/F1 attempts used `--phase controls` without `--shuffle-k`, which refuses before reading gates (my argument error, rerun with `--shuffle-k 8,12`). `scratch-CI5` lock files remain after exit; the OS releases them, harmless.

## NOT CHECKED

- Real learners and real step counts: all numbers are fakes (5 steps, 1 candidate).
- Two concurrent launches against the same results folder (lock behaviour under contention).
- Hard kill during the prepare or controls phase; kill during `archive()` itself.
- `--max-minutes` pause combined with a kill; `--phase all` resume from a half-written controls file.
- Ledger tampering beyond the A4 two-file case; no check of the ledger's own hash.
- Unit tests (`harness\test_harness.py`, 43 tests) not run by me; no diff review against the pass-8 code beyond the pass-9 diff read for context.
- D: drive: never touched. No git, no network. Transcripts (`.jsonl`) not opened.
