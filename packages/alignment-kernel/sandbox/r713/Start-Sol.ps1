# Separate local PowerShell process. No mode is implicit. No application is closed.
[CmdletBinding()]
param(
    [Parameter(Mandatory)][ValidateSet('Rehearse','Run')][string]$Mode,
    [Parameter(Mandatory)][ValidatePattern('^[0-9a-f]{40}$')][string]$ExpectedCommit,
    [Parameter(Mandatory)][ValidatePattern('^[0-9a-f]{64}$')][string]$ExpectedPlan
)
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$node = (Get-Command node.exe -CommandType Application | Select-Object -First 1).Source
$runner = Join-Path $PSScriptRoot 'measure.mjs'
$info = & $node $runner --preflight | ConvertFrom-Json
if ($LASTEXITCODE -or !$info -or $info.commit -cne $ExpectedCommit -or $info.planHash -cne $ExpectedPlan -or
    $info.scoredCalls -ne 296 -or $info.experiment -cne 'R7.13') {
    throw 'Check commit, plan and clean working tree'
}
if ($Mode -eq 'Rehearse') {
    $dryRoot = Join-Path $env:LOCALAPPDATA ('Fidelity\r713-dry-' + [guid]::NewGuid().ToString('N'))
    & $node $runner --dry --evidence $dryRoot
    exit $LASTEXITCODE
}
if ($Mode -cne 'Run') { throw 'Use the exact Run mode' }
& $node $runner --wait-and-run $ExpectedCommit $ExpectedPlan
exit $LASTEXITCODE
