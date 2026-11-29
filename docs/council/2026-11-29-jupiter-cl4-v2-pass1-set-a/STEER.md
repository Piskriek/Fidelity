# STEER — Jupiter CL4 V2 Pass #1 Lens Set A

## Vector

Frozen target: bundle `8b97b127ce839eec6ec1dc09bdde22a1730f5249`, V2 patch SHA-256 `325eecac8d89a423125f1b346c36230978e940d022bc9a3ea04e29c1e086bbc0`, source `9411d34fb03633f402d756bf81927399bbfa2532`. Static review finds 0 High / 0 Medium and one Low: F6 recovery guidance lacks the explicit no-copy stop at `experiments/chaos-horizon/harness/run.py:824-825`. F1–F5 are closed in this patch; F7–F11 appear addressed. These are same-context findings, not independent confirmations.

## First step

Have the patch owner add the no-copy/escalation text to the controls-time gate-change message and a focused synthetic regression, then obtain a genuinely independent Lens Set A/B review of the exact revised frozen patch. Do not edit the target in this referee session.

## Forbidden until verified

Do not edit `claude/chaos-horizon`, Claude’s PR, or `arena/7d2ade3a-fidelity`; do not run real controls (`k=8,12,16,20`), the production `b=24` ladder, upstream application, or Janus. Preserve the V1 patch/manifest and append-only journal. Do not claim P10 independence, two-pass convergence, or gate clearance from these same-context reports.

## The check that settles it

Independent readers verify the exact revised patch/hash and F1–F11 line-by-line; run the expanded synthetic suite on Linux and target Windows/Python 3.12.10; clear all High/Medium findings in two consecutive independent Set A then Set B passes; then separately obtain the required owner authorization for controls and ladder.
