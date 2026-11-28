"""Extra probe: crash inside rung 1 (after some rows are written), then --phase all resumes.
Checks: rows of the unfinished rung dropped, no duplicate rows, C2 warm start reloads rung 0 checkpoint."""
import collections
import csv
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C  # noqa: E402
import run  # noqa: E402
import chaos_models as cm  # noqa: E402

T = "b24_s20261128"
_inner = cm.select_classifier
state = {"n": 0}


def crashing_select(*a, **k):
    state["n"] += 1
    if state["n"] == 4:                      # rung 0: calls 1 (B), 2 (C2); rung 1: 3 (B), 4 (C2 warm start)
        raise RuntimeError("injected crash in C2 warm start at k=1")
    return _inner(*a, **k)


cm.select_classifier = crashing_select
C.fresh_res()
C.set_argv("--phase", "all", "--max-minutes", "0.001")
try:
    run.main()
except SystemExit:
    pass
except RuntimeError as e:
    print("first run raised:", e)
print("after pause at rung 0 status:", run.read_json(f"run_{T}.json")["status"])

# Let the ladder reach rung 1 and crash there
C.set_argv("--phase", "all")
try:
    run.main()
    print("no crash?? status", run.read_json(f"run_{T}.json")["status"])
except RuntimeError as e:
    print("second run raised:", e)
print("run record:", run.read_json(f"run_{T}.json")["status"], "| reason:", run.read_json(f"run_{T}.json").get("reason"))
st = run.read_json(f"ladder_state_{T}.json")
print("state next_k:", st["next_k"], "| c2_compute_steps:", st["c2_compute_steps"])
with open(os.path.join(C.RES, f"metrics_{T}.csv"), newline="") as fh:
    rows = list(csv.reader(fh))[1:]
print("rows on disk after crash, by k:", dict(collections.Counter(int(r[3]) for r in rows)))
print("c2 checkpoints:", sorted(f for f in os.listdir(C.RES) if f.startswith("c2_")))

# Resume without the injected failure
cm.select_classifier = _inner
C.set_argv("--phase", "all")
run.main()
with open(os.path.join(C.RES, f"metrics_{T}.csv"), newline="") as fh:
    rows = list(csv.reader(fh))[1:]
per = collections.Counter((r[1], r[2], int(r[3]), r[0]) for r in rows)
dups = [key for key, v in per.items() if v > 1]
print("after resume rows by k:", dict(collections.Counter(int(r[3]) for r in rows)))
print("duplicate (split,k,model) rows:", dups[:5], "count", len(dups))
print("run record:", run.read_json(f"run_{T}.json")["status"], "| cliffs exists:",
      os.path.exists(os.path.join(C.RES, f"cliffs_{T}.json")))
print("commands.log:")
print(open(os.path.join(C.RES, "commands.log")).read())
