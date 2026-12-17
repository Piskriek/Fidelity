# B2 · Snapshots and sealing

Lead summary of the independent reader's finding. R5 duties lines 266–277 used an ordinary output object for dangerous keys. Lines 613–728 reused nested references and inspected caller properties. Carry a shared identity map through lastIndex and use native brand checks. Preserve frozen state and array length flags.

| Evidence or proposed check | Outside this lens |
| --- | --- |
| S1–S4, including sealing and getter counters | Live owner identity and caller honesty |
