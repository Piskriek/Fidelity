import sys
sys.path.insert(0, r"C:\Fidelity\experiments\chaos-horizon\harness")
import numpy as np
import chaos_stats as cs

n = 65536
ids = np.arange(n)  # one sample per cell (singletons), as at b = 24 in practice
for alpha, label in ((0.02 / 236, "236 tests"), (0.02 / 221, "221 tests")):
    lo = None
    for above in range(0, 1200):
        correct = np.zeros(n, dtype=np.int8)
        correct[: n // 2 + above] = 1
        r = cs.test_vs_chance(correct, ids)
        if r["p_two_sided"] < alpha:
            lo = above
            break
    print(label, "alpha", alpha, "first significant 'above half' count:", lo, "correct:", n // 2 + lo if lo is not None else None)
for c in (n // 2 + 504, n // 2 + 503, n // 2 + 502, n // 2 + 501):
    correct = np.zeros(n, dtype=np.int8)
    correct[:c] = 1
    r = cs.test_vs_chance(correct, ids)
    print("correct", c, "above half", c - n // 2, "p_two_sided", "%.3e" % r["p_two_sided"], "se_kind", r["se_kind"])
