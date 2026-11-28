"""Diagnostic for the halted label-shuffle control (controls_b24.json, 2026-11-28).

Question: with training labels shuffled at k = 1, is validation accuracy centred on 50 % across many shuffles
(no leak; one shuffle just lands far from 50 % because the learner's output is one arbitrary function of x),
or consistently above 50 % (a leak)? Varies only the shuffle permutation; model settings as in the control.
Output: results/shuffle_null_b24.json
"""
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
import run as R

B, SEED, K = 24, 20261128, 1
torch.set_num_threads(4)
sp = R.load_data(B, SEED)
xtr, xva = sp["train"].x_hat(B), sp["val"].x_hat(B)
ytr, yva = cd.labels(sp["train"].top, K), cd.labels(sp["val"].top, K)
y0 = cd.labels(sp["train"].top, 0)
base = cm.train_mlp(cm.make_mlp(cm.DEFAULT_WIDTH, torch.float32), xtr, y0, lr=cm.DEFAULT_RATE, seed=SEED)
out = {}


def acc(pred):
    return float((pred == yva).mean())


def summary(name, accs, t0):
    a = np.array(accs)
    out[name] = {"shuffles": len(a), "mean": a.mean(), "sd": a.std(ddof=1), "min": a.min(), "max": a.max(),
                 "share_above_half": float((a > 0.5).mean()), "accs": [round(v, 4) for v in a],
                 "seconds": round(time.perf_counter() - t0, 1)}
    print(name, {k: (round(v, 4) if isinstance(v, float) else v) for k, v in out[name].items() if k != "accs"},
          flush=True)


t0 = time.perf_counter()
summary("A2_logistic", [acc(cm.Logistic().fit(xtr, ytr[np.random.default_rng(s).permutation(ytr.size)])
                            .predict(xva)[0]) for s in range(1, 201)], t0)
t0 = time.perf_counter()
summary("A1_lookup", [acc(cm.Lookup(22, SEED).fit(xtr, ytr[np.random.default_rng(s).permutation(ytr.size)])
                          .predict(xva)[0]) for s in range(1, 51)], t0)
R_MLP = 8
for name in ("B_mlp", "C2_curriculum", "C1_regrow"):
    t0 = time.perf_counter()
    accs = []
    for s in range(1, R_MLP + 1):
        perm = np.random.default_rng(s).permutation(ytr.size)
        if name == "B_mlp":
            m = cm.train_mlp(cm.make_mlp(cm.DEFAULT_WIDTH, torch.float32), xtr, ytr[perm], lr=cm.DEFAULT_RATE, seed=SEED)
            accs.append(acc(cm.mlp_predict(m, xva)[0]))
        elif name == "C2_curriculum":
            import copy
            m = cm.train_mlp(copy.deepcopy(base), xtr, ytr[perm], lr=cm.DEFAULT_RATE, seed=SEED)
            accs.append(acc(cm.mlp_predict(m, xva)[0]))
        else:
            t = (4.0 * xtr * (1.0 - xtr))[perm]
            m = cm.train_mlp(cm.make_mlp(cm.DEFAULT_WIDTH, torch.float64), xtr, t, lr=cm.DEFAULT_RATE, seed=SEED,
                             regression=True)
            accs.append(acc(cm.c1_predict(m, xva, K)[0]))
    summary(name, accs, t0)

with open(os.path.join(R.RESULTS, "shuffle_null_b24.json"), "x", encoding="utf-8") as fh:   # never overwrite (CI4 #2)
    json.dump(out, fh, indent=2, default=float)
