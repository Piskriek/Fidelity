# Code-truth refutation of CK5 #1 (pass 11)

Verdict: NOT REFUTED. The claim is true of the current code. Severity by the brief's rule: High (a hand edit changes a reported measured number, and BRIEF.md:353 says an edit of one record is visible).

## What the code does

- harness/run.py:748-758. On every start with a state file, the frozen check compares only `frozen` (n_tests, alpha, control_checks, shuffle_ks, controls_sha256, code_sha256, data_sha256) and four top-level fields (n_tests, alpha, control_checks, shuffle_ks). Fields `cliff`, `consecutive`, `first_quiet`, `anti`, `bayes_cliff`, `bayes_consecutive`, `bayes_first_quiet`, `next_k`, `c1`, `c2_width` are not compared with anything.
- harness/run.py:828-838. The resume path checks metrics rows against `next_k` and the Bayes row count only. It does not recompute cliffs from the metrics rows.
- harness/run.py:908 and 931. A learner with a non-null `cliff` in state is skipped, and `already_done` is read from state. A hand-set cliff therefore stops that learner from being re-measured.
- harness/run.py:920-926 and 1001. A non-null `bayes_cliff` in state is never recomputed.
- harness/run.py:1009-1010. The reported cliffs are read straight from state.
- harness/run.py:1027-1031. The cliffs file and the DONE ledger row are written from that state, so the ledger records the edited values too. Consequently the sha check at harness/run.py:1046 cannot catch the edit.
- harness/run.py:1053-1064 (finish_late, no DONE row branch). The state is compared with the cliffs file, but the state is the same edited state, so the two agree and the check passes.

## After finish

If the cliffs file and DONE row exist, a later state edit changes nothing that is reported, since finish_late (harness/run.py:1045-1050) checks only the cliffs file sha. The risk window is therefore mid-ladder, before the finish, which is the case the reader describes.

## Tests

harness/test_harness.py:352-361 and 561-571 cover edits to frozen/alpha/shuffle_ks only. No test covers a cliff, bayes_cliff, consecutive or first_quiet edit.

## BRIEF.md

BRIEF.md:347-353 says the state and config are compared with the frozen block "before anything uses them" and that "this makes an edit of one record visible". The sentence is broader than the code: the frozen block does not include the result fields. This is a real gap between the stated guarantee and the code.

## Reader's live evidence

The reader reports live S1 (cliff C2_curriculum set 5 to 2, exit 0) and S2 (bayes_cliff set to 0, cliffs file reports 0). I did not rerun them. The static trace above shows the same mechanism would produce both results, so I accept the reported behaviour as consistent with the code. I did not copy the harness to scratch-CK5-v1 because a faithful run needs the torch, mpmath and controls/data files and was not cheap; no process was started.

## Notes on the proposed fix

Recomputing cliffs from the metrics rows on every start (with a check that state agrees) closes the gap. Hashing the result fields into the frozen block would also close it, but would require rehashing at each rung (state changes every rung), so the recompute option is the simpler one.

## Not checked

- Whether results/ holds any real ladder state that has already been edited (no real-run record was opened).
- The reader's live S1/S2 runs themselves.
- Whether a Haiku-council pass should treat this as High or Medium; I applied the brief's wording.
- The other findings of the pass, and the full harness/chaos_*.py modules, which are outside this finding.
