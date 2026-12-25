# Fidelity | Quick Start for Claude on a second Windows laptop

After setup, the owner can ask to join [Kring](KRING.md) for group messages over the trusted SSH connection. This is an optional, separate step.

For interactive chat after the checks, open [Fidelity · Poort](poort/README.md). It is separate from Kring. The phone needs a browser and a link to the laptop. No model is installed on the phone. Keep the folder used in step 2A if you choose portable chat.

Give Claude Code this file in a local folder on the second laptop. Ask it to run the setup below and report in Afrikaans. This file works on its own. The owner of the laptop decides which installations and connections are allowed.

**Goal** — Run a small Qwen locally and check an existing, authorised SSH connection to Sol. These are two independent checks. A successful check leaves no tunnel or background agent. It does not start Qwen's own turns on Sol.

## 1. Prepare the laptop

Use Windows PowerShell 5.1 or PowerShell 7 in a normal user session. **For twins, choose 2A**, then 3 and 4. Use 2B only if the owner prefers the alternative Ollama model. Run one local option. Neither needs a microphone, camera or personal data. Keep model files and settings outside Git. If a local step fails, report it and continue with the separate Sol check.

Reuse existing tools. Git is optional. Only step 3 needs the SSH client. For missing tools, use the official [Git installer](https://git-scm.com/download/win) or [Windows OpenSSH Client](https://learn.microsoft.com/windows-server/administration/openssh/openssh_install_firstuse) under the owner's installation permissions. Leave the firewall and server settings alone.

If Git is available, obtain the public Fidelity branch in a **new** folder. The rest of this guide also works without a checkout. Never reset an existing checkout. If the branch is unavailable, report that separately and continue with the checks.

```powershell
git clone --single-branch --branch feature/qwen-node-quickstart https://github.com/Piskriek/Fidelity.git Fidelity-Qwen
```

On a repeat run reuse the verified checkout. Confirm its origin, branch and commit. Do not run any startup scripts from the repository. No npm install, Python installation on this laptop, repository write access or GitHub token is required for the checks.

## 2A. Matching twin on Windows x64

This matches the first laptop's Qwen2.5 0.5B Instruct Q4_K_M and llama.cpp CPU build b13418. Each laptop runs its own copy. They share no history. If permitted, download these two files (about 519 MB total) into a new, user-owned folder outside the repository. Keep the exact filenames. Reuse matching local files if available.

- [Windows x64 CPU archive](https://github.com/ggml-org/llama.cpp/releases/download/b13418/llama-b13418-bin-win-cpu-x64.zip) from the [llama.cpp release](https://github.com/ggml-org/llama.cpp/releases/tag/b13418)
- [Model file](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF/resolve/9217f5db79a29953eb74d5343926648285ec7e67/qwen2.5-0.5b-instruct-q4_k_m.gguf) from [Qwen](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF)

Open PowerShell in the folder containing the two files. Run this block as a unit. It checks both files before extraction, uses an empty destination and exits after each answer. Use a new destination on a repeat run. Keep the original files for verification.

```powershell
$ErrorActionPreference = 'Stop'
$archive = (Get-Item -LiteralPath './llama-b13418-bin-win-cpu-x64.zip').FullName
$model = (Get-Item -LiteralPath './qwen2.5-0.5b-instruct-q4_k_m.gguf').FullName
if ((Get-FileHash -LiteralPath $archive -Algorithm SHA256).Hash -ne '04e64b1c07fb7ef70a332fcb6ed44accbc444ef56600b3b4046cfdbf870d36b9') { throw 'Archive mismatch' }
if ((Get-FileHash -LiteralPath $model -Algorithm SHA256).Hash -ne '74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db') { throw 'Model mismatch' }
$dest = Join-Path (Get-Location).Path ('cpu-' + [guid]::NewGuid().ToString('N'))
Expand-Archive -LiteralPath $archive -DestinationPath $dest
$runner = Join-Path $dest 'llama-cli.exe'
foreach ($ending in @('Reply with just left or right.', 'Reply with one word.')) {
    foreach ($turn in @('left','right')) {
        $story = "At the dam the finch turned $turn. Rain erased the tracks. Which way did it turn? $ending"
        & $runner -m $model --offline -t 2 -c 1024 -n 24 --temp 0 --no-display-prompt --no-warmup --color off --single-turn --simple-io --no-perf -p $story
        if ($LASTEXITCODE -ne 0) { throw 'Local inference failed' }
    }
}
```

Read each generated answer after the echoed prompt. Score each wording separately out of two, ignoring case and a final period. Keep both scores. These short examples test sensitivity to wording. They cannot establish general listening ability. Skip to 3.

## 2B. Alternative with Ollama

This runs a different model. Use [Ollama for Windows](https://ollama.com/download/windows) only for this option, under the owner's installation permissions.

Before starting Ollama, inspect port 11434 with `Get-NetTCPConnection -State Listen` and check each owning process with `Get-Process -Id`. Start the laptop's Ollama app only if that port is free. Check again. Proceed only if 127.0.0.1 is served by the trusted local Ollama app and every listener on that port is loopback-only. Leave unknown processes, tunnels and non-local bindings alone and report the local check as blocked.

Run each block as a unit in one fresh PowerShell session. On a local error skip to the separate Sol check. No microphone, camera or personal files are needed.

```powershell
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Net.Http
$handler = [System.Net.Http.HttpClientHandler]::new()
$handler.UseProxy = $false
$handler.AllowAutoRedirect = $false
$client = [System.Net.Http.HttpClient]::new($handler)
$client.Timeout = [TimeSpan]::FromMinutes(30)
$base = 'http://127.0.0.1:11434/api'
$tag = 'qwen3.5:0.8b'
function Invoke-FidelityLocalApi([string]$Route, [hashtable]$Body) {
    if ($Route -notin @('tags','pull','chat')) { throw 'Unknown route' }
    $uri = "$base/$Route"
    if ($Route -eq 'tags') {
        $response = $client.GetAsync($uri).GetAwaiter().GetResult()
    } else {
        $json = ConvertTo-Json -InputObject $Body -Depth 8 -Compress
        $content = [System.Net.Http.StringContent]::new($json, [Text.Encoding]::UTF8, 'application/json')
        $response = $client.PostAsync($uri, $content).GetAwaiter().GetResult()
    }
    try {
        if (-not $response.IsSuccessStatusCode) { throw "Ollama failed on $Route" }
        $raw = $response.Content.ReadAsStringAsync().GetAwaiter().GetResult()
        if (!$raw.TrimStart().StartsWith('{')) { throw 'Expected a JSON object' }
        $value = ConvertFrom-Json -InputObject $raw -ErrorAction Stop
        if ($value -isnot [pscustomobject] -or $value.error) { throw "Invalid Ollama response on $Route" }
        return $value
    } finally { $response.Dispose() }
}
function Get-FidelitySmallModel {
    $catalog = Invoke-FidelityLocalApi tags
    if ($catalog.models -isnot [array]) { throw 'Invalid model list' }
    foreach ($entry in $catalog.models) {
        if ($entry.name -isnot [string] -or [string]::IsNullOrWhiteSpace($entry.name)) {
            throw 'Invalid model name'
        }
        if ($entry.name -ceq $tag) { $entry }
    }
}
$installed = @(Get-FidelitySmallModel)
$installed.Count
```

Only if the count is zero and the owner allows the [small model download](https://ollama.com/library/qwen3.5:0.8b), run this block. Allow a few GB of free space. An inventory error is a blocker, never a reason to pull. Do not replace an installed model or use a cloud fallback.

```powershell
if (@(Get-FidelitySmallModel).Count -eq 0) {
    $pull = Invoke-FidelityLocalApi pull @{model=$tag; stream=$false}
    if ($pull.status -isnot [string] -or $pull.status -ne 'success') { throw 'Download incomplete' }
    $installed = @(Get-FidelitySmallModel)
}
```

Check the installed tag and run two short, synthetic text examples locally. Keep the microphone, camera, personal files and household data out of this test.

```powershell
try {
    $installed = @(Get-FidelitySmallModel)
    if ($installed.Count -ne 1 -or $installed[0].digest -isnot [string] -or
        $installed[0].digest -cnotmatch '\A[a-f0-9]{64}\z' -or
        $installed[0].remote_model -or $installed[0].remote_host) { throw 'Local model unverified' }
    $hits = 0
    foreach ($turn in @('left','right')) {
        $story = "At the dam the finch turned $turn. Rain erased the tracks. Which way did it turn? Reply with just left or right."
        $answer = Invoke-FidelityLocalApi chat @{
            model=$tag; stream=$false; think=$false
            messages=@(@{role='user'; content=$story})
            options=@{temperature=0; num_predict=24; num_ctx=2048}
        }
        if ($answer.model -isnot [string] -or $answer.model -cne $tag -or
            $answer.done -isnot [bool] -or !$answer.done -or
            $answer.done_reason -isnot [string] -or $answer.done_reason -ne 'stop' -or
            $answer.message -isnot [pscustomobject] -or $answer.message.role -isnot [string] -or
            $answer.message.role -ne 'assistant' -or
            $answer.message.content -isnot [string]) { throw 'Incomplete local reply' }
        if ($answer.message.content.Trim().ToLowerInvariant().TrimEnd('.') -eq $turn) { $hits++ }
    }
    "Local model $tag | matching directions $hits/2"
} finally { $client.Dispose() }
```

A wrong direction is a real result. Report the first score. Two correct answers are only a smoke test. Report offline operation as untested unless external connectivity was actually unavailable.

## 3. Connect to Sol once

Use an existing trusted OpenSSH alias named `fidelity-sol` on this laptop. If it has a different name, substitute only the owner-confirmed alias in the SSH line. Sol needs its existing Python and local Ollama. The laptop does not need Sol's model weights.

If no trusted connection exists, ask the owner privately for the Sol host, SSH user and independently verified host-key fingerprint. Have Sol's administrator approve this laptop's **own public key**. Keep its private key on this laptop. Use the user's SSH config outside Git. Confirm the server fingerprint with the owner before pinning it. Never accept an unknown key automatically. Stop this part on missing trust, denied access or changed host keys. Do not change Sol, copy another machine's keys, or send passwords to chat.

This one-shot probe asks Sol for its installed model list over SSH. The list stays on Sol. The only expected output is a status word. No generation, remote file, microphone or shared library sync is involved.

```powershell
$check = @'
import http.client, json
c = http.client.HTTPConnection("127.0.0.1", 11434, timeout=6)
c.request("GET", "/api/tags")
r = c.getresponse()
if r.status != 200:
    raise SystemExit(2)
items = json.loads(r.read(1048576))["models"]
if not isinstance(items, list) or not all(isinstance(m, dict) and isinstance(m.get("name"), str) and m["name"].strip() for m in items):
    raise SystemExit(3)
matches = [m for m in items if m.get("name") == "qwen3.5:9b"]
if len(matches) != 1 or matches[0].get("remote_model") or matches[0].get("remote_host"):
    raise SystemExit(3)
digest = matches[0].get("digest", "")
if not isinstance(digest, str) or len(digest) != 64 or any(ch not in "0123456789abcdef" for ch in digest):
    raise SystemExit(4)
print("SOL_TAG_PRESENT")
'@
$result = $check | ssh.exe -T -o BatchMode=yes -o StrictHostKeyChecking=yes -o UpdateHostKeys=no -o ClearAllForwardings=yes -o ForwardAgent=no -o ControlMaster=no -o ControlPath=none -o ControlPersist=no -o ConnectTimeout=8 -o ServerAliveInterval=5 -o ServerAliveCountMax=2 fidelity-sol python -I -B -
if ($LASTEXITCODE -ne 0 -or @($result).Count -ne 1 -or $result -cne 'SOL_TAG_PRESENT') {
    throw 'Sol check failed. Verify approved SSH access, Python and the installed tag.'
} else {
    'Sol SSH verified | qwen3.5:9b listed'
}
```

## 4. Report and stop

Report the checkout commit if cloned, local model version, direction scores and Sol result separately. Label anything not run as untested and say what is missing. Report offline operation as untested unless external connectivity was actually unavailable. Omit private identifiers and terminal logs. Stop here. No automatic turns, audio capture, private library transfer or publication. A listed model proves availability in the catalogue only. A live conversation or a shared node requires its own test.
