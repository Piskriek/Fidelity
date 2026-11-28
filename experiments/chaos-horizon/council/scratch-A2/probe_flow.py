import numpy as np

# Read-only probe of BRIEF.md sections 4-5: (a) cross-split collisions of rounded x,
# (b) oracle accuracy vs k (label = bit k+1 XOR bit k+2 of phi, input = x rounded to b bits).
rng = np.random.default_rng(12345)
N_TR, N_VA, N_TE = 2**17, 2**15, 2**16


def label(p, k):
    def bit(j):
        return np.floor(p * 2.0**j).astype(np.int64) % 2
    return bit(k + 1) ^ bit(k + 2)


def rounded_x(p, b):
    x = np.sin(np.pi * p) ** 2
    return np.round(x * 2.0**b) / 2.0**b


# (a) collisions
phi_tr = rng.random(N_TR)
phi_va = rng.random(N_VA)
phi_te = rng.random(N_TE)
for b in (16, 24, 32):
    xtr, xva, xte = rounded_x(phi_tr, b), rounded_x(phi_va, b), rounded_x(phi_te, b)
    print(f"b={b}: distinct rounded x in train={np.unique(xtr).size} of {N_TR}")
    print(f"  test samples whose rounded x also occurs in train: {int(np.isin(xte, xtr).sum())}")
    print(f"  val samples whose rounded x also occurs in train: {int(np.isin(xva, xtr).sum())}")
    print(f"  test samples whose rounded x also occurs in val: {int(np.isin(xte, xva).sum())}")

# (b) oracle: phi_hat = arcsin(sqrt(x_b))/pi, predict bits of phi_hat
n = 200000
phi = rng.random(n)
print("oracle accuracy, n=%d (chance 0.5, 3 sigma = %.4f)" % (n, 3 * 0.5 / np.sqrt(n)))
for b in (16, 24):
    xb = rounded_x(phi, b)
    phi_hat = np.arcsin(np.sqrt(xb)) / np.pi
    row = []
    for k in range(0, 41, 2):
        acc = float(np.mean(label(phi, k) == label(phi_hat, k)))
        row.append(f"k{k}:{acc:.3f}")
    print(f"b={b}: " + " ".join(row))
