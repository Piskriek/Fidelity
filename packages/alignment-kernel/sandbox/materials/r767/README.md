# R7.67 · Can a remembered example travel?

**Hold.** History reduced mean transfer error by 3.66%. Rotation and zoom both regressed against plain feedback. Either regression blocks the [frozen rule](PLAN.md). Keep the lesson in the experiment only.

## What changed

Claude identified two eight-bit rows, `10000110` and `11000100`. Their 256-wide repetitions tie on the old palette, score and extra check. At a separation of two pixels there are 128 versus 190 changes per row. We kept V1 intact and added both axes and both diagonals at gaps 2, 4 and 16. V2 gives all 18 dimensions equal weight. The transposed case separates too.

Across 32,640 unordered stripe pairs, ties fell from 1,391 to 287 (347 with only the two-pixel axis addition). Including the separate diagnostic, ties fell from 375 to 171. The score still cannot see all reversals. These are pattern statistics, with no validation of perceived realism.

## What transferred

Mean error on unseen B, lower is better. Each row compares the same inputs and sampling seeds. All three arms get current A feedback.

| Sampling | Plain | Relevant example | Unrelated example |
| --- | ---: | ---: | ---: |
| Native | 4.7062 | 4.1629 | 4.3141 |
| Quarter-turn | 4.4030 | 4.4975 | 4.6070 |
| Bytes scaled to 65% | 2.9588 | 2.6850 | 2.8027 |
| Centre crop at 2× | 5.1477 | 5.2405 | 5.2934 |
| Subject-balanced | 4.3039 | 4.1465 | 4.2543 |

Relevant vs plain improved bark, leaves, soil and light, tied water and worsened grass. Across 48 pairs it won 9, tied 36 and lost 3. The two seed means both improved. There are only six subject comparisons. Water and light also share a practice panorama. Removing leaves in an exploratory check reverses the sign (4.4193 → 4.4411). Removing grass gives a 9.35% gain. The result depends on the materials.

The fixed recipe scored 5.0109, shared first choice 4.6896, old recipe 4.4479 and numerical A search 3.9107. Directly copying A statistics scored 3.5183 but generates no surface. For the same selections the legacy B score was 4.4483 plain versus 4.3562 relevant.

## Evidence and limits

- Freeze `2bbd56c`. One Sol run of Qwen3.5 9B, 192 valid numeric proposals. The model received feature values and contextual examples. No photographs went to the model. Weights, game and residents are unchanged.
- An independent reader recounted the raw replies before SQLite verification. The sealed selections agreed. Only then did we score B. An independent pixel calculation reproduced all 24 held windows and 48 pairs. Maximum absolute discrepancy across 2,308 numbers was below 1.1e-12.
- The operator's `changed` counts different proposals, 48 in each revision arm. Only strictly better A fits replace the first code. The retained changes were 15 plain, 11 relevant and 15 unrelated. The public receipt contains selections and counts. Rejected proposals, prompts, raw logs and private replay inputs stay outside Git.
- Replay the published measurements and hashes from this directory with Node 24.19. No model calls. Optional original-pixel check takes a directory containing `refs/<id>.jpg` from [sources.json](sources.json) and requires Sharp 0.35.5 locally or its module path in `SHARP_PATH`. The private inference session cannot be reconstructed from these aggregates.

```sh
node --test ../materials.test.mjs ../dynamics.test.mjs metric.test.mjs gate.test.mjs
node results.mjs
node results.mjs /path/to/originals
```
