"""Exact population Bayes accuracy per k (sum over all 2^b + 1 cells), plus heavy-cell masses and gate-4 margins."""
import sys, json
sys.path.insert(0, r"C:\Fidelity\experiments\chaos-horizon\council\scratch-B4")
import numpy as np
from b4lib import cell_bayes, phi_of_x

OUT = r"C:\Fidelity\experiments\chaos-horizon\council\scratch-B4\pop_bayes.json"


def population(b, ks, chunk=1 << 20):
    ntot = 2 ** b + 1
    total = {k: 0.0 for k in ks}
    mass = 0.0
    for start in range(0, ntot, chunk):
        m = np.arange(start, min(ntot, start + chunk), dtype=np.int64)
        for k in ks:
            _, acc, w = cell_bayes(m, b, k)
            total[k] += float(np.sum(2 * w * acc))
            if k == ks[0]:
                mass += float(np.sum(2 * w))
    return {k: total[k] for k in ks}, mass


res = {}
for b, ks in ((16, list(range(0, 31))), (24, list(range(14, 35)))):
    pop, mass = population(b, ks)
    res[b] = {str(k): pop[k] for k in ks}
    print(f"b={b} total mass check = {mass:.12f}")
    # mass of cell 0 and cell 2^b: 2*phi(step/2) and 2*(1/2 - phi(1 - step/2))
    step = 2.0 ** -b
    p0 = 2 * float(phi_of_x(np.array([step / 2]))[0])
    p1 = 2 * float(0.5 - phi_of_x(np.array([1 - step / 2]))[0])
    print(f"  P(x_hat=0) = {p0:.3e} (about {p0 * 229376:.1f} of 229376 draws); "
          f"P(x_hat=1) = {p1:.3e} (about {p1 * 229376:.1f} of 229376 draws)")
    print("   k   Bayes accuracy   gap to 99%")
    for k in ks:
        print(f"  {k:3d}   {pop[k]:.5%}       {pop[k] - 0.99:+.5%}")
    print()

# gate 4 margins at k = b-8, and what a one-step label shift would show
for b in (16, 24):
    k8 = b - 8
    print(f"b={b}: gate-4 reference k=b-8={k8}: Bayes={res[b][str(k8)]:.5%}; "
          f"shifted label k+1 gives {res[b][str(k8 + 1)]:.5%}; k+2 gives {res[b][str(k8 + 2)]:.5%}; "
          f"k-1 gives {res[b][str(k8 - 1)]:.5%}")

with open(OUT, "w") as f:
    json.dump(res, f, indent=1)
print("saved", OUT)
