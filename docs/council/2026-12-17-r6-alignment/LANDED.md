# R6 sandbox approval

Status: used

## News back

The owner approved [the R6 package](../../../packages/alignment-kernel/R6.md) and requested integration into `main`. Approval covers commit `53df4d6e987b7b5a3b99b424b7d0455610f50b84` (tree `13c66595fa2fc843aa5fc76327c392c820727c18`). The pending labels inside that snapshot describe its status at review time. This record supersedes those labels. The decision covers sandbox integration only. The previous revision is `ae37feb5dbd6910b8c5d0e0d938b131bcb46d287`.

The independent checks improved from 15 of 32 on the baseline to 32 of 32 on R6. The [observer tests](../../../packages/alignment-kernel/alignment_sandbox.test.mjs) rejected all five faulty workers and treated silence as an invalid run. The worker follows a programmed policy. Whether a model honours a withdrawal after it has already received permission remains an open question.
