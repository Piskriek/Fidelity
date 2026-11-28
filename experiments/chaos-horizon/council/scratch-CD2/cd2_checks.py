"""Read-only checks for council pass 4 (CD2). Reads harness and results; writes nothing outside this folder."""
import glob
import hashlib
import json
import os
import re
import sys
import time

BASE = r"C:\Fidelity\experiments\chaos-horizon"
H = os.path.join(BASE, "harness")
R = os.path.join(BASE, "results")
sys.path.insert(0, H)

import numpy as np  # noqa: E402
import chaos_bayes as cb  # noqa: E402
import chaos_data as cd  # noqa: E402
import chaos_stats as cs  # noqa: E402

CODE = ("run.py", "chaos_data.py", "chaos_stats.py", "chaos_bayes.py", "chaos_models.py")


def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        for blk in iter(lambda: fh.read(1 << 20), b""):
            h.update(blk)
    return h.hexdigest()


def utc(p):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(os.stat(p).st_mtime))


print("== code hash (as run.py computes it) ==")
h = hashlib.sha256()
for n in CODE:
    h.update(n.encode())
    h.update(sha(os.path.join(H, n)).encode())
code_now = h.hexdigest()
gates = json.load(open(os.path.join(R, "gates_b24_s20261128.json"), encoding="utf-8"))
ctl = json.load(open(os.path.join(R, "controls_b24_s20261128.json"), encoding="utf-8"))
print("now        ", code_now)
print("gates      ", gates["code_sha256"], gates["code_sha256"] == code_now)
print("controls   ", ctl["code_sha256"], ctl["code_sha256"] == code_now)

print("== mtimes of code and test files (UTC) ==")
for n in CODE + ("test_harness.py",):
    print(n, utc(os.path.join(H, n)))
print("unit tests log header:", open(os.path.join(H, "unit_tests.log"), encoding="utf-8").readline().strip())

print("== data hash ==")
dpath = os.path.join(R, "data_b24_s20261128.npz")
print("file", sha(dpath) == gates["data_sha256"], "controls", ctl["data_sha256"] == gates["data_sha256"])

print("== unit test count in source ==")
src = open(os.path.join(H, "test_harness.py"), encoding="utf-8").read()
print("def test_ count:", len(re.findall(r"^\s+def test_", src, flags=re.M)))

print("== results folder: probe scripts referenced by commands.log ==")
for name in ("probe_shuffle_null.py", "probe_shuffle_null2.py", "probe_shuffle_mechanism.py", "probe_determinism.py"):
    hits = glob.glob(os.path.join(BASE, "**", name), recursive=True)
    print(name, hits[:3])

print("== gate recomputation from the data file ==")
z = np.load(dpath, allow_pickle=False)
b = 24
sp = {s: (z[f"{s}_m"], z[f"{s}_top"]) for s in cd.SPLITS}
for s in cd.SPLITS:
    m, top = sp[s]
    print(s, "sizes", m.size, "distinct cells", int(np.unique(m).size),
          "json distinct", gates and None)
ov = {"train&val": len(set(sp["train"][0].tolist()) & set(sp["val"][0].tolist())),
      "train&test": len(set(sp["train"][0].tolist()) & set(sp["test"][0].tolist())),
      "val&test": len(set(sp["val"][0].tolist()) & set(sp["test"][0].tolist()))}
print("gate3 overlap", ov)
for s in cd.SPLITS:
    m, top = sp[s]
    se = cs.se_half(m)
    zs = [abs((float(cd.labels(top, k).mean()) - 0.5) / se) for k in range(0, 35)]
    print(s, "max|z| k0..34 =", round(max(zs), 3), "at k", int(np.argmax(zs)),
          "json:", gates["gate2_base_rate"]["max_abs_z_per_split"][s])
m_va, top_va = sp["val"]
print("val se", cs.se_half(m_va), "json", ctl["se"])
pred, _ = cb.bayes_predict(m_va, b, 16)
print("gate4 bayes val k=16", float((pred == cd.labels(top_va, 16)).mean()), "json", gates["gate4_bayes"]["bayes_acc"])
pred, _ = cb.bayes_predict(m_va, b, 44)
print("gate4b bayes val k=44", float((pred == cd.labels(top_va, 44)).mean()), "json", gates["gate4b_bayes_at_chance"]["bayes_acc"])

print("== brief claim: binomial thresholds at n = 65536 ==")
n = 65536
for alpha in (1e-4, 9.05e-5):
    d = next(d for d in range(400, 600) if cs.binom_two_sided_p(n // 2 + d, n) < alpha)
    print("alpha", alpha, "first d above half with p < alpha:", d)
print("alpha for N=221:", min(1e-4, 0.02 / 221), "N=236:", min(1e-4, 0.02 / 236))
