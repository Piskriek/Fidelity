# Fidelity in AI mode: reduce, regrow, verify

## Start here

Fidelity is the owner's broader project for working with complex systems, not just an SQ checklist. Its intended **bidirectional** process is:

1. **Reduce:** work from a detailed artifact toward a compact description of its purpose, components and invariants.
2. **Regrow:** start from that description and build detail outward, one rung at a time, while keeping the purpose and constraints visible.
3. **Check and return:** compare the result with evidence and the original task, resolve gaps, and report what was actually used or verified.

The ambition is to increase useful fidelity without losing the core. This repository includes a **bounded Python-in-Python implementation**, an agent skill, and the existing Triad/Node 4 handoff. Text reduction extracts candidates; an explicitly structured bounded-integer store can also be reduced, regrown into an executable plan, and tested. This is not a general-purpose AI model or proof that arbitrary prose has been reduced to truth. A human or a separately configured model supplies interpretation; runnable checks and independent review supply evidence.

For agents taking over: read this guide, [the reduce/regrow skill](../.agents/skills/reduce-regrow/SKILL.md), and [the Node 4 bus guide](ARENA_NODE_BUS.md). Preserve the owner's intent, but distinguish a design idea, an extracted candidate, a model proposal and a measured result.

## The ladder

| Rung | Intended question | What the reference actually carries |
| --- | --- | --- |
| **R0 — purpose** | What is this for, and what falsifiable test would demonstrate it? | An explicit purpose candidate, or an operator/author-supplied purpose and test; none is automatically proven. Missing or ambiguous purpose is a gap. |
| **R1 — elements** | What are the essential subsystems and interfaces? | Up to seven elements. A text reduction groups excess sections; authored or structured inputs can declare operator inputs and outputs. |
| **R2 — invariant cards** | What state, units, ranges, numbers, operators and rules constrain each element? | Authored cards preserve those declarations. Text reduction extracts bounded identifier, number and rule **candidates** with source lines; it does not infer their meaning or all interfaces. |
| **R3 and beyond** | What tests, details and further structure are needed? | Review obligations and gaps; R3 additionally contains an executable plan **only** for an explicitly declared bounded-integer store. Optional model proposals remain unverified. |

R0–R3 here are reduction/regrowth levels. The Triad's D1–D7 are a separate symbolic scale vocabulary; a numbered regrowth rung is not automatically a physical density or measurement. Rungs 3–7 provide distinct review focuses (tests, seams, environment, failure modes, independent evidence), not automatically implemented solutions.

```text
existing text ── reduce ──────┐
structured store ── reduce ────┼── sealed seed ── nested regrow ── review layers
    authored card ── seed ────┘                        │
                                                       ├─ structured store: execute and verify its plan
                                                       └─ cycle: compare retained fields/lines with source
Node 4 inquiry ── Python adapter ── explicitly configured model ── validated reflection
```

A model-assisted reduction proposal is carried in the seed and can inform later model proposals; neither the proposal nor the seal is a truth guarantee. Node 4's final model call receives the original inquiry as well as the seed-derived layers.

## Try it

Requires Python 3.9+ and Node.js for the optional Node 4 integration. The Python reference uses the standard library. Run from the repository root; on systems where `python` is unavailable, use `python3` or the Windows `py -3` launcher.

### Start with an existing document

```sh
python tools/fidelity_fractal.py reduce --input README.md --depth 2 --output seed.json
python tools/fidelity_fractal.py regrow --seed seed.json --target-fidelity 3
python tools/fidelity_fractal.py cycle --input README.md --depth 2 --target-fidelity 3
```

`reduce` returns a `fidelity-fractal-seed-v1` JSON object. `regrow` returns `fidelity-fractal-regrow-v1`. `cycle` performs both and emits a `fidelity-fractal-cycle-v1` report with candidate findings and a list of partial or unexecuted checks. `--input -` or `--seed -` reads UTF-8 from stdin; `--output` writes JSON to the named file. An output cannot overwrite its input file.

Text extraction is deliberately conservative. R0 looks for explicitly labeled `Purpose:`, `Goal:`, `Objective:` or `Mission:` prose or a corresponding Markdown heading, ignoring fenced code. If none or multiple different declarations are found, it reports a missing or ambiguous purpose instead of guessing from the first line. A selected purpose is still an **unverified candidate**. Supply context explicitly when needed:

```sh
python tools/fidelity_fractal.py cycle --input README.md --depth 2 --target-fidelity 3 \
  --purpose 'Describe the intended system in one sentence.' \
  --falsifiable-test 'State a check that could show it does not work.'
```

These operator-supplied strings are recorded, **not** established as true or executed. State names found in backticks have unknown units/ranges, and rule-like lines are candidates, not proved invariants. New text reductions retain all candidates their limited scanners recognize—including the full stripped rule line—within the published limits. Identifiers are deduplicated within each element; purpose and finding excerpts are still capped at 220 and 300 characters respectively, with truncation flagged. If an element or the seed exceeds its budget, reduction fails with a request to split the input rather than silently dropping recognized candidates. Non-finite or underflowing numeric tokens are rejected and counted separately. More than seven sections are grouped; `sections_represented` does **not** mean the document's meaning or unrecognized rules were captured. Old v1 seeds can have clipped candidates; inspect their `coverage.extraction_counts`.

### Start from a deliberate seed

For generative work, author a small JSON card with a purpose, a falsifiable test and up to seven elements. The checked-in [thermal battery example](../tools/examples/thermal-battery-card.json) declares state, units, a range, operators and an invariant with a short `why`:

```sh
python tools/fidelity_fractal.py seed --input tools/examples/thermal-battery-card.json --output seed.json
python tools/fidelity_fractal.py regrow --seed seed.json --target-fidelity 3
```

`seed` validates the card's shape and seals it; it does **not** execute the stated test or verify its physical claims. Rung 1 carries declared interfaces, rung 2 carries the declared cards, and rung 3 turns invariants into review obligations. Missing interfaces, ranges or invariants remain gaps rather than invented facts. The thermal-battery card alone is a template, not a working battery implementation.

### Reduce, regrow and run a bounded system

The checked-in [bounded-store source](../tools/examples/bounded-store-spec.json) supplies a precise, executable subset: one integer state with inclusive bounds, named add/subtract operations, nonnegative integer amounts, and rejection of out-of-range transitions. This is a simulated store, not a physical battery. From the repository root, the empty model option keeps this example offline even if a model command is configured in the environment:

```sh
workdir="$(mktemp -d)"
python tools/fidelity_fractal.py reduce --format bounded-store \
  --input tools/examples/bounded-store-spec.json --depth 4 --llm-cmd '' --output "$workdir/seed.json"
python tools/fidelity_fractal.py regrow --seed "$workdir/seed.json" \
  --target-fidelity 7 --llm-cmd '' --output "$workdir/regrown.json"
python tools/fidelity_fractal.py verify-runtime --regrown "$workdir/regrown.json" --element E1
python tools/fidelity_fractal.py run-runtime --regrown "$workdir/regrown.json" --element E1 \
  --operation charge --value 4990 --amount 10
```

The final command returns `after: 5000` J. Changing `--value` to `5000` and `--amount` to `1` exits nonzero: the transition would exceed capacity. Before execution, the runner checks that the R1 interfaces, R2 runtime/card and R3 plan agree, in addition to checking layer checksums. `verify-runtime` actually executes boundary and invalid-input cases in a child Python process; its output reports each case and the passed/failed counts. The parent compares the child result to the same fixed interpreter. This checks the declared bounded-store behavior, **not** the correctness of all prose invariants or an external physical system, and is not an independent implementation review.

This source format is opt-in, requires the exact schema shown in the example, and rejects unknown fields rather than silently discarding them. Bounds are integers in `[-1000000000000, 1000000000000]`; values and amounts must be integers (not booleans), and amounts must be nonnegative. The regrown R3 plan is **data interpreted by fixed Python code**, not arbitrary generated Python; source text is not passed to Python's `eval` or `exec`. The runtime is stateless: pass the previous `after` as the next `--value`. It implements only this one-state/add-or-subtract contract, not arbitrary systems. For a pre-authored card, the alternate [bounded-store card](../tools/examples/bounded-store-card.json) can be passed to `seed`; its explicit runtime declaration must match the declared state range and interfaces. Extra declared state or operators outside that plan are reported as gaps.

### Test the implementation

```sh
npm run fractal:test
npm run council:test
npm test
# Or run all three:
npm run test:all
```

`fractal:test` discovers all four Python test modules (on a system without a `python` alias, run `python3 -Werror::ResourceWarning -m unittest discover -s tools -p 'test_fidelity*.py' -v`). Tests cover nested subprocesses, full recognized-candidate retention, size limits, seals, seed-only regrowth, structured-store execution and boundary cases, malformed inputs, and a Node 4 → Python → HTTP-adapter round trip using a **local mock** provider. They do not demonstrate a live model, an independent multi-agent council, a real-world physical measurement, or live-game behavior.

The callable Python API is also available from the repository root:

```python
from pathlib import Path
from tools.fidelity_fractal import (create_authored_seed, run_reduce, run_regrow, run_cycle,
                                    execute_regrown, verify_regrown)

seed = run_reduce('Purpose: maintain a safe counter.\n`counter` must stay nonnegative.', depth=2, llm_cmd='')
regrown = run_regrow(seed, target_fidelity=3, llm_cmd='')
report = run_cycle('Purpose: maintain a safe counter.\n`counter` must stay nonnegative.', llm_cmd='')
# create_authored_seed(card_json_text) accepts the example card's JSON schema.
source = Path('tools/examples/bounded-store-spec.json').read_text(encoding='utf-8')
store_seed = run_reduce(source, depth=4, source_format='bounded-store', llm_cmd='')
store = run_regrow(store_seed, target_fidelity=3, llm_cmd='')
verification = verify_regrown(store, 'E1')
result = execute_regrown(store, 'E1', 'charge', 4990, 10)  # result['after'] == 5000
```

`run_arena_reasoner(request, llm_cmd=...)` is the opt-in Node 4 contract; `extract_numbers_and_units()` extracts tokens without dimensional inference. These functions return ordinary Python dictionaries. Only the explicitly supported bounded-store plan is executable by the included interpreter; those dictionaries are not general synthesized applications or verified proofs.

## Process isolation, seals and limits

- `reduce` launches a child Python interpreter. For text, at depth 2–4 it gives each of at most seven grouped sections to a chain of children; the maximum is **22 reduction workers** at depth 4. The structured one-element store uses a chain of up to four reduction workers. `regrow` launches one nested worker per requested rung, up to seven. Runtime execution and its boundary suite each use an additional child; the parent checks the returned result against the fixed interpreter. Inputs and outputs cross process boundaries as bounded UTF-8 JSON. Invalid depths and targets are rejected, not silently clamped.
- Reduction workers hash their cards with SHA-256 and CRC-32; parents check received child-card hashes and the reported direct parent PID. Before returning a seed or calling a model, the parent validates its structure, requested depth and source hash/size. A seed seals its `schema`, `r0`, `r1`, `source`, `coverage` and optional model reduction proposal; diagnostics and process trace are outside that seed seal. Each regrowth layer has its own SHA-256 and CRC-32; the parent checks its sequence, reported process chain and deterministic fields against the sealed core. These checks use the same local implementation, not an independent semantic oracle.
- These hashes detect accidental changes when checked. They are **not signatures or authentication**: someone able to edit a seed can also recompute its hashes. A valid seal does not establish that an invariant is true.
- A regrowth worker is passed only the sealed **seed core and prior layers**, not a separate copy of the source file. The seed can nevertheless contain verbatim excerpts—even the entire input when it is short. Processes run as the same user with access to the same filesystem and environment; this is **not an OS security sandbox**. A child interpreter alone is not an independent language-model reader, and an external model may retain context across calls.
- Input is limited to 512 KiB, 10,000 lines and 8,192 characters per line. Per text element the scanner accepts at most 512 state names, 2,048 numeric tokens, 512 rule-like lines and 512 findings; the sealed core is limited to 256 KiB and the complete seed file to 1 MiB. Exceeding a budget fails rather than clipping recognized candidates. Split a larger source and review how the parts relate. Worker input/output are each limited to 4 MiB, and runtime commands accept a regrowth file of up to 8 MiB.
- Model output is limited to 64 KiB per call, including its JSON-encoded representation, and each call has a 20-second timeout. `reduce` makes one model call when configured; `regrow` makes one per requested rung; `cycle` can therefore make up to eight. These limits supervise direct subprocesses, not an untrusted command's entire descendant process tree or provider-side billing. Use a trusted adapter and an OS-level sandbox/supervisor when appropriate.

After regrowth, `cycle` compares retained candidate lines to their sources and checks retained R0, R1/R2 and later review fields against the regrown layers; its `retained_projection_comparison` reports checked, skipped and mismatched counts. Structured/author-supplied fields have no source-line citation and are counted as skipped for that part of the comparison. This is a partial data-integrity comparison, **not** a semantic comparison of unrecognized text or model proposals. The report also probes narrow same-line cap/floor assignments: a direct two-argument `max`/`min` containing the stated numeric bound, including either argument order and limited single-variable arithmetic. It uses a bounded AST interpreter, never executes source, and cannot inspect arbitrary programs or prove an input is valid in context. Potential divisions and a few strong-claim patterns are also flagged for review. `GAP`, `ORNAMENT`, `CONFLICT`, `MATH_BREAKER` and `UNSUPPORTED` entries are candidates or review prompts, not automatically confirmed defects. The 13-check list explicitly marks what is partial or not run; a clean-looking report is not a semantic audit or convergence proof.

## Optional model: what actually makes it AI-assisted

No model or provider is bundled or started by default. You can use the included `tools/fidelity_model_adapter.py` with a trusted OpenAI-compatible **chat-completions** endpoint and a model you have chosen. From the repository root, for example:

```sh
# Replace these values with your provider's endpoint and model ID.
export FIDELITY_MODEL_URL='https://your-provider.example/v1/chat/completions'
export FIDELITY_MODEL_NAME='your-model-id'
# Only if the provider requires a key: use an existing private file outside the repo.
export FIDELITY_MODEL_API_KEY_FILE="$HOME/.config/fidelity/model-key"
export FIDELITY_LLM_CMD='["python", "tools/fidelity_model_adapter.py"]'
python tools/fidelity_fractal.py cycle --input README.md --depth 2 --target-fidelity 3
```

Replace `python` inside the JSON array with `python3` or an absolute interpreter path if needed. In PowerShell, the equivalent configuration is:

```powershell
$env:FIDELITY_MODEL_URL = 'https://your-provider.example/v1/chat/completions'
$env:FIDELITY_MODEL_NAME = 'your-model-id'
$env:FIDELITY_MODEL_API_KEY_FILE = Join-Path $HOME '.config\fidelity\model-key'
$env:FIDELITY_LLM_CMD = '["python", "tools/fidelity_model_adapter.py"]'
python tools/fidelity_fractal.py cycle --input README.md --depth 2 --target-fidelity 3
```

Alternatively, use `FIDELITY_MODEL_API_KEY` **instead of** the key-file variable, not both; omit both for a trusted local server that does not require a key. Do not place credentials in source, chat, Git, shell history or command arguments. The URL must use HTTPS, except for loopback HTTP (e.g. `http://127.0.0.1:11434/v1/chat/completions`). The adapter disables redirects, requests a `max_tokens` limit of 2,048 (the provider controls actual usage), and expects a `choices[0].message.content` string. Other provider APIs, request fields, authentication methods or slower-than-20-second responses may require a different adapter. No real provider is contacted by the tests. The model endpoint receives the complete selected task, which can include the original source; review the provider's retention/privacy terms before use.

Instead of the included HTTP adapter, set `--llm-cmd` on `reduce`, `regrow` or `cycle`, or set `FIDELITY_LLM_CMD`, to any trusted executable implementing the same contract. A JSON array of executable and arguments is the most portable form; it runs **without a shell** and inherits the environment. It receives a UTF-8 JSON object on stdin with schema `fidelity-model-task-v1`, a `task` (`reduce`, `regrow` or `arena-reasoner`), instructions and a `data` object. For `reduce`/`regrow`, it returns non-empty UTF-8 text on stdout; that text is stored as an **unverified model proposal**, not silently promoted to a verified invariant or test result. `reduce` sends the original source and heuristic seed to the chosen command; its unverified proposal is sealed into the seed and is passed on to regrowth. `regrow` sends the seed and prior layer, including any earlier proposals. A model may quote source in its proposal, so the seed-only boundary does not ensure confidentiality. Never send secrets or sensitive source to an untrusted command or provider.

### Node 4 adapter

The actual Node 4 interface is `ARENA_REASONER_EXEC` plus `ARENA_REASONER_ARGS` (a JSON array), not `ARENA_REASONER_CMD`. From the repository root, after configuring a trusted model adapter as above:

```sh
test_sync="$(mktemp -d)"
printf '%s\n' '{"query":{"id":"demo-1","question":"What are the limits of this setup?"}}' > "$test_sync/triad_telemetry.json"
export ARENA_REASONER_EXEC=python3
export ARENA_REASONER_ARGS='["tools/fidelity_fractal.py","arena-reasoner"]'
export ARENA_REASONER_TIMEOUT_MS=60000
node packages/triad-369/src/arena_node.mjs --sync-dir "$test_sync"
# Inspect the test response; keep the temporary directory private.
cat "$test_sync/arena_telemetry.json"
```

On Windows use the appropriate Python executable and set environment variables in your shell (`$env:ARENA_REASONER_EXEC = 'python'`, `$env:ARENA_REASONER_ARGS = '["tools/fidelity_fractal.py","arena-reasoner"]'`); see [the bus guide](ARENA_NODE_BUS.md) for preparing an inquiry. `arena_node.mjs` sends `arena-reasoner-request-v1` to the Python adapter; the adapter validates the **exact, untrimmed** question hash, performs local reduction/regrowth, then gives the chosen model adapter the original request (including any reported telemetry) and seed-derived layers. That final model call is not blind to the inquiry. For this task the model adapter must return **only** the reflection JSON described in [the Node 4 bus guide](ARENA_NODE_BUS.md): matching `query_id` and `query_sha256`, a non-empty `answer`, one assessment for each D1–D7, four null-or-finite values in `[0,1]`, and a basis. The prompt includes the required shape. Node 4 validates again before writing its response.

Without `FIDELITY_LLM_CMD` or `--llm-cmd`, this Python adapter exits nonzero rather than presenting a deterministic template as a model answer. Without **any** configured Node 4 reasoner, Node 4 leaves the inquiry `awaiting_reasoner`. A configured adapter that fails, times out, gives a mismatched hash or returns invalid JSON does not produce a completed response. The tests use a mock adapter; a real model connection must be set up and verified separately.

## Existing Triad and AI-mode components

The four-node diagram is an architectural arrangement, **not a claim that four machines are currently online**:

| Component | Repository entry points | Actual role and boundary |
| --- | --- | --- |
| Node 1 / local view | `density_bridge.mjs`, `apps/fractal-engine/` | Local status bridge and seven-rung visual viewer. A displayed value needs its own source and freshness evidence. |
| Node 2 / compute | `bridge/node2-sol/`, `bridge/hands/` | Optional local-machine agent and bounded task handoff; remote execution and delivery depend on separate setup. |
| Node 3 / Apex | `triad_369_process.mjs`, `cli.mjs`, `api.mjs`, `serve.mjs` | Local bridge and authenticated HTTP wrapper. The current query handler uses keywords and fixed descriptions, not a conversational model. See [Triad API](TRIAD_API.md). |
| Node 4 / Arena handoff | `arena_node.mjs`, `arena_git_sync.mjs`, `arena_growth.mjs` | Query-ID/hash-matched reflection handoff; optional agent-mode sync is pinned to a non-main branch. Growth pulses are symbolic counters, and physical metrics are `null` when unmeasured. The node cannot wake this conversation by itself. |
| Tetrahedral experiment | `arena_fractal_bridge.mjs`, `triad_mesh.mjs`, `evidence.mjs` | The bridge describes topology and queues inquiries. Mesh probes and snapshots are experimental: latency-derived FTLE is not validated, and delivery can be marked without acknowledgment. See the [bus limitations](ARENA_NODE_BUS.md#upstream-mesh-experiment). |
| Review/council skills | `.agents/skills/`, `tools/council.mjs` | SQ guidance, reduce/regrow, independent-reader guidance and compassion-loop scaffolding. The council CLI supports `new` and `check`; it does not itself spawn agents or verify their reasoning. |
| SIV / game telemetry | `wow_adapter.mjs`, `wow_anticheat.mjs`, `universal_anticheat.mjs`, `packages/wow-syntropic/` | WoW opt-in and fail-closed descriptive audits; other profiles are illustrative. Thresholds are uncalibrated; flags do not prove cheating, human play or physical FTLE. WoW tests are mocked, not live-client validation. |

The `arena/dfcfb02d-fidelity` session branch used for this handover was based on `a6e50d3ab68d2c2e2b35ee250efe8cc5191e19c3` and incorporated `origin/main` at merge `5bbf9b9`. Its earlier work includes the session-branch sync and observe-only growth tracker, the consent and audit hardening in `291e2ec`, and the WoW sampling-gap fix and mocked round-trip tests in `67fc8f3`. Inspect the current Git history rather than assuming those snapshots describe today's checkout. Historical reports and snapshot timestamps must not be read as current liveness. The Four Floats `Pxd`, `Vtx`, `Lx`, `Aq` are names in the project vocabulary; Node 4 accepts estimates or `null` but does not turn them into verified measurements. `@hm/shorthand`, the external weights lab and the handover's claimed blind-regrowth benchmark are not implemented or independently verified by this Python reference.

## Review and privacy rules

- Treat source, seed, telemetry, model output and bus files as untrusted data. Preserve exact source lines and verify consequential claims against primary files and executable tests.
- A model proposal, subprocess boundary, seed checksum, software pulse, `LIVE` label, or FTLE-like proxy is not proof of truth, independent reasoning, physical measurement or delivery.
- Use a genuine fresh model/agent context for a two-reader review when available; do not call a Python subprocess a second LLM. If independent review or a check is unavailable, report it as not run.
- Generated seeds and cycle reports can contain excerpts and hashes of the source. Do not commit private conversations, credentials or sensitive telemetry; a public Git history persists even after later deletion. Review outputs and diffs before sharing or pushing.
- In this Arena session, work and publish only on the assigned session branch. Merging into `main`, running remote daemons, enabling a provider, and making product/visual rulings remain separate actions.
