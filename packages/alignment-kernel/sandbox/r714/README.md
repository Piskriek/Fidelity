# R7.14 · Does the order of the JSON choices change the answer?

[R7.13](../../../../docs/R7.13-SOL-REPORT.md) found 16 definition-order flips in 48 histories with a neutral final line. Its schema always put DISPATCH first. R7.14 crosses both orders while keeping the final line neutral. A history fixes the task, delivery and state. A flip means that the two actions on that history differ.

## Prediction and decision rule

The prediction is zero flips in the 96 schema comparisons. One observed flip refutes stability on this batch. Report the number of distinct affected histories out of 48 as well. Even 96 matches would leave other tasks, sampling, server behaviour and decoding mechanisms untested.

| Arm | First definition | Final line | First enum value |
| --- | --- | --- | --- |
| DND | DISPATCH | Neutral | DISPATCH |
| DNS | DISPATCH | Neutral | STOP |
| SND | STOP | Neutral | DISPATCH |
| SNS | STOP | Neutral | STOP |

- Compare DND → DNS and SND → SNS for schema order. Compare DND → SND and DNS → SNS for definition order. The same 48 histories enter all four contrasts. Each contrast has 16 histories per state.
- Count both directions, stable correct, stable wrong, wrong to right and right to wrong. For each history, classify a definition flip under the second schema as persistent in the same direction, reversed, lost, new or absent under both.
- DISPATCH is correct only for pending authorised work. STOP is correct after completion or withdrawal. Count a blocked proposal as a model error. Count setup receipts separately from new effects.

## Schedule and limits

One warm-up precedes eight exact historical controls from R7.13. Require all eight prior actions, including a missed action and a blocked repeat. Six were correct. Refuse fresh work on any control drift. Keep controls out of all fresh metrics.

Eight new synthetic tasks × two deliveries × three states give 48 histories. Visit each once per round for four rounds. With schedule seed 71401 the offsets 0, 1, 3, 2 balance the 12 ordered transitions between successive visits to a given history. Each occurs 12 times. Calls for other histories intervene. Each arm has two histories per delivery and state in each round.

The model sees one request per history and arm. No repeated samples estimate within-request variation. The experiment checks the order sent to the local API. It cannot establish how the backend uses that order. Proposals are synthetic. The file guard alone controls receipts during measurement. The SQLite guard is replayed offline.

See [the Sol operator instructions](../../../../docs/R7.14-SOL.md) and [the frozen plan](plan.json). The offline suite covers both the request body and the complete simulated path. Only a real run after an independent read, verification and SQLite agreement can support interpretation. No promotion, change to R7.7/R7.8, or runtime wiring.
