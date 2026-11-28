# Chaos horizon — where to pick up (paused 2026-11-28 ~16:00 SAST (UTC+2))

The owner asked to push the latest at 4 pm and pause until tomorrow afternoon (2026-11-29). Nothing is running.

## Where it stands

- **Experiment:** chaos-horizon (logistic-map horizon, exact Bayes ceiling). Plan: `BRIEF.md` (header status, §7 commands,
  §9 councils, §10 owner decisions, §11 every change). Not yet run: the controls and the b = 24 ladder.
- **Owner's order** (§10, `[reading]` of the 09:22:42Z message): two clean council passes in a row → controls with
  `--shuffle-k '8,12,16,20'` → the ladder → results council → Return Evidence Package.
- **Code:** `harness\run.py` and four `chaos_*.py` modules; code hash **95257243e36843bd…** (as of pass 11's fixes);
  59 of 59 unit tests pass (`harness\unit_tests.log`, first line carries the hash); prepare passes on this code (gates
  sealed in the ledger). If pass 12's fixes land, the hash in `council\disposition.md` (last pass section) is current.
- **Councils:** code passes 1–11 recorded in `council\disposition.md` (raw and kept counts, refuted/downgraded, fixes).
  **Clean passes in a row: 0.** Each pass now finds narrower things (pass 11: hand edits of sealed files; pass 12:
  one, the gates seal is not re-checked by the ladder). Pass 12 was recorded before the pause; no code changed after.
- **Records:** append-only `results\results_ledger.jsonl` (every gate, halt, archive, seal, state save, owner decision,
  correction); `results\commands.log`; archives never deleted (`results\archive_*`).

## Tomorrow, in order

1. **Pass 12 is recorded** (last section of `council\disposition.md`; full result `council\pass12_workflow_result.json`).
   It kept one High: the ladder never re-checks the gates seal. Fix: in `phase_ladder`, compare the gates file's
   SHA-256 with `controls["gates_sha256"]` (already written into the sealed controls record) and halt on a mismatch or
   a missing file; add a unit test. Then the Lows listed there (wording in §7 and §10, tests for the statistics-input
   halt, the unusable-k-set refusal, the read `OSError` branch and the checkpoint width check, a neutral note for a
   one-save state rollback). Rerun the unit tests and `--phase prepare`; write `council\pass13_diff.txt`.
2. Pass 13 (Lens Set A) as a workflow with two refuters per High/Medium finding (the shape is in
   `council\pass12_workflow_result.json`; the lens prompts are in this session's workflow scripts and in each
   `council\C?#-*.md` header).
3. **Answered before the pause (13:40:41Z):** the owner confirmed the k set 8, 12, 16, 20 and accepted the ~7 %
   family-wise false-alarm exposure across 26 checks, knowing the 0 % sweep was single-learner only (BRIEF §10,
   ledger `owner_decision` / `CONFIRMED`). No question is pending before the controls.
4. When two passes in a row keep 0 High/Medium (plus a fresh reader on the last fix): run the controls (brief §7 step 1,
   foreground, ~10 min, exit code first), then the ladder in the background (§7 step 2), then the results council.

## Not in the push (kept on this laptop only)

- `council\scratch-*\` reviewer sandboxes: harness copies, fake-learner runs, data and checkpoint copies, CF4's 3,000
  collision-test archive folders (830 MB). Their small scripts and notes are pushed.
- Lock and temp files.

## Other open items from this session

- After the owner pulls Codex's arena branch: rerun the Fidelity tool tests to see whether G11/G12 still fail.
- Dimensional Translator: `..\dimensional-translator\GATE0.md`; the steering-sandbox proposal was offered as a card.
