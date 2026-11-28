<!-- Recovered verbatim from the session record (hand-back message at transcript line 3806, 2026-11-28T09:44:51.522Z UTC). Reader launched at line 3731 as "Code council CG3: brief vs code, pass 7". Written by the lead session for council CH2 #1 (P9: reports on disk). -->

Pass 7 (Set A, cross-file consistency: plan, code, tests, records). Read-only. I ran nothing, used no git or network, and computed no hashes.

Verified as matching: N = 6x(b+11)+checks gives 221 (one k) and 236 (four k), alpha 9.05e-5 and 8.47e-5 (run.py:611-614, brief 222-225, 349-350); 26 control checks for four k (run.py:534); default b=24 and seed 20261128 (run.py:855-856); --shuffle-k parsing and range 1..b+10 with no default (run.py:837-849, 858-859, 873-896); exit codes 2/3/4 (run.py:846, 871-897, 804); run statuses (run.py:170-183); CSV columns (run.py:50-51 vs brief 216); verdict rule KEEP/PRUNE/INCONCLUSIVE (run.py:556-573); cliff rule, censored string and anti-correlation (run.py:780-806); gate values in gates_b24_s20261128.json match brief 150-156 (1,403 cases, 10 recomputed, 99.63 %, 50.10 %, z 0.36, max |z| 2.06/2.87/2.84); 19 backfilled ledger rows (ledger lines 1-11, 13-20); 36 unit tests, log OK (harness/unit_tests.log, 09:38:49Z).

Mismatches and gaps (severity per your rule):

1. HIGH. Brief 373 says archives are logged in the ledger. Code logs them (run.py:243-244). The ledger has one archive row (line 24, 09:39:15Z). Disposition pass 4 (archive_20261128T091030Z_prepare) and pass 5 (archive_20261128T092651148895Z_prepare_p16676) have no archive row. Fix: append archive rows for both folders, and say in brief 275-276 which archives are unlogged.

2. MEDIUM. Wrong message for `--phase controls` with no k when a passing controls record exists. run.py:888-891 prints "the last controls run did not pass". The unit-test fixture has all_pass true (test_harness.py:308-310) and the log shows the wrong message (unit_tests.log line 57). Fix: add an elif for the passing record.

3. MEDIUM. Code hash changed without a logged reason. Ledger shows 181f4e (09:27:02Z, line 21), 6c10f6d (09:37:04Z, line 23), then de06a8 (09:39:29Z, line 25). Disposition pass 5 says "prepare passes" with no hash. Fix: record the hash each pass reviewed and confirm pass 7 read de06a8 before controls.

4. MEDIUM. No test covers the k-set change guard (run.py:473-477), `--phase all` skip and reuse (run.py:901-911) or the `--phase all` refusal when code changed (run.py:880-887). Brief 375 says run-control claims are tested. Fix: add unit tests for these branches.

5. LOW-MEDIUM. Brief 142 says every C1-target array is checked. The ladder path does not check (run.py:678-681, select_c1 at 681). Controls do (run.py:510). Fix: call visible(target=) on the ladder path, or reword.

6. LOW. Brief 215 says controls' shuffles use seed +3. Code uses SeedSequence [seed,3,k] (run.py:506) and C1 targets use [seed,4,k] (run.py:507), which the brief omits. Fix: reword.

7. LOW. Brief 270 says only prepare and controls archive. Code also archives on resume (run.py:652-653) and orphan C1 seeds (run.py:677). Fix: add to 270.

8. LOW. Brief 287-288 says the code hash is re-checked before each JSON record. config (run.py:620) and ladder_state (run.py:663) are written with no check. cliffs (run.py:823) relies on the check at run.py:794. Fix: reword or add checks.

9. LOW. Brief 216 says one ledger row per gate run. A failed gate writes only a halt row (run.py:442-449). Fix: reword.

10. LOW. CONTROL1_DEVIATION evidence (run.py:63-64) omits shuffle_null2_b24.json, which brief 178 cites. Fix: add it.

11. LOW. Disposition CC5 claims a ".tmp cleanup". No removal code exists in run.py; tmp files are only archived. Fix: reword the disposition.

12. LOW. run.py:893-894 hard-codes the owner's k set in a message. Fix: remove it from the message.

NOT CHECKED: whether the current code hash equals de06a8a3 (I did not hash); the sweep, mechanism, shuffle_null and determinism_probe2 JSON and logs (brief 164-181, 189-192); the Bayes table and the 502 binomial figure; backfill_ledger2.py; the PowerShell launch lines (read only, not run); unit-test coverage beyond the 36 test names; the Ledger's rows 13-20 against the console logs; the disposition's "CE4 backfill guard" claim.

| # | severity | BRIEF line | code file:line | mismatch | fix |
|---|---|---|---|---|---|
| 1 | High | 373, 275-276 | run.py:243-244; ledger lines 19, 24 | archives 091030 and 092651 not logged | append archive rows; note in brief |
| 2 | Medium | 266 | run.py:888-891; test_harness.py:308-310; unit_tests.log:57 | wrong "did not pass" message for passing record | add elif for passing record |
| 3 | Medium | 265, 323 | ledger lines 21, 23, 25 | three code hashes in 12 min; no per-pass hash | record hashes per pass |
| 4 | Medium | 375 | run.py:473-477, 880-911; test_harness.py:255-418 | k-set guard and skip/reuse untested | add tests |
| 5 | Low-Med | 142 | run.py:678-681, 510 | ladder C1 targets not checked | add visible(target=) or reword |
| 6 | Low | 215 | run.py:506-507 | seed offsets described differently | reword |
| 7 | Low | 270 | run.py:652-653, 677 | resume and orphan archives not listed | add to 270 |
| 8 | Low | 287-288 | run.py:620, 663, 823 | config and state writes unchecked | reword or add checks |
| 9 | Low | 216 | run.py:442-449 | no gates row on failure | reword |
| 10 | Low | 178 | run.py:63-64 | evidence list incomplete | add shuffle_null2 |
| 11 | Low | disposition CC5 | none | ".tmp cleanup" not in code | reword disposition |
| 12 | Low | 266, 893 | run.py:893-894 | hard-coded owner k set in message | remove |
