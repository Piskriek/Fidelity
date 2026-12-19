param([switch]$Worker)
$ErrorActionPreference='Stop'
$root=(Resolve-Path -LiteralPath "$PSScriptRoot\..\..").Path
if ($env:COMPUTERNAME -ne 'PISKRIEKDESK' -or $root -notlike '*\r7-sol-trials-3cffe3') { throw 'Wrong host or directory' }
$homeDir=Join-Path $env:LOCALAPPDATA 'Fidelity\vallei369'
if (-not (Test-Path -LiteralPath "$homeDir\river.sqlite") -or (Test-Path -LiteralPath "$homeDir\STOP")) { throw 'Room unavailable' }
if (!$Worker) {
    $cmd='"{0}\powershell.exe" -WindowStyle Hidden -NoProfile -NonInteractive -File "{1}" -Worker' -f $PSHOME,$PSCommandPath
    $p=Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{CommandLine=$cmd; CurrentDirectory=$root}
    if ($p.ReturnValue -ne 0) { throw 'CIM failed' }
    Write-Output "Story worker $($p.ProcessId)"
    exit 0
}
Set-Location -LiteralPath $root
$env:GIT_CONFIG_COUNT='1'
$env:GIT_CONFIG_KEY_0='safe.directory'
$env:GIT_CONFIG_VALUE_0=$root.Replace('\','/')
$log=Join-Path $homeDir "clock-$PID-$([datetime]::UtcNow.Ticks).txt"
& "$env:LOCALAPPDATA\Microsoft\WindowsApps\python.exe" -B -u "$PSScriptRoot\sol.py" --river *> "$log"
exit $LASTEXITCODE
