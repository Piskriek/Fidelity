"""Determinism probe 3 (council CG1 finding 4): probe 2 covered only the float32 MLP path. This covers C1's float64
regression seed and A2's L-BFGS logistic, with seeded weights as the harness uses them.

Usage: python -I -B probe_determinism3.py within        -> 4 threads twice and 1 thread twice in one process
       python -I -B probe_determinism3.py cross <label> -> 1 thread; prints SHA-256 fingerprints of the outputs
"""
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
y16 = cd.labels(sp["train"].top, 16)


def c1_out():
    t = 4.0 * xtr * (1.0 - xtr)
    m = cm.train_mlp(cm.make_mlp(64, torch.float64, seed=SEED), xtr, t, lr=3e-3, seed=SEED, regression=True)
    return cm.c1_apply(m, xva, 3)


def a2_out():
    return cm.Logistic().fit(xtr, y16).predict(xva)[1]


def fp(a):
    return hashlib.sha256(np.ascontiguousarray(a).tobytes()).hexdigest()[:16]


if sys.argv[1] == "within":
    for th in (4, 1):
        torch.set_num_threads(th)
        for name, fn in (("C1 float64 regression", c1_out), ("A2 logistic L-BFGS", a2_out)):
            a, b = fn(), fn()
            print(f"within-process threads={th} {name}: max |difference| = {float(np.max(np.abs(a - b))):.3e}",
                  flush=True)
else:
    torch.set_num_threads(1)
    print(f"cross-process {sys.argv[2]} threads=1: C1 {fp(c1_out())}  A2 {fp(a2_out())}", flush=True)
