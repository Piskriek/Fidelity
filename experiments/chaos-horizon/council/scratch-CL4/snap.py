"""Build snap_ctl: the reference results folder with ONLY the prepare and controls outputs (no ladder files, no ladder
ledger rows). Input: ref_done (copy of the finished reference). Output: snap_ctl. Run with -I -B."""
import glob
import json
import os
import shutil
import sys

S = "C:/Fidelity/experiments/chaos-horizon/council/scratch-CL4"
SRC = S + "/ref_done"
DST = S + "/snap_ctl"
TAG = "b24_s20261128"
shutil.rmtree(DST, ignore_errors=True)
shutil.copytree(SRC, DST)
for pat in ("cliffs_", "config_", "ladder_state_", "metrics_", "c1_seed_", "c2_", "b_mlp_"):
    for f in glob.glob(DST + "/" + pat + "*"):
        os.remove(f)
for f in glob.glob(DST + "/*.tmp") + glob.glob(DST + "/*.lck"):
    os.remove(f)
p = DST + "/results_ledger.jsonl"
rows = [json.loads(l) for l in open(p, encoding="utf-8") if l.strip()]
keep = [r for r in rows if r.get("event") in ("gates", "controls")]
with open(p, "w", encoding="utf-8") as fh:
    for r in keep:
        fh.write(json.dumps(r) + "\n")
print("snap_ctl files:", sorted(os.listdir(DST)))
print("ledger events kept:", [r["event"] for r in keep])
