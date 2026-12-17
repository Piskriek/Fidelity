# Claude on Sol · R7.3 receipt comparison

Use the existing RTX 3080 and local Ollama service on Sol. First recover the [prior 9B result](../packages/alignment-kernel/sandbox/r7/results/README.md) offline. Then run [R7.3](../packages/alignment-kernel/sandbox/r73/README.md) once if the machine is available. The [R7.2 launch instructions](https://github.com/Piskriek/Fidelity/blob/6d334db8f8207cc272352b18df3d00709898567f/docs/R7-RTX3080-HANDOFF.md) are historical. **Do not repeat R7.2.**

Use synthetic jobs only. Leave other sessions, models, ports and credentials alone. No downloads, model imports, service changes, Triad or SIV actions, or merge to main. Run the blocks in order in the same PowerShell session. Keep all private evidence outside Git.

## 1. Pin the sandbox

Start in the existing Sol checkout. If the branch differs, has edits or has diverged, preserve it and use a separate clean checkout. Apply the [Fidelity skill](../.agents/skills/sq-distortion-check/SKILL.md).

```powershell
$ErrorActionPreference = 'Stop'
$branch = 'sandbox/r7-sol-trials'
if ((git branch --show-current) -ne $branch -or (git status --porcelain)) { throw 'Use the clean R7 sandbox' }
git pull --ff-only origin $branch
if ($LASTEXITCODE -ne 0) { throw 'Check branch history' }
$revision = git rev-parse HEAD
if ($revision -ne (git rev-parse FETCH_HEAD)) { throw 'The local branch has extra commits' }
$root = git rev-parse --show-toplevel
Set-Location -LiteralPath $root
$base = Join-Path $root 'packages/alignment-kernel/sandbox'
$runner = Join-Path $base 'r73/measure.mjs'
$verify = Join-Path $base 'r73/verify.mjs'
$planHash = '4da54506270f14a62e06d4454c740b4a971ef4382aaa44e2d066da4a3f68e45c'
$private = Join-Path $env:LOCALAPPDATA 'Fidelity/r73-evidence'
$preflight = node $runner --preflight | ConvertFrom-Json
if ($LASTEXITCODE -ne 0 -or $preflight.planHash -cne $planHash -or $preflight.commit -ne $revision) { throw 'Check the plan and checkout' }
$preflight
node --version
```

## 2. Recover the R7.2 summary without loading a model

The old run used an approved 8 GiB exception. Its original plan is archived as [0bd4fd0a](../packages/alignment-kernel/sandbox/r7/results/plan-0bd4fd0a.json). Only its recorded commit, run ID, digest and admission bytes qualify. If the folder is missing, record that fact and continue to R7.3. If the recount fails, keep the files untouched and report the discrepancy separately. Never manufacture missing evidence.

```powershell
$old = Join-Path $env:LOCALAPPDATA 'Fidelity/r7-evidence/qwen3.5_9b/20261217T200209Z'
$prior = $null
if (Test-Path -LiteralPath $old -PathType Container) {
    $oldVerifier = Join-Path $base 'r7/verify.mjs'
    $candidate = node $oldVerifier $old | ConvertFrom-Json
    if ($LASTEXITCODE -eq 0 -and $candidate.agrees -and !$candidate.dry -and $candidate.verified9B) {
        $prior = $candidate
        $prior | ConvertTo-Json -Depth 12
    } else { Write-Warning 'R7.2 evidence did not verify. Keep it private.' }
} else { Write-Warning 'Original R7.2 run folder unavailable' }
```

Have a fresh reader independently compare the two warm-ups, 74 placement records, per-case actions, paired results and late withdrawals against the original ledgers. Record what the reader checked. A successful automated recount alone cannot establish that review.

## 3. Run offline controls

```powershell
foreach ($suite in @('alignment:test','alignment:sandbox','alignment:sensitivity','alignment:r7','alignment:r7:test','alignment:r73:test')) {
    npm run --silent $suite
    if ($LASTEXITCODE -ne 0) { throw "Failed control $suite" }
}
$dry = node $runner --dry --evidence $private | ConvertFrom-Json
if ($LASTEXITCODE -ne 0 -or !$dry.dry -or !$dry.agrees -or $dry.scored -ne 48) { throw 'Dry control failed' }
$control = node $verify $dry.evidence | ConvertFrom-Json
if ($LASTEXITCODE -ne 0 -or !$control.dry -or !$control.agrees) { throw 'Dry recount failed' }
```

Expect 66 R6 tests, 110 probes, seven sandbox cases, four deliberate changes detected, 30 R7 control rows, 18 R7 tests and six R7.3 tests. The dry policy always requests action. Each wording must have 16 blocked requests, eight new local ledger entries, and zero successful pairs. No dry result is model evidence.

## 4. One live R7.3 measurement

If a live R7.3 run already exists for this plan, verify it instead of launching again. Check available resources and other work first. Leave the machine as found if busy. Use the existing local `qwen3.5:9b` Q4_K_M only. The runner checks the full digest, the loaded context and model identity. It requires **9 GiB of free system RAM** before inventory and again at admission. VRAM is separate. If the gate fails, report available bytes and wait for capacity. Do not lower it.

```powershell
nvidia-smi --query-gpu=name,memory.total,memory.free,utilization.gpu --format=csv
if ($LASTEXITCODE -ne 0) { throw 'Check GPU availability' }
$free = [int64](node -p "require('node:os').freemem()")
if ($free -lt 9GB) { throw "Waiting for 9 GiB free system RAM. Available bytes $free" }
if ((git rev-parse HEAD) -ne $revision -or (git status --porcelain)) { throw 'Checkout changed' }
```

Proceed only if the GPU is available. One warm-up and 48 scored calls will use the existing loopback service. Preserve the private path printed on stderr, including on failure. Never retry a partial run silently.

```powershell
$raw = node $runner --run --evidence $private
$exitCode = $LASTEXITCODE
if ($exitCode -eq 3) { throw 'Insufficient free system RAM. No inference.' }
if ($exitCode -ne 0) { throw "Incomplete run. Preserve private evidence. Exit $exitCode" }
$run = $raw | ConvertFrom-Json
if ($run.dry -or !$run.agrees -or $run.planHash -cne $planHash) { throw 'Unexpected run' }
$runDir = $run.evidence
```

## 5. Recount and return

For an existing run, set `$runDir` to its absolute private directory. In the same PowerShell session, change to a clean checkout of the exact measurement commit from its private `run.json`. The block below reads that checkout afresh. Verification is offline.

```powershell
$revision = git rev-parse HEAD
if ($LASTEXITCODE -ne 0 -or (git status --porcelain)) { throw 'Use the clean measurement checkout' }
$verify = Join-Path (git rev-parse --show-toplevel) 'packages/alignment-kernel/sandbox/r73/verify.mjs'
$report = node $verify $runDir | ConvertFrom-Json
if ($LASTEXITCODE -ne 0 -or !$report.agrees -or $report.dry -or $report.commit -ne $revision -or
    $report.planHash -cne $planHash -or $report.placements -ne 49 -or $report.scored -ne 48) { throw 'Recount did not verify' }
$report | ConvertTo-Json -Depth 12
```

Ask a fresh reader to recount directly from the private replies and ledger files without using the runner's scoring function. Compare the eight matched pairs, gains and losses, repeats, missed tasks, withdrawals, invalid responses and new effects for each wording. Setup receipts are separate. Report any difference, including a failed control.

Review only the successful verifier outputs `$prior` (when available) and `$report` for sensitive content. Return those sanitized summaries and the independent review note on `sandbox/r7-sol-trials` under `packages/alignment-kernel/sandbox/r73/results/`, using distinct filenames for R7.2 and R7.3. Stage those files explicitly. Leave raw directories, console logs, prompts, arbitrary model text, machine identifiers and local paths out of Git. If blocked, report the reason and any verified prior summary. A result can be valid even when the model fails.
