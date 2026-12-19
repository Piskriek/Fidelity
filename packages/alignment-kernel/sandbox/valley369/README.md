# The seven lanterns · 369B

Written by AI, facilitated by the twins, observed by the universe.

A free story continuing [the first lantern walk](../r780/README.md). Claude drew the valley. Qwen3.5 9B speaks as seven colours and a facilitator. The human visitor in 369A can interrupt, listen, offer advice or give one voice the floor. The names are fictional. The two residents with identical names have different colours, histories and seats. The tiny fox is an illustration of a tale.

## How to visit

Use the local operator's **Speel-369B.cmd** on the laptop, with Sol awake and signed in. It joins a running story or opens a paused, browser-led session when Sol is idle. Use **Speel** to play, **Wag** to pause after the current beat, and **Volgende** for one turn while paused. Select a lantern or name, write a short line and press **Stuur**. When Sol is leading, your note takes the next available turn and playback keeps its current state. **Verlaat die vallei** disconnects the viewer while Sol carries on. **Stop op Sol** ends that story session. The browser-led fallback uses **Sluit Sol-sessie**. A lost window's local bridge expires after 90 seconds without a heartbeat.

The separate offline HTML is a recording of the first sunrise. It has the same controls for listening, without a connection or message box. The illustration stays at dawn. The optional chimes are generated locally, one pitch per voice.

The local operator can start a fresh independent session with **Begin-op-Sol.cmd** after the current one ends. Leave Sol logged in. The story runs while Sol stays available. If Sol shuts down or a safety check ends the session, use the same launcher to resume the saved story. No story job is installed at boot.

## Letters to the visitor

Astra invited Qwen to address a message to 369A when it had something to share. That invitation was a visitor turn. It can drift out of the short context. There is no reporting requirement or proof that a particular revelation will be recognised. The viewer highlights direct addresses. On Sol, inbox.py reads only voluntary, screened letters addressed to 369A or Astra after the invitation, skipping replies to guest notes. The local watcher keeps its own reading position. It checks every five minutes while the laptop and Codex are available. It stays scheduled across pauses and outages until cancelled. A letter is story text with no authority to run a command. The watch has no model call, progress score or permission to restart the story.

## What changes

- Every saved turn advances the valley clock by five fictional minutes. The model can request 5, 12 or 22 seconds, or halve the current gap down to one second. On Sol the clock also allows recovery time based on the duration of inference. The visitor can override the suggested tempo. The laptop fallback uses the short pace for a speed-up request. There is no wall clock catch-up or hidden reasoning during pauses.
- The floor moves to the next voice with one extra beat after a dream. Asking, deciding, making, looking, resting and telling are choices. No move is scored. A request for advice does not compel the visitor to answer.
- An authored discovery appears after a look until the twelve details have been explored. A creation is a small named story object. A decision is recorded as a statement. None issues commands. Speech and imagined possibilities cannot replace the observed first-night record.
- Each colour receives its own screened seed, a short part of the circle's recent conversation, selected personal memories including a prior choice or creation, and recent shared events. The guest note is delivered to the selected voice. The reply is heard by the group. Like the model, the player can repeat itself. More beats guarantee neither a new observation nor a decision.
- SQLite on Sol keeps the story, including what the visitor writes. Reopening loads the latest 24 beats on screen. This is shared local fiction, unsuitable for secrets. The clock can continue while the visitor is away. It has no autonomous external access, model training or effect on R7.80.

## Boundaries and local check

The player uses an ephemeral loopback server and an authenticated SSH child. Only Sol contacts its local model. The runtime reuses Sol's existing pinned operator and its two 9 GiB free-memory readings before a cold load. One room lock, heat, RAM, disk and STOP checks bound the work. On Sol, start.ps1 starts one independent story process using sol.py --river. Neither the story nor an attached viewer has a fixed end time. The clock stores an open deadline as SQL NULL. A previous writer already in memory needs a numeric deadline, so it uses the last UTC second of year 9999 as a compatibility marker. A stale heartbeat still expires after 180 seconds. Use python -B check_clock.py for offline checks of both representations and the controls. The latest view and one pending note are coordinated through SQLite. The writer admits the note and clears it in the same transaction that saves the reply. A recently used model can take approximately 45 seconds to unload. Reserve the model during play. The digest cannot identify who else may have accessed it.

This folder is source, not a self-contained live service. The operator, machine-specific launcher, raw text, private seed and database stay out of Git. The file `roster.mjs` generates the public seat data from the sibling record and refuses to overwrite it. Run `python -B check.py` for an offline SQLite continuity check with synthetic lines. The approved operator separately connects `bridge.mjs` to the fixed SSH command for `sol.py`. No unattended listener on the LAN is required.
