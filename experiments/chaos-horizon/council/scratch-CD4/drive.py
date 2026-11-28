"""CD4 driver: runs run.main() against a scratch RESULTS folder, with fast fakes for the three slow fits.
Usage: python -I -B drive.py <scratch_results_folder> <run.py args...>
Only the three fits are replaced (train_mlp steps=5, select_classifier, select_c1). Everything else is the real code.
"""
import copy
import os
import sys
import time

HARNESS = r"C:\Fidelity\experiments\chaos-horizon\harness"
sys.path.insert(0, HARNESS)

import numpy as np  # noqa: E402
import torch  # noqa: E402
import run as R  # noqa: E402
import chaos_models as cm  # noqa: E402

_real_train = cm.train_mlp


def fast_train(model, x, target, *, lr, seed, steps=5, regression=False):
    return _real_train(model, x, target, lr=lr, seed=seed, steps=5, regression=regression)


def fast_select_classifier(x_tr, y_tr, x_va, y_va, *, seed, widths=cm.WIDTHS, rates=cm.RATES, start=None):
    if start is None:
        model = cm.make_mlp(16, torch.float32, seed=seed)
        width = 16
    else:
        model = copy.deepcopy(start)
        width = None
    model = fast_train(model, x_tr, y_tr, lr=1e-2, seed=seed)
    acc = cm.accuracy(cm.mlp_predict(model, x_va)[0], y_va)
    return {"val_acc": acc, "width": width, "lr": 1e-2, "model": model, "candidates": 1}


def fast_select_c1(x_tr, x_va, *, seed):
    t_tr = 4.0 * x_tr * (1.0 - x_tr)
    model = fast_train(cm.make_mlp(16, torch.float64, seed=seed), x_tr, t_tr, lr=1e-2, seed=seed, regression=True)
    with torch.no_grad():
        pred = model(torch.from_numpy(2.0 * x_va - 1.0).double().unsqueeze(1)).squeeze(1).numpy()
    mse = float(np.mean((pred - 4.0 * x_va * (1.0 - x_va)) ** 2))
    return {"val_mse": mse, "val_rmse": mse ** 0.5, "width": 16, "lr": 1e-2, "model": model, "candidates": 1}


def main() -> None:
    folder = os.path.abspath(sys.argv[1])
    os.makedirs(folder, exist_ok=True)
    R.RESULTS = folder
    cm.train_mlp = fast_train
    cm.select_classifier = fast_select_classifier
    cm.select_c1 = fast_select_c1
    sys.argv = ["run.py"] + sys.argv[2:]
    t0 = time.perf_counter()
    code = 0
    try:
        R.main()
    except SystemExit as e:
        code = e.code if isinstance(e.code, int) else (0 if e.code is None else 1)
    print(f"DRIVER EXIT {code} wall={time.perf_counter() - t0:.1f}s", flush=True)


if __name__ == "__main__":
    main()
