# CB1 goalposts review (read-only, pass 2 lens)

**Verdict.** One change was made because a check failed and moved a pinned control parameter without the owner: control 1 moved from k = 1 to k = b − 8 = 16. The diagnosis of the k = 1 failure is measured and holds. The choice of k = 16 is not: it was picked from validation control outcomes, its evidence ran under settings the final control does not use, and the brief still says the shuffled learners "centre" on 50 %.

**Strongest case against the director.** The halt (`pre_fix_1/controls_b24.halted-1.json`, shuffle k = 1: A2 z = 38.8, C2 z = 65.6, C1 z = 69.7) was a failed control. The brief's own rule (§4) says a halt means "look, not leak". The director then ran probes that scored shuffles on the validation split (`probe_shuffle_null2.py`: `yva`, K = B − 8), tried one replacement k, and moved the control to the k where it passed. Brief §4 says "Fixed settings, no selection on validation for controls"; that is not true for k. The owner's go-ahead covered the plan as shown in v3, and the compassion-loop rule forbids changing a default to make a check pass without the owner's word.

**Concessions.** The mechanism is measured, not invented: `shuffle_mechanism_b24.json` shows share above 50 % going from 1.0 to 0.0 when the train base rate moves below 1/2. k = 1 labels are one band in x, so a shuffled x-only learner is not a true null there. The k = 1 halt was a defect of the control, not evidence of a leak. Moving the control is defensible; choosing its replacement without asking is not. The thread change, the gate-4 move, the self-tests, the near-boundary scan and A1 = b bits each tighten or match the brief, and each traces to a file. Alpha (1e-4 to 9.05e-5) changes power by under 1 %.

## Findings

- **F1, control 1 k (High).** `harness/run.py:345` uses `b - 8`; comments at `run.py:338-344` cite three JSONs. Evidence and final run differ: `probe_shuffle_null2.py` sets `torch.set_num_threads(4)`, uses `cm.Lookup(22, SEED)` and validation labels; the final run uses 1 thread (`run.py:311`) and `A1_bits` 24 (`controls_b24_s20261128.json` `settings`). Only k = 16 was probed; no sweep.
- **F2, "centre" overstated (Medium).** `shuffle_null2_b24.json` A2: mean 0.50232, share above half 0.82, `max_abs_z` 3.08 (one shuffle outside the 3-SE band in 50). Mean sits about 5.8 SE above 0.5 using se_val / sqrt(50); rough, since shuffles share validation labels. B_mlp, C2 and C1 have 4 shuffles each (`"shuffles": 4`). Brief §4 and §6 still say "centre".
- **F3, power of the moved control unmeasured (Medium).** Planted self-tests (`run.py:368-375`) cover only k = b + 20. No planted leak runs at k = 16. Brief §4's "one shuffle catches it about 3 times in 4" comes from CA5 at an unstated k.
- **F4, threads 4 to 1 (Medium).** Made because `determinism_probe.log` showed 0.0298 difference at 4 threads (a check failed). Within one process it is fixed. Across processes, `cross_process_probe.log` shows different hashes and accuracies at the same settings (0.502930 vs 0.500885), with `set_num_threads(1)` in `probe_cross_process.py`. Brief §5a discloses this; `run.py:311` and `:395` still say "bit-reproducible".
- **F5, "cause now measured" (Medium-Low).** `probe_shuffle_mechanism.py` drops 674 label-1 rows, which changes the data as well as the base rate, for one k and one seed. That supports a mechanism; it does not establish "the cause".
- **F6, disclosure split (Medium).** Brief "Changed after the go-ahead" notes cover only k and threads. Gate 4 (test to validation), N/alpha, A1 bits, self-tests and the near-boundary scan appear only in `disposition.md`'s code-council table. Brief §4 gate 4 and §6 (N = 221) carry no change marks.
- **F7, baseline not in record (Medium).** The task says `disposition.md` reproduces v3 text before the changes. It does not; it holds a change table only. No BRIEF.v1 or v3 copy is in `council\`. `prepare` deletes derived config files (`run.py:245`), so pre-fix N and alpha cannot be recovered from `pre_fix_1\`. Whether 221 was in the owner's v3 is unverifiable here.
- **F8, timestamps (Low).** Disposition gives the halt at ~09:55 SAST; `controls_b24.halted-1.json` `finished_utc` is 07:33:35Z = 09:33 SAST. Thread probe "~10:10" vs file 07:54Z (09:54 SAST).
- **F9, undisclosed passing runs (Low).** `pre_fix_1\controls_b24.pass-4threads.json` and `controls_b24.json` both passed at k = 16 with 4 threads, before the code fixes. The brief mentions only the halted run.

| # | severity | change | made because a check failed? | weaker/equal/stronger | disclosed? | finding |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| 1 | High | control 1 k: 1 to b − 8 (16) | Yes (halted-1, z 38.8 / 65.6 / 69.7) | weaker (unmeasured power at k = 16) | brief §4 and disposition: yes, "not pre-registered"; owner not asked | F1, F3 |
| 2 | High | evidence for k = 16 at 4 threads, A1 22 bits, validation-scored | basis for #1 | not a check; settings differ from final | no | F1 |
| 3 | Medium | shuffle "centre" claim at k = 16 | n/a | n/a | partly | F2 |
| 4 | Medium | no in-run self-test for the moved shuffle control | no | weaker | no | F3 |
| 5 | Medium | threads 4 to 1 | Yes (0.0298 difference) | stronger within process; not across | §5a yes; code comment no | F4 |
| 6 | Medium | mechanism "measured" | n/a | n/a | yes | F5 |
| 7 | Medium | change notes incomplete in brief | no | n/a | disposition only | F6 |
| 8 | Medium | pre-fix v3 baseline and N unrecoverable | no | unknown | no | F7 |
| 9 | Medium | N 221, alpha 9.05e-5 | no (code council) | equal (under 1 %) | disposition only | F6, F7 |
| 10 | Low | gate 4 test to validation (`run.py:288-292`) | no (passed both) | stronger | disposition only | F6 |
| 11 | Low | A1 bits 22 to b (`run.py:333`) | no (CA3#1) | stronger or equal | disposition only | F6 |
| 12 | Low | near-boundary scan, `rec_near > 0` (`run.py:240`) | no | stronger | yes | none |
| 13 | Low | two passing 4-thread control runs before fixes | no | n/a | no | F9 |
| 14 | Low | disposition timestamps | n/a | n/a | no | F8 |

**Owner decision still open.** Whether control 1 should sit at k = 16 (or elsewhere) is the owner's call. Only the owner can rule on it.

**Not checked.** I did not run `run.py` or any probe, and did not recompute the 5.8 SE or the N = 221 count beyond reading `run.py:409-410`. I did not read `chaos_models.py`, `chaos_data.py` or `chaos_stats.py` (coin rule, clustering, Lookup). I did not read the CA1-CA5 or B-series council files, so disposition counts and CA5's "3 in 4" are unverified. I did not check the 1-in-50 false-halt rate beyond `max_abs_z`. No git or network was used.
