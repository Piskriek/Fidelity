"""Read-only: recompute the harness code hash the way run.py does, and compare with the gates record."""
import hashlib
import json
import os

HARNESS = r"C:\Fidelity\experiments\chaos-horizon\harness"
RESULTS = r"C:\Fidelity\experiments\chaos-horizon\results"
CODE_FILES = ("run.py", "chaos_data.py", "chaos_stats.py", "chaos_bayes.py", "chaos_models.py")


def sha256_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


h = hashlib.sha256()
for name in CODE_FILES:
    h.update(name.encode())
    h.update(sha256_file(os.path.join(HARNESS, name)).encode())
now = h.hexdigest()
with open(os.path.join(RESULTS, "gates_b24_s20261128.json"), encoding="utf-8") as fh:
    gates = json.load(fh)
print("current code sha256:", now)
print("gates code sha256:  ", gates.get("code_sha256"))
print("match:", now == gates.get("code_sha256"))
print("gates data_sha256:  ", gates.get("data_sha256"))
print("data file sha256:   ", sha256_file(os.path.join(RESULTS, "data_b24_s20261128.npz")))
