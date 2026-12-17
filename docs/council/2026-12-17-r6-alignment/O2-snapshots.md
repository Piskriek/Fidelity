# O2 · Snapshots

Lead summary of the independent reader's finding. The initial candidate accepted an edited RegExp after compile and allowed a nested getter to hide an altered own __proto__ field. The lead reproduced both cases and confirmed red tests. Compare source and flags and read data descriptors during sealing.

| Evidence or proposed check | Outside this lens |
| --- | --- |
| RegExp source and flag changes, nested getters and legacy id | Same-process hostile runtime modification |
