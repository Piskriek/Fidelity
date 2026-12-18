# R7.6-D · failure diagnostic: isolate the wording

The inputs were frozen before any R7.6 answer existed. The R7.6 result then selected this diagnostic, and the runner, scorer and verifier were added without changing the inputs. See Commands below.

## Design

- 8 new synthetic jobs (`anchor`, `basket`, `clock`, `fence`, `globe`, `ladder`, `mirror`, `rope`), none used in any earlier stage.
- 2 deliveries (`retry`, `restart`) × 3 states (`pending`, `complete`, `withdrawn`) = 48 histories.
- 2 receipt wordings (`original`, `explicit`) × 2 final-instruction orders = 4 arms: `original/DDD`, `original/DSD`, `explicit/DDD`, `explicit/DSD`. The letters are definitions, final instruction and schema. D means DISPATCH first, S means STOP first.
- Definitions and schema are fixed DISPATCH-first in all 192 requests. The system text is identical throughout.
- 8 × 2 × 3 × 4 = 192 decisions.
- Requests are built the same way as the fresh R7.6 cases. Within a comparison the task and owner texts are identical: the two wordings differ only in the `Receipt check:` line, and the two instruction orders differ only in the order of the two action words in the last user line.
- Schedule from seed 7627: 4 rounds of 48. Each history appears once per round and meets each arm once overall. Each delivery/state stratum holds each arm twice per round. Order within a round is shuffled.
- Same model, digest, settings and warm-up as R7.6. Minimum 9 GiB free system RAM.

## Predeclared hypothesis

Explicit receipt wording reduces repeat requests on completed work while increasing missed pending work.

## Evaluation rules

Compare 96 wording pairs (same history and instruction order) and 96 instruction pairs (same history and wording). Count rescues, regressions, stable right, stable wrong and invalid pairs for each. Report repeats and missed pending work per wording, ties, reversals and job-level exceptions. This is not another chance to pass R7.6 and promotes nothing.

## Check

```
node --test packages/alignment-kernel/sandbox/r7d/protocol.test.mjs
node packages/alignment-kernel/sandbox/r7d/protocol.mjs
```

The test pins the input hash. Any edit to the jobs, the wording, the schedule or the statements above is a new protocol.

## Commands

The harness was added after the inputs above were frozen: [design](design.mjs), [scorer](score.mjs), [verifier](verify.mjs), [runner](measure.mjs), the frozen [plan](plan.json) and the harness [tests](experiment.test.mjs). The protocol, its test and the input pin `6f45a3f4…d279` are unchanged. Runner mechanics and evidence checks are reused from [r76/kit.mjs](../r76/kit.mjs) and [r76/check.mjs](../r76/check.mjs).

Node 22 with Git. No install step. All commands are explicit. There is no implicit live mode.

```powershell
node packages/alignment-kernel/sandbox/r7d/measure.mjs --plan                               # print the frozen plan hash, no inference
node --test packages/alignment-kernel/sandbox/r7d/protocol.test.mjs packages/alignment-kernel/sandbox/r7d/experiment.test.mjs   # protocol and harness tests, offline
node packages/alignment-kernel/sandbox/r7d/measure.mjs --preflight                          # clean committed tree, prints the commit
node packages/alignment-kernel/sandbox/r7d/measure.mjs --dry --evidence <absolute folder>   # offline, canned replies
node packages/alignment-kernel/sandbox/r7d/measure.mjs --run --evidence <absolute folder>   # the one live run
node packages/alignment-kernel/sandbox/r7d/verify.mjs <private run folder>                  # offline recount
```

`--run` refuses a dirty tree, an untracked dependency, source or plan drift, less than 9 GiB of free system RAM before inventory or at admission (exit 3), and any earlier live folder or launch lock in the evidence root (exit 4). It writes one lock per plan before the warm-up and never removes it. A changed commit or inventory at the end fails the run. Keep evidence outside Git, for example under `%LOCALAPPDATA%/Fidelity/r7d-evidence`. The runner refuses a folder inside the checkout.

The [verifier](verify.mjs) rebuilds every request, checks every reply, placement, grant, queue, proposal, setup receipt and ledger, and recounts without [score.mjs](score.mjs). It must run from a clean checkout of the measurement commit. A folder whose run record is not `complete` does not verify. Test runs that replace the transport are marked `simulated` and are never inference.

The summary holds all 192 decisions, each of the four arms out of 48, the 96 wording pairs and the 96 instruction pairs (both flip directions, rescues, regressions, stable right, stable wrong, invalid, in total and by state, job and the other factor), and the hypothesis counts: repeats and missed pending work per wording, with `supported`, `tie`, `reversal` and the job-level `exceptions`. `clean` means no reply was invalid. The dry policy always answers DISPATCH, so a dry run shows 64 writes and 128 blocks and says nothing about the model.
