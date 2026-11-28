"""CA5 test 3: chaos_stats checks. Brute force for small n, exact integer tail at n = 65,536, and a null simulation
for clustered data where cells share outcomes (no writes; seeded)."""
import math
import sys
import time
from itertools import product  # noqa: F401  (kept for clarity of brute-force intent)

HARNESS = r"C:\Fidelity\experiments\chaos-horizon\harness"
sys.path.insert(0, HARNESS)

import numpy as np  # noqa: E402

import chaos_stats as cs  # noqa: E402

T0 = time.time()

# ---- A. binom_two_sided_p vs brute force (exact integers): outcomes with C(n,j) <= C(n,k) are "no more likely"
worst = 0.0
bad = []
for n in range(1, 31):
    for k in range(0, n + 1):
        ck = math.comb(n, k)
        num = sum(math.comb(n, j) for j in range(n + 1) if math.comb(n, j) <= ck)  # brute force, all outcomes
        brute = min(1.0, num / 2 ** n)
        mine = cs.binom_two_sided_p(k, n)
        err = abs(mine - brute)
        worst = max(worst, err)
        if err > 1e-12:
            bad.append((n, k, mine, brute))
print(f"A. brute force n=1..30, all k: cases={sum(n + 1 for n in range(1, 31))} max_abs_err={worst:.3e} mismatches={len(bad)}")
for row in bad[:5]:
    print("   mismatch", row)

# ---- B. n = 65,536 near the 1e-4 line: exact integer tail vs cs.binom_two_sided_p
N = 65536
offsets = list(range(480, 521))
los = sorted({N // 2 - d for d in offsets})  # lo = min(k, n-k) = n/2 - d
tails = {}
c = 1
acc = 0
want = set(los)
for j in range(0, N // 2 + 1):
    if j > 0:
        c = c * (N - j + 1) // j
    acc += c
    if j in want:
        tails[j] = acc
print("B. n=65536 exact vs chaos_stats (two-sided, cutoff 1e-4)")
first_exact = first_mine = None
rows = []
for d in offsets:  # d = distance above n/2
    k = N // 2 + d
    lo = N - k
    from fractions import Fraction  # local import to keep the top clean
    exact = float(Fraction(2 * tails[lo], 2 ** N)) if lo in tails else None
    mine = cs.binom_two_sided_p(k, N)
    rows.append((d, exact, mine))
    if first_exact is None and exact is not None and exact < 1e-4:
        first_exact = d
    if first_mine is None and mine < 1e-4:
        first_mine = d
worst_rel = 0.0
for d, exact, mine in rows:
    if exact and exact > 0:
        worst_rel = max(worst_rel, abs(mine - exact) / exact)
for d, exact, mine in rows:
    if d in (497, 498, 499, 500):
        print(f"   d={d} (k={N // 2 + d}) exact={exact:.6e} chaos_stats={mine:.6e}")
print(f"   first d with p < 1e-4: exact={first_exact}  chaos_stats={first_mine}  max rel err over d in 480..520={worst_rel:.3e}")

# ---- C. clustered null: cells share one fair coin (perfect sharing), H0 true. Empirical size of each test.
rng = np.random.default_rng(20261128)
REPS = 2000
for n_cells in (1000,):
    sizes_pool = np.arange(1, 40)
    sizes_p = np.ones(sizes_pool.size) / sizes_pool.size
    res = {"cluster_z": [], "test_vs_chance_max": [], "naive_binomial": []}
    for _ in range(REPS):
        sizes = rng.choice(sizes_pool, size=n_cells, p=sizes_p)
        coins = rng.integers(0, 2, size=n_cells).astype(bool)
        cl = np.repeat(np.arange(n_cells), sizes)
        correct = np.repeat(coins, sizes)
        _, pc = cs.cluster_z_p(correct, cl)
        res["cluster_z"].append(pc)
        res["test_vs_chance_max"].append(cs.test_vs_chance(correct, cl)["p_two_sided"])
        res["naive_binomial"].append(cs.binom_two_sided_p(int(correct.sum()), int(correct.size)))
    print(f"C. H0, {n_cells} cells, sizes 1..39 shared coin, reps={REPS}: empirical size")
    for name, ps in res.items():
        ps = np.array(ps)
        print(f"   {name:<20}" + "".join(f" a={a:<7g}: {np.mean(ps < a):.4f}" for a in (0.05, 0.01, 1e-3)))

# ---- D. the test cell count in the real data is ~ the sample size (distinct cells); checked in gates file, not here
print(f"elapsed {time.time() - T0:.1f}s")
