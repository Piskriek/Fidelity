# A2 — End-to-End State and Data-Flow Trace

**Context disclosure:** Same Agent Mode context for all five lenses; these are same-context review angles, not independent council voices. No claim of P10 independence or convergence. Frozen inputs: V2 patch SHA-256 `325eecac8d89a423125f1b346c36230978e940d022bc9a3ea04e29c1e086bbc0`; source `9411d34fb03633f402d756bf81927399bbfa2532`; Pass #2 `07354315de58d21c7ee0724588d2d4415342834d`.

## Thesis

The seal path now binds a single read to its parsed JSON and SHA, ties gates to the append-only ledger, carries that fingerprint into controls, then rechecks gates and controls before writing cliffs. Evidence: `experiments/chaos-horizon/harness/run.py:211-228` (“Read a regular record once, then parse and fingerprint those exact bytes”), `experiments/chaos-horizon/harness/run.py:730-753`, `experiments/chaos-horizon/harness/run.py:896-934`, and `experiments/chaos-horizon/harness/run.py:1348-1360`. The one remaining low is operator recovery guidance on the controls race (`experiments/chaos-horizon/harness/run.py:824-825`).

## Ranked findings

| # | Severity | file:line + exact quote | Impact | Check/fix |
|---:|---|---|---|---|
| 1 — Recount | Low | `experiments/chaos-horizon/harness/run.py:824-825` — “restore the matching gates record and rerun controls with the same --shuffle-k; do not replace results_ledger.jsonl” | Recovery branch omits a stop/escalate path when the exact archive copy is unavailable. | Add the no-copy guard and test the changed-gates-during-controls branch. |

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

No concurrent adversarial file mutation run beyond the recorded synthetic regression; no actual control execution or production ladder. `experiments/chaos-horizon/harness/test_harness.py:382-402` covers a synthetic pre-cliffs edit; `experiments/jupiter-preflight/cl4-patch-manifest-v2.json:110-118` says real controls and ladder were not run.

## SQ distortion log

Check 3/9: traced producer-to-consumer hashes rather than assuming matching field names; residual guidance is explicitly low, not a broken seal.
