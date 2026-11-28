"""Exact ties: frac(2^k phi) = 1/4 or 3/4 exactly for phi = n/2^300 (integer arithmetic). Counts vs the 2^(k-299) prediction,
and whether the 1500-bit mismatches of s6b are exactly these ties."""
import sys, random
sys.path.insert(0, r"C:\Fidelity\experiments\chaos-horizon\council\scratch-B4")
import mpmath as mp

BITS = 300
rnd = random.Random(7)


def is_tie(n, k):
    r = 1 << (BITS - k)  # frac(2^k phi) = (n mod 2^(300-k)) / 2^(300-k)
    v = n & (r - 1)
    return v == r // 4 or v == (3 * r) // 4


def bit(n, j):
    return (n >> (BITS - j)) & 1


def strict_label(n, k):
    mp.mp.prec = 1500
    phi = mp.mpf(n) / mp.mpf(2) ** BITS
    x = mp.sin(mp.pi * phi) ** 2
    for _ in range(k):
        x = 4 * x * (1 - x)
    return 1 if x > mp.mpf(1) / 2 else 0


S = 1 << 17
for k in (250, 280, 286, 290, 294, 298):
    ties = sum(1 for _ in range(S) if is_tie(rnd.getrandbits(299), k))
    print(f"k={k}: exact ties in {S} samples = {ties} (predicted {S * 2 ** (k - 299):.1f}; rate {ties / S:.2e})")

# the 1500-bit mismatches of s6b: are they exact ties?
mism = tie_mism = 0
rnd2 = random.Random(20261128)
for _ in range(40):
    n = rnd2.getrandbits(299)
    for k in range(0, 299):
        bl = 1 if bit(n, k + 1) != bit(n, k + 2) else 0
        if strict_label(n, k) != bl:
            mism += 1
            tie_mism += is_tie(n, k)
print(f"s6b-style check: mismatches vs strict 1500-bit iteration = {mism}, of which exact ties = {tie_mism}")
