"""Scratch driver for the CG5 council test. Imports run.py from the scratch copy only.

usage: python.exe -I -B drive.py [--crash] -- <run.py args...>
  --crash  raise RuntimeError at the 2nd active learner of ladder rung 2 (rung index 2, 0-based)
"""
import copy
import math
import os
import sys
import traceback

SCR = r"C:\Fidelity\experiments\chaos-horizon\council\scratch-CG5"
HARN = os.path.join(SCR, "harness")
sys.path.insert(0, HARN)

import numpy as np  # noqa: E402
import torch  # noqa: E402

import run  # noqa: E402
import chaos_models as cm  # noqa: E402
import chaos_bayes as cb  # noqa: E402
import chaos_stats as cs  # noqa: E402

run.RESULTS = os.path.join(SCR, "results")
assert os.path.normpath(run.HERE) == os.path.join(SCR, "harness"), run.HERE

args = sys.argv[1:]
crash = "--crash" in args
if crash:
    args.remove("--crash")
CRASH_C1 = "--crash-c1" in args
if CRASH_C1:
    args.remove("--crash-c1")
if args and args[0] == "--":
    args = args[1:]

# ---- fast fakes (steps = 5 for train_mlp; select_* reduced to one candidate)
_orig_train = cm.train_mlp
CALLS = {"fast_train": 0}


def fast_train(model, x, target, *, lr, seed, steps=None, regression=False):
    CALLS["fast_train"] += 1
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
    if CRASH_C1:
        raise RuntimeError("fake crash inside select_c1")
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

# ---- optional crash at the 2nd active learner of rung 2 (ladder phase only)
if crash:
    _orig_bayes = cb.bayes_predict
    _orig_tvc = cs.test_vs_chance
    ST = {"rung": -1, "calls": 0}

    def bayes_wrap(*a, **kw):
        if run.CURRENT["phase"] == "ladder":
            ST["rung"] += 1
            ST["calls"] = 0
        return _orig_bayes(*a, **kw)

    def tvc_wrap(*a, **kw):
        if run.CURRENT["phase"] == "ladder":
            ST["calls"] += 1
            # call 1 of a rung is the Bayes row; calls 2.. are active learners
            if ST["rung"] == 2 and ST["calls"] == 3:
                print("FAKE CRASH: rung 2, second active learner", flush=True)
                raise RuntimeError("fake crash at rung 2, second learner")
        return _orig_tvc(*a, **kw)

    cb.bayes_predict = bayes_wrap
    cs.test_vs_chance = tvc_wrap

sys.argv = ["run.py"] + args
print("argv:", sys.argv, "crash:", crash, flush=True)
code = 0
try:
    run.main()
except SystemExit as e:
    code = e.code if isinstance(e.code, int) else (0 if e.code is None else 1)
except BaseException:
    traceback.print_exc()
    code = 1
print("EXIT_CODE", code, "fast_train_calls", CALLS["fast_train"], flush=True)
sys.exit(code)
