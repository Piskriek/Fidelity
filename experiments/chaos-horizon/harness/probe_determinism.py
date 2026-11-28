import copy, os, sys
sys.path.insert(0, r"C:\Fidelity\experiments\chaos-horizon\harness")
import numpy as np, torch
import chaos_data as cd, chaos_models as cm, run as R
sp = R.load_data(24, 20261128)
xtr, xva = sp["train"].x_hat(24), sp["val"].x_hat(24)
y0, y44 = cd.labels(sp["train"].top, 0), cd.labels(sp["train"].top, 44)
for th in (4, 1):
    torch.set_num_threads(th)
    outs = []
    for rep in range(2):
        base = cm.train_mlp(cm.make_mlp(64, torch.float32), xtr, y0, lr=3e-3, seed=20261128)
        m = cm.train_mlp(copy.deepcopy(base), xtr, y44, lr=3e-3, seed=20261128)
        outs.append(cm.mlp_scores(m, xva))
    d = float(np.max(np.abs(outs[0] - outs[1])))
    print(f"threads={th}: max |score difference| between two identical C2 trainings = {d:.3e}", flush=True)
