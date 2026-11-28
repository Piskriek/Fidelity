"""Determinism probe 2 (council CE1 finding 7): probe 1 built models with an unseeded make_mlp, so its 4-thread pair
started from different initial weights while its 1-thread pair started from the same ones; thread effects and
initialisation were confounded. Here every model is built with make_mlp(..., seed=SEED), exactly as the harness does.

Usage: python -I -B probe_determinism2.py within        -> 4 threads twice and 1 thread twice in one process
       python -I -B probe_determinism2.py cross <label> -> one 1-thread training; prints a SHA-256 of its scores
Output lines are appended to results/determinism_probe2.log by the caller.
"""
import copy
import hashlib
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import numpy as np
import torch

import chaos_data as cd
import chaos_models as cm
import run as R

SEED = 20261128
sp = R.load_data(24, SEED)
xtr, xva = sp["train"].x_hat(24), sp["val"].x_hat(24)
y0, y44 = cd.labels(sp["train"].top, 0), cd.labels(sp["train"].top, 44)


def one():
    base = cm.train_mlp(cm.make_mlp(64, torch.float32, seed=SEED), xtr, y0, lr=3e-3, seed=SEED)
    m = cm.train_mlp(copy.deepcopy(base), xtr, y44, lr=3e-3, seed=SEED)
    return cm.mlp_scores(m, xva)


if sys.argv[1] == "within":
    for th in (4, 1):
        torch.set_num_threads(th)
        a, b = one(), one()
        print(f"within-process threads={th}: max |score difference| between two seeded trainings = "
              f"{float(np.max(np.abs(a - b))):.3e}", flush=True)
else:
    torch.set_num_threads(1)
    s = one()
    print(f"cross-process {sys.argv[2]} threads=1: sha256(scores) = {hashlib.sha256(s.tobytes()).hexdigest()[:16]}",
          flush=True)
