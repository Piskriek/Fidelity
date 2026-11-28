"""Gate 0 check: x_k > 1/2  <=>  bit k+1 of phi != bit k+2 of phi, against direct 400-bit iteration.

phi = n / 2^300 with n a random 299-bit integer (so phi is in [0, 1/2)). x_0 = sin^2(pi*phi).
Direct: x_{j+1} = 4 x_j (1 - x_j) in mpmath at 400 bits. Run: python -I -B check_bit_rule.py
"""
import random
import sys

import mpmath

ORBITS, KMAX, SEED = 200, 80, 12345


def main():
    mpmath.mp.prec = 400
    rng = random.Random(SEED)
    bad = total = 0
    for _ in range(ORBITS):
        n = rng.getrandbits(300) >> 1
        bits = bin(n)[2:].zfill(300)          # bits[0] is b1
        x = mpmath.sin(mpmath.pi * mpmath.mpf(n) / mpmath.mpf(2) ** 300) ** 2
        for k in range(KMAX):
            rule = int(bits[k]) ^ int(bits[k + 1])
            direct = 1 if x > 0.5 else 0
            total += 1
            bad += rule != direct
            x = 4 * x * (1 - x)
    print(f"python {sys.version.split()[0]} mpmath {mpmath.__version__} seed={SEED}")
    print(f"checked {total} labels ({ORBITS} orbits, k=0..{KMAX - 1}); mismatches {bad}")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
