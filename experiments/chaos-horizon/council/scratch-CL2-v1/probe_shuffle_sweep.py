"""Evidence for the owner's control-1 decision (council CB1: the replacement k was chosen from one probe after a halt).

For each k in a fixed list (declared here before running), 200 label shuffles of the logistic learner (the one that
showed the k = 1 geometry effect most clearly), 1 thread, the control's logistic settings. Reports the mean validation
accuracy, the share of shuffles above 50 %, and the share outside the 3 SE control band (the measured false-halt rate
for a clean learner). The shuffles are seeded 1 .. 200, not the control's own [seed, 3, k] stream: this estimates the
spread of clean shuffles, it does not replay the control.
Output: results/shuffle_sweep_b24_code<first 12 of the harness code hash>.json, with the code and data hashes and the
time (council CI1 #1: the first sweep, results/shuffle_sweep_b24.json from 08:25Z, recorded neither). Never overwrites.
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
import chaos_stats as cs
import run as R

torch.set_num_threads(1)
B, SEED, SHUFFLES = 24, 20261128, 200
K_LIST = (1, 2, 4, 8, 12, 16, 20)
sp = R.load_data(B, SEED)
xtr, xva = sp["train"].x_hat(B), sp["val"].x_hat(B)
se = cs.se_half(sp["val"].m)
CODE = R.code_hash()
if CODE != R.START_CODE_HASH:                                    # council CJ5 #3: same check as run.py's own
    raise SystemExit("the harness code changed while this probe was starting; nothing was written")
DATA = R.sha256_file(os.path.join(R.RESULTS, f"data_b{B}_s{SEED}.npz"))
OUT = os.path.join(R.RESULTS, f"shuffle_sweep_b{B}_code{CODE[:12]}.json")
if os.path.exists(OUT):
    raise SystemExit(f"{OUT} exists; nothing was changed")
out = {"b": B, "seed": SEED, "learner": "A2_logistic", "shuffles_per_k": SHUFFLES, "band": 3 * se,
       "code_sha256": CODE, "data_sha256": DATA, "started_utc": R.utc_now(), "rows": []}
for k in K_LIST:
    t0 = time.perf_counter()
    ytr, yva = cd.labels(sp["train"].top, k), cd.labels(sp["val"].top, k)
    accs = np.array([float((cm.Logistic().fit(xtr, ytr[np.random.default_rng(s).permutation(ytr.size)])
                            .predict(xva)[0] == yva).mean()) for s in range(1, SHUFFLES + 1)])
    row = {"k": k, "train_base_rate": float(ytr.mean()), "val_base_rate": float(yva.mean()),
           "mean": float(accs.mean()), "sd": float(accs.std(ddof=1)), "share_above_half": float((accs > 0.5).mean()),
           "share_outside_band": float((np.abs(accs - 0.5) > 3 * se).mean()),
           "max_abs_z": float(np.max(np.abs(accs - 0.5)) / se), "seconds": round(time.perf_counter() - t0, 1)}
    out["rows"].append(row)
    print({kk: (round(v, 4) if isinstance(v, float) else v) for kk, v in row.items()}, flush=True)
out["finished_utc"] = R.utc_now()
if R.code_hash() != CODE:
    raise SystemExit("the harness code changed during the sweep; nothing was written")
with open(OUT, "x", encoding="utf-8") as fh:                     # never overwrite (council CI4 #2)
    json.dump(out, fh, indent=2)
print("written", OUT, flush=True)
