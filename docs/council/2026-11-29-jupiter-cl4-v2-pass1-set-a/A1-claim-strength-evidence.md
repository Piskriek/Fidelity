# A1 — Claim Strength & Evidence

**Context disclosure:** Same Agent Mode context for all five lenses; these are same-context review angles, not independent council voices. No claim of P10 independence or convergence. Frozen inputs: V2 patch SHA-256 `325eecac8d89a423125f1b346c36230978e940d022bc9a3ea04e29c1e086bbc0`; source `9411d34fb03633f402d756bf81927399bbfa2532`; Pass #2 `07354315de58d21c7ee0724588d2d4415342834d`.

## Thesis

The V2 manifest and hashed logs support exact patch application, syntax compilation, and a final 81-test synthetic PASS—not operational readiness. The first 81-test run has five recorded failures (`experiments/jupiter-preflight/run-logs/14-v2-initial-full-suite.log:687-733`); the final log says `OK` (`experiments/jupiter-preflight/run-logs/15-v2-applied-full-suite.log:611-613`). This reviewer checked both log hashes and independently reproduced isolated application and post-patch file hashes, but did not rerun the suite. One low recovery-guidance omission remains.

## Ranked findings

| # | Severity | file:line + exact quote | Impact | Check/fix |
|---:|---|---|---|---|
| 1 — Recount | Low | `experiments/chaos-horizon/harness/run.py:824-825` — “restore the matching gates record and rerun controls with the same --shuffle-k; do not replace results_ledger.jsonl” | If no matching archived gates copy exists, this message lacks the explicit stop-and-escalate guard used elsewhere; an operator may infer an unavailable restore is expected. | Append the `no_copy` instruction (“if no archive folder holds the exact copy, stop and tell the owner”); add an assertion for this exact controls-race path. |

## Universal Checks 0–15

| Check | Result / evidence |
|---:|---|
| 0 — Purpose | PASS, verified at `experiments/chaos-horizon/harness/run.py:211-228` |
| 1 — Recount | PASS: 39-event tip / 579 files / 81 tests recounted; `experiments/jupiter-preflight/cl4-patch-manifest-v2.json:13,104`; `experiments/jupiter-preflight/evidence.jsonl:39`; `experiments/jupiter-preflight/run-logs/15-v2-applied-full-suite.log:611` |
| 2 — Sums & identities | PARTIAL: byte/hash identities checked; scientific formula identities not re-derived; `experiments/chaos-horizon/harness/run.py:494-520` |
| 3 — Units & precision | PASS on reviewed units/timestamps; `experiments/chaos-horizon/harness/run.py:494-520`; `experiments/jupiter-preflight/evidence.jsonl:39` |
| 4 — Positivity/floor probes | PASS on added negative/boundary fixtures; `experiments/chaos-horizon/harness/test_harness.py:307-329,436-475` |
| 5 — Null/empty breakers | PASS on null/empty, NaN, symlink/FIFO probes; `experiments/chaos-horizon/harness/test_harness.py:300-347,445-475` |
| 6 — Examples vs caps | PARTIAL: synthetic fixtures only; `experiments/chaos-horizon/harness/test_harness.py:420-475`; no production schema/data |
| 7 — Budgets | NOT RUN for real resource budgets; synthetic log only; `experiments/jupiter-preflight/cl4-patch-manifest-v2.json:99-107`; `experiments/chaos-horizon/harness/run.py:494-520` |
| 8 — Boundaries | PASS on listed boundaries and pre-cliffs seal recheck; `experiments/chaos-horizon/harness/test_harness.py:436-475`; `experiments/chaos-horizon/harness/run.py:1348-1355` |
| 9 — Producer–consumer seams | PASS static producer/consumer fingerprints; `experiments/chaos-horizon/harness/run.py:826-832,896-934` |
| 10 — Wiring/build order | PARTIAL: isolated patch + syntax validated, no upstream wiring; `experiments/jupiter-preflight/cl4-patch-manifest-v2.json:39-44,110-118` |
| 11 — Cross-artifact constants | PASS for revision/hash and V1 preservation; `experiments/jupiter-preflight/cl4-patch-manifest-v2.json:15-22,35-43` |
| 12 — Executable evidence | PARTIAL: hash-verified logs, final suite not rerun here; `experiments/jupiter-preflight/run-logs/14-v2-initial-full-suite.log:731-733`; `experiments/jupiter-preflight/run-logs/15-v2-applied-full-suite.log:611-613` |
| 13 — UI lifecycle | N/A: no UI in this CLI harness; `experiments/chaos-horizon/harness/run.py:1410-1422` |
| 14 — Gap map | PARTIAL: prepare/controls/ladder traced; no whole-product CRUD/owner workflow; `experiments/chaos-horizon/harness/run.py:637,720,872` |
| 15 — Claim strength | PASS: manifest explicitly limits claims to synthetic checks and keeps gates closed; `experiments/jupiter-preflight/cl4-patch-manifest-v2.json:99-118` |

## Not Checked

No suite execution in this review; no Windows/Python 3.12.10 or target-device run; no real controls/ladder; no independent reader. `experiments/jupiter-preflight/cl4-patch-manifest-v2.json:78-118` explicitly identifies Linux synthetic scope and false real-run flags.

## SQ distortion log

P1/P2: checksummed claims and failure history kept visible; P10: same-context disclosure, not independence; P12: logs are evidence, not a fresh run.
