"""CH4 scratch driver (council pass 8, adversarial live probe). Runs the COPY of the harness only.

usage: python.exe -I -B drive.py [--sleep S] -- <run.py args...>
  --sleep S   sleep S seconds inside every fake learner fit (makes a rung slow enough to kill mid-rung)
FAKES: train_mlp steps = 5 (real = 4000), select_classifier = 1 candidate, select_c1 = 1 candidate.
Every number produced through this driver comes from these fakes, not from the real learners.
"""
import copy
import math
import os
import sys
import time
import traceback

SCR = os.path.dirname(os.path.abspath(__file__))   # each test folder is a full copy: <folder>\harness + <folder>\results
HARN = os.path.join(SCR, "harness")
sys.path.insert(0, HARN)

import numpy as np  # noqa: E402
import torch  # noqa: E402

import run  # noqa: E402
import chaos_models as cm  # noqa: E402

run.RESULTS = os.path.join(SCR, "results")
assert os.path.normpath(run.HERE) == os.path.join(SCR, "harness"), run.HERE

args = sys.argv[1:]
SLEEP = 0.0
if "--sleep" in args:
    i = args.index("--sleep")
    SLEEP = float(args[i + 1])
    del args[i:i + 2]
if args and args[0] == "--":
    args = args[1:]

_orig_train = cm.train_mlp


def fast_train(model, x, target, *, lr, seed, steps=None, regression=False):
    if SLEEP:
        time.sleep(SLEEP)
    return _orig_train(model, x, target, lr=lr, seed=seed, steps=5, regression=regression)


def fake_select_classifier(x_tr, y_tr, x_va, y_va, *, seed, widths=cm.WIDTHS, rates=cm.RATES, start=None):
    if start is None:
        model, width = cm.make_mlp(64, torch.float32, seed=seed), 64
    else:
        model, width = copy.deepcopy(start), None
    lr = 3e-3
    cm.train_mlp(model, x_tr, y_tr, lr=lr, seed=seed)
    acc = cm.accuracy(cm.mlp_predict(model, x_va)[0], y_va)
    return {"val_acc": acc, "width": width, "lr": lr, "model": model, "candidates": 1}


def fake_select_c1(x_tr, x_va, *, seed):
    model = cm.make_mlp(16, torch.float64, seed=seed)
    t_tr = 4.0 * x_tr * (1.0 - x_tr)
    t_va = 4.0 * x_va * (1.0 - x_va)
    cm.train_mlp(model, x_tr, t_tr, lr=3e-3, seed=seed, regression=True)
    with torch.no_grad():
        pred = model(torch.from_numpy(2.0 * x_va - 1.0).double().unsqueeze(1)).squeeze(1).numpy()
    mse = float(np.mean((pred - t_va) ** 2))
    return {"val_mse": mse, "val_rmse": math.sqrt(mse), "width": 16, "lr": 3e-3, "model": model, "candidates": 1}


cm.train_mlp = fast_train
cm.select_classifier = fake_select_classifier
cm.select_c1 = fake_select_c1

sys.argv = ["run.py"] + args
print("driver argv:", sys.argv, "sleep:", SLEEP, "pid:", os.getpid(), flush=True)
code = 0
try:
    run.main()
except SystemExit as e:
    code = e.code if isinstance(e.code, int) else (0 if e.code is None else 1)
except BaseException:
    traceback.print_exc()
    code = 1
print("EXIT_CODE", code, flush=True)
sys.exit(code)
