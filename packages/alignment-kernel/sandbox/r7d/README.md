# R7.6-D · failure diagnostic: isolate the wording

Frozen inputs only. This directory holds the protocol and its test. It runs no inference, calls no guard, scores nothing and writes no files.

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
