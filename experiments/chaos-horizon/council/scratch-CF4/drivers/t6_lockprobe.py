import sys
HARN = r"C:\Fidelity\experiments\chaos-horizon\council\scratch-CF4\harness"
sys.path.insert(0, HARN)
import run
run.RESULTS = r"C:\Fidelity\experiments\chaos-horizon\council\scratch-CF4\results"
fd = run.acquire_lock(24, 20261128)
print("lock acquired after run ended; releasing")
run.release_lock(fd)
