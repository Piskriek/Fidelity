<!-- Recovered verbatim from the session record (hand-back message at transcript line 2951, 2026-11-28T08:59:18.939Z UTC). Reader launched at line 2851 as "Code council CD2: skill compliance, pass 4". Written by the lead session for council CH2 #1 (P9: reports on disk). -->

CD2 (pass 4), skill-compliance lens. Full report written to C:\Fidelity\experiments\chaos-horizon\council\CD2-skill.md. Read-only; my scratch script is C:\Fidelity\experiments\chaos-horizon\council\scratch-CD2\cd2_checks.py. No run.py run, nothing written under results\.

VERIFIED (re-derived, not just read):
- Code hash b0a3dffd… recomputed from the five files matches gates and controls records. Data hash 3f66b86d… matches the file and the controls record.
- Last code writes were 08:50:08Z; unit tests ran 08:50:10Z; 29 passes match 29 "def test_" in the source.
- Gate 2 max |z| recomputed from data: train 2.059, val 2.865, test 2.843 (brief's 2.87 is 2.865 rounded). Gate 3 overlap 0. Gate 4 99.63% and 4b 50.10% match JSON. Brief's 502 (alpha 9.05e-5) and 499 (1e-4) binomial thresholds confirmed. N=221 and N=236 alphas confirmed.
- PID 2872 not alive; no MarbleGp python running; no config, ladder or cliffs files, so the ladder has not started.

FINDINGS (no High; none has contaminated a result):
- M1 Medium, run.py:393-397, :460. controls never checks gates' code_sha256 against current code; --phase controls can reuse gates from older code and record the new hash.
- M2 Medium, run.py:374, :460, :486. code_hash() is computed at record time, not at process start; an edit during a run gets recorded as the code that ran.
- M3 Medium, run.py:398 before :406-408. clear_derived deletes valid controls_ and config_ records before the --shuffle-k range check, so a bad k destroys the prior controls record. Read from code, not executed.
- M4 Medium, brief §11. "Records cannot be reused with other code or data" is overstated given M1 and M2.
- M5 Medium, run.py:728, :61. The open owner decision on the shuffle k is operative by default (k=16), so a ladder started without a flag runs on it.
- M6 Medium, commands.log:5. The determinism claim cites probe_determinism.py, which lives in the scratchpad, not the folder.
- Lows: L1 placeholder timestamp "08:0xZ" (commands.log:5); L2 brief overstates the 200-bit Bayes check (test_harness.py:150-167 covers 40 cells at k=30,38,44); L3 two separate b-8 literals (run.py:363, :728); L4 --shuffle-k "" silently uses default (run.py:728); L5 refused second run is still logged (run.py:731 before :732); L6 code cites "brief v3" while BRIEF.md is v3.1; L7 unguarded NaN for a one-class split (chaos_stats.py:77-78).

NOT CHECKED: run.py phases were not executed, so resume, crash and lock paths were not re-probed; control rows (training) not recomputed; gate0 logs and the B4/CA5 numbers not verified beyond the binomial thresholds; other lens sets and second-reader refutation not run, so this is one lens and not convergence.

Recommended before the ladder starts: fix M1, M2, M3 and M5, and narrow the brief §11 wording (M4).

Table (# | severity | check or law | file:line | finding | fix) is in the report file.
