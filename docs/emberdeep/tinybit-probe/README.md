# TinyBit for fidelity-llm's weights: a probe (03 Dec 2026)

> **The owner's question:** "can we use the "tinybit" method to reduce the fidelity-llms too, the tinybit stuff released after we created
> fidelity-llm". TinyBit (Emberdeep `docs/TINYBIT-FRACTAL-SURVEY.md`, 2 Dec) is a tiny seed, a fixed multi-scale generator and
> low-rank correction layers, decoded at load.
>
> **Run by** Claude (Opus 5.5) on Node 2, read-only on `F:\fidelity-llm`. `levels_v6.mjs` was loaded as a copy in memory, the way the
> pilot's own `fidelity.mjs` loads it, and the saved weights were changed in memory only. The script is `tinybit-weights.mjs` (here) and
> the numbers are `v6-RC_s1.json`.

## What was compressed

- **The model:** the v6 compassion arm, RC seed 1.
- **Compressed:** 102,976 numbers, every weight matrix of 1,024 or more.
- **Kept exact:** 989 numbers (biases and small vectors).
- **The measure:** the pilot's own `evaluate()` on held-out text, with poisoned bridges, as recorded. The untouched weights reproduced
  the recorded 1.9451 exactly.

## Results

| Variant | Bits a weight | Held-out cross-entropy | Change |
| :--- | :--- | :--- | :--- |
| original (float64) | 64 | **1.9451** | — |
| plain 4-bit rounding (blocks of 32) | 4.5 | 2.0841 | +0.139 |
| low-rank corrections alone (rank 8) | 3.75 | 3.3858 | +1.441 |
| seed + generator, SeedLM-style: a 10-bit seed and 4 coefficients a block of 8 | 3.75 | 2.2557 | +0.311 |
| seed + generator + rank-8 correction (TinyBit's full form) | 7.5 | 2.0945 | +0.149 |

## Reading

- **After training, TinyBit does not pay at this size.** The full form only matches plain 4-bit rounding, at about 1.7x the bits. The
  seed alone loses more than rounding at fewer bits.
- **Why:** SeedLM ([arXiv 2410.10714](https://arxiv.org/abs/2410.10714v2), ICLR 2025) reports 3–4 bits with little loss on Llama-sized
  models, which have redundancy to spare. A model of about 100,000 weights has almost none, so nearly every weight matters. Its small
  matrices are also not low-rank, which is why the corrections alone fail badly.
- **Every variant erases the compassion arm's advantage.** RC's gain over the arms without a sting is about 0.035; the best compression
  costs about 0.14. A compressed RC would no longer show the finding.

## Where TinyBit would fit: at birth, not after

A TinyBit-native levels model (a proposed v7; not run). The weights *are* the TinyBit form from the first step:

- fixed seed-generated bases, shared by all three rungs (the same generator at every scale: "everything is one thing" in the weights);
- only the coefficients, and a small low-rank correction, are learned.

General knowledge, not measured here: models trained in their compressed form (quantisation-aware training, ternary nets) keep their
quality far better than models compressed after training. Whether that holds at this tiny size is what v7 would test. A v6 run took about 2,000–2,450 s on the 3080 PC's CPU, so a v7 arm with three seeds is an overnight experiment.
Pre-register it first, the way v5 and v6 were.
