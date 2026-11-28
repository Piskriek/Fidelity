"""Test 3: --phase all skip logic, resume after a paused ladder, and controls rerun under a live ladder."""
import csv
import collections
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C  # noqa: E402
import run  # noqa: E402

C.count_phases()
T = "b24_s20261128"


def rows():
    with open(os.path.join(C.RES, f"metrics_{T}.csv"), newline="") as fh:
        return list(csv.reader(fh))


def summary(tag):
    r = rows()[1:]
    per_k = collections.Counter(int(x[3]) for x in r)
    print(f"[{tag}] calls={dict(C.CALLS)} metrics_rows={len(r)} k_counts_first5={[per_k[k] for k in range(5)]} "
          f"max_k={max(per_k) if per_k else None}")


def state():
    return run.read_json(f"ladder_state_{T}.json")


def run_argv(*args):
    C.set_argv(*args)
    try:
        run.main()
        return "exit 0"
    except SystemExit as e:
        return f"SystemExit {e.code}"


print("== TEST 3A: --phase all, default offsets, pause after one rung, then resume ==")
C.fresh_res()
for k in C.CALLS:
    C.CALLS[k] = 0
print(run_argv("--phase", "all", "--max-minutes", "0.001"))
summary("after pause")
s = state()
print("next_k after pause:", s["next_k"], "| alpha:", s["alpha"], "| n_tests:", s["n_tests"], "| c1 set:", s["c1"] is not None)
print("run record:", run.read_json(f"run_{T}.json")["status"])
print(run_argv("--phase", "all"))
summary("after resume")
print("run record:", run.read_json(f"run_{T}.json")["status"], "| cliffs file:", os.path.exists(os.path.join(C.RES, f"cliffs_{T}.json")))
print("commands.log:")
print(open(os.path.join(C.RES, "commands.log")).read())
print("resume-dropped lines:", [l for l in open(os.path.join(C.RES, 'commands.log')) if 'resume' in l])

print("\n== TEST 3B: controls with different offsets while a ladder is paused ==")
C.fresh_res()
for k in C.CALLS:
    C.CALLS[k] = 0
print(run_argv("--phase", "all", "--max-minutes", "0.001"))
s0 = state()
c0 = run.read_json(f"controls_{T}.json")
cfg0 = run.read_json(f"config_{T}.json")
print("before: alpha", s0["alpha"], "n_tests", s0["n_tests"], "| controls control_checks", c0["control_checks"],
      "| config n_tests", cfg0["n_tests"], "alpha", cfg0["alpha"])
print(run_argv("--phase", "all", "--shuffle-k-offsets=-16,-12,-8,-4", "--max-minutes", "0.001"))
summary("after offsets change + one more rung")
s1 = state()
c1 = run.read_json(f"controls_{T}.json")
cfg1 = run.read_json(f"config_{T}.json")
print("after: next_k", s1["next_k"], "| alpha", s1["alpha"], "n_tests", s1["n_tests"],
      "| controls control_checks", c1["control_checks"], "shuffle_ks", c1["shuffle_ks"],
      "| config n_tests", cfg1["n_tests"], "alpha", cfg1["alpha"])
print("c1 select calls total:", C.CALLS["select_c1"])
print(run_argv("--phase", "all", "--shuffle-k-offsets=-16,-12,-8,-4"))
summary("finished")
f = json.load(open(os.path.join(C.RES, f"cliffs_{T}.json")))
print("cliffs n_tests_planned:", f["n_tests_planned"], "alpha:", f["alpha"])
