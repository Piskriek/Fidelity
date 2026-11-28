"""Lookup-table cliff (BRIEF.md:90): x rounded to b=24 bits, equal-width bins on x,
2^m bins with m chosen on validation. Train 2^17, val 2^15, test 2^16 (exact labels
from 300-bit integer phi). Reports test accuracy per k and the p<1e-4 cliff rule."""
import numpy as np
import random
import statistics

B = 24
NTR, NVA, NTE = 2 ** 17, 2 ** 15, 2 ** 16
KMAX = 30
rng = random.Random(11)
ntot = NTR + NVA + NTE
ms = [rng.getrandbits(299) for _ in range(ntot)]
# bits j = 1..KMAX+2 for every sample
bits = np.zeros((KMAX + 3, ntot), dtype=np.uint8)
for i, m in enumerate(ms):
    for j in range(1, KMAX + 3):
        bits[j, i] = (m >> (300 - j)) & 1
phi = np.array([m / 2.0 ** 300 for m in ms])
x = np.sin(np.pi * phi) ** 2
xr = np.round(x * 2 ** B) / 2 ** B
sl = slice(0, NTR)
sv = slice(NTR, NTR + NVA)
se = slice(NTR + NVA, ntot)
thr = 0.5 + 0.5 / 256 * statistics.NormalDist().inv_cdf(1 - 1e-4) / 1.0
thr = 0.5 + statistics.NormalDist().inv_cdf(1 - 1e-4) * (0.5 / 256)
print("p<1e-4 threshold (normal approx) = %.4f %%" % (100 * thr))

results = []
for k in range(0, KMAX + 1):
    y = bits[k + 1] ^ bits[k + 2]
    best = None
    for mb in range(2, 21):
        nb = 2 ** mb
        idx = np.minimum((xr * nb).astype(np.int64), nb - 1)
        ones = np.bincount(idx[sl], weights=y[sl], minlength=nb)
        tot = np.bincount(idx[sl], minlength=nb)
        pred = (2 * ones > tot).astype(np.uint8)
        va = np.mean(pred[idx[sv]] == y[sv])
        if best is None or va > best[1]:
            best = (mb, va)
    mb = best[0]
    nb = 2 ** mb
    idx = np.minimum((xr * nb).astype(np.int64), nb - 1)
    ones = np.bincount(idx[sl], weights=y[sl], minlength=nb)
    tot = np.bincount(idx[sl], minlength=nb)
    pred = (2 * ones > tot).astype(np.uint8)
    te = np.mean(pred[idx[se]] == y[se])
    empty = np.mean(tot == 0)
    results.append((k, mb, te))
    print("k=%2d  m=%2d  val=%.4f  test=%.4f %%  empty_bin_frac=%.3f" % (k, mb, best[1], 100 * te, empty))

cliff = None
for i in range(len(results) - 1):
    if results[i][2] < thr and results[i + 1][2] < thr:
        cliff = results[i][0]
        break
print("cliff (first k of two consecutive below p<1e-4 threshold):", cliff)
