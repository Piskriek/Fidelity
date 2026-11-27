---
name: reduce-regrow
description: Work bidirectionally from a system to a compact purpose and invariant seed, then regrow detail and check it against evidence. Use for complex specifications, code audits, or developing a design from an explicit seed.
---

# Fidelity reduce ↔ regrow

Fidelity's intended process is more than a static checklist: reduce a system to the purpose and constraints that matter, then regrow useful detail from that seed without silently discarding those constraints. Pair the process with the SQ and council guidance, actual tests and the owner's decisions. See `docs/FIDELITY_AI_MODE.md` for the executable reference and its limits.

## 1. Reduce: find the seed

- **R0:** write the purpose in one clear sentence and name a falsifiable test. If either is uncertain, mark it as a question, not an established truth.
- **R1:** name at most seven essential elements as concise noun–verb phrases. Record inputs, outputs and dependencies when the source or owner specifies them; do not invent a topology to fill a gap.
- **R2:** for each element, record state, units/ranges, constants, operators, interfaces and testable invariants. Cite the source and write each rule's `why=` in at most six meaningful words. Mark unknowns as unknown.
- Preserve source locations, omitted sections and uncertainty. A compressed card is useful only if a reader can distinguish an invariant from a guess.

`python tools/fidelity_fractal.py reduce --input <file> --depth 2` extracts bounded **candidates**, not verified semantic truth. It uses explicitly labeled prose for purpose; an absent or ambiguous purpose is a gap, not a first-line guess. `--purpose` and `--falsifiable-test` let the operator supply unverified R0 fields. Recognized candidates are retained within the limits; if a budget is exceeded the command asks for a split instead of silently dropping candidates. Rule lines are kept whole, but purpose and finding excerpts can still be truncated and flagged. This does not establish coverage of unrecognized rules or meaning. For a deliberate seed, author a `fidelity-invariant-card-v1` JSON file like `tools/examples/thermal-battery-card.json`, then run `python tools/fidelity_fractal.py seed --input <card> --output <seed>`. The authored card's assertions are still unverified.

## 2. Check the seed and the original

Use executable probes and primary evidence when available. The full human/agent review includes these 13 lenses; the Python tool reports which of them it only partially checks or cannot execute:

1. **Recount:** stated totals and lists.
2. **Sums and identities:** exact arithmetic and required equalities.
3. **Units:** dimensions and representations across each operation.
4. **Positivity and monotonicity:** floors, signs and direction of change.
5. **Breakers:** empty, zero, negative, NaN, infinity and invalid inputs.
6. **Examples versus caps:** fixtures and samples against declared constraints.
7. **Reachability:** intended extrema against clamps and gates.
8. **Budgets:** worst-case payload, memory, runtime and process counts.
9. **Boundaries:** values below, at and above each threshold.
10. **Seams:** producer and consumer names, shapes, units and ownership.
11. **Homes and build order:** paths, entry points and dependencies.
12. **Numeric precision and width:** float comparison, overflow and underflow.
13. **Evidence:** identify which claims are measured, tested, inferred or unsupported.

A pattern match or checksum is not a proof. Verify each consequential finding in its original context before changing code or documentation.

## 3. Regrow: add detail without losing the seed

Give a fresh reader only the reduced card and a narrow task, then expand interfaces, state/guards and verification obligations in stages. Compare the result with the original **after** that reader has derived its version. Record:

- **GAP:** a needed decision or test is missing or unknown.
- **CONFLICT:** a sourced rule and its reconstruction disagree.
- **UNSUPPORTED:** a claim lacks evidence sufficient for its strength.
- **ORNAMENT:** material appears unnecessary; establish that it serves no requirement before removing it.

`python tools/fidelity_fractal.py regrow --seed <seed> --target-fidelity 3` sends only the seed core and prior layers to child Python processes. It returns declared interfaces, candidates, gaps and review obligations. An explicitly structured bounded-integer store can also produce an executable R3 plan; `verify-runtime` runs its boundary cases and `run-runtime` executes a transition through the fixed interpreter. See the [guide](../../../docs/FIDELITY_AI_MODE.md#reduce-regrow-and-run-a-bounded-system); arbitrary prose or model output does not become executable code. `cycle` compares retained candidate lines and regrown fields to the source and seed; it cannot semantically compare omitted content or model proposals. A seed can contain verbatim source excerpts; subprocesses share filesystem/environment access, so this is not a security sandbox. A Python child process is **not** an independent model context. If a genuine fresh-reader/subagent context is unavailable, say so and treat the review as non-independent rather than claiming convergence.

A trusted external model command can be supplied explicitly with `--llm-cmd` or `FIDELITY_LLM_CMD`; it receives the documented `fidelity-model-task-v1` stdin contract. Outputs are proposals, not verified facts. Reduction sends the selected command the original source and seals its unverified model proposal into the seed; regrowth sends the seed and previous layer. The proposal may quote source, and a provider may retain its own context, so confidentiality and independence are not guaranteed. The optional HTTP adapter and privacy requirements are documented in `docs/FIDELITY_AI_MODE.md`.

## 4. Return and stop honestly

Report the R0/R1 ladder, findings with source locations and evidence, what was actually tested, unexecuted checks, and whether independent review ran. Do not declare zero defects, measured fidelity, or universal truth from the absence of a regex match. When product values or unverified assumptions affect a decision, carry the question back to the owner. The council scaffolder's loop is `ASK → DECISION → CHANGE → NEWS BACK`; a response is not landed until its recipient's use or feedback is known.
