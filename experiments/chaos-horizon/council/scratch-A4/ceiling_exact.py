"""Exact ceiling for predicting x_k > 1/2 from x_0 rounded to b bits.

phi uniform on [0, 1/2); x_0 = sin^2(pi phi) is monotone in phi, so a rounded
x-cell maps to a phi-interval. Label 1 at step k <=> frac(2^k phi) in (1/4, 3/4).
F(u) = phi-measure of {phi in [0,u] : label 1} is closed form, so accuracies
below are exact integrals over all 2^b cells (no sampling).

Two oracles:
  point : decode phi_hat = asin(sqrt(xhat))/pi, predict label at phi_hat (BRIEF O)
  bayes : best possible given the cell (majority label over the cell's phi-mass)
Also a Monte Carlo check with 2^16 exact 300-bit phi samples.
"""
import numpy as np
import random

SE = 0.5 / 256  # sigma for n = 65536 at p = 0.5 (0.195 %)


def F(u, k):
    p = 2.0 ** k
    s = p * u
    fl = np.floor(s)
    fr = s - fl
    return (fl * 0.5 + np.clip(fr - 0.25, 0.0, 0.5)) / p


def cells(b):
    n = 2 ** b
    i = np.arange(n + 1, dtype=np.float64)
    xhat = i / n
    xlo = np.maximum((i - 0.5) / n, 0.0)
    xhi = np.minimum((i + 0.5) / n, 1.0)
    plo = np.arcsin(np.sqrt(xlo)) / np.pi
    phi_hi = np.arcsin(np.sqrt(xhi)) / np.pi
    phat = np.arcsin(np.sqrt(xhat)) / np.pi
    return plo, phi_hi, phat


def exact(b, k):
    plo, phi_hi, phat = cells(b)
    mu1 = F(phi_hi, k) - F(plo, k)
    mu0 = (phi_hi - plo) - mu1
    total = 0.5
    bayes = np.maximum(mu1, mu0).sum() / total
    s = (2.0 ** k) * phat
    fr = s - np.floor(s)
    pred1 = (fr > 0.25) & (fr < 0.75)
    point = np.where(pred1, mu1, mu0).sum() / total
    # share of Bayes error mass from cells with xhat < 0.01 (phi < 0.0318)
    err = np.minimum(mu1, mu0)
    xs = np.arange(len(plo)) / 2.0 ** b
    near0 = err[xs < 0.01].sum() / max(err.sum(), 1e-300)
    return bayes, point, near0


def mc_point(b, k, nsamp=65536, seed=7):
    rng = random.Random(seed)
    hits = 0
    for _ in range(nsamp):
        m = rng.getrandbits(299)
        phi_f = m / 2.0 ** 300
        x = np.sin(np.pi * phi_f) ** 2
        xr = np.round(x * 2 ** b) / 2 ** b
        phat = np.arcsin(np.sqrt(xr)) / np.pi
        s = (2.0 ** k) * phat
        fr = s - np.floor(s)
        pred = 1 if (0.25 < fr < 0.75) else 0
        lab = ((m >> (300 - (k + 1))) & 1) ^ ((m >> (300 - (k + 2))) & 1)
        hits += (pred == lab)
    return hits / nsamp


if __name__ == "__main__":
    for b in (16, 24):
        print("b =", b)
        print(" k  bayes%    point%   excess_point(%)  err_share_x<0.01")
        last = None
        for k in range(0, 31):
            bay, pt, n0 = exact(b, k)
            print("%2d  %7.3f  %7.3f   %8.3f   %6.3f" % (k, 100 * bay, 100 * pt, 100 * (pt - 0.5), n0))
        print()
    print("Negative control: exact point/bayes at k = b+20")
    for b, k in ((16, 36), (24, 44)):
        bay, pt, _ = exact(b, k)
        print(" b=%d k=%d bayes=%.4f%% point=%.4f%%" % (b, k, 100 * bay, 100 * pt))
    print("MC check b=16 (65536 exact 300-bit phi), point oracle:")
    for k in (14, 18, 20):
        mc = mc_point(16, k)
        bay, pt, _ = exact(16, k)
        print(" k=%d MC=%.4f exact_point=%.4f diff_sigma=%.2f" % (k, mc, pt, (mc - pt) / SE))
