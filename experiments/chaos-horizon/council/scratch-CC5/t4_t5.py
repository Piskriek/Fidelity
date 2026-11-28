"""Test 4 (phase_controls with offsets -16,-12,-8,-4 called directly) and test 5 (stats, Lookup, seeded MLP)."""
import os
import sys

import numpy as np
import torch

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C  # noqa: E402
import run  # noqa: E402
import chaos_stats as cs  # noqa: E402
import chaos_models as cm  # noqa: E402

print("== TEST 4: phase_controls(b=24, offsets=-16,-12,-8,-4) ==")
C.fresh_res()
run.CURRENT.update(b=24, seed=20261128)
run.phase_controls(24, 20261128, (-16, -12, -8, -4))
r = run.read_json("controls_b24_s20261128.json")
print("shuffle_ks:", r["shuffle_ks"], "| shuffle_k_offsets:", r["shuffle_k_offsets"], "| control_checks:", r["control_checks"])
print("all_pass:", r["all_pass"], "| rows:", len(r["rows"]))
planted = [(x["k"], x["learner"], x["acc"], x["ok"]) for x in r["rows"] if x["planted_leak"]]
print("planted rows (k, learner, acc, ok):", planted)
print("planted_label rows per k:", sorted(x["k"] for x in r["rows"] if x["learner"] == "planted_label"))
print("deviations:", r["deviations"])
print("settings.steps:", r["settings"]["steps"], "(patched fits use 5 steps; the record still says cm.STEPS)")
print("band:", r["band"], "se:", r["se"])
print("controls log tail:")
print(open(os.path.join(C.RES, "run_b24_s20261128.json")).read()[:300])

print("\n-- offsets out of range --")
for bad in [(-30,), (-2,)]:
    try:
        run.phase_controls(24, 20261128, bad)
        print(bad, "accepted (unexpected)")
    except AssertionError as e:
        print(bad, "AssertionError:", e)
    except Exception as e:  # noqa: BLE001
        print(bad, type(e).__name__, e)

print("\n== TEST 5: guards ==")
for label, fn in [
    ("se_half([])", lambda: cs.se_half(np.array([], dtype=np.int64))),
    ("se_half(float [])", lambda: cs.se_half(np.array([], dtype=np.float64))),
    ("cluster_z_p one cluster", lambda: cs.cluster_z_p(np.ones(50, dtype=bool), np.zeros(50))),
    ("cluster_z_p empty", lambda: cs.cluster_z_p(np.array([], dtype=bool), np.array([], dtype=np.int64))),
    ("test_vs_chance one cluster", lambda: cs.test_vs_chance(np.ones(50, dtype=bool), np.zeros(50, dtype=np.int64))),
    ("binom n=0", lambda: cs.binom_two_sided_p(0, 0)),
    ("auc one class", lambda: cs.auc(np.array([0.2, 0.7]), np.array([1, 1]))),
    ("balanced_acc empty", lambda: cs.balanced_accuracy(np.array([], dtype=bool), np.array([], dtype=bool))),
    ("auc with NaN score", lambda: cs.auc(np.array([np.nan, 0.3, 0.9, 0.1]), np.array([1, 0, 1, 0]))),
]:
    try:
        print(f"{label:<28} ->", fn())
    except Exception as e:  # noqa: BLE001
        print(f"{label:<28} -> {type(e).__name__}: {e}")

print("\n-- Lookup --")
for label, fn in [
    ("predict before fit", lambda: cm.Lookup(8, 1).predict(np.array([0.5]))),
    ("fit on empty, predict", lambda: cm.Lookup(8, 1).fit(np.array([], dtype=np.float64),
                                                          np.array([], dtype=np.int8)).predict(np.array([0.3]))),
    ("fit on empty, predict empty", lambda: cm.Lookup(8, 1).fit(np.array([], dtype=np.float64),
                                                                np.array([], dtype=np.int8)).predict(np.array([], dtype=np.float64))),
    ("fit empty with int dtype x", lambda: cm.Lookup(8, 1).fit(np.array([], dtype=np.int64),
                                                               np.array([], dtype=np.int8)).predict(np.array([0.3]))),
    ("predict x==1.0 with bits 24", lambda: cm.Lookup(24, 1).fit(np.array([1.0]), np.array([1], dtype=np.int8)).predict(np.array([1.0]))),
    ("fit with y not int8", lambda: cm.Lookup(4, 1).fit(np.array([0.1, 0.9]), np.array([0, 1])).predict(np.array([0.1]))),
]:
    try:
        print(f"{label:<30} ->", fn())
    except Exception as e:  # noqa: BLE001
        print(f"{label:<30} -> {type(e).__name__}: {e}")

print("\n-- seeded make_mlp repeatability --")
torch.manual_seed(0)
a = cm.make_mlp(32, torch.float32, seed=7)
torch.rand(100)
np.random.rand(10)
b = cm.make_mlp(32, torch.float32, seed=7)
print("same weights after other draws:", all(torch.equal(p, q) for p, q in zip(a.parameters(), b.parameters())))
c = cm.make_mlp(32, torch.float32, seed=8)
print("different seed differs:", not all(torch.equal(p, q) for p, q in zip(a.parameters(), c.parameters())))
# training repeatability: same seed, same data, interleaved draws
x = np.linspace(0, 1, 512)
y = (x > 0.5).astype(np.float64)
m1 = cm.train_mlp(cm.make_mlp(16, torch.float32, seed=3), x, y, lr=1e-2, seed=3, steps=20)
torch.rand(50)
m2 = cm.train_mlp(cm.make_mlp(16, torch.float32, seed=3), x, y, lr=1e-2, seed=3, steps=20)
print("train_mlp repeatable with same seed after other draws:", all(torch.equal(p, q) for p, q in zip(m1.parameters(), m2.parameters())))
print("train_mlp default steps bound at import:", cm.train_mlp.__defaults__[0] if cm.train_mlp.__defaults__ else None)
