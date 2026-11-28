"""BRIEF s4/s6 bound check: bit rule vs direct iteration for every k up to 298, at 400 and 1000 bits; and the 299-bit reading."""
import sys, random
sys.path.insert(0, r"C:\Fidelity\experiments\chaos-horizon\council\scratch-B4")
import mpmath as mp

BITS = 300
rnd = random.Random(20261128)


def bit(n, j):
    """bit j of phi = n / 2^300 (j = 1 is the first binary digit after the point)."""
    return (n >> (BITS - j)) & 1


def direct_labels(n, prec):
    mp.mp.prec = prec
    phi = mp.mpf(n) / mp.mpf(2) ** BITS
    x = mp.sin(mp.pi * phi) ** 2
    out = []
    for k in range(0, 299):
        out.append(1 if x > mp.mpf(1) / 2 else 0)
        x = 4 * x * (1 - x)
    return out


def bit_labels(n):
    return [1 if bit(n, k + 1) != bit(n, k + 2) else 0 for k in range(0, 299)]


mism_400_bits = 0
mism_400_vs_1000 = 0
min_gap_at_k = {}
samples = 40
for _ in range(samples):
    n = rnd.getrandbits(299)  # uniform on [0, 2^299): phi uniform on [0, 1/2)
    lab400 = direct_labels(n, 400)
    lab1000 = direct_labels(n, 1000)
    bl = bit_labels(n)
    mism_400_bits += sum(1 for k in range(299) if lab400[k] != bl[k])
    mism_400_vs_1000 += sum(1 for k in range(299) if lab400[k] != lab1000[k])
print(f"{samples} random phi (n uniform in [0,2^299)), k = 0..298:")
print(f"  bit rule vs direct 400-bit iteration: mismatches = {mism_400_bits}")
print(f"  direct 400-bit vs direct 1000-bit iteration: mismatches = {mism_400_vs_1000}")

# the 299-bit literal reading: n with exactly 299 bits (top bit set) gives phi in [1/4, 1/2)
ones_k0 = 0
for _ in range(2000):
    n = (1 << 298) | rnd.getrandbits(298)
    ones_k0 += bit(n, 2)  # label at k=0 is bit 1 != bit 2; bit 1 is always 0 here
print(f"exact-299-bit reading: label at k=0 is 1 for {ones_k0}/2000 samples (base rate 100%, not 50%)")
print("uniform reading: label at k=0 base rate ~ 1/2 by construction")
