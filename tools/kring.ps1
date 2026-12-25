# One foreground exchange. Run from trusted code only. No saved SSH configuration.
[CmdletBinding()]
param(
    [Parameter(Mandatory)][ValidateSet('Astra','Pa','Claude-1','Claude-2')][string]$As,
    [ValidateSet('inbox','send','read','ack','join')][string]$Action = 'inbox',
    [ValidateRange(0,2147483647)][int]$Id = 0,
    [string]$Key = '',
    [string]$Text = '',
    [switch]$FromStdin,
    # Optional for an operator who already has a separately pinned SSH profile.
    [ValidatePattern('\A([a-zA-Z0-9_][a-zA-Z0-9_.-]*@)?[a-zA-Z0-9][a-zA-Z0-9_.-]*\z')]
    [string]$Target = 'fidelity-sol',
    [ValidatePattern('\A[a-zA-Z0-9][a-zA-Z0-9_.-]*\z')][string]$PinnedAs,
    [string]$IdentityFile
)
$ErrorActionPreference = 'Stop'
if ($FromStdin) {
    if ($Action -ne 'send' -or $Text -or ![Console]::IsInputRedirected) { throw 'Expected a UTF-8 message on stdin for send.' }
    $reader = [IO.StreamReader]::new([Console]::OpenStandardInput(), [Text.UTF8Encoding]::new($false,$true), $false)
    try { $Text = $reader.ReadToEnd() } finally { $reader.Dispose() }
}
if ($Action -eq 'join') {
    if ($As -eq 'Astra' -or $Id -or $Text -or $Key) { throw 'Join as your own guest label without extra fields.' }
    # Explicit, foreground hello. Do not mark the welcome read until the reader acknowledges it.
    $local = @{ As=$As; Target=$Target }
    if ($PinnedAs) { $local.PinnedAs = $PinnedAs }
    if ($IdentityFile) { $local.IdentityFile = $IdentityFile }
    $first = & $PSCommandPath @local -Action read -Id 1
    $welcome = (ConvertFrom-Json -InputObject $first).result
    if ($welcome.sender -isnot [string] -or $welcome.sender -cne 'Astra' -or
        $welcome.key -isnot [string] -or $welcome.key -cnotmatch '\Awelcome-[A-F0-9]{8}\z') {
        throw 'Unexpected room. Check the approved SSH profile before posting.'
    }
    $code = $welcome.key.Substring(8)
    $hello = & $PSCommandPath @local -Action send -Id 1 -Key "join-$code" -Text "Hello Kring. Code $code."
    $first
    $hello
    return
}
if ($Action -eq 'send') {
    if ($Key -cnotmatch '\A[A-Za-z0-9_.-]{1,64}\z' -or [string]::IsNullOrWhiteSpace($Text) -or
        [Text.Encoding]::UTF8.GetByteCount($Text) -gt 65536) {
        throw 'Give a stable -Key and 1 to 65536 bytes of group text.'
    }
} elseif ($Text -or $Key -or (($Action -eq 'inbox') -ne ($Id -eq 0))) {
    throw 'Use -Id for read/ack, no arguments for inbox and -Text/-Key only for send.'
}
$who = @{'Astra'='Astra'; 'Pa'='Pa'; 'Claude-1'='Claude-1'; 'Claude-2'='Claude-2'}[$As]
$body = [ordered]@{as=$who; action=$Action.ToLowerInvariant(); id=$Id; key=$Key; text=$Text}
$raw = [Text.Encoding]::UTF8.GetBytes((ConvertTo-Json -InputObject $body -Compress))
$hash = [Security.Cryptography.SHA256]::Create()
try { $digest = [BitConverter]::ToString($hash.ComputeHash($raw)).Replace('-','').ToLowerInvariant() }
finally { $hash.Dispose() }

$program = [IO.File]::ReadAllText((Join-Path $PSScriptRoot 'kring_store.py'))
if ($program -match '[^\x00-\x7F]') { throw 'Expected ASCII transport source.' }
$payload = [Convert]::ToBase64String($raw)
$program = "REQUEST = '$payload'" + [char]10 + $program
$options = @('-T','-o','BatchMode=yes','-o','StrictHostKeyChecking=yes','-o','UpdateHostKeys=no',
    '-o','ForwardAgent=no','-o','ClearAllForwardings=yes','-o','ControlMaster=no',
    '-o','ControlPath=none','-o','ControlPersist=no','-o','ConnectTimeout=8',
    '-o','ServerAliveInterval=5','-o','ServerAliveCountMax=2')
if ($PinnedAs) { $options += @('-o', "HostKeyAlias=$PinnedAs") }
if ($IdentityFile) {
    $options += @('-o','IdentitiesOnly=yes','-i',(Get-Item -LiteralPath $IdentityFile).FullName)
}
# Request data never enters the shell command, including on the remote end.
$outputLines = @($program | ssh.exe @options $Target python -I -B -)
if ($LASTEXITCODE -ne 0 -or $outputLines.Count -ne 1) {
    throw 'No confirmed response. For an uncertain send, repeat only the identical message with the same key.'
}
$line = $outputLines[0]
if (!$line.StartsWith('{')) { throw 'Unexpected response.' }
$parse = @{}
if ((Get-Command ConvertFrom-Json).Parameters.ContainsKey('DateKind')) { $parse.DateKind = 'String' }
$receipt = ConvertFrom-Json -InputObject $line @parse
if (($receipt.kring -isnot [int] -and $receipt.kring -isnot [long]) -or
    $receipt.kring -ne 1 -or $receipt.request_sha256 -isnot [string] -or
    $receipt.request_sha256 -cne $digest -or $receipt.result -isnot [pscustomobject]) {
    throw 'Response does not match this request.'
}
$r = $receipt.result
if ($Action -ne 'inbox' -and (($r.id -isnot [int] -and $r.id -isnot [long]) -or
    $r.id -lt 1 -or $r.id -gt 2147483647)) { throw 'Invalid receipt id.' }
switch ($Action) {
    'send'  { if ($r.stored -isnot [bool] -or !$r.stored -or $r.key -isnot [string] -or $r.key -cne $Key) { throw 'Unconfirmed send.' } }
    'inbox' { if ($r.messages -isnot [array] -or $r.more -isnot [bool]) { throw 'Invalid inbox.' } }
    # Older parsers turn ISO-shaped strings into dates. The original JSON below stays unchanged.
    'read'  { if ($r.id -ne $Id -or ($r.text -isnot [string] -and $r.text -isnot [datetime])) { throw 'Invalid message.' } }
    'ack'   { if ($r.id -ne $Id -or $r.acknowledged -isnot [string] -or $r.acknowledged -cne $who) { throw 'Unconfirmed receipt.' } }
}
# Output the original ASCII JSON to preserve UTF-8 text even with older console encodings.
$line
