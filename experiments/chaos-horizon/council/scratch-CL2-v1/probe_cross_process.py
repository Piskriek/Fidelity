"""Cross-process reproducibility probe (2026-11-28): within one process, two identical C2 trainings agreed exactly
with 1 thread (results/determinism_probe.log), but the C2 "beyond" control differed between two separate runs
(0.5013 vs 0.5019). Hypothesis [inference]: the BLAS library takes alignment-dependent code paths; MKL_CBWR=COMPATIBLE
should force identical results. Usage: python -I -B probe_cross_process.py <label>   (env MKL_CBWR set by caller)
Prints a SHA-256 of the validation scores of a C2-beyond-style training."""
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

torch.set_num_threads(1)
if len(sys.argv) > 2 and sys.argv[2] == "strict":
    torch.backends.mkldnn.enabled = False
    torch.use_deterministic_algorithms(True)
sp = R.load_data(24, 20261128)
xtr, xva = sp["train"].x_hat(24), sp["val"].x_hat(24)
y0, y44 = cd.labels(sp["train"].top, 0), cd.labels(sp["train"].top, 44)
base = cm.train_mlp(cm.make_mlp(64, torch.float32), xtr, y0, lr=3e-3, seed=20261128)
m = cm.train_mlp(copy.deepcopy(base), xtr, y44, lr=3e-3, seed=20261128)
s = cm.mlp_scores(m, xva)
acc = float(((s > 0.5).astype(np.int8) == cd.labels(sp["val"].top, 44)).mean())
print(f"{sys.argv[1]} mode={sys.argv[2] if len(sys.argv) > 2 else 'default'} "
      f"MKL_CBWR={os.environ.get('MKL_CBWR', '(unset)')} acc={acc:.6f} "
      f"sha={hashlib.sha256(s.tobytes()).hexdigest()[:16]}", flush=True)
