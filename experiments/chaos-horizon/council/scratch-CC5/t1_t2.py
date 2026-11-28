"""Tests 1 and 2: files_for scope, and prepare halt / --fresh cleanup."""
import hashlib
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C  # noqa: E402
import run  # noqa: E402

print("== TEST 1: files_for ==")
C.fresh_res()
names = [
    "gates_b24_s2.json", "gates_b24_s2.json.tmp", "controls_b24_s2_x.json",
    "gates_b24_s20.json", "controls_b24_s20.json", "metrics_b24_s20.csv",
    "gates_b2_s20261128.json",
    "ladder_state_b24_s20261128.json", "metrics_b24_s20261128.csv", "metrics_b24_s20261128.csv.tmp",
    "c2_b24_s2_k0.pt", "c2_b24_s20_k0.pt", "c2_b24_s20261128_k3.pt", "b_mlp_b24_s2_k1.pt",
    "config_b24_s2.json", "cliffs_b24_s2.json", "c1_seed_b24_s2.pt",
]
for n in names:
    open(os.path.join(C.RES, n), "w").close()
for pre in [("DERIVED", run.DERIVED), ("LADDER", run.LADDER_PROGRESS)]:
    for seed in (2, 20, 20261128):
        got = [os.path.basename(f) for f in run.files_for(pre[1], 24, seed)]
        print(pre[0], "seed", seed, "->", got)
print("tmp files listed for any seed:", [f for s in (2, 20, 20261128) for f in run.files_for(run.DERIVED, 24, s) if f.endswith(".tmp")])

print("\n== TEST 2: prepare with ladder progress ==")
C.fresh_res()
C.count_phases()
# dummy progress for the real seed and dummy files for seed 2 (must survive a seed-20261128 cleanup)
open(os.path.join(C.RES, "ladder_state_b24_s20261128.json"), "w").write('{"next_k": 5}')
for n in ["gates_b24_s2.json", "config_b24_s2.json", "metrics_b24_s2.csv", "cliffs_b24_s20.json",
          "gates_b24_s20261128.json.tmp"]:
    open(os.path.join(C.RES, n), "w").write("dummy")


def digest(n):
    return hashlib.sha256(open(os.path.join(C.RES, n), "rb").read()).hexdigest()[:12]


before = {n: digest(n) for n in ["gates_b24_s20261128.json", "controls_b24_s20261128.json", "data_b24_s20261128.npz"]}
C.set_argv("--phase", "prepare")
try:
    run.main()
    print("NO HALT (unexpected)")
except SystemExit as e:
    print("exit code:", e.code)
after = {n: digest(n) for n in before}
print("files unchanged by halt:", before == after)
print("run record status:", run.read_json("run_b24_s20261128.json")["status"],
      "| reason:", run.read_json("run_b24_s20261128.json").get("reason"))
print("lock removed after halt:", not os.path.exists(os.path.join(C.RES, "lock_b24_s20261128.json")))

C.set_argv("--phase", "prepare", "--fresh")
print("\n-- now with --fresh --")
try:
    run.main()
    print("finished without halt, exit ok")
except SystemExit as e:
    print("exit code:", e.code)
left = sorted(os.listdir(C.RES))
print("files left:", left)
print("seed-2 and seed-20 dummies survived:",
      all(n in left for n in ["gates_b24_s2.json", "config_b24_s2.json", "metrics_b24_s2.csv", "cliffs_b24_s20.json"]))
print("real-seed ladder_state removed:", "ladder_state_b24_s20261128.json" not in left)
print("stale .tmp of real seed survived (files_for ignores .tmp):", "gates_b24_s20261128.json.tmp" in left)
print("controls_b24_s20261128.json present after fresh:", "controls_b24_s20261128.json" in left)
print("run record:", run.read_json("run_b24_s20261128.json")["status"])
print("commands.log tail:")
print(open(os.path.join(C.RES, "commands.log")).read()[-600:])
