"""CA5 extra: validation base rate of label(k) vs the 3 SE control band and the 4 SE gate-2 band (validation split only)."""
import sys

HARNESS = r"C:\Fidelity\experiments\chaos-horizon\harness"
sys.path.insert(0, HARNESS)

import run as R  # noqa: E402
import chaos_data as cd  # noqa: E402
import chaos_stats as cs  # noqa: E402

sp = R.load_data(24, 20261128)
se = cs.se_half(sp["val"].m)
print(f"val se_half={se:.6f}  3SE={3 * se:.6f}  4SE={4 * se:.6f}")
for k in (1, 8, 10, 16, 20, 24, 32, 44):
    rate = float(cd.labels(sp["val"].top, k).mean())
    print(f"k={k:<3} val_rate={rate:.5f}  z={(rate - 0.5) / se:+.2f}  control_3SE_ok={abs(rate - 0.5) <= 3 * se}")
