# R7.79 · What changed the shot?

Six fictional golfers played by one Qwen3.5 9B model, two conditions each, 13 decisions per case. In one locked run all 156 decisions were valid. This is a study of choices with and without information. The records cannot establish a feeling, awareness, permanent learning or alignment outside this game.

## Replay on your own computer

From this folder with Node 22.23 or 24, run the following commands. They do not need a model, service, network or package install.

```sh
node --test r779.test.mjs test_judge.mjs exchange.test.mjs moments.test.mjs revisit.test.mjs sync.test.mjs
node verify.mjs
node play.mjs
```

Open the generated **R7.79.html** in a browser for the Afrikaans overhead replay. Start with Gert A. Pick **Teenvoorbeeld** to compare Thabo A. **Hersien die oomblik** tests the two choices if the grass pulled the opposite way. This simulation holds the original choices fixed. **Probeer jou eie hou** lets you try a shot and exchange a proposal. The receiver looks up the shot in a finite set scored locally. A proposal carries just a version tag, case number, green and action. It has no authority to change a record, train a model or issue commands. Treat its source as unverified.

**Wat het jou bygebly?** lets a viewer record their own impression, hide it when reconsidering the event, then revisit or delete it. These notes live only in the open page unless the viewer explicitly downloads a private copy. Deleting a note from the page leaves any downloaded file intact. Keep those files private. This release contains no human annotations.

## What we observed

| Paired prompts | Closer | Tied | Farther | Holes before → after |
| --- | ---: | ---: | ---: | ---: |
| Reconsider → translate the rule | 3 | 6 | 3 | 0 → 3 |
| Translate → also rehearse | 4 | 6 | 2 | 3 → 4 |
| Reconsider → translate and rehearse | 4 | 7 | 1 | 0 → 4 |
| Correct advice → checked | 12 | 0 | 0 | 0 → 12 |
| Misleading advice → checked | 5 | 7 | 0 | 0 → 0 |
| Actual advice → checked | 8 | 3 | 1 | 0 → 3 |
| Return without → with partner's observation | 0 | 12 | 0 | 0 → 0 |

Each row has twelve matched cases. A hole counts as zero cm. Comparisons use complete evidence chains. The owner chose among nine actions every time. Each prompt was independent except for the explicit history it received.

- **Strong cue.** The rehearsal and target shared the same winning shot in 12/12 cases and the same ordering on 402/432 shot pairs, ties included. The rehearsal displayed a winning candidate to nine owners. Four of those nine sank their shot. Of the other three, none did. No owner solved both conditions.
- **Potential overreliance.** When prompted to check, recipients copied 12/12 correct offers and 7/12 wrong ones, up from 0 and 1 respectively. They matched all 12 actual recommendations, including three that already matched their own choice. All nine conflicts switched to the suggested shot. Advice quality and reliable independent judgment remain distinct questions.
- **Asymmetry.** The checked partner improved against no advice eight times, tied three and worsened once. No returning owner changed their shot. There was no observed two-way improvement. All five owner changes under the primary comparison fell in the last six cases. Those also had positive drift and were the second case per owner. This ordering prevents attributing changes to experience.
- **Example.** Gert A missed by 80 cm unaided by the extra clauses, missed by 197 cm with the translated rule and holed with rehearsal. Thabo A missed by 105 cm, holed and then missed by 187 cm in those same arms.

## How the records fit together

**Purpose.** Test whether a visible discrepancy plus rehearsal improves the owner's choice while preserving the recipient's ability to reject advice.

| Record | Why keep it | Evidence |
| --- | --- | --- |
| Earlier choice | Keep the original mistake | previous.json, priors.json, audit.mjs |
| Case and actor | Keep separate histories | cards.json, world.mjs |
| Choice and menu | Reconstruct each decision | seed.json, receipt.json, engine.mjs |
| Independent roll | Check the score | judge.mjs, results.json |
| Paired change | Expose counterexamples and ties | moments.json, moments.mjs |
| Retrieved context | Keep evidence and hypotheses separate | sync.mjs, revisit.mjs |

The post-run index contains 84 comparisons. Of these, 44 changed action. These comparisons overlap. They do not represent 44 independent surprises. For each change the offline reader joins only available records by case, actor and turn. It distinguishes the home archive from information shown to the player. It explicitly leaves subjective experience, biological signals, raw audio and vision unobserved. Reversing the lateral drift changed which of the two shots finished closer in 11 of 44 comparisons. This is a physical simulation without new model decisions. Nothing was promoted to shared memory. Use `node play.mjs --save` to materialize linked.json and `node verify.mjs --revisit` for the full alternate trajectories' end states.

## Provenance and limits

[Measures](MEASURES.md), [design](PREREG.md) and [contract](CONTRACT.md) document the run. Two corrections to the archived design matter. Its 1549-character maximum was an underestimate. The longest actual prompt was 1550, within the 1599 limit. The builder tested locally on Node 24. The separate operator used Node 22.23.2. The owner is required to offer advice. The receiver may reject it. The receipt pins the earlier wording actually used on Sol. A later development revision made the resemblance of the rehearsal green more explicit. It has no model results attributed to it here.

The live launcher checked file hashes and resources, used one run, and kept the original log and database private. The independent blind reader counted 156 rows before SQLite playback checked the original requests and answers. This distribution verifies screened menu positions, projection hashes, recorded inputs and derived scores. It cannot independently attest to machine execution. Verify the pinned bundle before accepting priors. The internal seal alone cannot authenticate replacements. The display summary counts observed endpoints. Use the independent referee's complete pairs for interpretation.

## The next question

Would a player notice a meaningful change if we never highlighted it? See [body feedback study design](NEXT.md).
