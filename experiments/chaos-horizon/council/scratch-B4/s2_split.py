"""Cell-disjoint splits (BRIEF s4): sizes, samples per cell, heavy end cells, base rate and realised Bayes per split."""
import sys, json
sys.path.insert(0, r"C:\Fidelity\experiments\chaos-horizon\council\scratch-B4")
import numpy as np
from b4lib import sample_phi, cells_of, cell_split, label_float, cell_bayes

POP = json.load(open(r"C:\Fidelity\experiments\chaos-horizon\council\scratch-B4\pop_bayes.json"))
K = [0, 1, 2, 4, 8, 10, 12, 16, 20]
NAMES = ["train", "val", "test"]


def b24_run(seed_hash):
    b = 24
    rng = np.random.default_rng(1)
    quotas = [2 ** 17, 2 ** 15, 2 ** 16]
    buckets = [[], [], []]
    counts = [0, 0, 0]
    draws = 0
    while any(counts[i] < quotas[i] for i in range(3)):
        phi = sample_phi(rng, 1 << 16)
        draws += len(phi)
        s = cell_split(cells_of(phi, b), seed_hash, 4 / 7, 1 / 7)
        for i in range(3):
            take = np.where(s == i)[0][: quotas[i] - counts[i]]
            if len(take):
                buckets[i].append(phi[take])
                counts[i] += len(take)
    return b, [np.concatenate(x) for x in buckets], draws


def b16_run(seed_hash, n=229376, seed_draw=1):
    b = 16
    rng = np.random.default_rng(seed_draw)
    phi = sample_phi(rng, n)
    s = cell_split(cells_of(phi, b), seed_hash, 0.60, 0.15)
    return b, [phi[s == i] for i in range(3)], n


def report(b, parts, draws, label):
    print(f"== {label}: draws={draws}")
    cells = [cells_of(p, b) for p in parts]
    shared = 0
    for i in range(3):
        for j in range(i + 1, 3):
            shared += len(np.intersect1d(cells[i], cells[j]))
    print(f"   shared cells across splits: {shared}")
    for i, nm in enumerate(NAMES):
        u, c = np.unique(cells[i], return_counts=True)
        heavy = int(np.sum((cells[i] == 0) | (cells[i] == 2 ** b)))
        print(f"   {nm:5s} n={len(parts[i]):7d} (2^{np.log2(len(parts[i])):.2f}) distinct cells={len(u):7d} "
              f"samples/cell mean={len(parts[i]) / len(u):.2f} max={c.max()} heavy-end samples={heavy}")
    print("   k   base rate train/val/test (50%+-4sigma test)  Bayes realised train/val/test   population Bayes")
    for k in K:
        row_b, row_r = [], []
        for i in range(3):
            lab = label_float(parts[i], k)
            pred, _, _ = cell_bayes(cells[i], b, k)
            row_b.append(lab.mean())
            row_r.append(float(np.mean(pred == lab)))
        n_t = len(parts[2])
        z_t = (row_b[2] - 0.5) / (0.5 / np.sqrt(n_t))
        pop = POP[str(b)][str(k)] if str(k) in POP[str(b)] else float("nan")
        print(f"   {k:2d}  {row_b[0]:.4%} {row_b[1]:.4%} {row_b[2]:.4%} (z_test={z_t:+.2f})   "
              f"{row_r[0]:.4%} {row_r[1]:.4%} {row_r[2]:.4%}   {pop:.4%}")


b, parts, draws = b24_run(seed_hash=2026)
report(b, parts, draws, "b=24 cell-disjoint, quotas 2^17/2^15/2^16")

# sample-level split on the same number of draws (contrast with BRIEF s4 line 102-103)
rng = np.random.default_rng(7)
phi = sample_phi(rng, 2 ** 17 + 2 ** 15 + 2 ** 16)
u = rng.random(len(phi))
sp = np.where(u < 4 / 7, 0, np.where(u < 5 / 7, 1, 2))
cells = cells_of(phi, 24)
tr, te = np.unique(cells[sp == 0]), np.unique(cells[sp == 2])
print(f"CONTRAST sample-level split b=24: test samples whose x_hat is seen in train = "
      f"{np.mean(np.isin(cells[sp == 2], tr)):.4%}; shared distinct cells = {len(np.intersect1d(tr, te))}")

b, parts, draws = b16_run(seed_hash=2026)
report(b, parts, draws, "b=16 cell-disjoint 60/15/25, 229376 draws")

print("== b=16 spread across 10 hash seeds (test split): base rate at k=0,8 and realised Bayes at k=8,10")
for seed in range(10):
    _, p, _ = b16_run(seed_hash=100 + seed)
    c = cells_of(p[2], 16)
    out = []
    for k in (0, 8):
        out.append(label_float(p[2], k).mean())
    for k in (8, 10):
        pred, _, _ = cell_bayes(c, 16, k)
        out.append(float(np.mean(pred == label_float(p[2], k))))
    print(f"   seed {100 + seed}: n_test={len(p[2])} base0={out[0]:.4%} base8={out[1]:.4%} "
          f"bayes8={out[2]:.4%} bayes10={out[3]:.4%}")
