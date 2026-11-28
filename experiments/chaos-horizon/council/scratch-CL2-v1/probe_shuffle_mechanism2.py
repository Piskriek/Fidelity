"""Mechanism test 2 for the k = 1 shuffle result (council CC1 finding 1: test 1 dropped label-1 rows, which also
changed the x distribution, so base rate and x-marginal were confounded).

Here x is untouched: after each shuffle, a fixed number of randomly chosen label-1 rows are relabelled 0 (or label-0
rows relabelled 1). Base rate moves; the inputs do not. Hypothesis H (A2 geometry): share of shuffles above 50 % is
~1 when the train base rate is above 1/2 and ~0 below it. Also reports a constant-majority baseline per variant.
Output: results/shuffle_mechanism2_b24.json
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import numpy as np

import chaos_data as cd
import chaos_models as cm
import run as R

B, SEED, K, SHUFFLES, MOVE = 24, 20261128, 1, 200, 400
sp = R.load_data(B, SEED)
xtr, xva = sp["train"].x_hat(B), sp["val"].x_hat(B)
ytr, yva = cd.labels(sp["train"].top, K), cd.labels(sp["val"].top, K)
excess = int(ytr.sum() - (ytr.size - ytr.sum()))           # (#1 - #0) in train
out = {"k": K, "shuffles": SHUFFLES, "val_base_rate": float(yva.mean()), "train_excess_ones": excess, "variants": {}}
for name, flip_to, n_flip in (("base_above_half", 0, 0), ("base_below_half", 0, excess // 2 + MOVE),
                              ("base_above_half_more", 1, MOVE)):
    accs, rates = [], []
    for s in range(1, SHUFFLES + 1):
        rng = np.random.default_rng(s)
        ys = ytr[rng.permutation(ytr.size)].copy()
        if n_flip:
            pool = np.flatnonzero(ys == (1 - flip_to))
            ys[rng.choice(pool, size=n_flip, replace=False)] = flip_to
        rates.append(float(ys.mean()))
        accs.append(float((cm.Logistic().fit(xtr, ys).predict(xva)[0] == yva).mean()))
    a = np.array(accs)
    majority = 1 if np.mean(rates) > 0.5 else 0
    out["variants"][name] = {"train_base_rate": float(np.mean(rates)), "mean": float(a.mean()), "min": float(a.min()),
                             "max": float(a.max()), "share_above_half": float((a > 0.5).mean()),
                             "constant_majority_acc": float((yva == majority).mean())}
    print(name, {kk: round(v, 4) for kk, v in out["variants"][name].items()}, flush=True)
with open(os.path.join(R.RESULTS, "shuffle_mechanism2_b24.json"), "x", encoding="utf-8") as fh:   # never overwrite (CI4 #2)
    json.dump(out, fh, indent=2)
