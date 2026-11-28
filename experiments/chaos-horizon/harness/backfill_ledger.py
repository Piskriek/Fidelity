"""One-off: append the gate and control outcomes that happened before results_ledger.jsonl existed (owner intuition
#08, "never erase what reality answered"). Rows are marked logged_afterwards; times are the record files'
modification times. Run once: python -I -B backfill_ledger.py (refuses if the ledger already exists)"""
import json
import os
from datetime import datetime, timezone

R = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "results"))
if os.path.exists(os.path.join(R, "results_ledger.jsonl")):
    raise SystemExit("results_ledger.jsonl already exists; this backfill runs only once")


def mtime(p):
    return datetime.fromtimestamp(os.path.getmtime(p), timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def ctl(p):
    with open(p, encoding="utf-8") as fh:
        rec = json.load(fh)
    rows = rec["rows"]
    out = [r for r in rows if not r["ok"]]
    return rec, {"shuffle_ks": sorted({r["k"] for r in rows if r["control"] == "shuffle"}),
                 "outside_band": [{"learner": r["learner"], "k": r["k"], "acc": r["acc"], "z": r.get("z")} for r in out]}


events = []
for name, note in (("pre_fix_1/gates_b24.json", "first gates, pre-fix code"),):
    p = os.path.join(R, name)
    events.append({"utc": mtime(p), "event": "gates", "verdict": "PASS", "source": name, "note": note})
for name, note in (("pre_fix_1/controls_b24.halted-1.json", "label shuffle at k = 1 (brief v3); halted"),
                   ("pre_fix_1/controls_b24.pass-4threads.json", "shuffle moved to k = 16 without the owner; 4 threads"),
                   ("pre_fix_1/controls_b24.json", "k = 16; 1 thread")):
    p = os.path.join(R, name)
    rec, extra = ctl(p)
    events.append({"utc": mtime(p), "event": "controls", "verdict": "PASS" if rec["all_pass"] else "HALTED",
                   "source": name, "note": note, **extra})
for name in ("shuffle_null_b24.json", "shuffle_null2_b24.json", "shuffle_mechanism_b24.json",
             "shuffle_mechanism2_b24.json", "shuffle_sweep_b24.json", "determinism_probe.log", "cross_process_probe.log"):
    p = os.path.join(R, name)
    events.append({"utc": mtime(p), "event": "diagnostic", "verdict": "EVIDENCE", "source": name})

with open(os.path.join(R, "results_ledger.jsonl"), "a", encoding="utf-8") as fh:
    for e in sorted(events, key=lambda e: e["utc"]):
        fh.write(json.dumps({"experiment": "chaos-horizon", "b": 24, "seed": 20261128, "logged_afterwards": True,
                             **e}) + "\n")
print(f"appended {len(events)} history rows")
