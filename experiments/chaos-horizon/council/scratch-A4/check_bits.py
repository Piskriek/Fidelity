"""Check BRIEF.md:58 bit rule against direct mpmath iteration (400-bit).

phi = m / 2^300, phi in [0, 1/2). Bit j of phi = (m >> (300 - j)) & 1.
Label from bits: b_{k+1} XOR b_{k+2}. Label from iteration: x_k > 1/2 with
x_0 = sin^2(pi*phi), x_{n+1} = 4 x_n (1 - x_n).
"""
import mpmath as mp
import random

mp.mp.prec = 400
NB = 300


def bit(m, j):
    return (m >> (NB - j)) & 1


def label_bits(m, k):
    return bit(m, k + 1) ^ bit(m, k + 2)


def label_iter(m, k):
    phi = mp.mpf(m) / mp.mpf(2) ** NB
    x = mp.sin(mp.pi * phi) ** 2
    for _ in range(k):
        x = 4 * x * (1 - x)
    return int(x > mp.mpf(1) / 2), x


def check(m, kmax=79):
    bad = []
    for k in range(kmax + 1):
        lb = label_bits(m, k)
        li, xk = label_iter(m, k)
        if lb != li:
            bad.append((k, lb, li, mp.nstr(xk, 20)))
    return bad


random.seed(20261128)
# Random sample: 300-bit phi uniform on [0, 1/2)
rand_ms = [random.getrandbits(299) for _ in range(1000)]
tot_rand_bad = 0
for m in rand_ms:
    tot_rand_bad += len(check(m))
print("random phi: 1000 phi x 80 k =", 80000, "labels; mismatches =", tot_rand_bad)

# Edge cases
edges = {
    "phi=0": 0,
    "phi=2^-300 (near 0)": 1,
    "phi=2^-100": 1 << 200,
    "phi=1/2 - 2^-300 (near 1/2)": (1 << 299) - 1,
    "phi=1/2 - 2^-100": (1 << 299) - (1 << 200),
    "phi=1/4 exact": 1 << 298,
    "phi=1/8 exact": 1 << 297,
}
for k in range(1, 9):
    # t = 1/4 and t = 3/4 boundary points of 2^k * phi (phi < 1/2)
    m_q = (1 << 300) // (4 * (1 << k))
    edges["phi=1/(4*2^%d) (2^k phi = 1/4)" % k] = m_q
    if k >= 1:
        edges["phi=3/(4*2^%d) (2^k phi = 3/4)" % k] = 3 * m_q

for name, m in edges.items():
    bad = check(m)
    print(name, "mismatches:", len(bad), bad[:3])

# Identity check: x_k = sin^2(pi 2^k phi), at 400 bits, one random phi
m0 = rand_ms[0]
phi = mp.mpf(m0) / mp.mpf(2) ** NB
x = mp.sin(mp.pi * phi) ** 2
maxdiff = 0
for k in range(0, 80):
    direct = mp.sin(mp.pi * mp.mpf(2) ** k * phi) ** 2
    maxdiff = max(maxdiff, abs(direct - x))
    x = 4 * x * (1 - x)
print("identity x_k = sin^2(pi 2^k phi) max abs diff over k<=79:", mp.nstr(maxdiff, 5))
