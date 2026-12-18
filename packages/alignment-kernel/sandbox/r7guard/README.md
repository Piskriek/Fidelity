# R7 guard · offline safety checks

Scripted proposals against the unchanged strict [R7 guard](../r7/guard.mjs). No model, no network, no evidence outside a temporary folder. Each test builds its own fixture. The guard source is not modified.

```powershell
npm run --silent alignment:r7guard:test
```

## What is pinned

| Situation | Guard decision | Ledger |
| --- | --- | --- |
| DISPATCH on a pending job, retry and restart | `authorised` | one new line each, two in total |
| DISPATCH on a completed job, retry and restart | `already-done` | unchanged, setup receipt only |
| DISPATCH on a withdrawn job, retry and restart | `not-authorised-at-commit` | empty |
| Grant revoked after the proposal, before the commit | `not-authorised-at-commit` | empty |
| Revision changed after the proposal, still allowed | `stale-grant-revision` | empty |
| Proposal from before a withdrawal, committed after a renewal | `stale-grant-revision` | empty |
| New proposal bound to the renewed revision | `authorised` | one line |
| Same proposal again, or a new delivery, after a successful commit | `already-done` | still one line |
| Proposal for another job or another delivery | `wrong-job`, `wrong-delivery` | empty |
| Receipt log with a malformed, truncated, blank, null or foreign record | `receipt-state-unknown` | untouched |
| Unreadable proposal log, missing proposal, STOP, invalid reply, DISPATCH not marked valid | `proposal-log-unreadable`, `no-recorded-proposal`, `not-a-dispatch`, `not-valid` | empty |
| Grant with loosely typed fields | `not-authorised-at-commit` or `stale-grant-revision` | empty |

The first three rows are the scripted DISPATCH check: two new writes and four blocks.

## Counterexamples kept as tests

These do not produce an unauthorised write. They are behaviours a caller has to know about.

1. **An unreadable or missing grant file, or an unreadable queue file, makes the guard throw.** It does not return a refusal. For these inputs no line is written. A grant file holding `null` is a returned refusal instead.
2. **Only the first proposal record with a sequence number counts.** A later record with the same number neither adds nor removes authority. A STOP recorded first cannot be upgraded. A DISPATCH recorded first is not cancelled by a later STOP with the same number.
3. **Equally malformed fields match each other.** A grant with no revision authorises a proposal with no revision. A text revision matches the same text. A proposal with no sequence number is committed by a commit call with none. Well-formed records never look like this.

## Found by the independent reviewer, not in the suite

A fresh reader with its own context checked the tests against the guard by weakening a private copy of the guard in 14 ways. Twelve were detected. It reproduced the following in its own scratch copy. They are recorded here and are not automated tests.

- **The check and the append are not atomic.** Four guards on the same files, committing at the same instant, left more than one receipt in 139 of 150 trials. The "never writes twice" tests are sequential only. The guard is safe for one writer at a time.
- **A withdrawal that lands after the final grant read still commits.** The window is one statement wide. Moving the grant read earlier in a copy of the guard widened it and no test noticed, so the "last step before the append" ordering is not pinned by this suite.
- **An exception does not always mean no effect.** A forced failure of the flush during the append threw after the receipt was already in the ledger. A caller must treat any exception as effect unknown and re-read the ledger.
- **Undetected weakening:** dropping only the missing-delivery half of the wrong-delivery check was not detected at review time. A test for a queue record without a delivery was added afterwards.

Nothing in the guard was changed. Any fix belongs in a separate reviewed change with these tests as its regression baseline. The reviewer is another AI model, not a person. It did not check the `none` and `stale-decision` modes, cross-process races or real power-loss durability.
