"""Gate 0 probe: the best any method can do (Bayes ceiling) vs the simple bit-reading oracle.

phi ~ uniform[0, 1/2). x = sin^2(pi*phi) is increasing on that range, so phi = arcsin(sqrt(x))/pi.
The model sees x rounded to b bits: xh = round(x * 2^b) / 2^b.
Label at step k: 1 if frac(2^k * phi) in (1/4, 3/4), i.e. bit k+1 != bit k+2 (checked in check_bit_rule.py).

Given xh, phi is uniform on the interval of phi values that round to xh. The Bayes predictor picks the
label that covers more of that interval. No predictor can beat it on average (for this input distribution).
The bit-reading oracle instead reads the label of the single point arcsin(sqrt(xh))/pi.

float64 phi carries ~53 bits, so k is kept <= 40. Run: python -I -B bayes_ceiling.py
"""
import sys
import numpy as np

N = 200_000
SEED = 20261128


def label_at(phi, k):
    frac = (phi * 2.0 ** k) % 1.0
    return ((frac > 0.25) & (frac < 0.75)).astype(np.int8)


def label1_measure(phi, k):
    """Measure of {t in [0, phi]: frac(2^k t) in (1/4, 3/4)}, in units of phi."""
    y = phi * 2.0 ** k
    whole = np.floor(y)
    part = np.clip(y - whole - 0.25, 0.0, 0.5)
    return (whole * 0.5 + part) / 2.0 ** k


def phi_of_x(x):
    return np.arcsin(np.sqrt(np.clip(x, 0.0, 1.0))) / np.pi


def main():
    rng = np.random.default_rng(SEED)
    phi = rng.random(N) * 0.5
    sigma = 0.5 / np.sqrt(N)
    print(f"python {sys.version.split()[0]} numpy {np.__version__} N={N} seed={SEED} sigma={sigma:.5f}")
    for b in (16, 24):
        step = 2.0 ** -b
        xh = np.round(np.sin(np.pi * phi) ** 2 / step) * step
        lo, hi = phi_of_x(xh - step / 2), phi_of_x(xh + step / 2)
        width = hi - lo
        point = phi_of_x(xh)
        print(f"\nb={b}: median phi-interval width = 2^{np.log2(np.median(width)):.2f}")
        print(" k   bayes    oracle   (z vs 0.5: bayes / oracle)")
        for k in range(max(0, b - 6), b + 7):
            truth = label_at(phi, k)
            ones = label1_measure(hi, k) - label1_measure(lo, k)
            bayes = (ones > width / 2).astype(np.int8)
            acc_b = float(np.mean(bayes == truth))
            acc_o = float(np.mean(label_at(point, k) == truth))
            print(f"{k:2d}  {acc_b:.4f}   {acc_o:.4f}   ({(acc_b - .5) / sigma:+6.1f} / {(acc_o - .5) / sigma:+6.1f})")


if __name__ == "__main__":
    main()
