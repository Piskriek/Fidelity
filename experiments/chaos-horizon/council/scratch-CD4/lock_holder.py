"""CD4 lock test: holds run.acquire_lock(24, 7) on a scratch RESULTS folder for N seconds."""
import os
import sys
import time

HARNESS = r"C:\Fidelity\experiments\chaos-horizon\harness"
SCRATCH = r"C:\Fidelity\experiments\chaos-horizon\council\scratch-CD4\lockrun"
sys.path.insert(0, HARNESS)
import run as R  # noqa: E402

R.RESULTS = SCRATCH
os.makedirs(SCRATCH, exist_ok=True)
fd = R.acquire_lock(24, 7)
with open(os.path.join(SCRATCH, "holder_ready.txt"), "w") as fh:
    fh.write(str(os.getpid()))
print(f"holder {os.getpid()} acquired lock", flush=True)
time.sleep(float(sys.argv[1]))
R.release_lock(fd)
print("holder released", flush=True)
