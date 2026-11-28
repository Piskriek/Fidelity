<!-- Recovered verbatim from the session record (hand-back message at transcript line 3509, 2026-11-28T09:30:14.471Z UTC). Reader launched at line 3470 as "Code council CF3: operator view, pass 6". Written by the lead session for council CH2 #1 (P9: reports on disk). -->

ROLE-MIRROR REPORT (operator with brief + run.py only). Read-only; nothing run. Read: run.py in full; BRIEF.md 204-340 (§5a, §6, §7, §10, plus §8-9 and the §11 heading incidentally). Not read: §0-§4, §11 body, chaos_*.py, results/, council/.

(1) Run controls then ladder, k 8,12,16,20. Guess point: the command at BRIEF.md:255 is `--phase all --shuffle-k <k set> > ...ladder_console.log 2>&1`, which is bash syntax. Nothing says how to launch it in the background from PowerShell, so I would guess. Also, `all` runs controls and ladder in one go with no stop to read the controls first, though BRIEF.md:251-253 says to look before the ladder. No command for `--phase controls` then `--phase ladder` is written. BRIEF.md:310-311 says the run starts only after two clean council passes, and the brief does not say whether that gate has cleared.
(2) Watch progress: BRIEF.md:266 names the run record, metrics tail and console log. Mark: no progress line during prepare or controls; the console shows them only at the end.
(3) Pause and resume: `--max-minutes` is set at launch only (BRIEF.md:267). A live run cannot be paused, so a pause means a kill. Resume with the same command works only when controls passed (run.py:851-855; BRIEF.md:257-258). After a kill during controls, the same command gives "owner decision with no default" (run.py:864-866), which is misleading.
(4) Tell states apart: status values are in BRIEF.md:272-273 and run.py:168-181, exit codes in BRIEF.md:14-16. A hard kill (Stop-Process, or a hidden process with no Ctrl-C) leaves status "running" with no ledger row (run.py:168-181). The operator must check the pid by hand, so a stale "running" looks live.
(5) Edit harness code mid-run: the running process halts at the next rung end (run.py:112-115). That halt is printed with only the NO_GOALPOST line and no recovery step (run.py:184-190; the run record's next_step is the same text). The operator may revert the edit to make it pass, which is the goalpost risk the brief warns about. The re-run is then refused (run.py:872-877, 351-361) and does point to --fresh, but only after a second try.
(6) Start over: `--phase all --fresh --shuffle-k ...` archives the ladder (run.py:224-240, 366-370). Archive folder naming matches BRIEF.md:260. The archive is logged in commands.log (run.py:232), which the brief does not mention, and the ledger holds no archive pointer.
(7) Cliffs, Bayes, verdicts: learner cliffs are an int or "censored above 34"; the Bayes cliff is null when censored (run.py:785-791). A null reads as missing data. "Anti-correlation" is stored under `anti_correlation_k` (run.py:795), which BRIEF.md:231 does not name. A candidate that outlasted a cliffed B (censored) is INCONCLUSIVE with the direction only in the JSON (run.py:547-552), so a real edge reads as no result. The `edge_share` column is defined only in run.py:645 and the CSV header, not named in the brief.
(8) Archived older result: findable only by timestamp in the archive folder name. The run record copy is in the archive (run.py:236-239), good.

| # | severity | file:line | what the operator would do wrong | fix |
|---|---|---|---|---|
| 1 | Medium | run.py:113-114, 184-190 | After a mid-run code edit, reads "Do not change k..." as the next step and reverts the edit to get a pass | Halt with an explicit next step: "restart with --phase all --fresh --shuffle-k <set>; old ladder is archived" |
| 2 | Medium | BRIEF.md:255, 251-253 | Runs `all` and never inspects controls before the ladder; no `--phase controls` then `--phase ladder` command | Write both commands and say which to use first |
| 3 | Medium | run.py:168-181; BRIEF.md:277 | Reads a killed run as "running" and leaves it, or waits on it | Add a heartbeat check (updated_utc age and pid) to the steps; name "killed" as a state |
| 4 | Medium | run.py:851-866 | Retries a controls-stage kill with the same command, gets "owner decision", and thinks the k set is lost | Message: "controls had not passed; pass --shuffle-k <same set>" |
| 5 | Medium | run.py:785-791; BRIEF.md:215 | Reads Bayes `null` as no data, not censored | State Bayes censored = null in the brief and in the cliffs file |
| 6 | Medium | BRIEF.md:255, 310-311 | Starts the run although council passes 6+ have not cleared | Put the gate state in the command section |
| 7 | Low | run.py:547-552; BRIEF.md:241-242 | Reads INCONCLUSIVE for "candidate outlasted B" as no result | Show direction in the console line |
| 8 | Low | run.py:795; BRIEF.md:231 | Cannot find the anti-correlation list | Name `anti_correlation_k` in §6 |
| 9 | Low | run.py:224-240, 802-803 | Cannot tie an archive folder to its ledger rows | Add archive path to the ledger and run record |
| 10 | Low | BRIEF.md:255; run.py:846 | Shell `>` runs the job in the foreground; results/ must exist before the redirect | Give a Start-Process launcher |

Not checked: any actual run, exit codes, Windows msvcrt lock behaviour, the seed card, any result file, and whether the interpreter path exists.
