"""Data for the chaos-horizon experiment: sampling, rounding, labels and cell-disjoint splits.

Brief v3 section 4. phi = n / 2^300 with n uniform on [0, 2^299), so phi is uniform on [0, 1/2).
x = sin^2(pi*phi); the learner sees x_hat = m / 2^b, m = nearest integer to x * 2^b (m = 0 .. 2^b).
label(k) = 1  iff  bit k+1 of phi != bit k+2 of phi  (iff frac(2^k phi) in the open interval (1/4, 3/4)).

x_hat is computed in float64 and recomputed in mpmath at 400 bits whenever x * 2^b lies within
max(GUARD, 2^b * 1e-12) of a rounding boundary (1.7e-5 at b = 24; float64 error there is about 2^(b-52)).
Gate 1b checks the result against pure mpmath on fresh samples and on samples drawn near rounding boundaries.
"""
from __future__ import annotations

import hashlib
import random
from dataclasses import dataclass

import mpmath
import numpy as np

PHI_BITS = 300          # phi = n / 2^PHI_BITS
N_BITS = 299            # n uniform on [0, 2^N_BITS)
TOP_SHIFT = PHI_BITS - 64   # top64 = floor(phi * 2^64) = n >> TOP_SHIFT
MAX_LABEL_K = 62        # label(k) needs bits k+1, k+2 <= 64 of top64
GUARD = 1e-6            # distance to a rounding boundary that triggers the mpmath recomputation
MP_PREC = 400
SPLIT_EDGES = (4 / 7, 5 / 7)   # train < 4/7 <= validation < 5/7 <= test  (4 : 1 : 2)
SPLITS = ("train", "val", "test")


def draw_n(rng: random.Random) -> int:
    return rng.randrange(1 << N_BITS)


def x_hat_mp(n: int, b: int) -> int:
    """Reference: m = nearest integer to sin^2(pi n / 2^300) * 2^b, at 400 bits."""
    with mpmath.workprec(MP_PREC):
        x = mpmath.sin(mpmath.pi * mpmath.mpf(n) / mpmath.mpf(2) ** PHI_BITS) ** 2
        return int(mpmath.nint(x * mpmath.mpf(2) ** b))


def x_hat_cells(ns: list[int], b: int) -> tuple[np.ndarray, int]:
    """m for each n: float64 fast path, mpmath near rounding boundaries. Returns (m, number recomputed)."""
    phi = np.array([float(n) for n in ns]) / 2.0 ** PHI_BITS
    scaled = np.sin(np.pi * phi) ** 2 * 2.0 ** b
    m = np.rint(scaled).astype(np.int64)
    # float64 error in `scaled` is about 2^(b-52); the guard band is far wider than that for b <= 40.
    guard = max(GUARD, 2.0 ** b * 1e-12)
    near = np.abs(scaled - np.floor(scaled) - 0.5) < guard
    idx = np.flatnonzero(near)
    for i in idx:
        m[i] = x_hat_mp(ns[i], b)
    return m, int(idx.size)


def top64(ns: list[int]) -> np.ndarray:
    return np.array([n >> TOP_SHIFT for n in ns], dtype=np.uint64)


def labels(top: np.ndarray, k: int) -> np.ndarray:
    """label(k) from the top 64 bits of phi; exact for 0 <= k <= MAX_LABEL_K."""
    if not 0 <= k <= MAX_LABEL_K:
        raise ValueError(f"k={k} outside 0..{MAX_LABEL_K}")
    a = (top >> np.uint64(63 - k)) & np.uint64(1)
    c = (top >> np.uint64(62 - k)) & np.uint64(1)
    return (a ^ c).astype(np.int8)


def label_exact(n: int, k: int) -> int:
    """Same rule on the full integer (used by gate 1 against direct iteration)."""
    b1 = (n >> (PHI_BITS - (k + 1))) & 1
    b2 = (n >> (PHI_BITS - (k + 2))) & 1
    return b1 ^ b2


def split_of(m: int, seed: int) -> str:
    h = int(hashlib.sha256(f"{seed}:{m}".encode()).hexdigest()[:16], 16) / 2.0 ** 64
    return "train" if h < SPLIT_EDGES[0] else "val" if h < SPLIT_EDGES[1] else "test"


@dataclass
class Split:
    m: np.ndarray        # cell index, int64
    top: np.ndarray      # top 64 bits of phi, uint64 (never passed to learners)

    def x_hat(self, b: int) -> np.ndarray:
        return self.m.astype(np.float64) / 2.0 ** b


@dataclass
class Dataset:
    b: int
    seed: int
    splits: dict
    draws: int
    recomputed: int
    quotas: dict


def build_dataset(b: int, seed: int, quotas: dict, batch: int = 32768, max_draws: int = 4_000_000) -> Dataset:
    """Stream draws; each fills its cell's split until that split's quota is reached."""
    rng = random.Random(seed)
    got = {s: ([], []) for s in SPLITS}
    split_cache = np.full((1 << b) + 1, -1, dtype=np.int8)     # 16.8 MB at b = 24; index into SPLITS
    draws = recomputed = 0
    while any(len(got[s][0]) < quotas[s] for s in SPLITS):
        if draws >= max_draws:
            raise RuntimeError(f"quotas not reached after {draws} draws: " +
                               ", ".join(f"{s}={len(got[s][0])}" for s in SPLITS))
        ns = [draw_n(rng) for _ in range(batch)]
        draws += batch
        ms, rec = x_hat_cells(ns, b)
        recomputed += rec
        tops = top64(ns)
        for m, t in zip(ms.tolist(), tops.tolist()):
            i = int(split_cache[m])
            if i < 0:
                i = SPLITS.index(split_of(m, seed))
                split_cache[m] = i
            s = SPLITS[i]
            if len(got[s][0]) < quotas[s]:
                got[s][0].append(m)
                got[s][1].append(t)
    splits = {s: Split(np.array(got[s][0], dtype=np.int64), np.array(got[s][1], dtype=np.uint64)) for s in SPLITS}
    return Dataset(b, seed, splits, draws, recomputed, dict(quotas))


def cell_overlap(ds: Dataset) -> dict:
    """Gate 3: number of cells shared between each pair of splits."""
    cells = {s: set(ds.splits[s].m.tolist()) for s in SPLITS}
    return {"train&val": len(cells["train"] & cells["val"]), "train&test": len(cells["train"] & cells["test"]),
            "val&test": len(cells["val"] & cells["test"])}
