import sys, os, copy
HARN = r"C:\Fidelity\experiments\chaos-horizon\council\scratch-CF4\harness"
RES = r"C:\Fidelity\experiments\chaos-horizon\council\scratch-CF4\results"
sys.path.insert(0, HARN)
import torch
import run
import chaos_models as cm
run.RESULTS = RES
MODE = sys.argv[1]
sys.argv = ["run.py"] + sys.argv[2:]
_real_train = cm.train_mlp
_real_sel = cm.select_classifier
_real_c1 = cm.select_c1

def fast_train(model, x, target, *, lr, seed, steps=cm.STEPS, regression=False):
    return _real_train(model, x, target, lr=lr, seed=seed, steps=5, regression=regression)

def fast_sel(x_tr, y_tr, x_va, y_va, *, seed, widths=cm.WIDTHS, rates=cm.RATES, start=None):
    if MODE == "ctrlc":
        raise KeyboardInterrupt("fake Ctrl-C from driver")
    model = copy.deepcopy(start) if start is not None else cm.make_mlp(cm.DEFAULT_WIDTH, torch.float32, seed=seed)
    model = _real_train(model, x_tr, y_tr, lr=cm.DEFAULT_RATE, seed=seed, steps=5)
    if MODE == "nan":
        with torch.no_grad():
            for p in model.parameters():
                p.fill_(float("nan"))
        acc = 0.5
    else:
        acc = cm.accuracy(cm.mlp_predict(model, x_va)[0], y_va)
    return {"val_acc": acc, "width": cm.DEFAULT_WIDTH if start is None else None, "lr": cm.DEFAULT_RATE,
            "model": model, "candidates": 1}

def fast_c1(x_tr, x_va, *, seed):
    t_tr = 4.0 * x_tr * (1.0 - x_tr)
    model = _real_train(cm.make_mlp(cm.WIDTHS[0], torch.float64, seed=seed), x_tr, t_tr, lr=cm.RATES[0],
                        seed=seed, steps=5, regression=True)
    return {"val_mse": 0.01, "val_rmse": 0.1, "width": cm.WIDTHS[0], "lr": cm.RATES[0], "model": model,
            "candidates": 1}

cm.train_mlp = fast_train
cm.select_classifier = fast_sel
cm.select_c1 = fast_c1
print("MODE", MODE, "ARGV", sys.argv, "RESULTS", run.RESULTS, flush=True)
try:
    run.main()
    print("EXIT 0", flush=True)
except SystemExit as e:
    print("EXIT", e.code, flush=True)
    sys.exit(e.code)
