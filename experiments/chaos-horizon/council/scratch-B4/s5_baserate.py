"""Base-rate gate (BRIEF s4 line 110): how often a correct harness fails '50% +- 4 sigma' by chance under cell-disjoint splits."""
import sys
sys.path.insert(0, r"C:\Fidelity\experiments\chaos-horizon\council\scratch-B4")
import numpy as np
from b4lib import sample_phi, cells_of, cell_split, label_float

KS = [0, 1, 2, 4, 8, 12, 16, 20]
SEEDS = 300


def trial_family(b, n, fr, label):
    rng = np.random.default_rng(42)
    phi = sample_phi(rng, n)
    m = cells_of(phi, b)
    labs = {k: label_float(phi, k) for k in KS}
    fails = {k: 0 for k in KS}
    fail_any = {k: 0 for k in KS}
    worst = {k: 0.0 for k in KS}
    for seed in range(SEEDS):
        s = cell_split(m, 1000 + seed, *fr)
        for k in KS:
            bad = False
            for i in range(3):
                sel = s == i
                ni = int(sel.sum())
                rate = labs[k][sel].mean()
                z = (rate - 0.5) / (0.5 / np.sqrt(ni))
                worst[k] = max(worst[k], abs(z))
                if abs(z) > 4:
                    bad = True
                    if i == 2:
                        fails[k] += 1
            fail_any[k] += bad
    print(f"== {label}: n={n}, split fractions {fr}, {SEEDS} hash seeds")
    print("   k   test-split gate fails (4 sigma)   any split fails   max |z| seen")
    for k in KS:
        print(f"   {k:2d}   {fails[k] / SEEDS:.1%}                          {fail_any[k] / SEEDS:.1%}            {worst[k]:.2f}")
    print()


def sample_level(n, fr, label):
    rng = np.random.default_rng(42)
    phi = sample_phi(rng, n)
    labs = {k: label_float(phi, k) for k in KS}
    fails = {k: 0 for k in KS}
    for seed in range(SEEDS):
        u = np.random.default_rng(5000 + seed).random(n)
        s = np.where(u < fr[0], 0, np.where(u < fr[0] + fr[1], 1, 2))
        for k in KS:
            sel = s == 2
            rate = labs[k][sel].mean()
            if abs(rate - 0.5) > 4 * 0.5 / np.sqrt(sel.sum()):
                fails[k] += 1
    print(f"== CONTROL sample-level split: n={n}")
    print("   k   test-split gate fails (4 sigma)")
    for k in KS:
        print(f"   {k:2d}   {fails[k] / SEEDS:.1%}")
    print()


trial_family(24, 1 << 18, (4 / 7, 1 / 7), "b=24 cell-disjoint (pool 2^18)")
trial_family(16, 229376, (0.60, 0.15), "b=16 cell-disjoint 60/15/25")
sample_level(229376, (0.60, 0.15), "b=16")
