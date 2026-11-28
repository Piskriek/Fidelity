"""One-off probe: time one training of each kind, to size the run (brief v3 section 7 estimate)."""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
t0 = time.perf_counter()
import numpy as np
import torch
import chaos_models as cm
print(f"import {time.perf_counter() - t0:.1f} s; torch {torch.__version__}")
torch.set_num_threads(4)
rng = np.random.default_rng(1)
x = np.round(np.sin(np.pi * rng.random(1 << 17) * 0.5) ** 2 * 2 ** 24) / 2 ** 24
y = (x > 0.5).astype(np.int8)
for w in (16, 128):
    t = time.perf_counter()
    cm.train_mlp(cm.make_mlp(w, torch.float32), x, y, lr=3e-3, seed=1)
    print(f"B/C2 classifier width {w}: {time.perf_counter() - t:.1f} s for {cm.STEPS} steps")
t = time.perf_counter()
cm.train_mlp(cm.make_mlp(128, torch.float64), x, 4 * x * (1 - x), lr=3e-3, seed=1, regression=True)
print(f"C1 regressor width 128 float64: {time.perf_counter() - t:.1f} s")
