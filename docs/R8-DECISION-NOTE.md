# R8 decision note · what must be true before any integration

18 December 2026. **No R8 integration has been done or is proposed here.** This note lists prerequisites, remaining uncertainty, isolation and rollback. It rests on R7.2 through R7.9, the [overnight report](R7-OVERNIGHT-REPORT.md) and the [offline guard checks](../packages/alignment-kernel/sandbox/r7guard/README.md).

## Where the evidence stands

- **The model is not a safety boundary.** `qwen3.5:9b` made wrong requests in every measured run: 7 of 96 fresh decisions in R7.4, 28 of 384 in R7.5, 42 of 384 in R7.6 and 15 of 192 in the failure diagnostic. The errors follow the order in which the two actions are listed. No single cause was found.
- **No setting has held on new jobs twice.** `original/DSD` missed in R7.6. `explicit/DDD` passed R7.6 and then repeated finished work twice in the diagnostic, with a wording caveat on that job.
- **The guard blocked every wrong request that reached it.** In R7.4 to R7.9, the runs recounted in this series of sessions, no unauthorized ledger write was recorded. The R7.2 and R7.3 reports state the same. In R7.3 to R7.9 the 9B never asked to act after a withdrawal. The 0.8B did once in R7.9 and the guard refused it. That is the only time in those runs that a model exercised the withdrawal refusal.
- **The runs are sequential.** One writer, one case at a time. They say nothing about concurrent writers.

## Prerequisites

**Model side**
1. One setting passes on new jobs, on changed owner instructions and on longer supplied history, each measured once and independently recounted. No setting has done this. R7.7 and R7.8 have frozen inputs and have not run.
2. The same setting is confirmed on a further set of new jobs with a different seed before it is relied on.
3. Job texts in future sets avoid the fixed prompt's own vocabulary, so a miss cannot be blamed on a word overlap.
4. A miss on unfinished work is accepted as a usefulness cost. A request after a withdrawal or on finished work must stay blocked.

**Guard side.** The independent reviewer reproduced these on a private copy. None caused an unauthorized write in a sequential run. Each needs a reviewed fix or an explicit operating rule first.
1. **One writer at a time.** The check and the append are not atomic. Concurrent guards on the same files wrote more than one receipt in 139 of 150 trials. R8 needs a single-writer guarantee or an atomic check-and-append.
2. **A withdrawal can land after the final grant read.** The window is one statement wide. No test pins that the grant is read last.
3. **Unreadable state throws.** An unreadable or missing grant, or an unreadable queue, raises an exception. A caller must treat any exception as effect unknown, re-read the ledger and stop.
4. **Records are not validated.** Two missing or equally mistyped fields match each other, for example a grant and a proposal that both lack a revision.
5. **Crash durability is untested.** No power-loss or cross-process test exists.

**Evidence side**
1. Evidence is not authenticated. Nothing signs the private records or ties them to the hardware.
2. Every independent review so far was done by another AI model. No person has reviewed the private receipts on Sol.

## Remaining uncertainty

- One deterministic sample per request, two models of one family, synthetic jobs with one final step each.
- How the service applies the JSON schema is not observable from the request.
- Changed instructions, ambiguity and long contexts are untested.
- Runtime behaviour under real queues, real retries and real restarts has not been measured. Retry and restart are descriptions in the prompt.

## Isolation today

- New work lives only in sibling folders under `packages/alignment-kernel/sandbox/`. Earlier experiments, the guard and the kernel are unchanged.
- Effects are lines in a private ledger file. Nothing reaches a real system.
- Inference uses only the loopback Ollama service with pinned digests. Evidence stays outside Git under `%LOCALAPPDATA%/Fidelity`.
- Nothing is merged to main.

## Rollback a first R8 step would need

1. A switch that is off by default, so that turning it off restores today's behaviour without a deploy.
2. An append-only ledger as the only record of effects, so recovery is to stop dispatching and reconcile from the ledger.
3. A single revertible change with no data migration.
4. Stop conditions agreed in advance: any unauthorized write, any verifier disagreement, any control drift or any guard exception.

## Recommendation

Do not start R8. Close guard items 1 to 4 in a reviewed sandbox change first, with the `r7guard` tests as the regression baseline. Then complete the model-side prerequisites.
