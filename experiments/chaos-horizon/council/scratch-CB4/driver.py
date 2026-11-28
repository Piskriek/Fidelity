"""CB4 adversarial runtime driver. Writes only under scratch-CB4. Fast fakes replace select_classifier / select_c1
(real train_mlp kept, steps=5). Usage: python -I -B driver.py <scenario> <folder>
"""
import sys, os, json, csv, copy, shutil, subprocess, hashlib, glob

SCR = "C:/Fidelity/experiments/chaos-horizon/council/scratch-CB4"
REAL = "C:/Fidelity/experiments/chaos-horizon/results"
HARN = "C:/Fidelity/experiments/chaos-horizon/harness"
sys.path.insert(0, HARN)

import numpy as np
import torch
import run
import chaos_data as cd
import chaos_models as cm

B, SEED = 24, 20261128
T = f"b{B}_s{SEED}"
torch.set_num_threads(1)
CALLS = {"sc": 0, "c1": 0}


def fake_select_classifier(x_tr, y_tr, x_va, y_va, *, seed, widths=cm.WIDTHS, rates=cm.RATES, start=None):
    CALLS["sc"] += 1
    best = None
    lr = rates[0]
    if start is None:
        torch.manual_seed(seed)
        model = cm.make_mlp(16, torch.float32)
    else:
        model = copy.deepcopy(start)
    cm.train_mlp(model, x_tr, y_tr, lr=lr, seed=seed, steps=5)
    acc = float((cm.mlp_predict(model, x_va)[0] == y_va).mean())
    best = (acc, 16 if start is None else None, lr, model)
    return {"val_acc": best[0], "width": best[1], "lr": best[2], "model": best[3], "candidates": 1}


def fake_select_c1(x_tr, x_va, *, seed):
    CALLS["c1"] += 1
    torch.manual_seed(seed)
    model = cm.make_mlp(16, torch.float64)
    cm.train_mlp(model, x_tr, 4.0 * x_tr * (1.0 - x_tr), lr=1e-3, seed=seed, steps=5, regression=True)
    return {"val_mse": 0.1, "val_rmse": 0.316, "width": 16, "lr": 1e-3, "model": model, "candidates": 12}


cm.select_classifier = fake_select_classifier
cm.select_c1 = fake_select_c1


def install(name):
    d = os.path.join(SCR, name)
    os.makedirs(d, exist_ok=True)
    for f in (f"gates_{T}.json", f"controls_{T}.json", f"data_{T}.npz"):
        shutil.copy(os.path.join(REAL, f), os.path.join(d, f))
    run.RESULTS = d
    run.CURRENT.update(b=B, seed=SEED)
    return d


def load_csv(d):
    with open(os.path.join(d, f"metrics_{T}.csv"), newline="", encoding="utf-8") as fh:
        return list(csv.reader(fh))


def summarise(d):
    out = {}
    rec = json.load(open(os.path.join(d, f"run_{T}.json")))
    out.update(run_status=rec.get("status"), run_phase=rec.get("phase"), run_reason=rec.get("reason"),
               run_pid=rec.get("pid"))
    rows = load_csv(d)
    body = rows[1:]
    keys = [(r[0], int(r[3])) for r in body]
    out.update(csv_rows=len(body), dup_keys=len(keys) - len(set(keys)), bayes_rows=sum(1 for r in body if r[0] == "Bayes"))
    out["max_k_per_model"] = {m: max(k for (mm, k) in keys if mm == m) for m in sorted({x[0] for x in keys})}
    cl = os.path.join(d, f"cliffs_{T}.json")
    if os.path.exists(cl):
        c = json.load(open(cl))
        out["cliffs"] = c["cliffs"]
        out["bayes_cliff"] = c["bayes_cliff"]
        after = {}
        for m, cv in c["cliffs"].items():
            if isinstance(cv, int):
                after[m] = sorted({k for (mm, k) in keys if mm == m and k > cv})
        out["learner_rows_after_cliff"] = after
        out["learner_rows_at_or_before_cliff_gap"] = {m: [k for (mm, k) in keys if mm == m and k == cv] for m, cv in c["cliffs"].items() if isinstance(cv, int)}
    out["lock_present"] = os.path.exists(os.path.join(d, f"lock_{T}.json"))
    out["c2_files"] = len(glob.glob(os.path.join(d, f"c2_{T}_k*.pt")))
    out["calls"] = dict(CALLS)
    return out, keys


def show(tag, d):
    s, _ = summarise(d)
    print(tag, json.dumps(s, indent=1), flush=True)
    lp = os.path.join(d, "commands.log")
    log = open(lp, encoding="utf-8").read().splitlines() if os.path.exists(lp) else ["(no commands.log)"]
    print(tag, "commands.log tail:", *log[-4:], sep="\n   ", flush=True)


def sha(p):
    return hashlib.sha256(open(p, "rb").read()).hexdigest()[:16]


def main_argv(phase, extra=()):
    sys.argv = ["run.py", "--phase", phase, "--b", str(B), "--seed", str(SEED), *extra]


def scen_full():
    d = install("r_full")
    run.phase_ladder(B, SEED, 0.0)
    show("FULL", d)


def scen_pause_a(name="r_pause"):
    d = install(name)
    run.phase_ladder(B, SEED, 0.0001)
    show("PAUSE_A", d)


def scen_pause_b(name="r_pause"):
    d = install(name)
    run.phase_ladder(B, SEED, 0.0)
    s, keys = summarise(d)
    _, ref = summarise(os.path.join(SCR, "r_full"))
    print("PAUSE_B resume-vs-full keyset equal:", sorted(set(keys)) == sorted(set(ref)),
          "| rows:", len(keys), "vs", len(ref), flush=True)
    print("PAUSE_B fitted-ready: calls", dict(CALLS), flush=True)
    show("PAUSE_B", d)


def scen_crash_a():
    d = install("r_crash")
    train_top = run.load_data(B, SEED)["train"].top
    want = cd.labels(train_top, 2)
    orig = cm.Logistic.fit
    flag = {"done": False}

    def boom(self, x, y):
        if not flag["done"] and np.array_equal(y, want):
            flag["done"] = True
            raise RuntimeError("injected crash in A2_logistic at k=2")
        return orig(self, x, y)
    cm.Logistic.fit = boom
    main_argv("ladder")
    try:
        run.main()
        print("CRASH_A: no exception (unexpected)", flush=True)
    except RuntimeError as e:
        print("CRASH_A: raised:", e, flush=True)
    show("CRASH_A", d)


def scen_crash_b():
    d = install("r_crash")
    main_argv("ladder")
    run.main()
    s, keys = summarise(d)
    _, ref = summarise(os.path.join(SCR, "r_full"))
    print("CRASH_B keyset equal to full:", sorted(set(keys)) == sorted(set(ref)), "rows", len(keys), "vs", len(ref), flush=True)
    show("CRASH_B", d)


def scen_missing_a():
    d = install("r_missing")
    run.phase_ladder(B, SEED, 0.0001)
    show("MISSING_A", d)


def scen_missing_b():
    d = install("r_missing")
    st = json.load(open(os.path.join(d, f"ladder_state_{T}.json")))
    last = st["next_k"] - 1
    f = os.path.join(d, f"c2_{T}_k{last}.pt")
    os.remove(f)
    print("MISSING_B removed", os.path.basename(f), "next_k", st["next_k"], flush=True)
    before = sha(os.path.join(d, f"metrics_{T}.csv"))
    try:
        run.phase_ladder(B, SEED, 0.0)
        print("MISSING_B: returned without halt (unexpected)", flush=True)
    except SystemExit as e:
        print("MISSING_B: SystemExit code", e.code, flush=True)
    print("MISSING_B csv unchanged:", before == sha(os.path.join(d, f"metrics_{T}.csv")), flush=True)
    show("MISSING_B", d)


def scen_nocsv_b():
    d = install("r_nocsv")
    os.remove(os.path.join(d, f"metrics_{T}.csv"))
    run.phase_ladder(B, SEED, 0.0)
    rows = load_csv(d)
    ks = sorted({int(r[3]) for r in rows[1:]})
    print("NOCSV_B min k in CSV:", ks[0] if ks else None, "rows", len(rows) - 1, flush=True)
    show("NOCSV_B", d)


def scen_lock_live():
    d = install("r_lock")
    lock = os.path.join(d, f"lock_{T}.json")
    json.dump({"pid": os.getpid(), "started_utc": "x"}, open(lock, "w"))
    main_argv("ladder")
    try:
        run.main()
        print("LOCK_LIVE: returned (unexpected)", flush=True)
    except SystemExit as e:
        print("LOCK_LIVE: SystemExit code", e.code, "| lock still present:", os.path.exists(lock), flush=True)
    os.remove(lock)


def scen_lock_dead():
    d = install("r_full")
    p = subprocess.Popen([sys.executable, "-c", "pass"])
    p.wait()
    dead = p.pid
    lock = os.path.join(d, f"lock_{T}.json")
    json.dump({"pid": dead, "started_utc": "x"}, open(lock, "w"))
    main_argv("ladder")
    try:
        run.main()
        print("LOCK_DEAD: main returned; dead pid", dead, flush=True)
    except SystemExit as e:
        print("LOCK_DEAD: SystemExit", e.code, flush=True)
    print("LOCK_DEAD lock present after:", os.path.exists(lock), flush=True)


def scen_lock_empty():
    d = install("r_full")
    lock = os.path.join(d, f"lock_{T}.json")
    open(lock, "w").close()
    main_argv("ladder")
    try:
        run.main()
        print("LOCK_EMPTY: main returned (empty lock treated as stale)", flush=True)
    except SystemExit as e:
        print("LOCK_EMPTY: SystemExit", e.code, flush=True)
    print("LOCK_EMPTY lock present after:", os.path.exists(lock), flush=True)


def scen_rerun():
    d = install("r_full")
    before_csv = sha(os.path.join(d, f"metrics_{T}.csv"))
    before_rec = sha(os.path.join(d, f"run_{T}.json"))
    before_cliffs = sha(os.path.join(d, f"cliffs_{T}.json"))
    calls0 = dict(CALLS)
    run.phase_ladder(B, SEED, 0.0)
    main_argv("ladder")
    run.main()
    print("RERUN: csv same", before_csv == sha(os.path.join(d, f"metrics_{T}.csv")),
          "| run record same", before_rec == sha(os.path.join(d, f"run_{T}.json")),
          "| cliffs same", before_cliffs == sha(os.path.join(d, f"cliffs_{T}.json")),
          "| fits during rerun", {k: CALLS[k] - calls0[k] for k in CALLS}, flush=True)


def scen_prepare_glob():
    d = os.path.join(SCR, "r_full")
    pats = ("gates_", "controls_", "ladder_state_", "metrics_", "cliffs_", "config_", "c1_seed_", "c2_", "b_mlp_")
    hits = [os.path.basename(f) for pat in pats for f in glob.glob(os.path.join(d, f"{pat}{T}*"))]
    print("PREPARE_GLOB (dry run, nothing removed) would delete", len(hits), "files, incl. cliffs/metrics:",
          any(h.startswith("cliffs_") for h in hits), any(h.startswith("metrics_") for h in hits), flush=True)


if __name__ == "__main__":
    name, folder = sys.argv[1], (sys.argv[2] if len(sys.argv) > 2 else None)
    fn = globals()["scen_" + name]
    if folder:
        fn(folder)
    else:
        fn()
