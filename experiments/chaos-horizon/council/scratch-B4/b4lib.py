"""Shared helpers for the B4 break probes (read-only reference: BRIEF v2 sections 3-6)."""
import numpy as np

M = np.uint64
GOLD = 0x9E3779B97F4A7C15


def phi_of_x(x):
    return np.arcsin(np.sqrt(np.clip(x, 0.0, 1.0))) / np.pi


def cell_phi_interval(m, b):
    """phi-interval [lo, hi] of all x that round to cell m (x_hat = m / 2^b), phi in [0, 1/2]."""
    step = 2.0 ** -b
    xc = m.astype(np.float64) * step
    lo_x = np.maximum(xc - step / 2, 0.0)
    hi_x = np.minimum(xc + step / 2, 1.0)
    return phi_of_x(lo_x), phi_of_x(hi_x)


def F(phi, k):
    """Measure of {t in [0, phi]: frac(2^k t) in (1/4, 3/4)}."""
    y = phi * 2.0 ** k
    whole = np.floor(y)
    part = np.clip(y - whole - 0.25, 0.0, 0.5)
    return (whole * 0.5 + part) / 2.0 ** k


def cell_bayes(m, b, k):
    """Exact Bayes prediction, cell accuracy and phi-width for each cell index m at step k."""
    lo, hi = cell_phi_interval(m, b)
    width = hi - lo
    ones = F(hi, k) - F(lo, k)
    pred = (ones > width / 2).astype(np.int8)
    acc = np.maximum(ones, width - ones) / width
    return pred, acc, width


def label_float(phi, k):
    frac = (phi * 2.0 ** k) % 1.0
    return ((frac > 0.25) & (frac < 0.75)).astype(np.int8)


def sample_phi(rng, n):
    """phi uniform on [0, 1/2) on a 2^-54 grid (float64 exact; labels exact for k <= 50)."""
    return rng.integers(0, 2 ** 53, size=n, dtype=np.int64).astype(np.float64) / 2.0 ** 54


def cells_of(phi, b):
    x = np.sin(np.pi * phi) ** 2
    return np.round(x * 2.0 ** b).astype(np.int64)


def splitmix64(x, seed):
    with np.errstate(over="ignore"):
        z = x.astype(np.uint64) + M(seed & 0xFFFFFFFFFFFFFFFF) * M(GOLD) + M(GOLD)
        z = (z ^ (z >> M(30))) * M(0xBF58476D1CE4E5B9)
        z = (z ^ (z >> M(27))) * M(0x94D049BB133111EB)
        z = z ^ (z >> M(31))
    return z


def unit(z):
    return (z >> M(11)).astype(np.float64) / 2.0 ** 53


def cell_split(m, seed, fr_train, fr_val):
    """0 = train, 1 = val, 2 = test; assignment depends only on the cell index m."""
    u = unit(splitmix64(m, seed))
    out = np.full(m.shape, 2, dtype=np.int8)
    out[u < fr_train + fr_val] = 1
    out[u < fr_train] = 0
    return out


def binom_sigma(p, n):
    return np.sqrt(p * (1 - p) / n)
