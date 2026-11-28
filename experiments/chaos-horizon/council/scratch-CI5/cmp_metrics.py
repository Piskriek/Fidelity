import csv, glob, json, os, re, subprocess
S = r"C:\Fidelity\experiments\chaos-horizon\council\scratch-CI5"
def rows(p):
    with open(p, encoding="utf-8") as fh:
        r = list(csv.reader(fh))
    hdr = r[0]
    drop = {hdr.index(c) for c in ("wall_s", "peak_mb", "steps_cum", "steps_rung") if c in hdr}
    return sorted(tuple(v for i, v in enumerate(x) if i not in drop) for x in r[1:])
ref = rows(os.path.join(S, "ref_done", "metrics_b24_s20261128.csv"))
out = {}
for d in sorted(sorted(glob.glob(os.path.join(S, "w", "*")))):
    p = os.path.join(d, "results", "metrics_b24_s20261128.csv")
    if os.path.exists(p):
        r = rows(p)
        out[os.path.basename(d)] = {"rows": len(r), "same_as_ref_ignoring_timing": r == ref, "dup": len(r) - len(set(r))}
print(json.dumps(out, indent=1))
# pids started by the kill tests
for f in glob.glob(os.path.join(S, "w", "E*", "results", "run_*.json")):
    pass
