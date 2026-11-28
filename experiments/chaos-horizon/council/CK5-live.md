# CK5 live adversarial break, pass 11, Lens Set A (reader CK5)

Scope: the harness code hash fbb253f8175c2911... (run record `code_sha256_at_start` in every copy, checked). Everything ran on copies under `council\scratch-CK5\t\<name>\`. Nothing was written to `harness\` or `results\` (real): the real ledger and run record are last written before my first run (11:46 UTC; my first run 11:50 UTC). No process is left running (checked with Win32_Process; none with the scratch paths). No D: access.

**Fakes.** Learners are real for A1 (Lookup), A2 (Logistic), the Bayes ceiling, gates and controls' label/shuffle logic. B, C1 and C2 MLPs are fakes: `train_mlp` at 5 Adam steps, `select_classifier` and `select_c1` at one candidate (`scratch-CK5\drive.py`). So every cliff (A1 21, A2 3, B 1, C1 1, C2 5, Bayes 29) is a fake-learner number, not a result. Crash timing: `import torch` takes about 18 s here, so kills before 20 s land before the ladder.

## What holds (live, 28 attacks)

- **Resume after a kill** at 2, 6, 12, 20, 25, 35, 45 s (`R0-R3`, `R70-R72`, `K4`), including rung 0 (`K4`: `next_k` 0 at the kill). Each rerun exits 0; cliffs equal the uninterrupted reference; metric rows equal it, ignoring `wall_s`, `peak_mb` and the C1 `fit_s` inside `settings` (timing only). No false halt from the new metrics checks.
- **Hard exit at the cliffs write** (`R5`, `os._exit`): rerun exits 0; DONE row written normally.
- **Hard exit at the resume's first archive move** (`R6`): rerun exits 0; no row lost or duplicated.
- **Kill inside controls, then `--phase all`** (`K1`): exits 0; controls rerun; ledger shows `killed`.
- **k-set change through `--phase all`** after a passing record (`K2`): exits 2 under the lock; nothing moved.
- **Pause every call** (`M1`) and **torn metrics line** (`M2`): exit 0, rows identical.
- **Duplicated metric row** (`M3`) and **Bayes row deleted** (`M4`): exit 2, halt text as designed.
- **Config torch field edited mid-ladder** (`C1`): exit 2, names `torch`.
- **Controls record edited** (`C3`): exit 2 (seal).
- **Torn PASS row** (`L1`): exit 2 naming the unreadable line. **Torn line before a resume** (`L2`): exit 0, the next row starts on its own line.
- **Two ladders at once** (`P1`): exit 0 and 3, no double rows.
- **Seed 20261128 records copied to seed 7** (`X1`): exit 2.
- **Cliffs file edited after DONE** (`M6`): exit 2 (sealed).

Evidence: `council\scratch-CK5\ck5_summary.jsonl`, one JSON line per attack (rc, ledger events, archives, lost files, changed files).

## Findings

| # | sev | file:line | finding | evidence | fix |
|---|---|---|---|---|---|
| 1 | High | run.py:750-752, 803-808, 987-993, 1009 | The ladder state's result fields (`cliff`, `consecutive`, `first_quiet`, `bayes_cliff`, `anti`) are not covered by the frozen check. The check covers only `frozen` and four top-level fields. A hand edit mid-ladder silently changes the reported cliffs. BRIEF.md:353 says "This makes an edit of one record visible". | Live `S1`: `cliff["C2_curriculum"]` set 5 to 2 while paused. Exit 0; `cliffs_*.json` reports C2 = 2. Live `S2`: `bayes_cliff` set to 0; the cliffs file reports 0. | Recompute the cliffs from the metrics rows on every start and compare with the state, or put a SHA-256 of the state's result fields into the frozen block and the ledger at each rung. |
| 2 | High | run.py:820-838 | The metrics file is checked only for key and count (model, k, Bayes per rung). The values (`acc`, `p_two_sided`, `score`, `settings`) are never checked or sealed. The published per-rung table can be edited with no effect on the check, and the cliffs are computed from state, so they do not show the change. | Live `M5`: `acc` set to 0.999999 and `p` to 1e-99 on one C2 row while paused. Exit 0; the edited values survive into the final file. | Seal the metrics file (hash at each rung boundary, in state and in the ledger) and compare on resume. |
| 3 | Medium | run.py:651-660, 761-782, 813 | The controls record has no library versions (`settings` at 655 lists only harness settings). The config, which does, is first written at the ladder's first start (813) from the current versions, so a version change between controls and first ladder start has nothing to be compared with. The comment at run.py:760 says a version change halts. | Live `C2`: controls passed on torch 2.5.1+cpu; the first ladder start reports torch 2.4.0 (simulated by `drive.py --torch-version`). Exit 0; config records 2.4.0; cliffs produced. The ladder ran on a library other than the one the controls ran on. | Write the library versions into the controls record before it is sealed; compare at the ladder's start. |
| 4 | Low | chaos_stats.py:52, 79; run.py:1213-1220 | The new `ValueError` raises (CJ2 #6, #7) are not in the handlers that turn failures into halts. A shape error in `test_vs_chance` or `auc` ends as status `crashed` with exit 1 and a traceback (run.py:1230), not a halt with a reason. Not a wrong number, but it differs from the halt wording in BRIEF §7. | By reading only; not run live. | Catch `ValueError` next to `GuardError` and halt with a reason, or make the raise a `GuardError`. |

## Not checked

- Real learners. B, C1 and C2 ran on 5-step fakes, so no real-run timing, memory or cliff was measured.
- `test_harness.py` (55 tests) was not rerun. Each attack was run with the production `run.main()`, through `drive.py` only for the fakes and the crash points.
- Crash points inside prepare and during the archive moves of prepare and controls. Kills were at fixed wall-clock times, so a boundary may be hit only roughly.
- The gates record (`gates_*.json`) edited by hand: not read by the ladder; not tested with `--phase all`.
- Edits of a record and its ledger row together (the known scope, BRIEF §7).
- A torn metrics line in the middle of a row (only the last line was torn).
- Two different seeds in one folder with real data; only the one copied-records case (X1).
- Behaviour on D:; the portable drive was not touched.
- The pass-11 diff was read as a listing (`council\pass11_diff.txt`), not reviewed line by line against the older code beyond the hunks above.
