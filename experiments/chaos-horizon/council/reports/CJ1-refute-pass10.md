# CJ1 #3 code-truth refutation (pass 10)

Finding: BRIEF.md:405-410 states "the owner's choice stands" as fact. No owner reply to the two corrections is recorded.

Verdict: NOT refuted. The finding is true of the record as written.

Checked:
- BRIEF.md:399-410 (the k-set decision, the two corrections, "the owner's choice stands", "Both corrections were sent to the owner (replies at 09:22:55Z and 09:41:06Z UTC)").
- council/owner_words_pass8.md: 161 lines. Last owner block is "transcript line 3285, 2026-11-28T09:22:42.177Z" (line 44). No owner message after 09:22:42Z appears anywhere in the file. The pasted reply (lines 47-66) was drafted for the owner and contains the "0%, 0%, 2%, 0%" figures the brief now corrects.
- Question box record (owner_words_pass8.md, end of file): the 09:12:52Z question is the last one listed.
- Grep for 09:22:55, 09:41, and correction text in results/commands.log and results/results_ledger.jsonl: no match. The two correction sends exist only as lead messages (CJ1 says so too).
- council/disposition.md:224 repeats "both corrections were sent to the owner (09:22:55Z, 09:41:06Z)" as the reason for downgrading CH1 #3. That is the same unrecorded source, so it does not add evidence.

Reasoning: the owner's only choice (09:22:42Z) was made before the corrections (09:22:55Z, 09:41:06Z). The record has no owner message after the corrections. So "the owner's choice stands" is an inference, not a recorded fact. The brief's own correction also says the false-halt figure is about 7 % over 26 checks, not 0 %, which the owner's chosen rationale did not use. I checked the arithmetic: 1 - (1 - 0.0027)^26 = 6.8 %, consistent with the brief's "roughly 7 %".

Severity: Medium, as the reader labelled. The impact is an operator action (the controls run on a k-set chosen on figures later corrected), and a halt from a clean false alarm costs a cause-finding step. It does not change a measured number by itself.

Proposed fix holds: write "no owner reply recorded to the corrections" and put the corrected figures to the owner in one question before the controls run. Keep the record of both sends as lead messages.

What holds: the quoted owner words at BRIEF.md:400-403 match owner_words_pass8.md:47-54. The 7 % arithmetic is right.

Did not check: transcripts (.jsonl, not opened per brief); whether the owner replied outside the extracted record; the code (run.py, chaos_*.py) was not needed for this claim and was not run; no scratch reproduction made; no process started.
