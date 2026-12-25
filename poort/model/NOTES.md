# Model adapter

`import { chat, ChatError } from './adapters.mjs'`

`await chat(route, messages, { signal })` gives the answer as text, or throws a `ChatError`. Its `message` is safe to show, and its `code` is one of: `bad-request`, `too-long`, `not-set-up`, `unreachable`, `busy`, `occupied`, `asleep`, `uncertain`, `timeout`, `aborted`, `cut-off`, `empty`, `bad-reply`. One question is one call: no second try, and no switch to the other model.

Keep `sol_helper.py` beside `adapters.mjs`.

## Settings (environment of the server)

| Name | Meaning |
|---|---|
| `FIDELITY_SMALL` | empty or `ollama`: Ollama at 127.0.0.1:11434 with `qwen3.5:0.8b`. `llama`: llama.cpp at 127.0.0.1:8080. |
| `FIDELITY_SOL_DIGEST` | the full digest (64 hex characters) of the one model that may be asked on the big PC. |
| `FIDELITY_SOL_CLOCK` | the resident program's clock file on the big PC, relative to `LOCALAPPDATA` there. |
| `FIDELITY_SOL_HOST` | optional: another OpenSSH alias. Default: `fidelity-sol`. |

`sol` stays off until the digest and the clock are both set. Keep their values in the server's private settings, not in the repository. The alias, key and known host belong in the user's own OpenSSH settings. An unknown host key is refused, and no password is ever asked for.

## Bounds

- Klein uses a 4,096-token window, up to 900 reply tokens and a 120-second timeout.
- Sol uses the open window, up to 1,400 reply tokens and a 90-second timeout.
- Both reserve 256 tokens for formatting and count UTF-8 input bytes as a conservative Qwen estimate. If fewer than 128 reply tokens remain, the request is refused.
- An answer that was cut off is refused, not shown.

## What sol will not do

The helper requests a chat only after seeing the pinned model in memory with at least five seconds left, using that window size. It refuses when the resident program is active, the guard is held, the clock is missing or unrecognised, or another model is loaded. The checks and the Ollama call are separate. If the model leaves in between, Ollama might reload it. The helper sends the conversation on stdin and makes no deliberate file writes. Closing the link ends the helper. The underlying inference may finish later.

The small client and Sol helper limit requests to seven messages. The portal applies tighter byte limits before calling them. The private clock path and model pin are supplied by the operator. No remote model is called merely by starting the app.

## Tests

`node --test` in this folder. Everything is a stand-in on this computer. The helper's tests need Python 3; set `PYTHON` to its path if it is not on the PATH. Without Python they are skipped, and the report says so.
