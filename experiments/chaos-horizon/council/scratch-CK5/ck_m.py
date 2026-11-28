"""CK5 scratch: metric-value edit mid-ladder (not sealed) and a cliffs edit after the finish (should halt)."""
import csv, json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
import importlib.util
spec = importlib.util.spec_from_file_location("ck", os.path.join(HERE, "ck.py"))
ck = importlib.util.module_from_spec(spec)
sys.argv = ["ck.py", "NONE"]
spec.loader.exec_module(ck)

d = ck.mk("M5_metric_value_edit_mid_ladder", ck.BASE_CTL)
before = ck.inv(d)
ck.run(d, ["--phase", "ladder", "--max-minutes", "1e-9"])
p = os.path.join(d, "results", "metrics_" + ck.TAG + ".csv")
rows = list(csv.reader(open(p, newline="", encoding="utf-8")))
idx = [i for i, r in enumerate(rows) if r[0] == "C2_curriculum" and r[3] == "0"][0]
rows[idx][5] = "0.999999"          # acc of C2 at k=1 edited by hand (true value is near 0.5)
rows[idx][7] = "1.000e-99"         # and its p-value
csv.writer(open(p, "w", newline="", encoding="utf-8")).writerows(rows)
r = ck.run(d, ["--phase", "ladder"])
ck.summarize("M5_metric_value_edit_mid_ladder", d, before, r,
             "measured: rc and whether the edited row survives into the final metrics file",
             "hand edit of acc and p of one metric row while paused",
             {"edited_row_now": [x for x in csv.reader(open(p, newline="", encoding="utf-8")) if x[0] == "C2_curriculum" and x[3] == "0"][0][:8],
              "cliffs": ck.cliffs_of(d)})

d = ck.mk("M6_cliffs_edit_after_finish", ck.REF)
before = ck.inv(d)
cp = os.path.join(d, "results", "cliffs_" + ck.TAG + ".json")
o = json.load(open(cp, encoding="utf-8")); o["cliffs"]["B_mlp"] = 5
json.dump(o, open(cp, "w", encoding="utf-8"), indent=2)
r = ck.run(d, ["--phase", "ladder"])
ck.summarize("M6_cliffs_edit_after_finish", d, before, r, "exit 2 halt (cliffs differ from the DONE row)",
             "cliffs file of the finished ladder edited by hand", None)
print("M DONE", flush=True)
