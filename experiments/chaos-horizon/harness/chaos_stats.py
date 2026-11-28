"""Statistics for the chaos-horizon experiment (brief v3 section 6). numpy + math only (no scipy here)."""
from __future__ import annotations

import math

import numpy as np


class InputError(ValueError):
    """Scores, labels or cluster ids of the wrong shape: a failed check, which run.py turns into a halt (CK5 #4)."""


def _log_pmf_half(n: int, j: np.ndarray) -> np.ndarray:
    lg = np.vectorize(math.lgamma, otypes=[float])
    return lg(n + 1.0) - lg(j + 1.0) - lg(n - j + 1.0) - n * math.log(2.0)


def binom_two_sided_p(correct: int, n: int) -> float:
    """Exact two-sided p-value against p = 1/2: sum of all outcomes no more likely than the one observed.
    For p = 1/2 the distribution is symmetric, so these are the outcomes at least as far from n/2."""
    if n <= 0:
        raise ValueError("n must be positive")
    if not 0 <= correct <= n:
        raise ValueError("correct out of range")
    lo = min(correct, n - correct)
    if 2 * lo == n:
        return 1.0
    j = np.arange(0, lo + 1, dtype=np.float64)
    logs = _log_pmf_half(n, j)
    top = logs.max()
    tail = math.exp(top) * float(np.exp(logs - top).sum())
    return min(1.0, 2.0 * tail)


def cluster_z_p(correct: np.ndarray, clusters: np.ndarray) -> tuple[float, float]:
    """Cluster-robust z-test of mean(correct) = 1/2. Each cluster (input cell) contributes its centred total.
    With one sample per cluster this equals the normal approximation to the binomial."""
    c = np.asarray(correct, dtype=np.float64)
    n = c.size
    _, inv = np.unique(clusters, return_inverse=True)
    if inv.max(initial=-1) + 1 < 2:
        raise ValueError("cluster_z_p needs at least two clusters")
    totals = np.bincount(inv, weights=c - 0.5)
    se = math.sqrt(float((totals ** 2).sum())) / n
    if se == 0.0:
        return 0.0, 1.0
    z = (float(c.mean()) - 0.5) / se
    p = math.erfc(abs(z) / math.sqrt(2.0))
    return z, p


def test_vs_chance(correct: np.ndarray, clusters: np.ndarray) -> dict:
    """Both tests; the decision uses the larger (more conservative) p-value."""
    correct = np.asarray(correct)
    if correct.shape != np.asarray(clusters).shape or not np.isin(correct, (0, 1)).all():   # council CJ2 #7
        raise InputError("test_vs_chance needs a 0/1 array with one cluster id per sample")
    k = int(correct.sum())
    n = int(correct.size)
    p_exact = binom_two_sided_p(k, n)
    z, p_cluster = cluster_z_p(correct, clusters)
    use_cluster = p_cluster > p_exact
    return {"n": n, "acc": k / n, "p_exact": p_exact, "z_cluster": z, "p_cluster": p_cluster,
            "p_two_sided": max(p_exact, p_cluster), "se_kind": "cluster" if use_cluster else "exact"}


def se_half(clusters: np.ndarray) -> float:
    """Standard error of a mean of fair coin flips that are shared within clusters (worst case: perfectly
    shared), used by gate 2 and the control bands: sqrt(sum n_c^2) / (2 n)."""
    _, counts = np.unique(clusters, return_counts=True)
    n = counts.sum()
    if n == 0:
        raise ValueError("se_half needs at least one sample")
    return float(math.sqrt(float((counts.astype(np.float64) ** 2).sum())) / (2.0 * float(n)))


def auc(scores: np.ndarray, y: np.ndarray) -> float:
    """Rank AUC (Mann-Whitney) with average ranks for ties."""
    scores = np.asarray(scores, dtype=np.float64)
    if not np.all(np.isfinite(scores)):
        raise FloatingPointError("auc: scores must be finite")
    y = np.asarray(y).astype(bool)
    if y.shape != scores.shape:                                                              # council CJ2 #6
        raise InputError("auc needs one label per score")
    pos, neg = int(y.sum()), int((~y).sum())
    if pos == 0 or neg == 0:              # undefined; halts the run like any non-finite score (council CH2 #6)
        raise FloatingPointError("auc: needs both classes in the labels")
    uniq, inv, counts = np.unique(scores, return_inverse=True, return_counts=True)
    ends = np.cumsum(counts)
    avg_rank = ends - (counts - 1) / 2.0
    ranks = avg_rank[inv]
    return float((ranks[y].sum() - pos * (pos + 1) / 2.0) / (pos * neg))


def balanced_accuracy(pred: np.ndarray, y: np.ndarray) -> float:
    pred = np.asarray(pred).astype(bool)
    y = np.asarray(y).astype(bool)
    tpr = (pred & y).sum() / max(1, y.sum())
    tnr = (~pred & ~y).sum() / max(1, (~y).sum())
    return float((tpr + tnr) / 2.0)
