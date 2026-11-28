"""Re-check the k=20, b=16 point-oracle MC discrepancy (3.09 sigma) with two new seeds."""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ceiling_exact import mc_point, exact, SE

bay, pt, _ = exact(16, 20)
print("exact point oracle b=16 k=20: %.5f" % pt)
for seed in (101, 202):
    mc = mc_point(16, 20, seed=seed)
    print("seed %d MC=%.5f diff_sigma=%.2f" % (seed, mc, (mc - pt) / SE))
