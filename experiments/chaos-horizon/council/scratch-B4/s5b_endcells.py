"""Does the b=16 base-rate failure at k=0 come from end cells landing in the test split? 300 hash seeds."""
import sys
sys.path.insert(0, r"C:\Fidelity\experiments\chaos-horizon\council\scratch-B4")
import numpy as np
from b4lib import sample_phi, cells_of, cell_split, label_float

b = 16
rng = np.random.default_rng(42)
phi = sample_phi(rng, 229376)
m = cells_of(phi, b)
lab0 = label_float(phi, 0)
end_cells = {0: 0, 1: 0, 2: 0, 2 ** b - 2: 0, 2 ** b - 1: 0, 2 ** b: 0}
rows = []
for seed in range(300):
    s = cell_split(m, 1000 + seed, 0.60, 0.15)
    te = s == 2
    z = (lab0[te].mean() - 0.5) / (0.5 / np.sqrt(te.sum()))
    ends_in_test = int(np.sum(te & ((m <= 2) | (m >= 2 ** b - 2))))
    end_mass_test = int(np.sum(te & ((m == 0) | (m == 2 ** b))))
    rows.append((z, ends_in_test, end_mass_test))
rows = np.array(rows)
fail = np.abs(rows[:, 0]) > 4
print(f"test-split 4-sigma failures at k=0: {fail.sum()}/300")
for cnt in sorted(set(rows[:, 2].astype(int))):
    sel = rows[:, 2] == cnt
    print(f"  seeds with {cnt} of the two x_hat in {{0, 2^16}} in test: n={sel.sum():3d}, "
          f"mean z={rows[sel, 0].mean():+.2f}, failures={int(fail[sel].sum())}")
print(f"  corr(z, end-cell count) = {np.corrcoef(rows[:, 0], rows[:, 2])[0, 1]:+.3f}")
print(f"  corr(z, samples in cells {{0,1,2,..}} in test) = {np.corrcoef(rows[:, 0], rows[:, 1])[0, 1]:+.3f}")
