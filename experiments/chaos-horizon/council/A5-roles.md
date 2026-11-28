# Council voice A5: orchestrator and role-boundary duties

Input read-only: `C:\Fidelity\experiments\chaos-horizon\BRIEF.md` (133 lines). Rules: `C:\Users\Pierro\.claude\CLAUDE.md` (cited by section; line numbers from a Grep of that file: §2 = lines 9-12, §3.1 = line 16, §3.2 = line 17, §3.3 = lines 18-21, §3.4 = lines 22-24, §3.6 = lines 26-28) and `C:\Users\Pierro\.claude\skills\sq-distortion-check\SKILL.md` (P-laws at lines 46-59; §1 at lines 22-38; §5 at lines 126-130).

## Checked, no finding
- (e) Clock times: BRIEF:19 gives UTC and SAST (UTC+2) together. Pass.
- (d) Read-only folders are named and kept read-only: BRIEF:29, BRIEF:107. Pass in part (see finding 8).
- (f) Absolute folder and interpreter: BRIEF:107-108. Pass in part (see finding 7).
- (c) Owner reply is paired with the question it answered: BRIEF:9-10. Pass in part (see finding 6).

## Findings

**1. High, process stop and D: lock (g, d).** BRIEF:110 says a 1-2 hour background run with checkpoints. BRIEF:117 says every process is stopped "before the turn ends". These conflict. No PID capture, no command-line check, no D: check. Rule: CLAUDE §3.4 (line 22-24); SKILL P3 (line 48), §5 item 4 (line 130).

**2. High, download and run from GitHub without asking (i).** BRIEF:112-114 seals the seed card with "the real `fidelity_fractal.py seed` command from `main`". BRIEF:123 says those tools are not in any local checkout. The plan therefore fetches code from GitHub onto the laptop and runs it, with no ask step. BRIEF:30 shows Gate 0 already read the tree with `gh api`, also without a recorded ask. Rule: system prompt, "Explicit permission required" (downloading any file needs owner approval; state filename, source, size).

**3. High, no review before the run (a, roles).** BRIEF:129-132 puts the only independent council after results. The harness is multi-file code written by this session. Negative controls (BRIEF:81) are the only pre-run check. Rule: CLAUDE §2 (line 10, never sole author and reviewer of multi-file code); SKILL P10 (line 55), §1 item 1 (line 26).

**4. Medium, no owner go/no-go before the main run (a).** BRIEF:3 says "waiting for the owner's go-ahead" for Gate 0. After that the plan reads as if the 1-2 hour run starts without a stop. Rule: SKILL P10 (line 55, present options to the user), P8 (line 53, one decision question at a time).

**5. Medium, choices shown as settled (b, c).** BRIEF:75 (b = 24 main run), BRIEF:76 (split sizes), BRIEF:101-102 (p < 1e-4 and two-k stop rule), BRIEF:87-93 (model set), BRIEF:126 ("Fix it upstream", a change to shared Fidelity code) are not tagged `[proposal]` and not put to the owner. Rule: SKILL P8 (line 53, `[bridge]`/`[proposal]` labels); CLAUDE §3.1 (line 16, ask rather than stretch scope).

**6. Medium, reading stated as a fact (c).** BRIEF:10-11 quotes the owner's reply "ok then change the target?", which is a question, then says "That is a yes". The `[reading]` tag is present, which is right, but the whole plan rests on it and no confirmation question is planned. Rule: CLAUDE §3.1 (line 16); SKILL P2 (line 47), P1 (line 46). Not checked: the exact wording against the chat record.

**7. Medium, commands not runnable as written (f).** BRIEF:33 uses bare `python -m unittest discover -s tools` with relative paths, but BRIEF:26 (G4) says `python` is not on PATH. BRIEF:28 uses relative `scratchpad\probe_torch.py`. Rule: CLAUDE §3.4 (line 22); SKILL P5 (line 50).

**8. Medium, D: rule not verified (d).** Gate 0 already used D: (BRIEF:29-31: venv listings, `git cat-file`, file search). BRIEF:117 asserts "nothing runs from or locks D:" with no check step. Rule: CLAUDE §3.4 (line 24, zero open file locks at turn end); CLAUDE §3.3 (lines 18-21).

**9. Medium, plain language (h).** BRIEF:73, 115-116 use codes (C18, C35, Checks 1-8, P9 at BRIEF:111) and terms (oracle, cliff, warm start, σ, `fidelity-invariant-card-v1`) without gloss. The page opens with status, not the overall picture. Rule: CLAUDE §3.6 (lines 26-28); SKILL P8 (line 53).

**Low.** BRIEF:8-11 is the only owner quote in the brief. Other statements about the owner are unquoted paraphrase, which is acceptable if not presented as quotes. No further finding.

## Not checked
- The owner's chat record, so no word-for-word check of BRIEF:8-10.
- The facts G1-G12 and line references (BRIEF:23-34), and the Codex branch.
- Whether any process is running now, and whether D: has open handles.
- Whether the `gh api` read at BRIEF:30 was approved in a session I cannot see.
- The MEMORY files, and CLAUDE.md beyond the sections cited.
- No edits, no git, no network, no installs were done.

## Summary table

| # | severity | BRIEF line | rule | finding | fix |
| :--- | :--- | :--- | :--- | :--- | :--- |
| 1 | High | 110, 117 | CLAUDE §3.4 (22-24); SKILL P3 (48), §5 (130) | Background 1-2 h run vs "stopped before turn ends"; no PID or D: check | Log PID and command line; stop and verify at turn end; ask owner if run must outlive a turn |
| 2 | High | 112-114, 30 | System prompt: downloads need permission | Fetches and runs `fidelity_fractal.py` from GitHub main with no ask | Ask owner (file, source, size) before any fetch; log it |
| 3 | High | 129-132, 81 | CLAUDE §2 (10); SKILL P10 (55), §1 (26) | Only independent review after the run | Add pre-run council (Set A on harness, splits, leaks) |
| 4 | Medium | 3, 110 | SKILL P10 (55), P8 (53) | No owner go/no-go before main run | Two decision points: after Gate 0, after controls |
| 5 | Medium | 75, 76, 101-102, 126 | SKILL P8 (53); CLAUDE §3.1 (16) | Design choices not tagged [proposal]; "Fix it upstream" is a directive | Tag [proposal]; put 3-4 key choices to owner |
| 6 | Medium | 10-11 | CLAUDE §3.1 (16); SKILL P2 (47), P1 (46) | Question reply treated as "a yes" | Ask one confirmation question; quote reply in full |
| 7 | Medium | 33, 28 | CLAUDE §3.4 (22); SKILL P5 (50) | Bare `python`, relative paths | Absolute interpreter and cwd; confirm tests write nothing to D: |
| 8 | Medium | 29-31, 117 | CLAUDE §3.4 (24), §3.3 (18-21) | D: lock check not planned; Gate 0 touched D: | Add D: check step with recorded output |
| 9 | Medium | 73, 111, 115-116 | CLAUDE §3.6 (26-28); SKILL P8 (53) | Codes and jargon without gloss; no overall picture first | Five-line plain summary at top; gloss codes once |
