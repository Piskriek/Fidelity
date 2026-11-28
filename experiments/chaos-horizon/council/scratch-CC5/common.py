"""Shared setup for the CC5 break probes. Writes only inside scratch-CC5\\res (never under results\\)."""
import copy
import os
import shutil
import sys

SCR = r"C:\Fidelity\experiments\chaos-horizon\council\scratch-CC5"
HARN = r"C:\Fidelity\experiments\chaos-horizon\harness"
REAL = r"C:\Fidelity\experiments\chaos-horizon\results"
RES = os.path.join(SCR, "res")
COPIES = ["data_b24_s20261128.npz", "gates_b24_s20261128.json", "controls_b24_s20261128.json"]

sys.path.insert(0, HARN)
import run  # noqa: E402
import chaos_models as cm  # noqa: E402
import torch  # noqa: E402

run.RESULTS = RES
assert os.path.normcase(run.RESULTS).startswith(os.path.normcase(SCR)), run.RESULTS

_orig_train = cm.train_mlp
CALLS = {"prepare": 0, "controls": 0, "select_c1": 0, "select_classifier": 0}


def fast_train(model, x, target, *, lr, seed, steps=None, regression=False):
    return _orig_train(model, x, target, lr=lr, seed=seed, steps=5, regression=regression)


def fake_select_classifier(x_tr, y_tr, x_va, y_va, *, seed, widths=cm.WIDTHS, rates=cm.RATES, start=None):
    CALLS["select_classifier"] += 1
    m = cm.make_mlp(16, torch.float32, seed=seed) if start is None else copy.deepcopy(start)
    m = cm.train_mlp(m, x_tr, y_tr, lr=1e-2, seed=seed)
    acc = cm.accuracy(cm.mlp_predict(m, x_va)[0], y_va)
    return {"val_acc": acc, "width": 16 if start is None else None, "lr": 1e-2, "model": m, "candidates": 1}


def fake_select_c1(x_tr, x_va, *, seed):
    CALLS["select_c1"] += 1
    import math
    import numpy as np
    t_tr = 4.0 * x_tr * (1.0 - x_tr)
    m = cm.train_mlp(cm.make_mlp(16, torch.float64, seed=seed), x_tr, t_tr, lr=1e-2, seed=seed, regression=True)
    return {"val_mse": 0.01, "val_rmse": math.sqrt(0.01), "width": 16, "lr": 1e-2, "model": m, "candidates": 1}


cm.train_mlp = fast_train
cm.select_classifier = fake_select_classifier
cm.select_c1 = fake_select_c1
run.cm_patched = True


def fresh_res():
    if os.path.exists(RES):
        shutil.rmtree(RES)
    os.makedirs(RES)
    for f in COPIES:
        shutil.copy(os.path.join(REAL, f), os.path.join(RES, f))


def set_argv(*args):
    sys.argv = ["run.py"] + list(args)


def count_phases():
    """Wrap the phase functions so a driver can see which ran."""
    orig_p, orig_c = run.phase_prepare, run.phase_controls

    def p(*a, **k):
        CALLS["prepare"] += 1
        return orig_p(*a, **k)

    def c(*a, **k):
        CALLS["controls"] += 1
        return orig_c(*a, **k)
    run.phase_prepare, run.phase_controls = p, c


def ls(prefix_glob=""):
    return sorted(os.listdir(RES))
