"""Exact Bayes predictor for one rounded input (brief v3 section 3; same maths as gate0/bayes_exact.py).

Given x_hat = m / 2^b, phi is uniform on [phi(x_lo), phi(x_hi)] with x_lo/hi = (m -+ 1/2) / 2^b clipped to [0, 1]
and phi(x) = arcsin(sqrt(x)) / pi. The best guess is the label covering more of that interval. float64; valid k <= 44.
"""
from __future__ import annotations

import numpy as np

MAX_BAYES_K = 44


def _label1_measure(phi: np.ndarray, k: int) -> np.ndarray:
    y = phi * 2.0 ** k
    whole = np.floor(y)
    part = np.clip(y - whole - 0.25, 0.0, 0.5)
    return (whole * 0.5 + part) / 2.0 ** k


def _phi_of_x(x: np.ndarray) -> np.ndarray:
    return np.arcsin(np.sqrt(np.clip(x, 0.0, 1.0))) / np.pi


def bayes_predict(m: np.ndarray, b: int, k: int) -> tuple[np.ndarray, np.ndarray]:
    """Returns (prediction 0/1, posterior probability of label 1)."""
    if not 0 <= k <= MAX_BAYES_K:
        raise ValueError(f"k={k} outside 0..{MAX_BAYES_K}")
    step = 2.0 ** -b
    mf = np.asarray(m, dtype=np.float64)
    lo = _phi_of_x(mf * step - step / 2)
    hi = _phi_of_x(mf * step + step / 2)
    width = hi - lo
    ones = _label1_measure(hi, k) - _label1_measure(lo, k)
    post = np.where(width > 0, ones / np.where(width > 0, width, 1.0), 0.5)
    return (post > 0.5).astype(np.int8), post
