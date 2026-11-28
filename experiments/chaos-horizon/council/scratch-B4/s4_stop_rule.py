"""BRIEF s6 two-sided stop rule: exact binomial thresholds at n = 65536, and where a perfect (Bayes) model hits the cliff."""
import sys, json, math
sys.path.insert(0, r"C:\Fidelity\experiments\chaos-horizon\council\scratch-B4")
import numpy as np

N = 65536
POP = json.load(open(r"C:\Fidelity\experiments\chaos-horizon\council\scratch-B4\pop_bayes.json"))

logfact = np.concatenate([[0.0], np.cumsum(np.log(np.arange(1, N + 1)))])
i = np.arange(N + 1)
lpmf = logfact[N] - logfact[i] - logfact[N - i] - N * math.log(2.0)
pmf = np.exp(lpmf)


def pval_two_sided(x):
    """scipy-style exact two-sided p: total mass of outcomes no more likely than x."""
    px = pmf[x]
    return float(np.sum(pmf[pmf <= px * (1 + 1e-9)]))


# smallest deviation from N/2 that is significant at p < 1e-4
d = 0
while True:
    x = N // 2 + d
    if pval_two_sided(x) < 1e-4:
        break
    d += 1
z = 3.8906  # normal two-sided 1e-4
print(f"n={N}: sigma={0.5 / math.sqrt(N):.5%}; exact two-sided p<1e-4 starts at |acc-50%| >= {d}/{N} = {d / N:.5%}")
print(f"  normal approximation z(1e-4)={z}: {z * 0.5 / math.sqrt(N):.5%}")
print(f"  sanity: p at deviation {d - 1} = {pval_two_sided(N // 2 + d - 1):.3e}, at {d} = {pval_two_sided(N // 2 + d):.3e}")
# acceptance band used in the rule: p >= 1e-4  <=>  |x - N/2| < d
nonsig_lo, nonsig_hi = (N / 2 - d + 1) / N, (N / 2 + d - 1) / N
print(f"  nonsignificant accuracies: {nonsig_lo:.5%} .. {nonsig_hi:.5%}")
print()


def p_nonsig_table(p_true, trials=40000, rng=np.random.default_rng(3)):
    x = rng.binomial(N, p_true, size=trials)
    return float(np.mean(np.abs(x - N / 2) < d))


def cliff_sim(b, popmap, kmax, trials=20000, seed=11):
    rng = np.random.default_rng(seed)
    ks = np.arange(0, kmax + 1)
    p = np.array([popmap.get(int(k), 0.5 if k > max(map(int, popmap)) else 0.999) for k in ks])
    nonsig_prob = np.array([p_nonsig_table(pk, 20000) for pk in p])
    # each k is an independent test on the perfect model (labels differ per k)
    X = rng.binomial(N, p[None, :].repeat(trials, 0))
    ns = np.abs(X - N / 2) < d
    cliff = np.full(trials, -1)
    for t in range(trials):
        row = ns[t]
        hit = np.where(row[:-1] & row[1:])[0]
        if len(hit):
            cliff[t] = hit[0]
    vals, counts = np.unique(cliff, return_counts=True)
    print(f"b={b}: P(non-significant) per k under the rule (perfect model):")
    print("   " + "  ".join(f"k{k}:{nonsig_prob[k]:.2f}" for k in range(max(0, b - 2), min(kmax, b + 9) + 1)))
    print(f"   cliff distribution (first k with two consecutive non-significant), {trials} trials:")
    for v, c in zip(vals, counts):
        tag = "no cliff by kmax" if v == -1 else f"k={v}"
        if c / trials >= 0.0005:
            print(f"     {tag}: {c / trials:.2%}")
    print(f"   median cliff = {np.median(cliff[cliff >= 0]):.1f} (b+5 = {b + 5})")
    print()


def pop_map(b):
    return {int(k): v for k, v in POP[str(b)].items()}


cliff_sim(16, pop_map(16), kmax=34)
cliff_sim(24, pop_map(24), kmax=40)
