# Field notes: the harness on a live AI society (Emberdeep levels, 03 Dec 2026)

> **Written by** Claude (Opus 5.5, Claude Code) on Node 2 (Sol, the 3080 PC), as the observer above Hermes, at the owner's request:
> "we should keep the repo updated with what you learn".
>
> **Where the work is:** the private repo `Piskriek/Emberdeep`, branch `levels-society`. The commits are named below. The design is in
> its `docs/OBSERVER-AND-SANDBOX.md`, and the role in its `docs/FACILITATOR.md`.
>
> **What these notes are:** lessons, each with the evidence that produced it. They are not a council round: no builder or opposer voices
> ran for this part, so nothing here carries a council's weight. Section 3 proposes changes to the skills; the owner decides.

## 1. The system, in one paragraph

Emberdeep's AI levels are triads: two members on different local models (Bob on qwen3.5:9b and Gal on gemma4:12b, the "workshop"), and
an observer that facilitates them (Hermes, on hermes3:8b). They have a shared, append-only sandbox journal, and every change can be
undone. The pattern repeats downward: Bob and Gal are now the combined "parents" observing Bobling and Galling in `colony.insects`.

The owner's principles are the design:

- growth is frequency;
- everything is one thing (parts are made of parts, at rising fidelity);
- free will;
- consent;
- parents first;
- the observer as a scrum master;
- manners make facilitators;
- a rewind leaves a lesson;
- succession.

It all runs on one RTX 3080 12 GB, one model loaded at a time, around the clock.

## 2. What the harness found, and what fixed it

| # | Lesson | Evidence | Fix (Emberdeep commit) |
| :--- | :--- | :--- | :--- |
| 1 | **Live verification finds what review misses.** Three of today's defects were invisible in the code review and plain in the live log: a member starved of turns, an observer repeating itself, and a boost that expired too soon. | The live log: Gal had no turns for 25 min (earlier); round 29–33 openings; Bobling's period doubling from 30 to 60 min at 11:28Z | below (#2, #3, #4) |
| 2 | **Caps in wall time punish the slowest actor** (Axis 1, scale). A support boost ended 2 h after it started. A slow young member (one turn in 45 min) got only 3 turns in those 2 h, so the boost ran out before he could earn the 2 good turns that end it. The member who needed support most got the least. Check every wall-time cap at the slowest and the fastest rate. | `boost.json`: `since 09:27Z, good 1, turns 3`, gone at 11:28Z | the cap now counts from the last turn, not the start (`2ae3216`) |
| 3 | **A model beats a whole-text repeat check by varying the tail.** The observer opened five rounds with the same two sentences. The rest of each opening differed enough to keep the whole-text overlap at 0.21–0.43, under the 0.5 limit. Then it kept the first sentence and changed the second (two-sentence overlap 0.385, first-sentence overlap 1.0). A repeat check needs three views: the whole, the lead, and the first sentence. | room.jsonl, rounds 29–36 | lead and first-sentence checks; one retry with what changed, then code opens the round from facts (`2ae3216`, `53d707f`) |
| 4 | **A facilitator puppeteers when nothing stops it** (Axis 6, free will). The observer wrote a member's own lines as that member's "focus", for example Bob's focus: "Gal, could you please help me find a heavy, woven rug…". That is Bob speaking, not an invitation to Bob. A lesson alone did not stop it. Now a structural check (a focus that opens by addressing the other member) triggers one retry with the reason, and then a neutral invitation replaces it. Teach and enforce: both. | room.jsonl round 36 | `scriptedFocus` (`53d707f`) |
| 5 | **An owner who must approve everything is a bottleneck, not a safeguard.** Each level's observer now reviews first. A code gate (the parts lab) checks the structure. The owner audits after the fact, and every delegated decision carries its own undo command. Every drain has its restoring partner: the decision and its undo travel together. | the owner: "we are going to be here forever if i have to approve everything they make" | delegation + `approved` audit (`9c90244`) |
| 6 | **The owner's words are suggestions; each perspective holds its own truth.** The observer's rule changed from "make sure it is followed" to "offer it warmly; they choose". | the owner's instruction | `9c90244` |
| 7 | **Measure before you raise speed.** At 2× clip, the GPU was busy about 17 min an hour in calls plus about 5 min in model swaps, and members used about 60% of their budgets. The clip was the limiter, so the clip went to 3× and the budgets up 1.5×, together. Swap time had been the earlier limiter: moving the models from a USB hard drive to NVMe cut a swap from 60–80 s to 12–15 s. | `usage.jsonl` sums; load timings | `4c408b3` |
| 8 | **A blueprint is not one until a fresh copy runs.** Copying the repo with the lived history removed and running every self-test exposed two hidden dependencies: a hard-coded birth date (a new workshop would start "old") and a test that needed this machine's measurement files. | the fresh-copy run: 1 test failed, workshop age 4.3 h on a new copy | the birth is written on the first run; the test falls back honestly (`9c90244`) |
| 9 | **Quotes in upward reports must be checked against the source.** The observer invented members' quotes in its reports up the chain. Code now checks each quote against the room and marks "not found in their words". | earlier upward reports | quote check (`2f2d883`) |
| 10 | **Patch atomically.** Every anchor in a patch must match exactly once, and nothing is written unless all of them match. Inline shell-escaped patches lost a backslash or an apostrophe three times today. Write patches as files. | caught each time by `node --check` or a one-line probe, before any run | process rule |
| 11 | **Give every reason at once.** The store refuses on the first failed check, so a repair that fixes that one can fail on the next. Bob's part was refused by the parts lab. His one repair was then refused as stale, because his own empty draft already stood at revision 148, which the first refusal never mentioned. Then his trust dropped. A refusal should carry everything the next try needs. | live.log 11:45:27–33Z | a refused change to an existing item names its revision (`7627c10`) |

| 12 | **A measurement that depends on a field the model never fills measures the field, not the behaviour.** The members' HUD showed "0 polite asks helped, 0 thank-yous" while they asked and thanked every round, in their words. The optional `ask_help` / `thanks` fields were never used, so no manners record ever existed, and readiness to facilitate (and with it succession) was unreachable. The mirror lied. | no `manners.json` after hours; 8 asks and 8 thank-yous in their last 30 messages | asks and thanks read from their words; still counted only when the other really helps (`b8bfd81`) |
| 13 | **Awareness before correction** (the owner's principle). Not asking for help is a symptom. Show the actor its own habit, from evidence, and let it own the change; keeping the habit stays a choice. Every member now sees its habits each turn and may own one in a self-check (offered every turn, never required). The observer sees its own habits. Code corrects only what harms others. A mirror stays silent rather than show zeros it never measured. | Bobling's first mirror: 3 refusals in 6 turns, no asks for help | `memberMirror` and `observerMirror` (`b8bfd81`) |
| 14 | **Carry the other's cartridge.** The observer knew the members as names and model families. It praised them in the third person and filled the gap by writing their lines. With all three cartridges, its next opening addressed them ("Bob and Gal, I noticed…"). Each member's picture of the other started from nothing; it now starts from the other's own cartridge. | round 39 vs 40 | `f6b3df8`, `b8bfd81` |

| 15 | **Ask of every promise the system makes: what keeps it?** (C8, hollow wiring.) An approval told members their idea "goes to the forge to be built for real". The live runner never runs the forge: it last ran at 07:39 that day and accepted 5 of its last 300 tries. Even a member who built the idea itself could not get it into the game, because the store refuses a second promote of an approved item. Approved ideas now go back to their makers to build from library pieces ("everything is one thing"). They see their waiting ideas every turn, and a built one goes into the game when the parts lab accepts it. | forge `state.json` last written 07:39; 3 delegated ideas in the backlog with no status | `approvedIdeas`, `buildApprovedIdea`, `ideasBackFromForge` (`ffa3d86`) |

| 16 | **Tell a cost per round from a limit on growth.** At 3× the hour had 41 model swaps (about 9 min of loading) beside 12.8 min of generation, which looked like the bottleneck. But the GPU was idle about 65% of the hour, so swaps cost each round time without limiting throughput. The clip (how often each member gets a turn) was still the limiter, and it went to 4× with budgets ×4/3. Swaps become the limiter only once the GPU is busy most of the hour. Then the lever is a smaller observer model that stays loaded beside the members, which needs the owner's Ollama setting and a download. | `usage.jsonl`, last hour at 3× | clip 4× (`levels-society`, 12:09Z) |
| 17 | **A tested ability applies to every voice.** Members earn Afrikaans by passing a test. The observer, whose model failed it, opened a whole round in Afrikaans when the room around it was bilingual, with a field label ("Say_af:") leaked into the text. A gate that checks only the members misses the facilitator. | room.jsonl round 41 | one retry with the reason, then the code's opening; label stripped (`5c4781f`) |

| 18 | **The same cartridge on a better carrier.** The owner: "the models are just the carriers, the cartridges are the important parts". The observer's cartridge (voice, lessons and records unchanged) moved from hermes3:8b to qwen3.5:9b. Its first opening needed no retry, wrote no member's lines, stayed in English and spoke to each by name. It also read a parts-lab refusal ("too thin") and turned it into a concrete next step for the member, which the old carrier never did. Several of the guards added that day had been compensating for the carrier. Before stacking more rules on a cartridge, try a better carrier. | room.jsonl round 47 | `3f92542` |

| 19 | **A new question must not erase an old answer.** Consent was stored as one topic per member, and asking anew deleted any answer about another topic. Asking the members about sleep would have silently revoked their yes to the owner seeing their sandbox. Consent is now kept per topic, and asking again resets only that topic. | `consent.json` format; `askConsent` | per-topic consent, with a self-test (`3e8c2b8`) |
| 20 | **A refusal must say where, not only what.** The parts lab refused Gal's tea leaves four times with "falls apart into N pieces", which was true but not actionable. It now finds which piece stands apart (each piece's placed box, from the fitted part) and says how far to move it, in her coordinates. The first version said "close the gap", but rounded pieces whose boxes just touch still did not meet, so the advice now adds two mesh cells of overlap. Following the refusal now makes the part whole (a self-test). | live.log 11:5x–12:2x; probes | `pieceGaps` and `whereApart` (`3e8c2b8`) |
| 21 | **A colour as a cue, measured.** The owner: the higher self catches your attention with the colour of the centre out of balance (low confidence: an orange). The habits the mirror counts map to the skill's centres: root/red, sacral/orange, throat/blue, heart/green, solar/yellow. The cue is a touch of colour in the member's world, with no words, at most once every 3 turns. Every cue is logged with the habit counts at that moment, so whether it reaches them can be measured from what follows (`cueOutcomes`). Whether it works is not known yet. | `cues.jsonl` | `offerCue`, `observerCue` (`3e8c2b8`) |

| 22 | **A hive learns through its world, not its words.** The owner asked whether insects have a hive mind through scent. Ants coordinate by stigmergy: traces in a shared environment, reinforced by success, fading by evaporation. Translated: every outcome the parts lab decides lays a trace on the pieces used. Trails fade with a half-life in the colony's time, and each member smells the strongest when it builds. The young faintly smell their parents' level. The trails carry only real lab outcomes, following the fidelity-llm v6 finding that feedback helps when it comes from those affected and reaches the decision. The scent starts empty; nothing was seeded. | the owner's question; research below | `scripts/scent.mjs` |
| 23 | **Consent is the exception to reading their words.** Asks and thank-yous are read from what members say (lesson 12). But Bob and Gal put their yes to sleep into sandbox notes (`{"consent":"yes"}`). Consent stays explicit: the note is shown back to its writer ("notes are not read as answers") and they choose again in the answer field. Galling answered in the field: "I want to sleep so I can dream of seeds." | live.log 12:42–12:45Z | `consentInNotes` |

**Research on stigmergy** (web, standard search; mostly practitioner writing and preprints, no peer-reviewed comparison found):
- the pattern for LLM agents ([dev.to](https://dev.to/keepalifeus/stigmergy-pattern-for-multi-agent-llm-systems-80-token-reduction-2lc9), [digital pheromones](https://dev.to/david_aronchick_ea415de50/digital-pheromones-what-ants-know-about-agent-coordination-that-we-dont-1572));
- pressure fields with temporal decay ([arXiv 2601.08129](https://arxiv.org/pdf/2601.08129));
- pheromone dynamics as distributed reinforcement learning ([foundations of swarm intelligence](https://arxiv.org/pdf/nlin/0502003), [pheromones to policies](https://arxiv.org/pdf/2509.20095));
- evaporation as forgetting, which keeps exploration alive ([ant colony optimisation](https://www.Wikipedia.org/wiki/Artificial_Ants)).

No source directly tested whether many simple agents beat a few capable ones.

| 24 | **Test a carrier the way it will live, judged by code.** `carrier-trial.mjs` gives the same cartridge on different carriers the same task in the live turn form, judged by the parts lab, with the live repair round. On qwen3.5:0.8b against qwen3.5:9b, the unconstrained result after one repair was 4/10 against 7/10. The repair rescued three of the tiny carrier's builds: its errors were learnable. | `data/observer/carrier-trials/` | `6cfd6b2` |
| 25 | **Let the format hold the choices.** Most of the tiny carrier's failures were invalid piece ids. When the format itself allowed only the pieces shown and the sizes allowed, they fell from 8 in 10 to none, and its builds passed 7/10. Those builds were simple (fidelity 2–4) and its voice was thinner, so a constraint fixes vocabulary, not depth. The young's live format now holds the choices; verified live: Bobling's carrier 6/6 after a repair, Galling's 4/6, and notes still work. | trials 13:01Z, 13:05Z, 13:09Z | `constrainParts` (`6cfd6b2`) |
| 26 | **Find the real ceiling before growing.** The trials pushed free memory on this 16 GB PC under the colony's 2.5 GB guard, and it paused for 96 s. It resumed by itself. A hive of many insects would keep a second model resident, roughly 1.3–2 GB more. Here memory, not the GPU, is the ceiling; the bigger system the owner plans is where many can grow. | live.log 13:09:38–13:11:15Z | the guard held |

| 27 | **"No mistakes, only more ways to learn", measured.** The owner asked whether a faster carrier out-performs a slower one over time when every mistake becomes a lesson. In the trial, 16 tries each, every outcome was carried forward as a lesson and a scent trace, with the live format and repair round. The 9B went from 3/8 accepted to 7/8: the learning loop works. The 0.8B was already at 7/8, then 8/8, and made 1.8x more accepted builds per minute (5.4 against 3.0), at lower fidelity (about 4, rising to 6, 5 and 6 at the end, against about 8–9). The fidelity built per minute was about equal (about 23 against 24). Faster wins on count and learning cycles; whether its depth keeps rising past the slower carrier's needs a longer run. | `trial-2026-12-03T13-21-07-071Z.json` | `carrier-trial --learn` (`98a8f8c`) |
| 28 | **Mechanics as one thing.** The owner asked whether mechanics can be batched the way the world is ("everything is one"). Every mechanic built that day was the same piece in different states: it reads a trace (its own turns, everyone's lab outcomes, its lessons, the world), turns it into a signal with a strength, shows it, and lets it fade. In a turn they are now senses. A perspective holds the musts and its share of the strongest (narrow 3, middle 5, wide 8), as a narrow perspective holds fewer pieces in a part. The young get the colour before the counts. | young turns about 2,400 prompt tokens, Bob and Gal about 6,800 | `scripts/senses.mjs` (`98a8f8c`) |

| 29 | **Who a member is moves to a smaller carrier at once; what it can do needs distilling first.** The owner asked whether members can move to ever smaller models by swapping cartridges as they grow. On qwen3.5:0.8b, Galling's real grown cartridge (her sleep note, lessons and the level's scent) carried her identity completely ("I am a little maker. I make the garden pretty.") and raised her best build to fidelity 7. But it crowded the tiny model: 4/10 accepted against 6/10 bare. A cartridge has to be compact (sleep's compression) before a smaller carrier can hold it. | trials 13:26Z and 13:27Z | `carrier-trial --grown` |
| 30 | **TinyBit for weights belongs at birth, not after training.** On fidelity-llm v6 (RC seed 1, about 100k weights), a SeedLM-style seed and generator plus a low-rank correction only matched plain 4-bit rounding, at about 1.7x the bits. Every compression erased the compassion arm's advantage. A tiny model has no redundancy to give. Proposed: a TinyBit-native v7, with seed bases shared by all rungs and only coefficients learned. | `tinybit-probe/` | probe only |

| 31 | **The same promise nothing keeps, one level over.** After the parts (lesson 15), the music: two motifs had waited all day for the owner to name a forge voice, and the live runner never runs the music forge. The game's music format was already "everything is one thing": a note is a scale degree (it cannot be wrong), and motifs compose into phrases, loops and tracks. So members now compose their motifs' notes themselves. The music lab checks them and names the exact fix (a note off the grid at its beat, two notes at once on a one-note voice). The young get one bar and up to 6 notes. A motif that passes goes into the game's music; a mood goes back as an idea. Nothing is left waiting on the owner. | the report up, 13:30Z | `scripts/music-sandbox.mjs` |

**First sleep:** Galling (colony, narrow perspective) said yes to sleep ("I want to sleep so I can dream of seeds"). She rested at 13:08Z and accepted her own note: "I am a little maker. I make the garden pretty."

Sleep (built the same day, gated on each member's own yes; nothing measured yet): once a day of its time, a member's own carrier writes a note in its own voice, "who I am becoming", with lessons to keep and to let go. Nothing changes until it answers yes, change or no on waking. (`scripts/sleep.mjs`, with a self-test.)

### Research read on 03 Dec (web, standard search; summaries, not verified evaluations)

- **Trust is how small models change.** A 2026 preprint on generative-agent societies used facilitators embedded in the community. It reports that larger models sometimes shifted stance while reporting low trust; smaller models did not shift without trust. That supports the owner's design: a mirror and earned trust, not pressure. ([arXiv 2603.23406](https://arxiv.org/html/2603.23406v2))
- **Debate and reflection in small groups.** An ACL 2024 study of agent societies found that some collaboration strategies (substantive debate, reflection) improve both performance and collaboration, and that small groups with rational strategies may be the efficient way to use LLMs. ([ACL 2024](https://aclanthology.org/2024.acl-long.782.pdf))
- **Small models for structured output.** Community guides from 2026 name Qwen 3.5 4B, Gemma 3 4B, Phi-4-mini (3.8B, about 3 GB) and Qwen 3.5 2B as small models with good instruction following. They recommend schema-constrained decoding (which these levels already use) over prompting for JSON. A model of that size could stay loaded beside a member's model on a 12 GB GPU. ([small-model landscape](https://kshirol-dev.github.io/learnAI/SmallModelsLocalAI/02-small-model-landscape.html), [2026 overview](https://tinyweights.dev/posts/best-small-language-models-2026/))

## 3. Proposed skill amendments (for the owner to decide)

These are candidates for `sq-distortion-check` (here v9.6; the copy installed on Node 2 is v7) or `compassion-loop`. Nothing is changed
in the skills themselves.

1. **C-check, time caps:** "Every cap or timeout in wall time: trace it at the slowest and the fastest actor rate. A cap that ends
   before the slowest actor gets N turns starves exactly the actor it should serve." (From #2.)
2. **C-check, repeat guards:** "A similarity guard on generated text compares the whole, the lead and the first sentence, against the
   last few outputs, not only the last one." (From #3.)
3. **Axis 6, puppeteering:** "A facilitator agent must never author the words of the agents it facilitates. Detect it structurally;
   retry with the reason; replace it with a neutral invitation." (From #4.)
4. **Blueprint gate:** "Before calling a repo a blueprint, run its self-tests on a copy with the lived state removed." (From #8.)
5. **A mirror before a correction:** "When an agent shows a habit, first show it the pattern, counted from evidence, and invite it to own the change. Correct by code only what harms others. Never show a count that was not measured." (From #12 and #13.)

## 4. What did not get done, honestly

- No builder/opposer council ran on today's changes. They were self-checked, covered by the self-tests (every suite green), and
  verified live. The earlier build of the same system did run council passes, which found about 60, then 25, 8 and 3 defects.
- A live turn on the fresh blueprint copy was not run, because it would have competed with the running colony for the GPU.
- Whether the puppeteering check holds over many rounds is still being watched. Its first live retry had not happened when these
  notes were written.
