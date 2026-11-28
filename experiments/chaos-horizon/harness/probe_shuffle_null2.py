"""Diagnostic 2 for the halted label-shuffle control.

Hypothesis (written before this run): at k = 1 the label-1 region is one middle band; shuffling keeps the training
base rate, so a learner whose decision follows that base rate puts a half-line or blob over the middle and beats 50 %
by geometry, with the sign set by whether the train base rate at k = 1 is above 1/2.
Predictions: (1) train base rate at k = 1 > 0.5; (2) at k = b - 8 = 16, where the label alternates over ~2^17 bands,
shuffled-label learners centre on 50 % within sampling noise.
Output: results/shuffle_null2_b24.json
"""
import copy
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import numpy as np
import torch

import chaos_data as cd
import chaos_models as cm
import chaos_stats as cs
import run as R

B, SEED = 24, 20261128
torch.set_num_threads(4)
sp = R.load_data(B, SEED)
xtr, xva = sp["train"].x_hat(B), sp["val"].x_hat(B)
out = {"base_rate_k1": {s: float(cd.labels(sp[s].top, 1).mean()) for s in cd.SPLITS},
       "se_val": cs.se_half(sp["val"].m)}
print("base rate k=1:", out["base_rate_k1"], "val SE", round(out["se_val"], 5), flush=True)

K = B - 8
ytr, yva = cd.labels(sp["train"].top, K), cd.labels(sp["val"].top, K)
y0 = cd.labels(sp["train"].top, 0)
base = cm.train_mlp(cm.make_mlp(cm.DEFAULT_WIDTH, torch.float32), xtr, y0, lr=cm.DEFAULT_RATE, seed=SEED)


def acc(pred):
    return float((pred == yva).mean())


def summary(name, accs, t0):
    a = np.array(accs)
    out[name] = {"k": K, "shuffles": len(a), "mean": a.mean(), "sd": a.std(ddof=1), "min": a.min(), "max": a.max(),
                 "max_abs_z": float(np.max(np.abs(a - 0.5)) / out["se_val"]),
                 "share_above_half": float((a > 0.5).mean()), "seconds": round(time.perf_counter() - t0, 1)}
    print(name, {k: (round(v, 4) if isinstance(v, float) else v) for k, v in out[name].items()}, flush=True)


t0 = time.perf_counter()
summary("A2_logistic", [acc(cm.Logistic().fit(xtr, ytr[np.random.default_rng(s).permutation(ytr.size)])
                            .predict(xva)[0]) for s in range(1, 51)], t0)
t0 = time.perf_counter()
summary("A1_lookup", [acc(cm.Lookup(22, SEED).fit(xtr, ytr[np.random.default_rng(s).permutation(ytr.size)])
                          .predict(xva)[0]) for s in range(1, 21)], t0)
for name in ("B_mlp", "C2_curriculum", "C1_regrow"):
    t0 = time.perf_counter()
    accs = []
    for s in range(1, 5):
        perm = np.random.default_rng(s).permutation(ytr.size)
        if name == "B_mlp":
            m = cm.train_mlp(cm.make_mlp(cm.DEFAULT_WIDTH, torch.float32), xtr, ytr[perm], lr=cm.DEFAULT_RATE, seed=SEED)
            accs.append(acc(cm.mlp_predict(m, xva)[0]))
        elif name == "C2_curriculum":
            m = cm.train_mlp(copy.deepcopy(base), xtr, ytr[perm], lr=cm.DEFAULT_RATE, seed=SEED)
            accs.append(acc(cm.mlp_predict(m, xva)[0]))
        else:
            t = (4.0 * xtr * (1.0 - xtr))[perm]
            m = cm.train_mlp(cm.make_mlp(cm.DEFAULT_WIDTH, torch.float64), xtr, t, lr=cm.DEFAULT_RATE, seed=SEED,
                             regression=True)
            accs.append(acc(cm.c1_predict(m, xva, K)[0]))
    summary(name, accs, t0)

with open(os.path.join(R.RESULTS, "shuffle_null2_b24.json"), "x", encoding="utf-8") as fh:   # never overwrite (CI4 #2)
    json.dump(out, fh, indent=2, default=float)
