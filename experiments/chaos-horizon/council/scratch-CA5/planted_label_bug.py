"""CA5 test 2: planted label bugs must make run.gate1_labels fail (monkeypatched cd.labels; nothing written)."""
import sys
import time

HARNESS = r"C:\Fidelity\experiments\chaos-horizon\harness"
sys.path.insert(0, HARNESS)

import run as R  # noqa: E402
import chaos_data as cd  # noqa: E402

T0 = time.time()
ORIG = cd.labels
SEED = 20261128


def report(name, fn):
    cd.labels = fn
    try:
        g = R.gate1_labels(24, SEED, samples=1000)
    finally:
        cd.labels = ORIG
    print(f"{name:<34} checked={g['checked']:<7} mismatches={g['mismatches']:<7} pass={g['pass']}  first={g['first_mismatch']}")


report("unpatched (control of the test)", lambda top, k: ORIG(top, k))
report("planted: label(k+1) (off by one)", lambda top, k: ORIG(top, k + 1))
report("planted: complement of label(k)", lambda top, k: (1 - ORIG(top, k)).astype('int8'))
print(f"elapsed {time.time() - T0:.1f}s")
