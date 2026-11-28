"""Mechanism test for the k = 1 shuffle result (council CA1 finding 2: the cause was inferred, not measured).

Hypothesis H (geometry): with shuffled labels a logistic regression keeps only the train base rate; if that rate is
above 1/2 its "1" side is a half-line that covers the middle band (where k = 1 labels are 1), so it scores >= 50 %;
if the rate is below 1/2 its "1" side is a half-line away from the middle, so it scores <= 50 %.
Alternative L (leak): label information reaches the learner some other way; accuracy stays above 50 % either way.
Test: same 200 shuffles, once with the original train set (base rate 0.50105) and once after dropping just enough
label-1 rows to put the base rate below 1/2. H predicts the share above 50 % flips from ~1 to ~0. L predicts no flip.
Output: results/shuffle_mechanism_b24.json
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

B, SEED, K, SHUFFLES = 24, 20261128, 1, 200
sp = R.load_data(B, SEED)
xtr, xva = sp["train"].x_hat(B), sp["val"].x_hat(B)
ytr, yva = cd.labels(sp["train"].top, K), cd.labels(sp["val"].top, K)

ones = np.flatnonzero(ytr == 1)
excess = int(ytr.sum() - (ytr.size - ytr.sum()))          # (#1 - #0)
drop = np.random.default_rng(99).choice(ones, size=excess + 400, replace=False)
keep = np.setdiff1d(np.arange(ytr.size), drop)
variants = {"original": (xtr, ytr), "base_rate_below_half": (xtr[keep], ytr[keep])}

out = {"k": K, "shuffles": SHUFFLES, "val_base_rate": float(yva.mean())}
for name, (x, y) in variants.items():
    accs = []
    for s in range(1, SHUFFLES + 1):
        ys = y[np.random.default_rng(s).permutation(y.size)]
        accs.append(float((cm.Logistic().fit(x, ys).predict(xva)[0] == yva).mean()))
    a = np.array(accs)
    out[name] = {"train_rows": int(y.size), "train_base_rate": float(y.mean()), "mean": float(a.mean()),
                 "min": float(a.min()), "max": float(a.max()), "share_above_half": float((a > 0.5).mean())}
    print(name, out[name], flush=True)

with open(os.path.join(R.RESULTS, "shuffle_mechanism_b24.json"), "x", encoding="utf-8") as fh:   # never overwrite (CI4 #2)
    json.dump(out, fh, indent=2)
