"""Where does 400-bit direct iteration part from the bit rule, and at what k? Compare against 1500-bit iteration."""
import sys, random
sys.path.insert(0, r"C:\Fidelity\experiments\chaos-horizon\council\scratch-B4")
import mpmath as mp

BITS = 300
rnd = random.Random(20261128)


def bit(n, j):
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


first_bad = {400: [], 600: [], 1000: []}
ref_bad = {400: 0, 600: 0, 1000: 0}
bit_vs_ref = 0
samples = 40
for _ in range(samples):
    n = rnd.getrandbits(299)
    ref = direct_labels(n, 1500)
    bl = bit_labels(n)
    bit_vs_ref += sum(1 for k in range(299) if ref[k] != bl[k])
    for prec in (400, 600, 1000):
        lab = direct_labels(n, prec)
        bad = [k for k in range(299) if lab[k] != ref[k]]
        ref_bad[prec] += len(bad)
        if bad:
            first_bad[prec].append(bad[0])
print(f"{samples} samples, k = 0..298, reference = 1500-bit direct iteration")
print(f"  bit rule vs 1500-bit reference: mismatches = {bit_vs_ref}")
for prec in (400, 600, 1000):
    fb = sorted(first_bad[prec])
    print(f"  {prec}-bit direct vs reference: mismatches = {ref_bad[prec]}; first wrong k per sample: {fb[:12]}")
