"""Compare two scratch result folders (metrics rows without wall_s/peak_mb, cliffs, duplicates, ledger events).
usage: python.exe -I -B compare.py <folderA> <folderB>   (folders = scratch test folders holding results/)
"""
import csv
import json
import os
import sys
from collections import Counter

A, B = sys.argv[1], sys.argv[2]
T = "b24_s20261128"
DROP = {10, 11, 12, 13}  # wall_s and peak_mb columns are per-process timings, not results
DROP_COLS = {"wall_s", "peak_mb"}


def metrics(folder):
    p = os.path.join(folder, "results", f"metrics_{T}.csv")
    with open(p, newline="", encoding="utf-8") as fh:
        rows = list(csv.reader(fh))
    head = rows[0]
    keep_idx = [i for i, c in enumerate(head) if c not in DROP_COLS]
    body = []
    for r in rows[1:]:
        s = json.loads(r[-1])
        s.pop("fit_s", None)          # C1 fit wall time inside the settings JSON: timing, not a result
        body.append([r[i] for i in keep_idx[:-1]] + [json.dumps(s, sort_keys=True)])
    keys = Counter((r[0], r[3]) for r in rows[1:])
    dups = {k: v for k, v in keys.items() if v > 1}
    return body, dups, len(rows) - 1


def cliffs(folder):
    with open(os.path.join(folder, "results", f"cliffs_{T}.json"), encoding="utf-8") as fh:
        c = json.load(fh)
    return {k: c[k] for k in ("cliffs", "bayes_cliff", "verdicts_vs_B", "alpha", "n_tests_planned", "anti_correlation_k")}


def ledger(folder):
    with open(os.path.join(folder, "results", "results_ledger.jsonl"), encoding="utf-8") as fh:
        return [json.loads(l) for l in fh if l.strip()]


ma, da, na = metrics(A)
mb, db, nb = metrics(B)
print("rows A:", na, "rows B:", nb, "duplicate (model,k) in A:", da, "in B:", db)
print("metrics identical (minus wall_s, peak_mb):", ma == mb)
if ma != mb:
    for i, (x, y) in enumerate(zip(ma, mb)):
        if x != y:
            print("first diff at row", i, x, y)
            break
print("cliffs identical:", cliffs(A) == cliffs(B))
print("cliffs A:", json.dumps(cliffs(A)["cliffs"]))
print("cliffs B:", json.dumps(cliffs(B)["cliffs"]))
print("ledger events A:", Counter(r["event"] for r in ledger(A)))
print("ledger events B:", Counter(r["event"] for r in ledger(B)))
