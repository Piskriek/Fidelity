# CL4 live adversarial break on a copy, pass 12, Lens Set B (reader CL4)

Scope: harness code hash 95257243e36843bd... (every ledger row of the copy carries it; `CODE_FILES` in `harness\run.py:46`). Work ran only in `council\scratch-CL4\` (copy of the 6 harness files, `drive2.py`, `cl.py`, `snap.py`). No write to `harness\` or `results\`, no D:, no git, no network. Times UTC, 12:42 to 13:21 (2026-11-28). Summary per attack: `council\scratch-CL4\cl4_summary.jsonl`.

**Fakes.** Every learner number is from fakes (`drive2.py`): `train_mlp` 5 Adam steps (real 4000), one candidate for `select_classifier` and `select_c1`. A1 and A2 are real. With the fakes B and C2 write byte-identical checkpoints, so a B-for-C2 swap was not tested. Reference (uninterrupted, fakes): cliffs A1 21, A2 3, B 1, C1 1, C2 5, Bayes 29; 73 metric rows. Compared with the timing columns removed (wall_s, peak_mb, C1 fit_s).

**Method.** Kills are `Popen.kill()` (TerminateProcess, as Stop-Process -Force), triggered by polling the ledger or the state file, or in-process `os._exit` at a chosen state save (before or after its file). Each rerun is a foreground child with `-I -B`. One orchestrator bug left a child running after an exception (a Windows sharing violation on my own read of the state file); I stopped that child (PID 19984) with Stop-Process -Force, fixed the code (`cl.py` `sha`, `run`, `count_state_rows`) and reran. Two kill points (file 34, row 34) were past the last save (the ladder makes 33), so those two runs were no-ops; reran at 33 (K6, K9). Summary rows for the no-ops are kept in the JSONL. No child process remains (checked at return).

## What holds (29 attacks)

- **Hard kills (K1–K9), 11 kill moments:** external kills at save rows 2, 6, 20, 33 and file replaces 2, 12, 33; in-process exits before and after a file (row 2, file 6, row 33). Every rerun exits 0, no false halt, cliffs and 73 rows identical to reference. Kills near the state save also resumed correctly (K1, K4, K7, K9).
- **Torn ledger lines:** a torn state row while the file is at the previous save is accepted (L1, `run.py:839`, `saves[-2:]`). A torn line between saves is skipped (L4). A torn metrics line is dropped and archived (E6).
- **Halts as designed:** state result field and trailing byte (E1, E2, `run.py:841`); metric value, removed row, duplicated row (E3–E5, `run.py:914`, row check); C1 seed checkpoint (E7b, `run.py:979`); controls record (E9, `run.py:763`); config torch field (E10); state rows deleted from the ledger (L3); state file deleted (O1); torn state row with the file at the newer save (L2); rollback by two saves (R2); an old archived state after `--fresh` (R3, refused by the frozen check). E8b: edited gates under `--phase all` halts in prepare, nothing rebuilt (`run.py:1298`).
- **Nothing lost:** `lost_basenames` empty in all 29; resumes only archive (dropped rows, redo files), never delete (`run.py:928`, `:937`, `:943`).

## Findings

| # | sev | file:line | finding | evidence | fix |
|---|---|---|---|---|---|
| 1 | High | `run.py:1296-1307`, `run.py:622`; `BRIEF.md:484` | The gates record is checked only by the controls phase and by `--phase all`. `--phase ladder` never reads it, so an edited gates record is accepted, although BRIEF:484 says a hand edit of the gates record halts the run. The stated guarantee is broken. No cliff or metric changes (gates do not feed the ladder). | E8: `gate4_bayes` 0.99627 set to 0.5 while paused at save 12; `--phase ladder` rc 0, 73/73 rows and all cliffs identical; the edited file stays at 0.5 (`t\E8_gates_edit\results\gates_b24_s20261128.json`). E8b (same edit, `--phase all`): rc 2, halt in prepare, nothing rebuilt. | Check `gates_sealed(b, seed)` at every ladder start (halt if false), or put the gates SHA-256 in the frozen block. |
| 2 | Medium | `run.py:839`, `run.py:845-847` | A rollback of the state file by one genuine save is accepted. The run then prints "the last state save did not complete (a crash between its ledger row and the file)", which misdescribes an edit. It drops the rung's rows (archived) and redoes the rung. The window (last two saves) is a design choice that BRIEF:350-357 does not describe as an attack surface. | R1: state file put back to save 11 after save 12; rc 0; log `resume: dropped 2 metrics rows of unfinished rung 9`; 73/73 rows and cliffs identical (`t\R1_rollback_one_save\results\commands.log`). The rung redo matched here only because the fakes are deterministic; with a non-identical learner a rollback could change a number. R2 (two saves back) halts. | Decide and state the window; or record a monotonic save counter in the file and the row so a one-save rollback is visible; at minimum change the note text for the rollback case. |
| 3 | Low | `run.py:975-983`, used at `run.py:996` and `:1005` | A checkpoint is verified only when it is loaded. An edited C2 checkpoint of a learner whose cliff is already set is never checked and never reported. The numbers do not change (metric rows are sealed), but the file is no longer the one the state recorded. | E7: one byte appended to `c2_..._k11.pt` at save 12 (C2 cliff already 5); rc 0, cliffs and rows identical. | Verify every checkpoint's SHA-256 recorded in the state at each start (hash only, cheap), or document that unused checkpoints are not verified. |

## Not checked

- Power loss or machine stop (not a process kill): fsync order reads correct (ledger row fsynced at `run.py:282` before the state file is written through `write_bytes` at `run.py:157-162`), but not exercised.
- Pairing with another seed (a seed-7 copy) and cross-run mixing beyond R3 (frozen check).
- Real learners and their determinism; all numbers above are fakes.
- The `--die archive:N` path, two runs racing for the lock, and a kill during controls (covered by CK5, not rerun here).
- Edits of a record and its ledger row together (stated scope, BRIEF:356-357), not tested.
- Windows `os.replace` under a concurrent reader beyond the one incident above.
