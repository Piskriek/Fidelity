# Council disposition record — chaos-horizon brief

Every finding from the brief councils, what was checked, and where it landed. Times SAST (UTC+2), 2026-11-28.
"Kept" means the finding survived a check against the cited `file:line`, a log, or a fresh probe (skill P11).

## Pass 1 — Lens Set A on brief v1 (5 readers, haiku, ~08:47–09:00)

Raw 47 findings · kept 44 · refuted 2 · confirmation only 1 · **distinct kept High/Medium after merging duplicates: 14**

| Issue (merged) | From | Check done | Disposition → brief v2 |
| :--- | :--- | :--- | :--- |
| Ceiling "≈ b − 2" wrong; point oracle is not the ceiling | A1#1, A2#3, A4#1 | Own Monte Carlo (`gate0\bayes_ceiling.log`) and A4's exact sum agree | Kept High. §3 Bayes table; point oracle demoted to diagnostic |
| Sampling as written trips its own no-shared-input rule; b = 16 cannot meet sizes | A2#1, A2#2 | A2 probe re-read (`scratch-A2\probe_flow.py`); brief v1:77 already forbade shared x̂, so not a silent leak | Kept, A2#1 downgraded High→Medium. §4 split by input cell |
| One-sided test misses below-chance signal | A2#4 | Point oracle 46 % at k = b + 2 (`bayes_ceiling.log`) | Kept. §6 two-sided |
| Compute fairness; C1 supervision unstated | A2#5, A2#6 | — | Kept. §5 table column + compute line |
| Validation must choose all settings; test read once | A2#7, A2#10 | — | Kept. §5 |
| Lookup prediction wrong | A4#4 | A4 probe; contaminated by shared cells (B2#19) | Kept. §5, labelled |
| Base rate depends on sampling law | A4#2, A1#9 | A4: 70.7 % at k = 1 with uniform x | Kept. §3, §4 gate 2 |
| Two thresholds unexplained; "near 2 %" | A1#6, A3#3, A3#4, A4#5 | Arithmetic re-done | Kept. §4, §6 |
| Overclaim wording ("confirms", "cannot drift", G10 scope, single-build JSON claim) | A1#2,#3,#4,#7, A3#1 | Source lines re-read | Kept. §1, §2, §3 reworded |
| Probe outputs not saved | A1#5,#8,#14 | — | Kept. `gate0\*.py` + `.log` |
| Background run outlives turn; no PID record; no D: check | A5#1, A5#8 | — | Kept. §7 process control (owner yes asked in the go-ahead) |
| No harness review before the long run | A5#3 | — | Kept. §7 order step 3 |
| Bare `python` and relative paths | A5#7 | brief v1:33 | Kept. §1 G11 |
| No plain overview; codes unexplained | A5#9 | — | Kept. "In plain words" + glossary |
| Fetching the owner's own GitHub `main` needs separate download approval | A5#2 (also B2#3) | Owner's brief asked to inspect these exact files; owner's own repository | **Refuted** (kept as a note in §7) |
| A second go/no-go before the main run is required | A5#4 | One go-ahead covers the plan; gates halt on failure | **Refuted** as a requirement; B2#4 re-raises it, handled in the go-ahead wording |
| Rounding near 0 and 1 | A4#6 | — | Confirmation, no defect |
| Low items (ties, k-cap, learner-visible arrays, no refit, oracle gate, stdlib qualifier, null wording, branch names, voice count, "50 %" per split) | A1#9–15, A2#8–11, A3#2,#5,#6, A4#1 | — | Kept, folded into v2 |

## Pass 2 — Lens Set B on brief v2 (4 readers, haiku, from ~09:10)

| Reader | Raw | Kept | Refuted / downgraded | Disposition → brief v3 |
| :--- | ---: | ---: | :--- | :--- |
| B1 owner words | 12 | 8 | #3 refuted ("Cipher Reader" is in the owner's pasted title); #4 refuted (the limit is the safety check, not the owner's words); #2 and #9 downgraded (not using D: follows the owner's D: rule; now answered in one sentence) | §0 old-beliefs list, frontier line, D: answer, written go-ahead question |
| B2 skill compliance | 19 | 17 | #3 refuted (as A5#2); #4 handled in go-ahead wording | Exact Bayes table (`gate0\bayes_exact.log`), test-count rule, one split ratio, G16 typo, saved/unsaved column, vendor copy, why= lines, convergence rule |
| B3 implementer mirror | 24 | 24 | severities kept as given for anything that changes a measured number | New §5a "Harness settings" pins every choice |
| B4 break probe of v2 | 10 | 10 | #1 downgraded High→Medium (a consistent one-step shift is caught by gate 1, not gate 4; v3 makes gate 1 test the harness's own label code) | Sampling range pinned; ties bounded (2^(k−299)); cell-clustered SE for b = 16; memoriser coin fallback; anti-correlation rule; cliff b + 5 ± 1 |

Pass 2 totals: raw 65 · kept 59 · refuted 3 · downgraded 3. Brief v3 written 2026-11-28 about 09:15 SAST (UTC+2).

Convergence (skill §1.4): pass 1 and pass 2 both had kept High/Medium findings, so the brief has **not** converged.
The next pass runs on the harness code itself (brief §7 step 3), where these settings become executable and testable.

## After the go-ahead — runs that changed the plan (2026-11-28, SAST (UTC+2))

Times below are the result files' modification times (corrected after council CB1 F8; the first version of this table
gave estimates). A stray empty header row left from that first version was removed for council CI3 #1.

| When (SAST) | What happened | Evidence | Change |
| :--- | :--- | :--- | :--- |
| 09:31 | First gates passed | `results\pre_fix_1\gates_b24.json` | — |
| 09:33 | First controls run **halted**: shuffle control at k = 1 gave logistic 61.0 %, C2 68.6 %, C1 69.7 % | `results\pre_fix_1\controls_b24.halted-1.json` | Diagnosed before any change |
| 09:42 | 200 logistic shuffles all above 50 %; my first guess ("centred, both signs") was **wrong** | `results\shuffle_null_b24.json` | — |
| 09:47 | Train base rate at k = 1 is 50.105 %; at k = 16 shuffled learners centre | `results\shuffle_null2_b24.json` | Control 1 moved to k = b − 8 (not pre-registered; disclosed) |
| 09:51 | Controls passed at k = 16 (4 threads) | `results\pre_fix_1\controls_b24.pass-4threads.json` | — |
| 09:54 | 4 threads: identical trainings differ by 0.030; 1 thread: identical within a process | `results\determinism_probe.log` | 1 thread |
| 09:57 | Controls passed at k = 16 (1 thread) | `results\pre_fix_1\controls_b24.json` | — |
| 10:03 | Mechanism test: base rate pushed to 49.847 % flips logistic to 0 of 200 above 50 % | `results\shuffle_mechanism_b24.json` | Cause measured, for one k, one seed, with 674 rows dropped |
| 10:17 | Across processes, results still differ at noise level (no switch fixes it) | `results\cross_process_probe.log` | Documented, not fixed |
| 10:25 | Sweep of the shuffle control over k = 1..20 | `results\shuffle_sweep_b24.json` | k set put to the owner (CB1) |

## Code council pass 1 — Lens Set A on the harness (5 readers, haiku, ~10:15–10:35)

Raw 67 findings (CA1 15, CA2 9, CA3 21, CA4 15, CA5 7; CA5 also had 4 rows marked "Pass", which are confirmations and
are not counted — wording clarified for council CH2 #9, see `reports\CA5.md` rows 8–11) · kept about 64 · no leak
found by any reader.
CA5's planted-leak runs show the controls work: gate 1 catches a shifted label (22,499 / 45,000 mismatches) and an
inverted one; "beyond" catches a label-carrying leak every time; exact p-values match brute force on 495 cases.

| Issue (merged) | From | Disposition (code + brief) |
| :--- | :--- | :--- |
| Resume duplicates CSV rows; missing C2 checkpoint silently cold-starts | CA2#1–2, CA4#1, #14 | Rows of an unfinished rung dropped on resume; missing checkpoint halts |
| N omitted Bayes rows and miscounted controls (15 vs 11) | CA2#3, CA3#5–6, CA1#5 | N = 6 × (b + 11) + 11 = 221; alpha 9.05e-5; line ± 0.766 % (computed) |
| A1 capped at 22 bits vs brief 4..b | CA3#1 | Sparse lookup, m = 4..b |
| Compute columns understated candidate sweeps | CA1#4, CA2#8, CA3#8 | steps_rung / steps_cum count every fit; chosen-model steps in settings |
| Gates read test labels while the brief said none | CA1#1, CA2#6, CA3#2 | Gate 4 moved to validation; text: no learner fitted or scored on test before the ladder |
| run record: crash left "running", stale halt fields, no flags, per-file start time | CA4#2–3, #10, CA1#14 | run_b24_s<seed>.json per process, flags, "crashed" status, fields cleared |
| No single-instance lock; files keyed by b only; non-atomic writes; stale gates after new data | CA4#4–5, #7–8, #13 | Lock with live-pid check; seed in every name; atomic writes with retry; prepare clears derived files |
| No time budget | CA4#6 | `--max-minutes` pause, resumable |
| Gate 1b never exercised the mpmath branch | CA1#9 | 400,000-draw near-boundary scan: 1,403 cases, 10 recomputed, 0 mismatches |
| Provenance claim ("asserts on every array") too strong | CA1#8, CA2#7 | Now "by construction", plus an x̂ == m / 2^b assertion on every x̂ |
| Bayes "valid to k = 44" untested; no sparse-lookup test | CA1#11 | Two new unit tests (22 of 22 pass) |
| Shuffle control power and false-halt rate | CA1#3, CA5#1, #4 | Planted-leak self-tests in every run (z = +176, +7.8 caught); "beyond" named primary; 1-in-50 false-halt evidence quoted |
| Control k changed after a halt, not pre-registered | CA5#5 | Disclosed in brief §4 with the mechanism test |
| Wording: docstrings, "4 threads", file names, 69.8 → 69.7, config.json, cliff − Bayes cliff | CA1#10, #12–13, #15, CA3#9–11, CA4#11 | Fixed |
| split_cache unbounded | CA4#9 | int8 array of 2^b + 1 (16.8 MB) |
| No action: split copies ≤ 1 % pass controls (gate 3 covers exact copies); learner fitted on val scored on test is out of control scope | CA5#3, #7 | Stated in brief §4 |

## Code council pass 2 — Lens Set B on the fixed harness (4 readers, haiku, ~10:35–10:50)

| Reader | Raw | Kept | Disposition |
| :--- | ---: | ---: | :--- |
| CB1 goalposts | 14 | 13 | **Control-1 k chosen after a failed check without the owner** (High): put to the owner (brief §10), sweep evidence gathered, deviations recorded in every controls file, per-k planted checks added. "Centre" wording and incomplete change notes fixed (brief §11). Timestamps corrected. "Bit-reproducible" comments corrected. |
| CB2 skill compliance | 10 | 10 | No High. Deviations field; stats/lookup guards; edge-case unit tests (k = 62, end cells, one class); gate 2 max \|z\| per split; gate 4b; test runs logged |
| CB3 operator view | 16 | 16 | **Prefix glob could delete another seed's files** and **`--phase all` reset a paused ladder** (both High): exact-name matching, `--fresh` guard, `all` skips passed phases. Docs for pause timing, killed processes, Bayes tag |
| CB4 live runtime | 6 | 6 | All six live tests passed. Prepare deleting progress (High, same as CB3); missing CSV on resume now halts; empty-lock grace period; **unseeded model init** fixed; confirming-row wording |

Correction (appended 2026-11-28, council CI3 #2): CB3's own file (`CB3-operator.md`) has three High rows, not two. The
third, "the council gate is not enforced by code or command", had no disposition here. It is answered in brief §7:
the gate is kept by the lead session, because the code cannot see council results (written for council CH1 #2).

After the fixes: 26 of 26 unit tests pass; prepare (gates 1–4b) and controls (11 checks, 3 planted leaks caught) pass.
One live crash happened during the rerun (a numpy boolean in a printout): status "crashed" was recorded and the lock
released, as designed; root cause fixed in `chaos_stats.se_half`.

## Code council pass 3 — Lens Set A on the pass-2 code (5 readers, haiku, ~10:40–10:55)

No reader found a leak. CC5 ran the new code live: exact-seed file matching, the `--fresh` guard, `--phase all` skip and
resume, crash-and-resume without duplicates, four shuffle k (26 checks, one planted check per k), all guards, 26 tests.

| Reader | Raw | Kept | Main kept findings → fix |
| :--- | ---: | ---: | :--- |
| CC1 claims | 15 | 15 | **"Cause measured" covered logistic only, and the row-dropping test also changed x** (High) → second mechanism test with x untouched (`shuffle_mechanism2_b24.json`: 200/200 above at 50.10 %, 0/200 at 49.69 %); C1/C2 cause stated separately. **"99.6 % catch" with four k was wrong** (a label-k leak is caught only at k) → withdrawn. b = 16 vs 24 "within 0.01" → 0.12 point. Live-test, timing, false-halt and power wording scoped. Unit tests rerun after the last edit |
| CC2 data flow | 8 | 8 | Alpha recomputed per invocation, controls rewritable under a ladder (Medium) → alpha fixed at ladder start; controls refuse without `--fresh`; clean halts for missing files |
| CC3 consistency | 17 | 17 | Gate 4b missing from the §4 list; N rule fixed at 221 (Medium) → general N rule; Lows: wording, config fields, C1-target check, torn-line resume |
| CC4 process | 11 | 11 | Stale-lock race, non-fsynced data/model files, no code/data provenance (Medium) → OS file lock (`msvcrt.locking`), fsync, SHA-256 of code and data in every record |
| CC5 break | 4 | 4 | `--shuffle-k-offsets -16,...` rejected by argparse; alpha drift measured live (Medium) → `--shuffle-k 8,12,16,20`; alpha fixed; `.tmp` cleanup; NaN guards |

After the fixes: 29 of 29 unit tests pass (new: OS lock, exact file matching, NaN AUC); prepare and controls pass with
code hash `b0a3dffd…` and data hash `3f66b86d…` recorded; control values identical to the previous separate-process
run. Brief rewritten as v3.1.

## Code council pass 4 — Lens Set B on the pass-3 code (4 readers, haiku, ~11:00–11:10)

CD4 ran live: two real processes and the OS lock (second refused, exit 3; after `Stop-Process` a third got the lock in
0.5 s), alpha frozen across a pause, forged controls record halted, code-hash halt, torn CSV line dropped. CD2
recomputed the code and data hashes, gate 2's |z| values and both binomial lines: all match.

| Reader | Raw | Kept | Refuted / downgraded | Main kept findings → fix |
| :--- | ---: | ---: | :--- | :--- |
| CD1 goalposts, owner words | 9 | 8 | #8 refuted: 49.847 % and 674 rows **are** in `shuffle_mechanism_b24.json` (grep) | **Default k = 16 acted on an open owner decision** (High) → no default; controls refuse without `--shuffle-k`. Unfavourable k = 16 figures reported; §11 coverage stated; owner reply paired with its question; "confirms" → "consistent with"; k range 1..b+10 |
| CD2 skill | 13 | 13 | — | Controls ignored the gates' code hash; hash taken at record time; bad k deleted a record first; determinism script only in scratch → hash at process start and re-checked; controls check gates; validation first; script copied in; `commands.log` placeholder time corrected by an appended line |
| CD3 operator | 13 | 13 | — | **`--fresh` deleted a finished result with no archive** (High) → archive folders, nothing deleted. Next-step and no-goalpost text in every halt; Ctrl-C "stopped"; exit 4 for paused; resume reuses the stored k set; log after lock; absolute command with console log; per-k shuffle seeds |
| CD4 live | 5 | 5 | — | **Bad `--shuffle-k` with `--fresh` deleted a paused ladder before the range check** (High, measured) → parse and validate before anything is touched; archive instead of delete; malformed k halts cleanly |

Owner intuition #08 (append-only "Landauer log", "license to falsify") adopted in the same pass: `results_ledger.jsonl`
(11 history rows backfilled and marked, then one row per event), and a written-in-advance KEEP / PRUNE / INCONCLUSIVE
rule for C1 and C2 against B.

After the fixes: 31 of 31 unit tests pass (new: k parsing, archive); prepare passes with the new code hash; the old gates
and controls are in `results\archive_20261128T091030Z_prepare\`; `--phase controls` without a k set refuses with
exit 2 and changes nothing.

Not yet converged: pass 5 (Lens Set A) reads the fixed code next. The controls and the ladder wait for the owner's k set.

Correction (appended 2026-11-28, council CE3 #11): the pass-2 row above says an "empty-lock grace period" was added. It
was, in pass 2, and was then replaced in pass 3 by the OS file lock, which needs no grace period.

## Code council pass 5 — Lens Set A on the pass-4 code (5 readers, haiku, ~11:15–11:25)

No leak; CE2 confirmed a ladder cannot pair with gates, controls or data of another run. CE5 ran a full copy of the
harness live (bad k refused with nothing changed; pause exit 4; k-set reuse on resume; `--fresh` archived 17 files
byte-identical; code edit during a pause caught; Ctrl-C "stopped" with the lock released; ledger rows unchanged).

| Reader | Raw | Kept | Main kept findings → fix |
| :--- | ---: | ---: | :--- |
| CE1 claims | 11 | 11 | **Ledger completeness overclaimed** (High): two passing runs (08:09Z, 08:35Z) had been deleted by pre-archive code and a third (08:50Z) had no row → 8 rows added afterwards (`backfill_ledger2.py`), deletions disclosed in brief §7. **Determinism probe used unseeded weights** (Medium) → seeded probe 2: 4 threads and 1 thread both exact, cross-process identical; the thread explanation was wrong and is corrected. Wording: k = 16 majority as inference; B listed with C1/C2 |
| CE2 data flow | 9 | 9 | Data file overwritten, not archived (Medium, also CE3, CE4, CE5) → archived; k-set reuse checks the data hash; censored direction field |
| CE3 consistency | 14 | 14 | Archive not tied to `--fresh` (wording), data file, NaN crash vs halt (Medium) → wording, archive, halt; Lows: exit-code docs, `--phase ladder --fresh` refused, k check before lock |
| CE4 process | 10 | 10 | Data file (Medium); archive name collisions, glob escape, inner BaseException, backfill guard (Low) → all fixed |
| CE5 live | 6 | 6 | Data file; misleading resume message after a code edit (Medium) → specific message; pause and stop ledger rows; run-record copy in archives |

After the fixes: 31 of 31 unit tests pass; prepare passes; the old data file is in
`results\archive_20261128T092651148895Z_prepare_p16676\`. The owner chose the k set 8, 12, 16, 20 during this pass.

Not yet converged: pass 6 (Lens Set B) reads the fixed code next.

## Code council pass 6 — Lens Set B on the pass-5 code (4 readers, haiku, ~11:30–11:45)

No High. CF4 ran the whole flow live on a copy (four-k controls 26 checks; pause exit 4; resume; data archived
byte-identical; 3,000 archives, no collision; NaN halt; refusals change nothing; Ctrl-C "stopped"; lock exit 3).
CF2 recomputed the code and data hashes, every gate number and N = 236.

| Reader | Raw | Kept | Refuted / downgraded | Main kept findings → fix |
| :--- | ---: | ---: | :--- | :--- |
| CF1 goalposts | 10 | 8 | #2 refuted (the `owner_decision` ledger row exists, appended 09:29:06Z); #4 partly (probe 1's pattern is exactly what unseeded weights produce; now labelled inference supported by probe 2) | Full owner quote with cuts and its question; exposure (~7 %, inference) and unswept learners stated; §11 crash row; k-set change needs `--fresh`; k-set reuse logged; stale comments; probe-2 ledger row |
| CF2 skill | 11 | 10 | #3 downgraded (the 09:10:42Z log line is the pass-4 code; note appended) | z figures labelled as archived pass-3 evidence; **end-to-end unit tests** (pause/resume, NaN halt, refusals, verdicts); exposure stated; dropped rows and orphan seeds archived; console logs timestamped; phase plan read under the lock; `next_step` cleared |
| CF3 operator | 10 | 10 | — | Code-change halt names the next step; PowerShell launch commands, controls first; killed-run check; specific messages after a part-way controls run; Bayes censored string; `anti_correlation_k` named; archive pointers in the ledger |
| CF4 live | 3 | 3 | — | **`peak_mb` always 0** (Windows handle truncated) → typed call, NaN on failure, unit test; missing-data message; steps recorded from the constant (noted) |

After the fixes: 36 of 36 unit tests pass (new: verdict rule, end-to-end pause/resume/finish, NaN halt, refusals change
nothing, peak memory); prepare passes. Not yet converged: pass 7 (Lens Set A) next.

## Code council pass 7 — Lens Set A on the pass-6 code (5 readers, haiku, ~11:39–11:55 SAST (UTC+2))

Code reviewed: hash de06a8a3… (ledger row 09:39:29Z). No leak: CG2 recomputed that the code and data hashes match the
gates record and traced every learner input (x_hat only; test labels used only for scoring; selection on validation
only). CG5 ran a copy live with the owner's k set: full flow, a crash mid-rung and a resume (0 duplicate rows, cliffs
identical to an uninterrupted run), orphan C1 seed archived, k-set guard, missing-data message.

Severity rule given to every reader: High = could change a measured number, break a stated guarantee, or let a leak or
unapproved change through; Medium = could plausibly lead to a wrong result or an operator action that loses or mixes
results; Low = wording or hardening.

| Reader | Raw | Kept H/M | Refuted / downgraded | Main kept findings → fix |
| :--- | ---: | ---: | :--- | :--- |
| CG1 claims | 12 | 4 | — | **Rung-0 resume erased partial rows and redone-rung checkpoints were overwritten** (High, also CG2) → archive before truncate or overwrite (`save_checkpoint`), crash-in-rung-0 test. Two archives without ledger rows (Medium, also CG3) → `backfill_ledger3.py`, 2 marked rows. Header said the owner "chose" the k set (Medium) → header now says a drafted reply, read as the owner's choice `[reading]`. Repeatability claim covered one trainer (Medium) → seeded probe 3: C1 float64 and A2 L-BFGS, 0 difference at 4 and 1 threads, identical across processes. Lows: "0 of 200", SD 8.9 points, "12 run-control tests of 39", significance line recomputed (504 above half at 8.47e-5), unmeasured costs marked |
| CG2 data flow | 5 | 1 | #2 downgraded to Low (the redo is recomputed identically, CG5 measured it; the brief now says a redone rung reads test a second time, first attempt archived) | Rung-0 erase (High, same as CG1 #1). Lows: finished-but-unrecorded run no longer runs an extra rung (`already_done`); code hash taken before the harness imports |
| CG3 consistency | 12 | 4 | #1 kept at Medium, not High (a record-keeping gap, no number or result affected) | Archive ledger rows (with CG1 #2); wrong "did not pass" message when a passing controls record exists → its own message; k-set guard, `--phase all` skip/reuse and code-change refusal had no unit test → added; code hash per pass now recorded here. Lows: seed streams, archive cases, evidence list, hard-coded k set removed from a message |
| CG4 process | 13 | 0 | All six of its Mediums downgraded: none can change a number, break a guarantee or lose results (record-vs-ledger crash window, stale run-record fields, `Start-Process` without `-PassThru`, PID reuse, partial archive on a failed move, lifetime peak memory) | Cheap fixes made anyway: controls clears stale `cliffs`/`next_k`, launch uses `-PassThru`, liveness checked through the lock, ledger claim reworded, `peak_mb` documented as process peak |
| CG5 live | 5 | 0 | #1 downgraded to Low: a plain prepare archiving the controls record is intended (new gates make old controls invalid; nothing is lost); the docstring was stale | Docstring rewritten; `--phase controls` with the data file missing now halts cleanly instead of a traceback; "is missing" message; process-peak memory documented |

Raw 47, kept at High/Medium 9 (CG1 #1 and CG2 #1 are the same defect, so 8 distinct). Not clean, so the convergence count
restarts.

After the fixes: 39 of 39 unit tests pass (`harness\unit_tests.log`, 09:55Z); prepare passes (gate 4b 50.10 %, z 0.36);
code hash 2c8da2f5105697db… (ledger rows 09:54:47Z and 09:55:02Z). Writing this record showed the `peak_mb` note
was not yet in the code or the brief; a docstring and one brief sentence were added, tests 39 of 39 and prepare passed
again, code hash now 8520831d6ada6564…. No leftover processes.

Not yet converged: pass 8 (Lens Set B) reads code 8520831d… next.

## Code council pass 8 — Lens Set B on the pass-7 code (4 readers, haiku, ~12:05–12:20 SAST (UTC+2))

Code reviewed: hash 8520831d6ada6564…. Same severity rule as pass 7. CH1 had the owner's words only from
`owner_words_pass8.md` (extracted verbatim by the lead; the first version lacked the end-of-turn question boxes, which
caused CH1 #5). CH4 ran a copy live with fakes in `scratch-CH4\` (hard kill and resume identical to an uninterrupted
run; two runs at once refused with exit 3; code edit during a pause and during a run refused). All reports are in
`reports\CH1.md` … `reports\CH3.md` and `CH4-live.md` (a copy is `reports\CH4.md`; wording corrected for council CK3 #4).

| Reader | Raw | Kept H/M | Refuted / downgraded | Main kept findings → fix |
| :--- | ---: | ---: | :--- | :--- |
| CH1 owner words | 9 | 2 | #5 refuted: both paired questions were asked word for word in the end-of-turn question box (07:19:44Z, transcript line 1429; 09:12:52Z, line 3136); the extract given to CH1 lacked the boxes, now added. #2 downgraded: the code cannot see council results; §7 now says the lead keeps that gate. #3 downgraded: both corrections were sent to the owner (09:22:55Z, 09:41:06Z). #4 downgraded: `GATE0.md:138` files it as owner intuition #08 from Gemini; the brief now says so | **§7 order put the controls before the councils** (Medium) → the owner's order. **Halt text "a halt means look, not leak"** leans toward false alarm (Medium) → neutral in code and brief. Lows: ledger correction row (09:22:42Z, cut marker) and commands.log correction line via `backfill_ledger4.py`; D: rule cited to `CLAUDE.md` |
| CH2 skill | 11 | 1 | — | **Reports of passes 3–7 were not on disk** (Medium, P9) → 44 reports recovered word for word into `reports\` (the 9 brief readers and 35 code readers of passes 1–8 up to CH3; 41 of them are from before pass 8; wording corrected for council CK3 #3). Lows: float64 ceiling not called "exact"; B4's alpha and its 0.6 %; "largest of 50" at z 3.08; CA5 and G15 figures marked as reported, output not saved; AUC with one class halts; code hash in the unit-test log; pass-1 wording; KEEP-margin noise stated (rule unchanged); ID key |
| CH3 operator | 14 | 0 | F1, F5, F6, F7, F9 downgraded: none can lose or mix results (a stale controls file cannot pair with a ladder, which checks the code and data hashes; a killed run resumes; hand edits of metrics are outside what the run promises) | Fixed anyway: exit code first, a console pass line, quoted k list, timeout note, how to stop a run, a `killed` ledger row, a late finish recorded, restore-the-file next step, `--help` text, `--b` refused before the lock, a clean-finish checklist |
| CH4 live | 8 | 2 | #3 and #4 downgraded to Low (measured: nothing rewritten or lost), fixed anyway | **A hand edit of alpha in the ladder state was accepted** (High) and **a hand edit of the k set in the controls record reached the ladder** (High) → the controls record is sealed by its SHA-256 in the PASS ledger row; the frozen block (alpha, N, k set, controls/code/data hashes) is recomputed from the sealed record at every start and compared with the ladder state and config; unit tests for both. Lows: torn records halt with exit 2; ladder files without their state halt; killed row; code-change message; harness modules imported at start with a hash re-check; b/seed checks |

Raw 42, kept at High/Medium 5. Not clean, so the count of clean passes stays at 0.

After the fixes: 43 of 43 unit tests pass (`harness\unit_tests.log`, its first line now carries the code hash);
prepare passes (gate 4b 50.10 %, z 0.36); code hash now 1bd6693cb21147da…. The diff from the pass-8 code is in
`pass9_diff.txt` for a fresh diff reader. A `__pycache__` folder made by my own syntax check was moved to the
scratchpad (not part of any run). No leftover processes.

Not yet converged: pass 9 (Lens Set A, run as a workflow with refuters per finding) reads code 1bd6693c… next.

## Code council pass 9 — Lens Set A on the pass-8 code (6 readers + 24 refuters, haiku, workflow, ~12:40–13:10 SAST (UTC+2))

Code reviewed: hash 1bd6693cb21147da…. Run as workflow `wf_db0b6f4e-2cc` (30 agents, 0 errors). Six single-lens
readers (claims, data flow, consistency, process, live break, a fresh reader on `pass9_diff.txt`); every High/Medium
finding went to two refuters at once, one checking the code at file:line and one applying the severity rule. I then
checked every survivor and every split verdict at file:line myself. Reports: `CI1-claims.md` … `CI6-diff.md` (copies in
`reports\`). CI5 ran 40 attacks on copies with fakes (`scratch-CI5\w\`); the single-file edits of pass 8 were all caught.

| Reader | Raw | Kept H/M | Refuted / downgraded (by the refuters, then checked) | Kept → fix |
| :--- | ---: | ---: | :--- | :--- |
| CI1 claims | 5 | 0 | #1 (the sweep "at the final settings" has no code hash) to Low by the severity refuter; the code refuter confirmed the facts. Fixed anyway: the logistic sweep was rerun on the current code and gave the same shares at every k (`shuffle_sweep_b24_code021be9850fac.json`) | Lows: "logistic only" at k = 8 and 12; report copies in `reports\`; "nothing is deleted" scoped to result records; probe 1's 1-thread result explained at file:line |
| CI2 data flow | 10 | 2 | #3 (completed metrics rows not hashed) and #4 (config without state restarts) to Low by the severity refuter (bounded; outside the run's promises). #4 fixed anyway: the state is written before the config, and a config without a state halts | **An edited cliffs file was accepted by the late-finish step** (High by the code refuter, Medium by the severity refuter; kept at Medium) → the DONE row seals the cliffs file; a late file must match the ladder state and frozen settings. **A torn ledger line swallows the next row** (Medium, both refuters; reproduced in `scratch-CI2-v2`) → a new row starts on a new line; unreadable lines are counted in the seal halt |
| CI3 consistency | 4 | 0 | — | Lows: a stray table header here; CB3 had three Highs (correction appended); `reports\CB3.md` vs `CB3-operator.md` (brief now names the fuller files); "kill" → `killed`, and the other ledger event names listed |
| CI4 process | 11 | 2 | #3 (backfill scripts append without the lock) to Low: all four have run and refuse to run again; one claim in it was wrong (`backfill_ledger4.py` does fsync) | Torn ledger line (same defect as CI2 #2). **Probe scripts overwrote their evidence files** (Medium, both refuters) → every probe opens its output with "x" (never overwrite); the sweep writes a new file named by the code hash. Lows: command log inside the error handling; vanishing file pre-lock exits 2; `-I -B` enforced |
| CI5 live | 5 | 2 | #1 (edit the controls record **and** its ledger row together) to Low: the brief and the code state that scope ("an edit of both the record and the ledger together is not caught") | **The config's top-level alpha and n_tests were never compared** (code refuter Low, severity refuter High; kept at High because brief §6 promised "a hand edit … in any one file halts the run") → compared, with b, seed, k set and hashes. **A deleted cliffs file after a finished ladder was rebuilt with a second DONE row** (Medium, both) → halts; the finish never runs twice. Lows: wrong-shape JSON halts cleanly |
| CI6 diff | 7 | 1 | #1's severity refuter said Low, its code refuter Medium; it is the same defect as CI2 #2 and CI4 #1, which both refuters kept at Medium, so kept | Torn ledger line (merged). Lows: undefined-AUC halt wording; phase "plan" during the under-lock checks; tests for every new branch |

Raw 42; kept at High/Medium 7 rows (CI2 2, CI4 2, CI5 2, CI6 1; an earlier version said 8, corrected for council CJ2 #1),
**5 distinct** (1 High, 4 Medium). Not clean; clean passes in a row: 0.

After the fixes: 48 of 48 unit tests pass (21 run-control; 5 new tests: torn ledger line, unreadable run record,
broken controls record before the lock, a config edit and a foreign controls record (one test), edited and deleted
cliffs file — wording corrected for council CK3 #2); prepare passes;
code hash now 021be9850facba06…. The diff from the pass-9 code is in `pass10_diff.txt` (the probe scripts changed too,
outside the code hash). No leftover processes, no `__pycache__`.

Not yet converged: pass 10 (Lens Set B, workflow with refuters) reads code 021be985… next.

## Code council pass 10 — Lens Set B on the pass-9 code (5 readers + 14 refuters, haiku, workflow, ~13:15–13:40 SAST (UTC+2))

Code reviewed: hash 021be9850facba06…. Workflow `wf_17c8829f-754` (19 agents, 0 errors). Readers: owner words (CJ1),
skill (CJ2), operator (CJ3), live break on a copy (CJ4), fresh diff reader on `pass10_diff.txt` (CJ5). CJ4 returned
before its own attack script finished; the script kept running in `scratch-CJ4\` (it writes only there) and I let it
finish and read its measured output myself (`CJ4-live.md`, written by me from `scratch-CJ4\attack_summary.jsonl`).

| Reader | Raw | Kept H/M | Refuted / downgraded (by the refuters, then checked) | Kept → fix |
| :--- | ---: | ---: | :--- | :--- |
| CJ1 owner words | 8 | 0 | #1 (a cited owner message was not in the extract), #2 (the KEEP/PRUNE source and "license to falsify" not in the extract), #3 ("the owner's choice stands" with no reply recorded) all to Low by the severity refuter: no number, rule or decision rests on them. Fixed anyway: `owner_words_v2.md` holds all 20 owner messages (the stopped first brief cut after its opening request; lines naming a cipher target cut and marked); the source is package #08 at `owner_words_v2.md:548`, *"Explicit License to Falsify ("Zero-Ego Pruning")"*; §10 now says no reply is recorded | Lows: first-brief quote marked and sourced; "[…] most of what you need is on d:"; "I took that question as a yes"; the owner's three named fixes mapped in §11 (`[reading]`), with a new unit test for the data-hash part |
| CJ2 skill | 9 | 0 | — | Lows: pass-9 row count (7, not 8); diff header label; `seed.sealed.json` location; the "504 above half" wording; input-guard errors now halt; length checks in `auc` and `test_vs_chance`; gate 2 now also checks k = b + 20 (maxima unchanged; k = 44 within 0.73 SE) |
| CJ3 operator | 6 | 0 | #1 (the checklist asked for an exit code the log never prints), #2 (the missing-cliffs halt pointed to an archive copy that may not exist), #4 (repeating step 1 reruns the controls) to Low by the severity refuter | Fixed anyway: exit code read from `$p.ExitCode` / `$LASTEXITCODE`; the DONE row now holds the full cliffs record and every "put back from the archive" step says what to do when there is no copy; step 1 says a repeat reruns and archives. Lows: missing data file halts; the code hash re-checked before the cliffs record; `-I -B` checked before any import |
| CJ4 live | 1 + 75 attacks | 1 | — | Its 75 measured attacks on a copy (fakes; ended 11:45:55Z UTC; `CJ4-live.md`, `CJ4-attack_summary.jsonl`): every single-file edit of controls, state, config and cliffs halted, except **an edit of the ladder state after the finish was accepted** (A8, A9), the same defect as CJ5 #1. Coordinated forgeries (cliffs + state with the DONE row removed, A5) are inside the stated scope. Lows fixed: missing `all_pass` halts (D2, D4); unreadable ledger lines are reported (D8); whole config compared (B1); duplicate metrics rows and a moved resume point halt (B12, B16); an unreadable checkpoint halts (B14). Lock, torn line during a live run, live code edit, hard kill and resume, and an injected death during the finish and during an archive, all passed with nothing lost (the two "lost" files in its table, A3 and B15, were deleted by the attacks themselves) |
| CJ5 diff | 7 | 1 | — | **The late-finish path returned before the ladder state was compared with the frozen block** (code refuter Medium, severity refuter High because brief §7 said the file "agrees with the ladder state and the frozen settings"; kept at High) → the state and config are compared on every start, finished or not, before anything uses them. Lows: probe start-hash check; tests for the new branches; strict decoding when counting unreadable ledger lines; CJ5 #7 refuted (the unit-test log header time is UTC, the file times it compared were local, 13:06 SAST = 11:06Z) |

Raw 31 plus CJ4's attack list; kept at High/Medium 2 rows, **1 distinct** (High). Not clean; clean passes in a row: 0.

After the fixes: 55 of 55 unit tests pass (27 run-control; new: state edit after the finish, a start without `-B`
in a temporary copy, a missing record before the lock, a torn seal row, an input-guard failure, k-set reuse with a
changed data file, and record edits on a paused ladder); prepare passes (gate 2 maxima unchanged); code hash now
fbb253f8175c2911…; the diff from the pass-10 code is in `pass11_diff.txt`. No leftover processes, no `__pycache__`.

Not yet converged: pass 11 (Lens Set A, workflow with refuters) reads the fixed code next.

## Code council pass 11 — Lens Set A on the pass-10 code (6 readers + 15 refuters, haiku, workflow, ~13:50–14:25 SAST (UTC+2))

Code reviewed: hash fbb253f8175c2911…. Workflow `wf_c5b698d0-805` (22 agents; one refuter failed on its output
format, so CK5 #3 has only its code verdict; I checked it myself). Every finding and verdict is in
`pass11_workflow_result.json` (also `pass9_…` and `pass10_…`, written for council CK3 #5). Reports `CK1-claims.md` …
`CK6-diff.md`. CK5 ran its attacks in the foreground on a copy with fakes (`scratch-CK5\`) and left no process.

| Reader | Raw | Kept H/M | Refuted / downgraded (by the refuters, then checked) | Kept → fix |
| :--- | ---: | ---: | :--- | :--- |
| CK1 claims | 5 | 0 | — | Lows: test counts (now 59 / 31 run-control); "before any harness or numerical import"; citation `owner_words_v2.md:549`; archive pointer for the z = +176 / +7.8 run; "derived and checked" instead of "proven" |
| CK2 data flow | 5 | 1 | #2 (the version comparison halts a resume after a library update) split: code refuter Medium, severity refuter Low (a design choice, nothing lost; the brief now states it and why: results from two library versions are never mixed). Kept as behaviour, documented | **Checkpoints loaded with no fingerprint or width check** (Medium, both) → every checkpoint's SHA-256 is kept in the sealed state and checked on load, with the width. Lows: missing learner rows now caught by the metrics fingerprint; unsealed-controls wording |
| CK3 consistency | 9 | 0 | — | Lows: counts and three wording errors in this file (pass 8, pass 9) corrected; refuter verdicts now on disk; `next_step` texts for a prepare rerun say what it archives; the 504 / 502 figures pinned in a unit test |
| CK4 process | 9 | 3 | — | **Gates record not sealed** (Medium, both) → its SHA-256 in the gates PASS row, checked by the controls and `--phase all`. **The state's result fields (cliffs, counts) not checked** (High, both) → the sealed state save (below). **Metrics rows and checkpoints not hashed** (Medium, both) → same mechanism. Lows: a stored k set checked for shape before reuse; `PermissionError` while reading a record halts; harness folder searched last for modules; one run at a time stated |
| CK5 live | 4 | 3 | — | **A hand-edited cliff (C2 5 → 2) and Bayes cliff (→ 0) in a paused state were accepted and reported** (High, both; measured live) → every state save first writes a ledger `state` row with the SHA-256 of the exact bytes and of the completed rungs' metrics rows, then the file; a start requires the disk state to match the last row (or the one before, after a crash between row and file). **Metrics values editable** (refuters High / Medium; kept at Medium) → metrics fingerprint checked on resume. **Library versions not tied to the controls** (code refuter Medium; the severity refuter failed, checked by me: Medium) → the controls record holds them and the ladder requires them. Lows: statistics shape errors halt |
| CK6 diff | 9 | 0 | — | Lows: tests for the new branches (shape checks, missing `all_pass`, missing data file, broken ledger bytes, C2 checkpoint path); `cfg_expected` serialised like every record; test files closed (no ResourceWarning) |

Raw 41; kept at High/Medium 7 rows, **5 distinct** (1 High: the state's result fields; 4 Medium: metrics rows,
checkpoints, gates record, library versions). Not clean; clean passes in a row: 0.

After the fixes: 59 of 59 unit tests pass (31 run-control; new: edits of a cliff, a metrics value, a checkpoint
swapped, a moved resume point, a crash between a state row and its file, the gates seal, a missing `all_pass`, a
library-version change, broken ledger bytes, the statistics shape checks, the 504 / 502 figures); prepare passes and
its PASS row carries the gates seal; code hash now 95257243e36843bd…; the diff is in `pass12_diff.txt`. One test
artefact found on the way: with fake learners B and C2 write byte-identical checkpoints, so the swap test uses the
C1 seed's bytes. No leftover processes, no `__pycache__`.

Not yet converged: pass 12 (Lens Set B, workflow with refuters) reads code 95257243… next.

## Code council pass 12 — Lens Set B on the pass-11 code (5 readers + 16 refuters, haiku, workflow, ~14:45–15:20 SAST (UTC+2))

Code reviewed: hash 95257243e36843bd…. Workflow `wf_48aa9057-03b` (21 agents, 0 errors); every finding and verdict in
`pass12_workflow_result.json`. CL1 returned its report only as the structured result (no `CL1-owner-words.md`); the
others are `CL2-skill.md` … `CL5-diff.md` (copies in `reports\`). Checked after the pass: no file in the real
`results\` or `harness\` changed after my prepare at 12:38:54Z UTC (CL4's driver wrote only into its scratch copy).

| Reader | Raw | Kept H/M | Refuted / downgraded (by the refuters, then checked) | Kept → fix |
| :--- | ---: | ---: | :--- | :--- |
| CL1 owner words | 6 | 0 | #1 (ask the owner to confirm the k set now that the 0 % figures are known to be logistic-only and the clean-halt risk is about 7 %) to Low by the severity refuter: no number changes, the corrections were sent. Put to the owner before the pause; **answered 13:40:41Z UTC: the owner kept 8, 12, 16, 20 and accepted the ~7 % exposure** (ledger `owner_decision` / `CONFIRMED`, BRIEF §10) | Lows (for tomorrow): question order in §10 (08:39 ask, then the owner's 08:41 message, then the 08:55 ask, superseded by 09:12); KEEP margin and INCONCLUSIVE band are the lead's `[proposal]`, only PRUNE-on-tie-or-loss is in package #08; the skill update the owner approved ("Yes, update it") recorded in §11; go-ahead given on earlier "proven/exact" wording noted |
| CL2 skill | 6 | 0 | #1 refuted by both refuters: it compared a local file time (14:35:44 SAST = 12:35:44Z) with a UTC log time (12:37:38Z); the tests ran on the current files | Lows: "a hand edit of a checkpoint halts" holds only for checkpoints that are loaded (B's are recorded, not reloaded); `balanced_accuracy` scores an absent class instead of halting |
| CL3 operator | 10 | 0 | #1 (the controls-seal halt points to an archive copy that may not exist) to Low | Lows: no-copy fallback in that halt; halts without a next step; halt detail kept only in the run record; gates hold no versions; the crash-between-row-and-file note only on the console; `updated_utc` not refreshed during rung 0; the §7 launch line has no `--max-minutes`; "run this step once" vs "repeating is allowed"; version-halt next step |
| CL4 live | 3 | 1 | #2 (a one-save rollback of the state is accepted) to Low: a stated design choice (BRIEF §7), harmless (the rung is redone), but the note misdescribes an edit as a crash — word it neutrally | **The ladder never re-checks the gates seal** (High, both refuters; CL5 #1 found the same: code refuter High, severity refuter Low as an overclaim) → **pending, tomorrow:** the ladder compares the gates file with the `gates_sha256` the sealed controls record already holds, plus a test. Lows: B checkpoints checked only when loaded (state it) |
| CL5 diff | 8 | 0 (merged) | #1 merged with CL4 #1; #2, #3 (no test drives the statistics-input halt or the unusable-k-set refusal) to Low | Lows: tests for the `OSError` read branch, the checkpoint width check; brief line on "a row is written right after its record" now outdated for the state row; `gates_sha256` in the controls record is written but never read (the pending fix uses it) |

Raw 33; kept at High/Medium 1 distinct (High: the ladder does not re-check the gates seal). Not clean; clean passes
in a row: 0. **Paused here at the owner's request (2026-11-28 ~16:00 SAST); no code changed after this pass.** The
fix and the Lows above are the first work tomorrow, then pass 13 (Lens Set A).
