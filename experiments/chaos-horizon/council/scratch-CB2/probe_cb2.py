import sys, math, random, warnings
H = "C:/Fidelity/experiments/chaos-horizon/harness"
sys.path.insert(0, H)
import numpy as np
import chaos_stats as cs, chaos_data as cd, chaos_bayes as cb
warnings.simplefilter("always")
def show(label, f):
    try:
        r = f()
        print(label, "->", r)
    except Exception as e:
        print(label, "-> EXC", type(e).__name__, str(e)[:120])
# Check 5 breakers
show("auc one class", lambda: cs.auc(np.array([0.1, 0.9]), np.array([1, 1])))
show("auc empty", lambda: cs.auc(np.array([]), np.array([], dtype=bool)))
show("cluster_z one cluster [1,1,1,0]", lambda: cs.cluster_z_p(np.array([1, 1, 1, 0]), np.zeros(4, int)))
show("cluster_z one cluster all 1s n=1000", lambda: cs.cluster_z_p(np.ones(1000), np.zeros(1000, int)))
show("cluster_z flat n=1000 all 1s", lambda: cs.cluster_z_p(np.ones(1000), np.arange(1000)))
show("se_half empty", lambda: cs.se_half(np.array([], dtype=np.int64)))
show("se_half single", lambda: cs.se_half(np.array([7])))
show("binom n=0", lambda: cs.binom_two_sided_p(0, 0))
show("test_vs_chance single correct", lambda: cs.test_vs_chance(np.array([True]), np.array([0])))
show("test_vs_chance one cluster 1000 ones", lambda: cs.test_vs_chance(np.ones(1000, bool), np.zeros(1000, int)))
# Check 5 Lookup guards
import importlib
show("Lookup.predict before fit", lambda: __import__("chaos_models").Lookup(8, 1).predict(np.array([0.5])))
show("Lookup fit empty then predict", lambda: __import__("chaos_models").Lookup(8, 1).fit(np.array([]), np.array([], dtype=np.int8)).predict(np.array([0.5])))
# Check 8/labels k=62
top_draws = [random.Random(9).randrange(1 << 299) for _ in range(20000)]
tops = cd.top64(top_draws)
mism = {}
for k in range(0, 63):
    lab = cd.labels(tops, k)
    ex = np.array([cd.label_exact(n, k) for n in top_draws[:300]])
    mism[k] = int((lab[:300] != ex).sum())
print("labels vs label_exact mismatches over k=0..62 (300 samples each), nonzero:", {k: v for k, v in mism.items() if v})
show("labels k=63", lambda: cd.labels(tops[:3], 63))
show("labels k=62 first 3", lambda: cd.labels(tops[:3], 62).tolist())
show("label_exact k=62 first 3", lambda: [cd.label_exact(n, 62) for n in top_draws[:3]])
# Check 8 Bayes boundaries
for k in (0, 16, 34, 44):
    p, post = cb.bayes_predict(np.array([0, 1, 2**24 - 1, 2**24]), 24, k)
    print("bayes k=%d m=[0,1,2^24-1,2^24] post=%s pred=%s" % (k, np.round(post, 6).tolist(), p.tolist()))
show("bayes k=45", lambda: cb.bayes_predict(np.array([3]), 24, 45))
# Bayes accuracy at the rungs the brief quotes (read-only load of the data file)
with np.load("C:/Fidelity/experiments/chaos-horizon/results/data_b24_s20261128.npz", allow_pickle=False) as z:
    for s in ("val", "test"):
        m = z[f"{s}_m"]; top = z[f"{s}_top"]
        for k in (16, 34, 44):
            p, _ = cb.bayes_predict(m, 24, k)
            print("bayes acc", s, "k=%d" % k, round(float((p == cd.labels(top, k)).mean()), 5))
