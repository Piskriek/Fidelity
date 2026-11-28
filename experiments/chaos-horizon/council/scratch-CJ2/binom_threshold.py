import math

# Read-only recount: exact two-sided binomial p-value against 1/2 at n = 65536, computed from one
# cumulative log-pmf pass (the harness helper recomputes per call, too slow for all j here).
N = 65536
logs = [math.lgamma(N + 1) - math.lgamma(j + 1) - math.lgamma(N - j + 1) - N * math.log(2.0) for j in range(N + 1)]
m = max(logs)
w = [math.exp(x - m) for x in logs]
total = sum(w)
# tail[j] = P(X <= j) for j <= N/2 (cumulative from the low end)
cum = []
s = 0.0
for j in range(N + 1):
    s += w[j]
    cum.append(s)


def p_two_sided(correct):
    lo = min(correct, N - correct)
    if 2 * lo == N:
        return 1.0
    return min(1.0, 2.0 * cum[lo] / total)


for alpha in (8.47e-5, 9.05e-5):
    above = [j for j in range(N // 2 + 1, N + 1) if p_two_sided(j) < alpha]
    print("alpha", alpha, "count of correct > n/2 with p < alpha:", len(above),
          "first j:", above[0] if above else None, "first acc %:", round(100 * above[0] / N, 3) if above else None)
