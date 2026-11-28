"""CK5 scratch driver (council pass 11, adversarial live break). Runs the COPY of the harness only.

usage: python.exe -I -B drive.py [--sleep S] [--slow-replace S] [--die cliffs|archive:N] [--torch-version V] -- <run.py args...>
FAKES: train_mlp steps = 5 (real = 4000), select_classifier = 1 candidate, select_c1 = 1 candidate.
--sleep S          : sleep S seconds inside every fit (widens the window for a kill mid-rung)
--slow-replace S   : sleep S seconds before every replace_retry (widens crash windows)
--die cliffs       : os._exit(9) instead of the replace that writes cliffs_*.json
--die archive:N    : os._exit(9) at the (N+1)-th replace whose destination is inside an archive_* folder
--torch-version V  : report torch.__version__ = V to run.py (a simulated library-version change)
os._exit skips every handler and finally block, like a hard kill.
Every learner number produced through this driver comes from these FAKES, not from the real learners.
"""
import copy
import math
import os
import sys
import time
import traceback

SCR = os.path.dirname(os.path.abspath(__file__))
HARN = os.path.join(SCR, "harness")
sys.path.insert(0, HARN)

import numpy as np  # noqa: E402
import torch  # noqa: E402

import run  # noqa: E402
import chaos_models as cm  # noqa: E402

run.RESULTS = os.path.join(SCR, "results")
assert os.path.normpath(run.HERE) == os.path.join(SCR, "harness"), run.HERE

args = sys.argv[1:]
SLEEP, SLOW, DIE, TV = 0.0, 0.0, None, None
for opt in ("--sleep", "--slow-replace", "--die", "--torch-version"):
    if opt in args:
        i = args.index(opt)
        val = args[i + 1]
        del args[i:i + 2]
        if opt == "--sleep":
            SLEEP = float(val)
        elif opt == "--slow-replace":
            SLOW = float(val)
        elif opt == "--die":
            DIE = val
        else:
            TV = val
if args and args[0] == "--":
    args = args[1:]

_orig_train = cm.train_mlp
_orig_rr = run.replace_retry
_moves = {"n": 0}


def fast_train(model, x, target, *, lr, seed, steps=None, regression=False):
    if SLEEP:
        time.sleep(SLEEP)
    return _orig_train(model, x, target, lr=lr, seed=seed, steps=5, regression=regression)


def rr(src, dst):
    base = os.path.basename(dst)
    if DIE == "cliffs" and base.startswith("cliffs_") and not base.endswith(".tmp"):
        print("DIE: before replacing cliffs", flush=True)
        os._exit(9)
    if DIE and DIE.startswith("archive:") and ("archive_" in dst.replace("\\", "/")):
        n = int(DIE.split(":")[1])
        if _moves["n"] >= n:
            print(f"DIE: at archive move {n + 1} ({base})", flush=True)
            os._exit(9)
        _moves["n"] += 1
    if SLOW:
        time.sleep(SLOW)
    _orig_rr(src, dst)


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
run.replace_retry = rr
if TV:
    torch.__version__ = TV

sys.argv = ["run.py"] + args
print("driver argv:", sys.argv, "sleep:", SLEEP, "slow:", SLOW, "die:", DIE, "torch:", torch.__version__,
      "pid:", os.getpid(), flush=True)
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
