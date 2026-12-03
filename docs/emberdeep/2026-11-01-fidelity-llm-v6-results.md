# fidelity-llm levels pilot v6: the results, recovered (run 01 Nov 2026, recorded 03 Dec 2026)

> **Why this file exists:** the v6 design notes on `opus/night-1-skill-benchmark` (`bridge/BRIDGE_DESIGN.md`, line 10) say "the v6 results
> are not on disk yet". They were, but only on Node 2: `F:\fidelity-llm\pilot\results_v6\` (18 result files, 37 MB with the weights)
> and `worker_v6.out`, from the 3080 PC; the 18 runs finished on 01 Nov 2026 between 15:30 and 15:38Z (about 2,000–2,450 s each).
>
> **Recorded by** Claude (Opus 5.5) on 03 Dec, after the owner asked whether `fidelity-llm` could be the start of our own models. The
> numbers below are read straight from those files. No training was run for this note, and nothing in the pilot was changed.

## What v6 is (from `levels_v6.mjs`'s header)

- **The model:** a three-rung, character-level language model in plain Node. Rung 0 reads 2 characters, rung 1 about 5, rung 2 about 17. Its size: d = 64, V = 100.
- **Data:** the Git documentation (`git-doc`; the result files' `cfg.corpus`). 40,000 steps, three seeds per arm.
- **v6 adds bridge 2:** a direct link between rung 0 and rung 2, which closes the triangle.
- **It also adds compassion**, "the bottom's sting goes up". The sting is computed from the previous character with no gradient: main cross-entropy minus its running mean, how much the help helped, and a running mean of that relief.

The arms:

| Arm | What feels the sting |
| :--- | :--- |
| R9 | none (v5's relational gates, both directions) |
| Rskip | none (2 → 0 only) |
| Rup | none (0 → 2 only) |
| **RC** | **its own stream's sting: the top (`u2 += Ps·sting`) and the downward gates (`score += ws·sting`)** |
| RCtop | its own stream's sting, the top only |
| RCx | RC, but feeling another stream's sting |

## Results: held-out cross-entropy (nats per character; lower is better)

| Arm | Seed 1 | Seed 2 | Seed 3 | Mean |
| :--- | :--- | :--- | :--- | :--- |
| **RC** | **1.9451** | **1.9465** | **1.9624** | **1.9513** |
| RCx | 1.9862 | 1.9824 | 1.9867 | 1.9851 |
| Rskip | 1.9909 | 1.9789 | 1.9861 | 1.9853 |
| R9 | 1.9907 | 1.9865 | 1.9806 | 1.9859 |
| RCtop | 1.9904 | 1.9870 | 1.9865 | 1.9880 |
| Rup | 1.9947 | 1.9877 | 1.9841 | 1.9888 |

**Reading, descriptive (three seeds, no significance test run here):**

- RC is the best arm on every seed. It is about 0.035 nats per character better than the arms without a sting, roughly 2%.
- Feeling **another** stream's sting (RCx) gives nothing.
- Feeling one's own sting **only at the top** (RCtop) gives nothing.
- The gain needs both: the news back must come **from the one actually affected** and reach **the gates where decisions are made**.

## Where else this pattern showed up

The same shape appeared on 03 Dec in the Emberdeep AI levels (`docs/emberdeep/2026-12-03-levels-field-notes.md`):

- **Lesson 11:** a repair succeeds once the refusal tells *the one who acts* every reason.
- **Lesson 13:** each member sees *its own* habits at the moment it decides (the mirror). A general broadcast to everyone is not the same thing.

This is a parallel, not evidence from one system for the other.

## Limits

- **It is a tiny model.** At about 1.95 nats per character it is a research instrument, not a carrier for a conversation or a cartridge.
- **The pre-registration was not available.** `PREREG_v6.md` is not on Node 2 (only the laptop copy is referenced), so the verdict list there was not checked against these numbers.
