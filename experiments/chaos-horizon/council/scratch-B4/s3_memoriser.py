"""Negative control 2 (BRIEF s4 line 115): exact-cell memoriser on cell-disjoint splits, plus a nearest-seen-cell learner."""
import sys
sys.path.insert(0, r"C:\Fidelity\experiments\chaos-horizon\council\scratch-B4")
import numpy as np
from b4lib import sample_phi, cells_of, cell_split, label_float

KS = [0, 1, 2, 4, 6, 8, 10, 12, 16, 20, 24]


def split_pool(b, seed_hash, n, frac):
    rng = np.random.default_rng(1)
    phi = sample_phi(rng, n)
    m = cells_of(phi, b)
    s = cell_split(m, seed_hash, *frac)
    return phi, m, s


def majority_by_cell(cells_tr, lab_tr):
    U, inv = np.unique(cells_tr, return_inverse=True)
    cnt = np.bincount(inv, minlength=len(U)).astype(float)
    ones = np.bincount(inv, weights=lab_tr.astype(float), minlength=len(U))
    return U, (ones * 2 > cnt).astype(np.int8), ones / cnt


def memoriser(cells_tr, lab_tr, cells_te):
    U, maj, _ = majority_by_cell(cells_tr, lab_tr)
    pos = np.clip(np.searchsorted(U, cells_te), 0, len(U) - 1)
    hit = U[pos] == cells_te
    fallback = np.int8(lab_tr.mean() >= 0.5)
    pred = np.where(hit, maj[pos], fallback)
    return pred, hit


def nearest_seen(cells_tr, lab_tr, cells_te):
    U, maj, _ = majority_by_cell(cells_tr, lab_tr)
    pos = np.searchsorted(U, cells_te)
    left = np.clip(pos - 1, 0, len(U) - 1)
    right = np.clip(pos, 0, len(U) - 1)
    pick = np.where(np.abs(U[left] - cells_te) <= np.abs(U[right] - cells_te), left, right)
    return maj[pick]


def run(b, phi, m, s, label):
    tr, te = s == 0, s == 2
    print(f"== {label}: n_train={tr.sum()} n_test={te.sum()} test fraction seen in train = "
          f"{np.mean(np.isin(m[te], m[tr])):.4%}")
    sig = 0.5 / np.sqrt(te.sum())
    print(f"   3-sigma band for test accuracy: 50% +- {3 * sig:.4%}")
    print("   k    memoriser (exact)   nearest-seen cell    chance-check")
    for k in KS + [b + 20]:
        lab_tr = label_float(phi[tr], k)
        lab_te = label_float(phi[te], k)
        pred, hit = memoriser(m[tr], lab_tr, m[te])
        acc_m = np.mean(pred == lab_te)
        acc_n = np.mean(nearest_seen(m[tr], lab_tr, m[te]) == lab_te)
        flag = "OUT" if abs(acc_m - 0.5) > 3 * sig else "in"
        print(f"   {k:3d}   {acc_m:.4%} ({flag})        {acc_n:.4%}")
    print()


# b = 24: cell-disjoint split, 2^17 / 2^15 / 2^16 via the same quotas as s2 (use a larger pool, then keep the cell split)
phi, m, s = split_pool(24, seed_hash=2026, n=1 << 18, frac=(4 / 7, 1 / 7))
run(24, phi, m, s, "b=24 cell-disjoint (pool 2^18, split 4/7 : 1/7 : 2/7 by cell)")

phi, m, s = split_pool(16, seed_hash=2026, n=229376, frac=(0.60, 0.15))
run(16, phi, m, s, "b=16 cell-disjoint 60/15/25")

# contrast: sample-level split (what BRIEF s4 line 102 rules out), b = 24
rng = np.random.default_rng(5)
phi = sample_phi(rng, 1 << 18)
m = cells_of(phi, 24)
u = rng.random(len(phi))
s = np.where(u < 4 / 7, 0, np.where(u < 5 / 7, 1, 2)).astype(np.int8)
run(24, phi, m, s, "CONTRAST b=24 sample-level split (leaky by design)")
