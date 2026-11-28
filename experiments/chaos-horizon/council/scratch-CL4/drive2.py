"""CL4 scratch driver (council pass 12, adversarial live break on a COPY). Runs the COPY of the harness only.

usage: python.exe -I -B drive2.py [--sleep S] [--dump-states DIR] [--state-die row:N|file:N] [--die archive:N]
                                  [--torch-version V] -- <run.py args...>
FAKES (every learner number produced through this driver comes from these, not from the real learners):
  train_mlp steps = 5 (real = 4000), select_classifier = 1 candidate, select_c1 = 1 candidate.
  With these fakes B and C2 write byte-identical checkpoints, so a B-for-C2 swap is not a real swap.
--sleep S            : sleep S seconds inside every fit (widens the window for an external kill)
--dump-states DIR    : copy every state file write (the exact bytes handed to write_bytes) to DIR/state_NNN.json
--state-die row:N    : os._exit(9) at the N-th state save, AFTER its ledger row and BEFORE its state file
--state-die file:N   : os._exit(9) at the N-th state save, AFTER its state file is replaced
os._exit skips every handler and finally block, like a hard kill.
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
SLEEP, DUMP, SDIE, DIE, TV = 0.0, None, None, None, None
for opt in ("--sleep", "--dump-states", "--state-die", "--die", "--torch-version"):
    if opt in args:
        i = args.index(opt)
        val = args[i + 1]
        del args[i:i + 2]
        if opt == "--sleep":
            SLEEP = float(val)
        elif opt == "--dump-states":
            DUMP = val
        elif opt == "--state-die":
            SDIE = val
        elif opt == "--die":
            DIE = val
        else:
            TV = val
if args and args[0] == "--":
    args = args[1:]

_orig_train = cm.train_mlp
_orig_wb = run.write_bytes
_orig_rr = run.replace_retry
_moves = {"n": 0, "state": 0}


def fast_train(model, x, target, *, lr, seed, steps=None, regression=False):
    if SLEEP:
        time.sleep(SLEEP)
    return _orig_train(model, x, target, lr=lr, seed=seed, steps=5, regression=regression)


def wb(name, data):
    if name.startswith("ladder_state_"):
        _moves["state"] += 1
        n = _moves["state"]
        if DUMP:
            os.makedirs(DUMP, exist_ok=True)
            with open(os.path.join(DUMP, "state_%03d.json" % n), "wb") as fh:
                fh.write(data)
        if SDIE == "row:%d" % n:
            print("DIE: state save %d, after its ledger row, before its file" % n, flush=True)
            os._exit(9)
        _orig_wb(name, data)
        if SDIE == "file:%d" % n:
            print("DIE: state save %d, after its file" % n, flush=True)
            os._exit(9)
        return
    _orig_wb(name, data)


def rr(src, dst):
    base = os.path.basename(dst)
    if DIE and DIE.startswith("archive:") and ("archive_" in dst.replace("\\", "/")):
        n = int(DIE.split(":")[1])
        if _moves["n"] >= n:
            print(f"DIE: at archive move {n + 1} ({base})", flush=True)
            os._exit(9)
        _moves["n"] += 1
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
run.write_bytes = wb
run.replace_retry = rr
if TV:
    torch.__version__ = TV

sys.argv = ["run.py"] + args
print("driver argv:", sys.argv, "sleep:", SLEEP, "dump:", DUMP, "state_die:", SDIE, "die:", DIE,
      "torch:", torch.__version__, "pid:", os.getpid(), flush=True)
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
