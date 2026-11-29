# Brief O1 (Subagent 2): V3 Pass #2, Lens Set B, adversarial attack on V3's surgical changes

ROLE: Independent Council Voice [O1: Lens Set B — adversarial boundary/break probe, role-mirror reader (read as the operator who only has run.py's messages), verbatim user-rule fit]
APPLY SKILL: sq-distortion-check v9.6 (`E:\fidelity-v3-council\.agents\skills\sq-distortion-check\SKILL.md`). Read it first.
Model: Sonnet 5.5, effort high. You are independent of Subagent 1 (Lens Set A): you do NOT see its report and must not read `E:\fidelity-v3-council\docs\council\2026-11-29-jupiter-cl4-v3-pass1-set-a\`.

## Frozen inputs (read-only; `S` = `C:\Users\RAMPAGE\AppData\Local\Temp\claude\d7d386f6373fd0cf\fef898f3-1d9c-4ec2-bd0d-1023eb11180d\scratchpad`)

- **V3-patched copy (the review target):** `S\v3-temp\experiments\chaos-horizon\harness\run.py` (SHA-256 `c23be1b7…`), `S\v3-temp\experiments\chaos-horizon\harness\test_harness.py` (`e68cf40b…`), `S\v3-temp\experiments\chaos-horizon\.gitattributes`. This is pinned source `9411d34` with `cl4-gates-seal-v3.patch` (`e289e745…`) applied on this host. **Cite line numbers in these V3-patched files.**
- **V2-patched baseline:** `S\v2-temp\experiments\chaos-horizon\harness\run.py` (`52f45c30…`), `S\v2-temp\experiments\chaos-horizon\harness\test_harness.py` (`e306b58d…`).
- **V2→V3 diffs:** `S\logs\v2-to-v3-run.py.diff` (20 hunks), `S\logs\v2-to-v3-test_harness.py.diff` (5 hunks).
- **V2 Pass #2 baseline round (`c835c23c`):** `E:\fidelity-v3-council\docs\council\2026-11-29-jupiter-cl4-v2-pass2-set-b\` (STEER.md, O1–O3 reports).
- **Builder's V3 claims:** `S\ref-v3\experiments\jupiter-preflight\cl4-patch-manifest-v3.json`.
- **Step 1 evidence measured on this Sol host:** `S\logs\05-v3-windows-full-suite.log` (Windows 11, CPython 3.12.10, numpy 2.1.3, torch 2.5.1 CPU, mpmath 1.3.0).

## Your thesis to defend: "V3's four surgical changes introduce or leave at least one High/Medium defect"

Attack as hard as the evidence allows, then concede exactly what the evidence forces.

1. **`invalidates_seal` edge cases** across `prepare`, `controls`, `archive`, `guard_ladder` and `last_ledger`: is it ever set where it should not be (bricking a paused ladder), or missing where a destructive/failed-artifact halt should invalidate (letting a stale PASS seal through)? Is the test "exactly `True`" robust (e.g. `1`, `"true"`, missing key, JSON round-trip)? Is ordering across multiple events (archive then halt then pass) right?
2. **Residual TOCTOU**: any remaining read-then-reopen or hash-then-reopen of `ladder_state`, `controls`, gates or ledger files after V3; any path where the bytes hashed differ from the bytes parsed.
3. **Windows specifics, measured on this host where you can**: `os.O_BINARY` use, NTFS `st_dev`/`st_ino` identity checks (do they hold, are they ever 0 on NTFS for Python 3.12?), `"a+b"` CRT append seek/read/write behaviour, Win32 `peak_mb` (finite, plausible units), CRLF handling given `.gitattributes` `results/** -text`, file locking via `msvcrt`.
4. **Second-order regressions**: did any V3 hunk weaken a fail-closed invariant, change an error message the tests or operators rely on, or make a test pass by mocking around the production path (anti-test-gaming)?

You MAY and SHOULD run probes with `S\venv312\Scripts\python.exe -I -B`, but only inside your own new directory `S\probes\O1\` (copy harness files there first; point any results/output paths there). Never modify anything under `S\v3-temp`, `S\v2-temp`, `S\ref-v3`, `S\ref-v2p2`, `S\logs` or `E:\fidelity-v3-council` except your one report. No network, no git, no pip, no servers, no sub-agents, no live controls sweep or ladder run (synthetic probes only, each < 60 s).

## Shared output contract (all voices)

1. Write exactly one file: **`E:\fidelity-v3-council\docs\council\2026-11-29-jupiter-cl4-v3-pass2-set-b\O1-adversarial-v3-surgical-attack.md`**, **≤ 900 words**, with these headings in order: `# <title>`, `## Thesis` (1 paragraph), `## Ranked findings` (each with ID, severity, exact `file:line` in the V3-patched copy, a **verbatim quoted line** in backticks, why it matters, and the concrete check/fix), `## Not Checked`, `## SQ distortion log` (1–3 lines), and end with a closing markdown table (`| ID | Severity | file:line | Status |`).
2. Severity: **High** = breaks correctness, safety, a user rule, or causes a stall/leak; **Medium** = a misleading seam or unowned duty; **Low** = wording/polish/non-blocking. Never invent APIs, counts, line numbers or quotes. Label each claim's evidence tier (C35: *measured*, *verified at file:line*, *inference*, `[reading]`). Probe results count as *measured* only if you ran them; include the probe path and its output line.
3. `## Not Checked` must disclose: every council voice here is an Anthropic Claude same-family model (Sonnet 5.5 / Opus 5.5) spawned by a Claude Opus 5.5 Referee session, so this is not cross-model review; the V1/V2 rounds had cross-model history (Codex) that this V3 round does not repeat; plus every check you could not execute.
4. Your final reply is the structured output requested by the orchestrator, consistent with the report.
