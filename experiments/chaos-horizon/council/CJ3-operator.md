# CJ3 - Role mirror, the operator (pass 10, Lens Set B)

Reader: CJ3. Scope: BRIEF.md §6 and §7, the run.py docstring and its halt/print messages, and `run.py --help`.
Nothing was run except `--help`. No controls, ladder, or prepare was started. No process was started, so none needs stopping.

## What I ran

- `run.py --help` via PowerShell: exit 0, usage and help text as expected. A first attempt through the Bash tool failed (exit 127) because Git Bash mangled the Windows path. That was my shell, not the harness.
- Read run.py lines 1-1193 in full, and BRIEF.md §6 (230-263) and §7 (265-357).

## Step walk-through (brief §7 order)

1. **Controls with `--shuffle-k '8,12,16,20'`: holds.** The argument checks run before the lock and write nothing (run.py:1068-1080, parse at 1039-1051). The pre-lock refusals at 1110-1122 only fire when `--shuffle-k` is omitted (gate at 1090). A success returns normally, so `main` exits 0 (1191-1192). Halts write the failed record before exiting 2 (650-655). The rerun gap is finding 4.
2. **Ladder in the background, find it, check it is alive: holds.** The lock is taken at 1123 before any record is read or written. A second launch exits 3 at 305-306 with no record written. The run record `pid` is `os.getpid()` (274), so the brief's "first run's id is in the run record" is correct. Liveness: `updated_utc` moves at each rung (961, 277).
3. **Pause or stop, then resume: holds.** `--max-minutes` exits 4 at 964-968. The lock is released in `finally` (1186-1188). A Stop-Process is a hard kill, so no `KeyboardInterrupt` runs. The next start logs `killed` (1129-1136). On resume the unfinished rung's metrics rows are dropped and archived (795-816), and its checkpoints are archived before redo (824-826). `--phase all` reuses the stored k set (1098-1100) and logs `k_set_reused` (1144).
4. **Machine stops mid-rung: holds.** State is written at rung end only, atomically (147-153, 958-961). A C1 seed without state is archived (838-840). A missing previous C2 checkpoint halts rather than cold-starting (860-865). Power loss leaves the lock released by the OS.
5. **Harness file edited while paused: holds for the ladder.** `--phase ladder` halts at 705-708. `--phase all` refuses before any write at 1102-1109. An edit during a rung is caught by `code_unchanged` at 958, and the rung is redone. The hash covers only the five run files (40). `test_harness.py` and the probes are outside it by design, so an edit to them changes nothing here.
6. **Clean finish: partly holds.** The DONE row and `cliffs_sha256` are written at 987-990, and the run record becomes `done` at 991. Item 1 of the brief's checklist does not work as written (finding 1).
7. **Halts: holds, with two dead ends.** The unreadable-record path (157-175) halts with a next step. The sealed-mismatch path (697-704) gives a next step that works (finding 4). The missing-cliffs path (731-735) gives a next step with no working route in normal runs (finding 2).

## What holds

- Controls-before-ladder ordering, the lock, and the exit codes match the docstring (1-23) and the brief.
- The N = 236 and alpha = 8.47e-5 figures match the four-k case: 6 x 35 + 26 checks (BRIEF §6; run.py:718-719).
- The `NO_GOALPOST` text is appended to every halt (281-287).

## Findings

| # | sev | file:line | finding | evidence | fix |
|---|---|---|---|---|---|
| 1 | Medium | BRIEF.md:301-302 (run.py:992) | Clean-finish item 1 says "exit code 0 in the console log". Nothing in the console log carries an exit code. The last ladder print is `cliffs:` (992). The code is FROZEN, so no print can be added. | run.py prints no exit code anywhere. | Change the brief to read `$p.ExitCode` after `$p.WaitForExit()`, or `$LASTEXITCODE` for a foreground run. Do not treat the log as the exit record. |
| 2 | Medium | run.py:731-735 | Missing-cliffs halt says to restore the file from `results/archive_*`. A cliffs file is archived only by `--fresh` (guard_ladder 455-471; cliffs_ is in LADDER_PROGRESS, line 73). In a normal run there is no archive copy, so the step is a dead end. The DONE row keeps cliffs and verdicts but not `anti_correlation_k`, `cliffs_minus_b`, or `c1_seed`. | Read of 455-471, 732-735, 73. | Brief §7 needs an explicit next step: if no archive copy exists, do not rebuild the file by hand; give the owner the DONE row and the choice of restore or a `--fresh` rerun (new frozen block, new ladder). Owner decision. |
| 3 | Low | run.py:709 | `--phase ladder` with the data file missing reaches `sha256_file` with no existence check. It crashes (status `crashed`, no next step) rather than halting as §7 implies. `--phase all` is covered (1098-1105). | Read of 709 vs 1098-1105. | Hardening only. Note in §7 that a missing data file under `--phase ladder` is a crash; the fix is `--phase all --fresh` (after restoring data). |
| 4 | Medium | run.py:1110-1122 with 1090 | The refusal "a passing controls record exists" applies only when `--shuffle-k` is omitted (gate at 1090). The brief's own step-1 command includes `--shuffle-k`, so repeating it on a passing run silently reruns controls: archives the passing record (583) and appends a second PASS row (657). The results are deterministic, so the numbers should match, but the protection the message promises does not hold for that command. | Read of 1090, 1110-1113, 578-583, 657. | Owner/brief: state that step 1 must not be repeated after PASS, and that a repeat is archived, not refused. Hardening option (owner's word, since the code is frozen): refuse at 578 when same-k PASS exists without `--fresh`. |
| 5 | Low | run.py:1068-1071 vs 54-61 | The `-I -B` refusal runs after module-level imports of the harness (54-61). Without `-B`, `__pycache__` is written into the harness folder before the refusal, so "nothing was changed" is not strictly true. | Read of import order. | Wording: change the message to "no record was written" or move the check above the imports (owner's word; frozen code). |
| 6 | Low | run.py:328-329 (brief line 328) | The brief says the hash is re-checked "before the gates, controls and cliffs records are written". No `code_unchanged` call sits between 958 and the cliffs write at 987. In-memory code is the start version, so the record is still correct; the claim of a re-check is overstated. | Read of 958-990. | Wording only. |

## NOT CHECKED

- Did not run controls, prepare, or the ladder. Did not start, pause, or kill any process, and did not test any Start-Process or Stop-Process command live. PowerShell syntax was reasoned, not executed.
- Did not run `test_harness.py` or read `unit_tests.log`.
- Did not read BRIEF.md §4-5, §8-11, the council reports, `disposition.md`, or `pass10_diff.txt`.
- Did not read `results\` (not needed; the ledger was not opened). Did not read the chaos_*.py modules.
- Did not verify msvcrt byte-lock behaviour on Windows, or the `peak_mb` values.
- Did not check the PowerShell redirect in §7 step 1 (`*> ... $LASTEXITCODE`) beyond reading it.
