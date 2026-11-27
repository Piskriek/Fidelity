---
name: haiku-council
description: Multi-agent Council orchestration protocol (ASK Builders + DECISION Opposers + Second-Reader Refutation). Use whenever auditing specs/plans, resolving architectural trade-offs, verifying multi-file changes, or running multi-pass check rounds so an authoring session never cuts corners or collapses Coach and Referee roles into a single context window.
---

# Multi-Agent Haiku Council Protocol — Parallel Subagent Fan-Out & Second-Reader Verification

## Why Councils Are Mandatory (Never Solo-Shortcut)

1. **Coach + Referee Collapse Is Forbidden (`P10`):** Reviewing your own specification, plan, or multi-file implementation inside the authoring context window misses your own latent assumptions. Spawning independent lightweight subagents (e.g. `model: "haiku"`, `flash`, or equivalent fast reader models) provides clean, uncontaminated context windows at a fraction of frontier-model token cost.
2. **Parallel Single-Turn Fan-Out:** Always launch all council voices for a round **in parallel in a single turn** (and pair with `node tools/council.mjs` / `.agents/skills/compassion-loop/SKILL.md` when scaffolding persistent `docs/council/` rounds).

---

## Mode A — 6-Voice Engineering & Bug-Batch Council (Default for Features, UI Passes & Refactors)

Launch **6 parallel subagents** (`3 Builders [ASK]` + `3 Opposers [DECISION]`):

- **Builders (`ASK` — Constructive Lenses):**
  - `B1 — Domain & Data Integrity:` Trace exact schema, types, constraints, integer minor-unit math, and API payloads (`file:line`).
  - `B2 — UX, Controls & Event Lifecycle:` Audit every interactive control (structured `<select>` dropdowns/pickers vs. uncontrolled text inputs, modal stack depth `<= 3`, `Esc`/`F12` topmost-only dismissal, listener cleanup across route transitions, role views).
  - `B3 — Minimal Surgical Wiring:` Identify the smallest exact file/line edits, build order, static asset regeneration, and automated test coverage.
- **Opposers (`DECISION` — Adversarial Lenses):**
  - `O1 — Seam & Contract Breaker:` Diff producer JSON keys, SQL parameters, HTTP verbs, and consumer selectors character-by-character (`file:line`).
  - `O2 — Boundary, Idempotency & Hit-Target Breaker:` Attack `0`, negative balances/stock, `id <= 0` inserts, duplicate reversals (`HTTP 409`), null/empty inputs, and CSS `z-index` pointer interception.
  - `O3 — Scope, Isolation & Invariant Auditor:` Verify zero cross-sandbox leaks, verbatim user-rule compliance, and zero `TODO` or toast-only stubs.

---

## Mode B — Two-Pass Frozen-Stage Check Council (Specifications, Architecture & Formal Audits)

1. **Freeze Stage First:** Copy target drafts into a frozen stage folder (`checksN/stageN/`) so every voice inspects identical bytes.
2. **Alternate Lens Sets Across Consecutive Rounds:**
   - **Lens Set A:** (1) Claim strength, (2) End-to-end flow trace across components/seats, (3) Cross-file consistency, (4) Context/sandbox leak scan, (5) Orchestrator/bridge duty check.
   - **Lens Set B:** (1) Verbatim user words (cuts marked `[…]`), (2) Fit to `sq-distortion-check`, (3–6) Role-mirror readers (each reading *only* what that target role/component receives), (7) Adversarial boundary/leak probe.
3. **Second-Reader Refutation Pass (Mandatory Before Editing):**
   - Spawn fresh second-readers on every High/Medium finding to attempt refutation against the exact cited `file:line`.
   - Report **both** counts to the user (raw findings raised vs. post-second-reader confirmed findings).
4. **Convergence Rule:** Stop only when **two consecutive rounds (one Set A, one Set B) confirm `0` High and `0` Medium findings**, with the unexecuted check list reported each time, and a fresh diff-reader has audited the final diff.

---

## Standard Council Voice Prompt Template

Include these exact constraints in every council subagent prompt:

```text
ROLE: Independent Council Voice [<ID>: <LENS_NAME>]
APPLY SKILL: sq-distortion-check (Purpose why=, Recount, Seams, Boundaries, Claim Strength)

TARGET FILES (READ-ONLY):
<explicit absolute paths>

RULES:
1. Read ONLY the listed files. Do not edit files, start servers, access external networks, or spawn sub-agents.
2. Cite exact `file:line` and quote the exact line for every finding. Never invent APIs, counts, or quotes.
3. Rate each finding High (breaks correctness, safety, user rule, or causes stall/leak), Medium (misleading seam or unowned duty), or Low (wording/polish).
4. Keep total output <= 900 words: (a) 1-paragraph thesis, (b) numbered findings ranked by severity with `file:line` + concrete check/fix, (c) explicit "Not Checked" list, (d) 1-line SQ distortion log.
```
