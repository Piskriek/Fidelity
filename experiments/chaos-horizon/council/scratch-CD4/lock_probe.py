"""CD4 lock test: tries run.acquire_lock(24, 7) once. Exit 3 from acquire_lock means refused."""
import os
import sys

HARNESS = r"C:\Fidelity\experiments\chaos-horizon\harness"
SCRATCH = r"C:\Fidelity\experiments\chaos-horizon\council\scratch-CD4\lockrun"
sys.path.insert(0, HARNESS)
import run as R  # noqa: E402

R.RESULTS = SCRATCH
fd = R.acquire_lock(24, 7)
print(f"probe {os.getpid()} GOT THE LOCK", flush=True)
R.release_lock(fd)
