import numpy as np

# Read-only probe: a pure lookup on the exact rounded-x cell (no learning) built from the
# train split, evaluated on the test split, at small k. Also the same with labels shuffled.
rng = np.random.default_rng(777)
N_TR, N_TE = 2**17, 2**16


def label(p, k):
    def bit(j):
        return np.floor(p * 2.0**j).astype(np.int64) % 2
    return bit(k + 1) ^ bit(k + 2)


def cell(p, b):
    return np.round(np.sin(np.pi * p) ** 2 * 2.0**b).astype(np.int64)


phi_tr = rng.random(N_TR)
phi_te = rng.random(N_TE)
for b in (16, 24):
    ctr, cte = cell(phi_tr, b), cell(phi_te, b)
    for k in (1, 5, 10):
        ytr, yte = label(phi_tr, k), label(phi_te, k)
        # majority label per train cell
        keys, inv = np.unique(ctr, return_inverse=True)
        ones = np.bincount(inv, weights=ytr.astype(float), minlength=keys.size)
        cnt = np.bincount(inv, minlength=keys.size)
        maj = (ones * 2 > cnt).astype(int)
        pos = np.searchsorted(keys, cte)
        pos = np.clip(pos, 0, keys.size - 1)
        hit = keys[pos] == cte
        coin = rng.integers(0, 2, N_TE)
        pred = np.where(hit, maj[pos], coin)
        acc = float(np.mean(pred == yte))
        sh = rng.permutation(ytr)
        ones_s = np.bincount(inv, weights=sh.astype(float), minlength=keys.size)
        maj_s = (ones_s * 2 > cnt).astype(int)
        pred_s = np.where(hit, maj_s[pos], coin)
        acc_s = float(np.mean(pred_s == yte))
        print(f"b={b} k={k}: test cells found in train={int(hit.sum())} "
              f"lookup acc={acc:.4f}  shuffled-label lookup acc={acc_s:.4f}")
