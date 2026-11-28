"""CE5 driver: imports run.py from the scratch copy, points RESULTS at the scratch results, installs fast fakes,
then calls run.main() with the arguments given on the command line. Only scratch-CE5 is written."""
import os
import sys

H = "C:/Fidelity/experiments/chaos-horizon/council/scratch-CE5/harness"
sys.path.insert(0, H)

import copy  # noqa: E402
import math  # noqa: E402

import numpy as np  # noqa: E402
import torch  # noqa: E402

import run  # noqa: E402
import chaos_models as cm  # noqa: E402

run.RESULTS = "C:/Fidelity/experiments/chaos-horizon/council/scratch-CE5/results"
assert os.path.normpath(run.HERE) == os.path.normpath(H), run.HERE

# fast fake 1: train_mlp with 5 Adam steps (the 4000-step default is what makes a real fit slow)
_real_train = cm.train_mlp


def fast_train(model, x, target, *, lr, seed, steps=5, regression=False):
    return _real_train(model, x, target, lr=lr, seed=seed, steps=5, regression=regression)


cm.train_mlp = fast_train


# fast fake 2: B/C2 classifier selection, one candidate
def fake_select_classifier(x_tr, y_tr, x_va, y_va, *, seed, widths=cm.WIDTHS, rates=cm.RATES, start=None):
    if os.environ.get("CE5_CTRLC") == "1":
        raise KeyboardInterrupt("CE5 injected Ctrl-C inside select_classifier")
    if start is None:
        w = 64
        model = cm.make_mlp(w, torch.float32, seed=seed)
    else:
        w = None
        model = copy.deepcopy(start)
    model = cm.train_mlp(model, x_tr, y_tr, lr=cm.DEFAULT_RATE, seed=seed)
    acc = cm.accuracy(cm.mlp_predict(model, x_va)[0], y_va)
    return {"val_acc": acc, "width": w, "lr": cm.DEFAULT_RATE, "model": model, "candidates": 1}


# fast fake 3: C1 seed selection, one candidate
def fake_select_c1(x_tr, x_va, *, seed):
    t_tr = 4.0 * x_tr * (1.0 - x_tr)
    t_va = 4.0 * x_va * (1.0 - x_va)
    model = cm.train_mlp(cm.make_mlp(16, torch.float64, seed=seed), x_tr, t_tr, lr=cm.RATES[1], seed=seed,
                         regression=True)
    with torch.no_grad():
        pred = model(torch.from_numpy(2.0 * x_va - 1.0).double().unsqueeze(1)).squeeze(1).numpy()
    rmse = math.sqrt(float(np.mean((pred - t_va) ** 2)))
    return {"val_mse": rmse ** 2, "val_rmse": rmse, "width": 16, "lr": cm.RATES[1], "model": model, "candidates": 1}


cm.select_classifier = fake_select_classifier
cm.select_c1 = fake_select_c1

if __name__ == "__main__":
    print("DRIVER argv:", sys.argv[1:], "code:", run.code_hash()[:16], flush=True)
    try:
        run.main()
        print("DRIVER EXIT 0", flush=True)
    except SystemExit as e:
        print("DRIVER EXIT", e.code, flush=True)
        sys.exit(e.code)
    except KeyboardInterrupt:
        print("DRIVER KEYBOARD INTERRUPT propagated out of main()", flush=True)
        sys.exit(130)
