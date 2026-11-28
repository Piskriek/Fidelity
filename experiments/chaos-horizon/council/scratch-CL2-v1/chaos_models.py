"""Learners for the chaos-horizon experiment (brief v3 sections 5 and 5a).

Every learner receives only x_hat (and, for training, labels or C1's one-step targets). None sees phi, n, exact x,
seeds of the data, or Bayes intervals; run.py passes plain arrays and asserts their dtypes and shapes.
"""
from __future__ import annotations

import copy
import math
import time

import numpy as np
import torch

WIDTHS = (16, 32, 64, 128)
RATES = (1e-3, 3e-3, 1e-2)
STEPS = 4000
BATCH = 256
DEFAULT_WIDTH, DEFAULT_RATE = 64, 3e-3   # fixed settings for the negative controls (no selection on validation)


# ---------------------------------------------------------------- seeded fair coin (deterministic per key)
def coin(keys: np.ndarray, seed: int) -> np.ndarray:
    z = (np.asarray(keys, dtype=np.uint64) ^ np.uint64(seed & 0xFFFFFFFFFFFFFFFF)) + np.uint64(0x9E3779B97F4A7C15)
    z = (z ^ (z >> np.uint64(30))) * np.uint64(0xBF58476D1CE4E5B9)
    z = (z ^ (z >> np.uint64(27))) * np.uint64(0x94D049BB133111EB)
    z = z ^ (z >> np.uint64(31))
    return (z & np.uint64(1)).astype(np.int8)


# ---------------------------------------------------------------- A1: lookup table
class Lookup:
    """2^bits equal bins over [0, 1]; each bin predicts its training majority, a seeded coin if empty or tied.
    Sparse: only bins that hold training data are stored, so any bits up to b fit in a few MB."""
    name = "A1_lookup"

    def __init__(self, bits: int, seed: int):
        self.bits, self.seed = bits, seed

    def _bin(self, x: np.ndarray) -> np.ndarray:
        n = 1 << self.bits
        return np.minimum((x * n).astype(np.int64), n - 1)

    def fit(self, x: np.ndarray, y: np.ndarray) -> "Lookup":
        t0 = time.perf_counter()
        self.keys, inv = np.unique(self._bin(x), return_inverse=True)
        self.tot = np.bincount(inv)
        self.ones = np.bincount(inv, weights=y.astype(np.float64))
        self.fit_seconds = time.perf_counter() - t0
        return self

    def predict(self, x: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        if not hasattr(self, "keys"):
            raise RuntimeError("Lookup.predict called before fit")
        bins = self._bin(x)
        if self.keys.size == 0:                       # fitted on no data: every bin is empty -> coin
            return coin(bins, self.seed), np.full(bins.shape, 0.5)
        pos = np.clip(np.searchsorted(self.keys, bins), 0, len(self.keys) - 1)
        seen = self.keys[pos] == bins
        tot = np.where(seen, self.tot[pos], 0)
        ones = np.where(seen, self.ones[pos], 0.0)
        undecided = (tot == 0) | (2 * ones == tot)
        pred = (2 * ones > tot).astype(np.int8)
        pred[undecided] = coin(bins[undecided], self.seed)
        score = np.where(tot > 0, ones / np.maximum(tot, 1), 0.5)
        return pred, score


# ---------------------------------------------------------------- memoriser (negative control 2)
class Memoriser:
    name = "memoriser"

    def __init__(self, seed: int):
        self.seed = seed

    def fit(self, cells: np.ndarray, y: np.ndarray) -> "Memoriser":
        uniq, inv = np.unique(cells, return_inverse=True)
        ones = np.bincount(inv, weights=y.astype(np.float64))
        tot = np.bincount(inv)
        self.cells = uniq
        self.major = np.where(2 * ones == tot, -1, (2 * ones > tot).astype(np.int8))
        return self

    def predict(self, cells: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        pos = np.clip(np.searchsorted(self.cells, cells), 0, len(self.cells) - 1)
        seen = self.cells[pos] == cells
        pred = coin(cells, self.seed)
        known = seen & (self.major[pos] >= 0)
        pred[known] = self.major[pos][known]
        return pred, pred.astype(np.float64)


# ---------------------------------------------------------------- A2: logistic regression on x_hat
class Logistic:
    name = "A2_logistic"

    def fit(self, x: np.ndarray, y: np.ndarray) -> "Logistic":
        t0 = time.perf_counter()
        xt = torch.from_numpy(2.0 * x - 1.0).double()
        yt = torch.from_numpy(y.astype(np.float64))
        self.w = torch.zeros(2, dtype=torch.float64, requires_grad=True)
        opt = torch.optim.LBFGS([self.w], max_iter=200, line_search_fn="strong_wolfe")
        loss_fn = torch.nn.BCEWithLogitsLoss()

        def closure():
            opt.zero_grad()
            loss = loss_fn(self.w[0] * xt + self.w[1], yt)
            loss.backward()
            return loss
        opt.step(closure)
        self.fit_seconds = time.perf_counter() - t0
        return self

    def predict(self, x: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        with torch.no_grad():
            s = torch.sigmoid(self.w[0] * torch.from_numpy(2.0 * x - 1.0).double() + self.w[1]).numpy()
        if not np.all(np.isfinite(s)):
            raise FloatingPointError("logistic produced non-finite scores")
        return (s > 0.5).astype(np.int8), s


# ---------------------------------------------------------------- MLPs (B, C2 classifiers; C1 regressor)
def make_mlp(width: int, dtype: torch.dtype, seed: int | None = None) -> torch.nn.Module:
    """With `seed`, the initial weights depend only on (width, seed), not on earlier random draws in the process
    (council CB4: unseeded init made a resumed fit differ from an uninterrupted one)."""
    if seed is not None:
        torch.manual_seed(seed)
    return torch.nn.Sequential(torch.nn.Linear(1, width), torch.nn.Tanh(), torch.nn.Linear(width, 1)).to(dtype)


def train_mlp(model: torch.nn.Module, x: np.ndarray, target: np.ndarray, *, lr: float, seed: int,
              steps: int = STEPS, regression: bool = False) -> torch.nn.Module:
    dtype = next(model.parameters()).dtype
    torch.manual_seed(seed)
    gen = torch.Generator().manual_seed(seed)
    xt = torch.from_numpy(2.0 * x - 1.0).to(dtype).unsqueeze(1)
    tt = torch.from_numpy(np.asarray(target, dtype=np.float64)).to(dtype).unsqueeze(1)
    opt = torch.optim.Adam(model.parameters(), lr=lr)
    loss_fn = torch.nn.MSELoss() if regression else torch.nn.BCEWithLogitsLoss()
    n = xt.shape[0]
    model.train()
    for _ in range(steps):
        idx = torch.randint(0, n, (BATCH,), generator=gen)
        opt.zero_grad()
        loss = loss_fn(model(xt[idx]), tt[idx])
        loss.backward()
        opt.step()
    model.eval()
    return model


def mlp_scores(model: torch.nn.Module, x: np.ndarray) -> np.ndarray:
    dtype = next(model.parameters()).dtype
    with torch.no_grad():
        return torch.sigmoid(model(torch.from_numpy(2.0 * x - 1.0).to(dtype).unsqueeze(1))).squeeze(1).double().numpy()


def mlp_predict(model: torch.nn.Module, x: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    s = mlp_scores(model, x)
    if not np.all(np.isfinite(s)):
        raise FloatingPointError("MLP produced non-finite scores")
    return (s > 0.5).astype(np.int8), s


def c1_apply(model: torch.nn.Module, x: np.ndarray, k: int) -> np.ndarray:
    """Apply the learned one-step map k times, clipping to [0, 1] after each step (float64)."""
    with torch.no_grad():
        y = torch.from_numpy(np.asarray(x, dtype=np.float64)).double().unsqueeze(1)
        for _ in range(k):
            y = torch.clamp(model(2.0 * y - 1.0), 0.0, 1.0)
        return y.squeeze(1).numpy()


def c1_predict(model: torch.nn.Module, x: np.ndarray, k: int) -> tuple[np.ndarray, np.ndarray]:
    y = c1_apply(model, x, k)
    if not np.all(np.isfinite(y)):
        raise FloatingPointError("C1 produced non-finite values")
    return (y > 0.5).astype(np.int8), y


def accuracy(pred: np.ndarray, y: np.ndarray) -> float:
    return float((np.asarray(pred) == np.asarray(y)).mean())


def select_classifier(x_tr, y_tr, x_va, y_va, *, seed: int, widths=WIDTHS, rates=RATES, start=None):
    """Grid search on validation accuracy. With `start`, every candidate is a copy of that model (warm start)."""
    best = None
    tried = 0
    for w in (widths if start is None else (None,)):   # a warm start keeps its width; only the rate is chosen
        for lr in rates:
            model = copy.deepcopy(start) if start is not None else make_mlp(w, torch.float32, seed=seed)
            train_mlp(model, x_tr, y_tr, lr=lr, seed=seed)
            tried += 1
            acc = accuracy(mlp_predict(model, x_va)[0], y_va)
            if best is None or acc > best[0]:
                best = (acc, w if start is None else None, lr, model)
    return {"val_acc": best[0], "width": best[1], "lr": best[2], "model": best[3], "candidates": tried}


def select_c1(x_tr, x_va, *, seed: int):
    """C1's seed: regression of 4x(1-x) on x_hat, chosen by validation mean squared error."""
    t_tr = 4.0 * x_tr * (1.0 - x_tr)
    t_va = 4.0 * x_va * (1.0 - x_va)
    best = None
    for w in WIDTHS:
        for lr in RATES:
            model = train_mlp(make_mlp(w, torch.float64, seed=seed), x_tr, t_tr, lr=lr, seed=seed, regression=True)
            with torch.no_grad():
                pred = model(torch.from_numpy(2.0 * x_va - 1.0).double().unsqueeze(1)).squeeze(1).numpy()
            mse = float(np.mean((pred - t_va) ** 2))
            if best is None or mse < best[0]:
                best = (mse, w, lr, model)
    return {"val_mse": best[0], "val_rmse": math.sqrt(best[0]), "width": best[1], "lr": best[2], "model": best[3],
            "candidates": len(WIDTHS) * len(RATES)}
