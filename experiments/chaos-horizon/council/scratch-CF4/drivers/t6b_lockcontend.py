import sys, subprocess
HARN = r"C:\Fidelity\experiments\chaos-horizon\council\scratch-CF4\harness"
sys.path.insert(0, HARN)
import run
run.RESULTS = r"C:\Fidelity\experiments\chaos-horizon\council\scratch-CF4\results"
fd = run.acquire_lock(24, 20261128)
print("holder acquired lock; starting a second run as a child process", flush=True)
r = subprocess.run([sys.executable, "-I", "-B", HARN + r"\run.py", "--phase", "ladder"], capture_output=True, text=True, timeout=120)
print("second run exit", r.returncode, "| stdout:", r.stdout.strip()[-200:], flush=True)
run.release_lock(fd)
print("released", flush=True)
