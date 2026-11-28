"""Gate 0: exact Bayes ceiling, summed over every rounded input value (no sampling).

phi ~ uniform[0, 1/2); x = sin^2(pi*phi) is increasing there, so phi = arcsin(sqrt(x))/pi.
Input: xh = m / 2^b for m = 0..2^b (nearest rounding). Cell m covers x in [xh - 2^-(b+1), xh + 2^-(b+1)],
clipped to [0, 1]. Given xh, phi is uniform on the matching phi interval [lo, hi].
Label at step k: 1 if frac(2^k * phi) in (1/4, 3/4)  (= bit k+1 != bit k+2; see check_bit_rule.py).
Bayes accuracy = sum over cells of max(measure of label 1, measure of label 0) / total measure (1/2).
float64 throughout; fine for k <= 44 (2^k * phi keeps >= 9 fractional bits, and edge errors are tiny next to a cell).
Run: python -I -B bayes_exact.py
"""
import sys
import numpy as np

CHUNK = 1 << 20


def label1_measure(phi, k):
    """Measure of {t in [0, phi]: frac(2^k t) in (1/4, 3/4)}."""
    y = phi * 2.0 ** k
    whole = np.floor(y)
    part = np.clip(y - whole - 0.25, 0.0, 0.5)
    return (whole * 0.5 + part) / 2.0 ** k


def phi_of_x(x):
    return np.arcsin(np.sqrt(np.clip(x, 0.0, 1.0))) / np.pi


def bayes_curve(b, ks):
    step = 2.0 ** -b
    correct = np.zeros(len(ks))
    total = 0.0
    for start in range(0, (1 << b) + 1, CHUNK):
        m = np.arange(start, min(start + CHUNK, (1 << b) + 1), dtype=np.float64)
        lo = phi_of_x(m * step - step / 2)
        hi = phi_of_x(m * step + step / 2)
        width = hi - lo
        total += width.sum()
        for i, k in enumerate(ks):
            ones = label1_measure(hi, k) - label1_measure(lo, k)
            correct[i] += np.maximum(ones, width - ones).sum()
    return correct / total, total


def main():
    print(f"python {sys.version.split()[0]} numpy {np.__version__}")
    for b in (16, 24):
        ks = list(range(0, b + 21))
        acc, total = bayes_curve(b, ks)
        print(f"\nb={b}  cells={(1 << b) + 1}  total phi measure={total:.15f} (expect 0.5)")
        print(" k  k-b   bayes_acc")
        for k, a in zip(ks, acc):
            print(f"{k:2d}  {k - b:+3d}   {a:.6f}")


if __name__ == "__main__":
    main()
