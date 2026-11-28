import csv, glob, json, os, re
S = r"C:\Fidelity\experiments\chaos-horizon\council\scratch-CI5"
def norm(p):
    rows = list(csv.DictReader(open(p, encoding="utf-8")))
    out = []
    for r in rows:
        r = {k: v for k, v in r.items() if k not in ("wall_s", "peak_mb")}
        r["settings"] = re.sub(r'"fit_s": [0-9.]+, ?', "", r["settings"])
        out.append(tuple(sorted(r.items())))
    return sorted(out)
ref = norm(os.path.join(S, "ref_done", "metrics_b24_s20261128.csv"))
res = {}
for d in sorted(glob.glob(os.path.join(S, "w", "*"))):
    p = os.path.join(d, "results", "metrics_b24_s20261128.csv")
    cl = os.path.join(d, "results", "cliffs_b24_s20261128.json")
    if os.path.exists(p) and len(list(csv.DictReader(open(p)))) == 72:
        res[os.path.basename(d)] = norm(p) == ref
print(json.dumps(res, indent=1))
