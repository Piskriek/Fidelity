"""Statistics checks for BRIEF.md:101-103 and the base rate under two samplers."""
import math
import statistics
import random

N = 65536
p0 = 0.5
sigma = math.sqrt(p0 * (1 - p0) / N)
print("sigma =", sigma, "=", round(100 * sigma, 4), "%")
print("3 sigma threshold = %.4f %%" % (100 * (0.5 + 3 * sigma)))

z = statistics.NormalDist().inv_cdf(1 - 1e-4)
print("normal z for p=1e-4 one-sided: %.4f -> threshold %.4f %%" % (z, 100 * (0.5 + z * sigma)))

# exact binomial: smallest c with P(X >= c) <= 1e-4
LN2N = N * math.log(2)
def tail(c):
    # P(X >= c) for Bin(N, 1/2) via log-pmf sum (float64)
    s = 0.0
    lgN = math.lgamma(N + 1)
    for j in range(c, N + 1):
        s += math.exp(lgN - math.lgamma(j + 1) - math.lgamma(N - j + 1) - LN2N)
    return s
# binary search on c using exact tail
lo, hi = N // 2, N
while lo < hi:
    mid = (lo + hi) // 2
    if tail(mid) <= 1e-4:
        hi = mid
    else:
        lo = mid + 1
print("exact binomial: smallest count with P(X>=c)<=1e-4 is c =", lo,
      "-> accuracy %.4f %%; tail(c)=%.3e, tail(c-1)=%.3e" % (100 * lo / N, tail(lo), tail(lo - 1)))

for ntests in (200, 400, 474):
    fw = 1 - (1 - 1e-4) ** ntests
    print("family-wise error for %d independent tests at 1e-4: %.4f (union bound %.4f)" % (ntests, fw, ntests * 1e-4))

# Base rate of x_k > 1/2 under two samplers of x_0
rng = random.Random(3)
M = 200000
def base_rates(sampler, kmax=5):
    cnt = [0] * (kmax + 1)
    for _ in range(M):
        x = sampler()
        for k in range(kmax + 1):
            if x > 0.5:
                cnt[k] += 1
            x = 4 * x * (1 - x)
    return [c / M for c in cnt]

# natural (arcsine) law: x = sin^2(pi phi), phi uniform on [0,1/2)
arc = base_rates(lambda: math.sin(math.pi * rng.random() * 0.5) ** 2)
uni = base_rates(lambda: rng.random())
print("k : P(x_k>1/2) arcsine(phi-uniform) | P(x_k>1/2) x0 uniform")
for k in range(6):
    print("%d : %.4f | %.4f" % (k, arc[k], uni[k]))
