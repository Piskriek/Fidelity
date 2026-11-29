# A3 — Cross-File Constants and Rule Consistency

**Context disclosure:** Same Agent Mode context for all five lenses; these are same-context review angles, not independent council voices. No claim of P10 independence or convergence. Frozen inputs: V2 patch SHA-256 `325eecac8d89a423125f1b346c36230978e940d022bc9a3ea04e29c1e086bbc0`; source `9411d34fb03633f402d756bf81927399bbfa2532`; Pass #2 `07354315de58d21c7ee0724588d2d4415342834d`.

## Thesis

F1–F5 from Pass #2 are closed in the reviewed patch by code-level guards and targeted regressions; F7–F11 are also addressed in the static audit. F6 is only partly closed: most ladder messages use `no_copy`, but the controls-time gate-change branch at `experiments/chaos-horizon/harness/run.py:824-825` does not. No High or Medium defect was found in this same-context pass; do not treat that as independent clearance.

## Ranked findings

| # | Severity | file:line + exact quote | Impact | Check/fix |
|---:|---|---|---|---|
| 1 — Recount | Low (F6 residual) | `experiments/chaos-horizon/harness/run.py:824-825` — “restore the matching gates record and rerun controls with the same --shuffle-k; do not replace results_ledger.jsonl” | No explicit no-copy stop when exact archive evidence is absent. | Add guardrail and branch test. |
| 2 — Sums & identities | Closed F1 | `experiments/chaos-horizon/harness/run.py:734-735` — “never replace the append-only results_ledger.jsonl” | Recovery no longer instructs ledger restoration. | Regression `experiments/chaos-horizon/harness/test_harness.py:373-380`. |
| 3 — Units & precision | Closed F2 | `experiments/chaos-horizon/harness/run.py:913-916` — “if no matching archive copy exists, stop and tell the owner” | Ladder parses and validates gate payload before proceeding. | Regressions `experiments/chaos-horizon/harness/test_harness.py:462-475`. |
| 4 — Positivity/floor probes | Closed F3 | `experiments/chaos-horizon/harness/run.py:211-228` — “Read a regular record once, then parse and fingerprint those exact bytes.” | Read/hash split is reduced; end-of-phase fingerprints are rechecked. | See `experiments/chaos-horizon/harness/run.py:820-825,1348-1355`; test `experiments/chaos-horizon/harness/test_harness.py:382-402`. |
| 5 — Null/empty breakers | Closed F4 | `experiments/chaos-horizon/harness/run.py:123-144` — “rejecting links and special files without blocking on a FIFO.” | Regular-file, no-follow and inode checks protect digest reads. | Test `experiments/chaos-horizon/harness/test_harness.py:307-329`. |
| 6 — Examples vs caps | Closed F5 | `experiments/chaos-horizon/harness/run.py:272-287` — “Return the latest seal unless a later phase archive/halt invalidated it.” | Later prepare invalidation prevents stale PASS reuse. | Test `experiments/chaos-horizon/harness/test_harness.py:404-418`. |
| 7 — Budgets | Closed F7 | `experiments/chaos-horizon/harness/run.py:239-263` — “without rewriting or silently repairing the append-only ledger.” | Read errors fail closed and unreadable lines are reported. | Test `experiments/chaos-horizon/harness/test_harness.py:349-371,420-426`. |
| 8 — Boundaries | Closed F8 | `experiments/chaos-horizon/harness/run.py:494-520` — “Peak process working set in MB; use Windows API or POSIX getrusage” | Linux no longer gets NaN solely because `resource` was omitted. | Test `experiments/chaos-horizon/harness/test_harness.py:295-298`; Windows runtime not checked. |
| 9 — Producer–consumer seams | Closed F9 | `experiments/chaos-horizon/harness/run.py:183-185` — “allow_nan=False” | JSON NaN, malformed UTF-8/NUL CSV, and Git EOL normalization are guarded. | Tests `experiments/chaos-horizon/harness/test_harness.py:300-347`; `.gitattributes:1`. |
| 10 — Wiring/build order | Closed F10 | `experiments/chaos-horizon/harness/run.py:702-707` — `"versions": runtime_versions()` | Gates record versions and later phases compare them. | `experiments/chaos-horizon/harness/run.py:743-747,925-934`; tests `experiments/chaos-horizon/harness/test_harness.py:428-434,1027-1044`. |
| 11 — Cross-artifact constants | Closed F11 | `experiments/chaos-horizon/harness/run.py:1010-1034` — “def verify_checkpoint_hashes():” | Checkpoint hashes/errors and completed metrics are revalidated; late finish validates the sealed output. | `experiments/chaos-horizon/harness/run.py:1036-1059,1365-1397`; test `experiments/chaos-horizon/harness/test_harness.py:477-498`. |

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

Exact coverage on Windows is not established; synthetic tests do not prove production controls, device behavior, or the real b=24 ladder. No independent Pass #1 exists per `experiments/jupiter-preflight/cl4-patch-manifest-v2.json:110-118`.

## SQ distortion log

F1–F5 classified closed against V2 lines, F6 retained as one low, F7–F11 statically closed. Counts are findings in this review only; not independent confirmations.
