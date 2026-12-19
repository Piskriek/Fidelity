# R7.66 · Can a compact surface recipe transfer?

The shared [Claude handoff](../../../../docs/R7.66-CLAUDE-HANDOFF.md) has the next tasks. No game, model or resident runtime imports this lab.

## Reproduce offline

From this folder, use Node 24.19 or a compatible Node 24 version.

```powershell
node --test materials.test.mjs dynamics.test.mjs
node replay.mjs
```

The replay generates 384 procedural candidates, checks all six numerical minima and rebuilds the reported means from the checked-in measurements and selected codes. The independent operator read the private logs on Sol. The public replay cannot repeat that step. No model call or network is necessary.

For pixel checks, supply Sharp 0.35.5 in the local dependency path or set SHARP_PATH to its absolute module folder. Give the scripts the path of a private report directory containing refs/ and woodB/. Use a new directory for view generation. Keep the inputs, outputs and any private game assets out of version control.

```powershell
node replay.mjs $reportDirectory
node pixels.mjs $reportDirectory
node view.mjs $reportDirectory
```

The first checks the reference vectors. The second recounts the seven private captures. The last writes Wêreldproef.html exclusively after checking file digests. It does not need Sharp. Reference inputs are 10 [Poly Haven assets](https://polyhaven.com/license) under CC0. The file sources.json specifies download URLs, SHA-256 values and 256×256 windows, measured from the top left in pixels. Store each unmodified file as refs/ followed by its ID and .jpg. The game PNGs are separately controlled and their digests are in frames.json. Without those files the aggregate replay and tests still work.

## Design and results

Use the first image A for the channel means and population standard deviations. Compare the mean absolute differences of display-space brightness (0.2126 R + 0.7152 G + 0.0722 B) at x then y lags of 1, 8 and 32 pixels. Use every valid pair without wrapping. The primary measure is RMSE over those six values. Average the six subject scores equally. The extra measure uses x, y and down-right at lag 3. It was never used for fitting. Palette RMSE uses the six channel statistics separately.

Each host algorithm uses a fixed seed. The first two digits select feature widths and heights at half, one, two or four times the base scale. The third selects a grain weight of 0.04, 0.26, 0.65 or 1.25. Code 222 is fixed. Numeric search minimises A error over 64 choices. Copying A predicts its statistics without building a field.

Qwen3.5 9B on Sol saw A statistics and the controls. One first code per subject was shared across two revision arms. Both saw that code and used the same revision seed, temperature 0.35 and 16-token limit. Only feedback saw the measured first vector and its error. Revision order alternated by subject. Each arm retained the lower A error of its two codes, keeping the first on a tie. The six first and twelve revision responses were valid. B vectors stayed off Sol. Human operators had previewed the panoramas to locate water and sky. This was a small paired pilot.

| Method | Practice A | Transfer B | Extra B |
| --- | ---: | ---: | ---: |
| Fixed | 2.772 | 4.973 | 5.525 |
| Copy statistics | 0.000 | 4.911 | 5.135 |
| Numeric | 1.494 | 4.998 | 4.454 |
| Qwen without measured feedback | 3.639 | 5.151 | 5.518 |
| Qwen with feedback | 2.259 | 5.808 | 6.045 |

Feedback helped on fallen leaves, tied on soil and lost on grass, bark, water and daylight. All five palette errors were near 30.81. Water and daylight share two tone-mapped panoramas, so these are six comparisons on five source pairs. The other four use diffuse maps with different conditions. Physical scale, illumination and orientation are uncontrolled. Equal stripe statistics can hide different shapes. No evidence here warrants a memory promotion, weight update or claim of photorealism.

## State and rendering

The trusted offline JSON demo has a version, local origin, six seeded profiles, reference digests, bounded event IDs and strength. Receipts are sorted by day and ID. Identical repeats collapse, conflicting IDs fail. Persistent scars and decaying exposures affect only the addressed field. The serialized example is 1,771 UTF-8 bytes. A 4,096-byte bound applies before and after normalisation. The renderer accepts 128, 256 or 512 samples per side without changing the record. Only 256 was calibrated. These are local texture fields. The stored origin is metadata, with no spatial alignment guarantee.

The optional 1,843-byte weather example uses a harmonic mass, spring and drag calculation for one blade. Wetness alters effective mass and brightness. Season changes decay and temperature changes a display tint. The illustration shifts pixel rows and clamps displayed displacement to ±6 mm. Raw displacement can exceed that range. Coefficients and momentary weather are illustrative. The permanent demo record uses the numeric candidate and contains no Qwen lesson.

## Private Woodhill experiment

One fixed-pose, 1440×810 capture sequence on a local SDF game copy tested only the grass signal. The first broad-turf trial had zero pixels over the threshold. In the second trial the browser injected a separate texture into the mown-fibre shader. It sampled the green channel of the 256² field, centred it on the A mean, scaled the difference by 2.6 around byte 128 and used a gain of 0.52 with a 1.32-unit repeat. The control used the same instrumentation with gain zero. No source game edits.

Four draws per mode used the same arguments in one callback. The capture sequence was off, fixed, alone, feedback, numeric, feedback again, off. At a threshold of at least five levels in any RGB channel, 227,733 of 1,166,400 pixels changed between the first off frame and feedback. The repeated feedback frame was byte-identical. The two off captures differed in 12,495 pixels, maximum channel change two. One pending GL error 1282 was read at startup, then zero for the seven captures. Its cause remains open. These are signal checks. They do not establish perceptual quality, runtime performance, unmodified engine parity or camera invariance across play.
