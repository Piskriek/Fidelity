"""Gate 0 probe: how deep a JSON array this Python's json.loads accepts before RecursionError.

fidelity_fractal.py:89-95 (_json_loads) has no depth bound of its own; it relies on this.
Run: python -I -B json_depth_probe.py
"""
import json
import platform
import sys

print(f"python {sys.version.split()[0]} {platform.system()} {platform.machine()} recursionlimit {sys.getrecursionlimit()}")
for n in (1000, 1500, 2000, 3000, 5000, 10000, 100000):
    try:
        json.loads("[" * n + "]" * n)
        print(f"depth {n}: parsed, no error")
    except RecursionError:
        print(f"depth {n}: RecursionError")
