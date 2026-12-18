# Next R7 handoff on Sol · operator access

This is the access section for the next Qwen3.5 9B study. Read it together with that study's frozen plan and launch instructions. It contains no launch command or new experiment approval.

**R7.13 is complete.** Preserve run `20261218T062938Z`, its operator folder, original evidence and launch lock. Never relaunch R7.13. Its [report](R7.13-SOL-REPORT.md) was published at `2561851` after measurement at `2c22646`.

## Who may connect

On 18 December 2026 the owner authorized **Astra only** to initiate approved `qwen3.5:9b` tests on Sol over key-based SSH from the laptop. For Astra alone this replaces the earlier R7 restriction on SSH. It grants no access to other operators or models. Use the private owner-provided connection details. Keep hostnames, addresses, account names, machine paths and keys out of Git.

First test with `echo ok` and verify the host identity. An address can change. If the connection fails before authentication, report that stage. Only if the server refuses the user's key should Astra return the public `.pub` line to the owner privately. Never transfer a private key or change access settings.

## Where the test runs

- Use only the designated Sol trials worktree on `sandbox/r7-sol-trials`. Leave the separate parent checkout alone. Scope any Git ownership exception to the one command and designated checkout. Never change global Git settings.
- The remote shell is Git Bash. For temporary launch scripts, confirm the worktree's `.claude/` directory is ignored before uploading there with SCP. Invoke PowerShell scripts explicitly with `powershell.exe -NoProfile -File` and the script path. Keep the worktree clean.
- Keep the owner signed in on Sol. Only Sol's local runner may contact its existing Ollama service on `127.0.0.1:11434`. Do not expose, forward or call that API from the laptop. Keep raw evidence, databases, logs, locks and operator state files in the private local application data area on Sol.
- Confirm the new study's clean measurement commit, source hashes, input and plan hashes, model digest, GPU capacity and unused private folders. Require two consecutive readings of at least **9 GiB free system RAM** and both internal admission checks. If memory is short, ask the owner to close apps. Never close them automatically or lower the threshold.
- Keep the SSH session open until the worker finishes. Check its recorded PID, executable and command line before waiting. If a disconnect is unavoidable, use the owner-approved detached Windows process method **at initial launch only**. Never launch a replacement worker. An interrupted connection requires a read-only status check.
- Allow one launch only. Preserve partial evidence and the lock on failure. No retries or lock removal.

## Review and publication

Independent review grants no additional SSH access. Before opening the summary or verifier output, have a fresh reader on Sol independently reconstruct every decision, matching request, effect and count from the private records. Run the study's offline verifier and SQLite replay on the clean measurement commit. Record any discrepancy and hold interpretation until all three agree.

Copy only small, reviewed, screened outputs to the laptop by SCP. Inspect and commit from the laptop checkout. Push only to `sandbox/r7-sol-trials`, never to `main`. Confirm the remote tip. A branch update or this permission note does not establish that SSH connectivity works.
