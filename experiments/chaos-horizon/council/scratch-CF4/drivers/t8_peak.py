import sys, ctypes
HARN = r"C:\Fidelity\experiments\chaos-horizon\council\scratch-CF4\harness"
sys.path.insert(0, HARN)
import run
print("peak_mb() =", run.peak_mb())
k = ctypes.windll.kernel32.GetCurrentProcess()
print("GetCurrentProcess() returned", k, "(pseudo-handle is -1 in 64-bit)")
