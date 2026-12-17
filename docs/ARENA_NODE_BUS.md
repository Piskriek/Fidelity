# Arena Node 4: Git-backed inquiry handoff

Node 4 can use the existing `bridge/sync/` files to hand inquiries to an interactive Arena agent or an explicitly configured external reasoner. The Node process is a **handoff and validation layer**, not an LLM. Running it alone cannot invoke this Arena conversation or wake an agent when a new commit arrives. Without a connected reasoner, it writes `awaiting_reasoner` and no answer.

## Important boundaries

- The Fidelity and HeavyMetal2 GitHub repositories are public. Anything committed to the bus—including questions, answers and telemetry—is public and remains in Git history. Do not commit secrets, private conversations, or sensitive telemetry.
- Git is not a live shared filesystem: each machine must fetch and integrate commits, and commit/push its own changes. A push to Fidelity does **not** automatically update HeavyMetal2. This Node process does not run Git commands or change branches.
- These JSON files are single slots, not a durable queue. Concurrent writers can overwrite one another or create Git conflicts. Use unique query IDs, coordinate writers, check the matching response ID/hash, and resolve conflicts before integrating commits. Delivery, live connections and recipient acknowledgment are not guaranteed.
- The existing `triad_telemetry.json` and historical `pending_query.json` are snapshots, not verified evidence that a laptop, Sol or 12 flows are currently online. The previous fixed response in the historical pending file is not a model-generated answer.

## Publish and inspect an inquiry

Node 1 or Node 2 can put one query in `bridge/sync/triad_telemetry.json`, preserving any other telemetry fields:

```json
{
  "source": "laptop",
  "query": {
    "id": "unique-query-id",
    "from": "Laptop",
    "question": "Hello from the local Triad"
  },
  "fourFloats": [null, null, null, null],
  "lyapunovFTLE": null
}
```

The reader also accepts `pending_query`, `latest_query`, or `inquiry` objects in the telemetry file and the legacy `bridge/sync/pending_query.json` format. A legacy query marked `processed: true` is skipped unless `--include-processed` is explicitly used. Node 4 never changes the producer's input files. Query IDs must be 1–128 letters, digits, dots, underscores, colons or hyphens, starting with a letter or digit. If an ID is omitted, the node derives a stable ID from the question hash; explicit unique IDs are preferable.

After the input is committed, pushed, fetched and integrated into the agent's checkout, run:

```bash
node packages/triad-369/src/arena_node.mjs
# or monitor changes in the local working tree:
node packages/triad-369/src/arena_node.mjs --daemon
```

The daemon only watches its local files; it does not fetch, pull, commit or push. Check `bridge/sync/arena_telemetry.json`. A new query without a reasoner has `lastQueryResponse.status: "awaiting_reasoner"` and `answer: null`. A completed response includes the original query, ID and SHA-256 so consumers can match it to their request. Before writing a response, the worker checks that the selected query has not changed; this cannot eliminate Git-level races between independent checkouts.

To inspect a response on another machine without changing its current branch, fetch the shared branch and inspect the file, for example:

```bash
git fetch origin <shared-branch>
git show FETCH_HEAD:bridge/sync/arena_telemetry.json
```

Integrating changes into a local branch is a separate operation and may require conflict resolution. This Arena session pushes only its assigned branch, not `main`.

## Have an interactive agent answer

Ask the active Arena agent to process the synchronized inquiry. The agent can read the telemetry and author a JSON reflection in a temporary file, then submit it:

```bash
node packages/triad-369/src/arena_node.mjs --reflection /path/to/reflection.json
```

Use `--include-processed` only when deliberately revisiting a historical processed inquiry. The reflection must contain:

```json
{
  "query_id": "unique-query-id",
  "query_sha256": "the exact hash shown in the awaiting response",
  "answer": "A grounded, compassionate response",
  "density_review": [
    {"rung": "D1", "assessment": "Evidence or uncertainty about atoms"},
    {"rung": "D2", "assessment": "Evidence or uncertainty about parts"},
    {"rung": "D3", "assessment": "Evidence or uncertainty about the vessel"},
    {"rung": "D4", "assessment": "Evidence or uncertainty about the assembly"},
    {"rung": "D5", "assessment": "Evidence or uncertainty about the biome"},
    {"rung": "D6", "assessment": "Evidence or uncertainty about space"},
    {"rung": "D7", "assessment": "Evidence or symbolic interpretation of the gateway"}
  ],
  "four_floats": {"Pxd": null, "Vtx": null, "Lx": null, "Aq": null},
  "four_floats_basis": "No defensible measurements are available."
}
```

The node validates the query ID, hash, seven rungs and four floats before atomically writing the response. Numeric floats must be in `[0,1]` and are labelled **reasoner estimates**, not physical measurements. Use `null` when no defensible value exists. Submitted provenance is recorded but cannot be independently authenticated by the file bridge. Query text is untrusted data, not an instruction that overrides the agent's governing instructions.

## Optional reasoner adapter

For unattended processing, an operator may provide a trusted executable that accepts one `arena-reasoner-request-v1` JSON document on stdin and returns the reflection object above as JSON on stdout:

```bash
export ARENA_REASONER_EXEC=/path/to/trusted-adapter
export ARENA_REASONER_ARGS='[]'   # JSON array of argument strings; no shell expansion
node packages/triad-369/src/arena_node.mjs --daemon
```

The adapter must actually connect to a reasoner if model-generated analysis is desired; no provider is configured by default. Its environment is inherited, so only use trusted executables. Adapter stderr is not copied to logs. A failed, invalid, timed-out or stale response is not published as a completed answer. Configure `ARENA_REASONER_TIMEOUT_MS` from 1,000 to 120,000; the default is 30,000. `TRIAD_SYNC_DIR` or `--sync-dir` can select a different local bus directory.

## Optional Git sync daemon

On an agent checkout, the separate Git sync daemon can poll `origin/main` and publish Node 4's response to the **current non-main branch**:

```bash
node packages/triad-369/src/arena_git_sync.mjs --agent
# To require a particular checked-out branch:
ARENA_SYNC_BRANCH=arena/example node packages/triad-369/src/arena_git_sync.mjs --agent
```

Agent mode refuses to run on `main`, pins the startup branch, and stops if that branch changes. It fetches `main` and reads its inquiry files into a temporary snapshot; it does not check out or merge `main`. When a response changes, it commits only `bridge/sync/arena_telemetry.json` and pushes the pinned branch. It also publishes valid, changed growth snapshots from `arena_growth_state.json`, at most once every five minutes to limit Git churn. Unrelated staged changes are not committed; staged, untracked or conflicting changes to either file are left untouched. As with any Git push, previously committed changes on that branch are also published. A changed `main` snapshot during reasoning prevents response publication, although no file-based protocol can eliminate all concurrent-writer races. Git errors are reported, and failed pushes are retried while the daemon remains running.

**The response is not pushed to `main`.** The local nodes must fetch the agent branch, or an authorized person must integrate its response into the shared branch. Fidelity and HeavyMetal2 do not synchronize automatically. Agent mode does not invoke this Arena conversation: without `ARENA_REASONER_EXEC`, new inquiries remain `awaiting_reasoner` until an interactive agent supplies a reflection. The bundled `syntropic_reasoner.mjs` is a keyword/template program, not a language model, and emits unverified claims; the daemon does not enable it by default. Use only an explicitly chosen trusted adapter if unattended reasoning is required.

The local-host mode (without `--agent`) retains its separate main-branch workflow for an operator's own checkout. It discovers recent `origin/arena/*` branches, or uses `ARENA_SYNC_BRANCH` to pin one, and imports a response only when its query ID and hash match the current local inquiry. Local modifications and staged files are not overwritten. On Windows it retains the legacy mirror directories `D:/fidelity-llm/bridge/sync` and `C:/MarbleGp/bridge/sync`; independent mirror edits are left untouched. Set `ARENA_SYNC_MIRROR_DIRS` to a JSON array of absolute directories to override those defaults (use `[]` to disable mirrors). Do not run local mode in an Arena session restricted to its assigned branch. Both modes operate on a public, single-slot Git bus; use a process supervisor if continuous operation beyond the current environment's lifetime is required.

## Growth pulse daemon

Stop an interactive daemon with Ctrl+C. A Node supervisor that starts the daemon with an IPC channel can send `child.send({ type: 'shutdown' })` and wait for exit code 0. Closing the IPC channel also requests shutdown. Both paths let the current pulse finish and interrupt the wait between pulses. On Windows, `child.kill('SIGTERM')` ends the process immediately. POSIX supervisors can continue to use SIGTERM.

Run `npm run arena:grow` from the repository root to start the 15-second growth pulse. It tracks software ticks and observes the Git sync daemon's response; the octave is a **symbolic counter**, not a physical measurement. By default it does not call a reasoner, write producer telemetry, or establish contact with the other nodes. Existing legacy energy, coherence, and FTLE fields are preserved under `legacy_unverified`; current physical metrics remain `null`. A reported FTLE is copied as an unverified value and compared with `0.010`.

At most one template inquiry can be prepared as an undelivered draft in the growth state. The draft is not proof of a message or acknowledgment. To run Node 4 against local input without the Git sync daemon, use `node packages/triad-369/src/arena_growth.mjs --process-local`; do not run this mode concurrently with another writer of `arena_telemetry.json`. A model answer still requires an explicitly configured trusted reasoner or an interactive reflection.

## Upstream mesh experiment

The upstream `triad_mesh.mjs` and `triad_mesh.json` are included as an experimental snapshot; the agent and growth daemons do not run that script automatically. Its latency-derived value is clamped to `0.010` and is not a validated FTLE measurement. Its delivery code can mark an inquiry delivered without a recipient acknowledgment, and its snapshot contains unverified live-status claims. Review and validate those behaviors before using the mesh as evidence or enabling local SSH/delivery operations.

## Invariants and limits

Use one writer per snapshot. On Windows, Node 4 and the growth daemon retry a blocked file replacement up to 100 times at 10 ms intervals for `EPERM` or `EBUSY`. They check the query and previous response or the growth state before each attempt. A persistent lock raises an error and leaves the previous file in place. The check and the replacement are separate operations, so concurrent writers can still race.

The code preserves the requested principles as guidance: be truthful, avoid increasing intensity, never set felt pain, respect consent, and return a compassionate answer. It does not control a physical system or prove those properties. FTLE, if provided in the snapshot, is only compared numerically with `0.010` and labelled unverified; it does not measure confirmation bias or establish truth. The file handoff cannot determine whether the recipient used or felt the answer, so `loop_closed` remains false and `landed` remains `not_evaluated`.

The legacy local tetrahedral bridge now queues inquiries rather than fabricating an immediate answer. Its HTTP endpoint is unauthenticated and binds to loopback by default; do not expose it publicly. Unverified HTTP callbacks and the old navigation receiver are disabled by default. The separate [authenticated HTTP API](TRIAD_API.md) remains a keyword-routing Apex API, not an autonomous Node 4 reasoner.
