"""CA5 test 1: planted leaks vs the validation controls (read-only; no MLP; no writes under results\\)."""
import sys
import time

HARNESS = r"C:\Fidelity\experiments\chaos-horizon\harness"
sys.path.insert(0, HARNESS)

import numpy as np  # noqa: E402

import run as R  # noqa: E402  (importing run does not execute main)
import chaos_data as cd  # noqa: E402
import chaos_stats as cs  # noqa: E402
import chaos_models as cm  # noqa: E402

T0 = time.time()
B, SEED = 24, 20261128
P = 40  # shuffles per (leak, k)

sp = R.load_data(B, SEED)
xtr, xva = sp["train"].x_hat(B), sp["val"].x_hat(B)
ttr, tva = sp["train"].top, sp["val"].top
mtr, mva = sp["train"].m, sp["val"].m
se = cs.se_half(mva)
band = 3 * se
print(f"se_val={se:.6f} band=+-{band:.6f} n_train={xtr.size} n_val={xva.size}")


def outside(acc):
    return not (abs(acc - 0.5) <= band)


def keyed_majority(key_tr, y_tr, key_te, nkeys):
    ones = np.bincount(key_tr, weights=y_tr.astype(np.float64), minlength=nkeys)
    tot = np.bincount(key_tr, minlength=nkeys)
    maj = (2 * ones > tot).astype(np.int8)
    return maj[key_te]


def leaks(k, ytr, rng):
    """Return {name: val predictions} for every planted learner at rung k with training labels ytr."""
    yva = cd.labels(tva, k)
    out = {}
    # (a1) memoriser on the exact top-64 bits as an extra key (top bits are the input)
    mem = cm.Memoriser(SEED).fit(ttr.astype(np.int64), ytr)
    out["a1_top64_memoriser"] = mem.predict(tva.astype(np.int64))[0]
    # (a2) top bits carry the label: key = the two bits whose XOR is label(k), i.e. bits k+1, k+2 of phi
    key_tr = ((ttr >> np.uint64(62 - k)) & np.uint64(3)).astype(np.int64)
    key_va = ((tva >> np.uint64(62 - k)) & np.uint64(3)).astype(np.int64)
    out["a2_top_label_bits_oracle"] = keyed_majority(key_tr, ytr, key_va, 4)
    # (a3) top bits, 12-bit prefix only (cannot carry label(k) for k > 10)
    kt = (ttr >> np.uint64(52)).astype(np.int64)
    kv = (tva >> np.uint64(52)).astype(np.int64)
    out["a3_top12_prefix"] = keyed_majority(kt, ytr, kv, 4096)
    # (b) learner fitted on validation labels, scored on validation
    out["b_fit_on_val_labels"] = cm.Lookup(22, SEED).fit(xva, yva).predict(xva)[0]
    # (c) split leak: 5 %, 1 %, 0.5 % of val cells copied into train WITH their true labels (added after shuffle)
    for f in (0.05, 0.01, 0.005):
        idx = rng.choice(xva.size, size=int(round(f * xva.size)), replace=False)
        x2 = np.concatenate([xtr, xva[idx]])
        y2 = np.concatenate([ytr, yva[idx]])
        out[f"c_split_leak_{f:.3f}"] = cm.Lookup(22, SEED).fit(x2, y2).predict(xva)[0]
    # clean reference
    out["clean_A1_lookup"] = cm.Lookup(22, SEED).fit(xtr, ytr).predict(xva)[0]
    return out


def summarise(tag, k, control, results_by_name):
    print(f"\n== {control} k={k}  ({tag})")
    print(f"{'leak':<28}{'caught':>10}{'median acc':>12}{'min':>9}{'max':>9}")
    for name, accs in results_by_name.items():
        a = np.array(accs)
        caught = int(sum(outside(x) for x in a))
        print(f"{name:<28}{caught:>4}/{len(a):<5}{np.median(a):>12.4f}{a.min():>9.4f}{a.max():>9.4f}")


rng = np.random.default_rng(SEED + 99)
summary = {}
for k in (1, 16):
    res = {}
    for i in range(P):
        perm = np.random.default_rng(SEED + 3 + 1000 * k + i).permutation(xtr.size)
        ytr = cd.labels(ttr, k)[perm]  # shuffle control, as run.py phase_controls
        preds = leaks(k, ytr, rng)
        for name, pred in preds.items():
            res.setdefault(name, []).append(float((pred == cd.labels(tva, k)).mean()))
    summarise("shuffle, 40 permutations", k, "shuffle", res)
    summary[f"shuffle_k{k}"] = res

# beyond control at k = 44 (unshuffled true train labels), one run
k = 44
res = {}
preds = leaks(k, cd.labels(ttr, k), rng)
for name, pred in preds.items():
    res[name] = [float((pred == cd.labels(tva, k)).mean())]
summarise("unshuffled, one run", k, "beyond", res)
summary["beyond_k44"] = res

# copies placed BEFORE the shuffle: the copied labels get shuffled too, so no real leak should remain
k = 16
res = {}
for i in range(10):
    perm = np.random.default_rng(SEED + 7 + i).permutation(xtr.size + int(0.05 * xva.size))
    idx = np.random.default_rng(SEED + 11 + i).choice(xva.size, size=int(0.05 * xva.size), replace=False)
    x2 = np.concatenate([xtr, xva[idx]])
    y2 = np.concatenate([cd.labels(ttr, k), cd.labels(tva, k)[idx]])[perm]  # labels only, inputs unpermuted (as run.py)
    acc = float((cm.Lookup(22, SEED).fit(x2, y2).predict(xva)[0] == cd.labels(tva, k)).mean())
    res.setdefault("c_copy_before_shuffle_0.050", []).append(acc)
summarise("copies shuffled with train, 10 runs", k, "shuffle", res)

print(f"\nelapsed {time.time() - T0:.1f}s")
