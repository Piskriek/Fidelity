import hashlib, os, sys, json
H = r"C:\Fidelity\experiments\chaos-horizon\harness"
R = r"C:\Fidelity\experiments\chaos-horizon\results"
CODE_FILES = ("run.py", "chaos_data.py", "chaos_stats.py", "chaos_bayes.py", "chaos_models.py")
def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        for b in iter(lambda: fh.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()
h = hashlib.sha256()
for n in CODE_FILES:
    h.update(n.encode()); h.update(sha(os.path.join(H, n)).encode())
print("current code hash:", h.hexdigest())
for n in CODE_FILES:
    print(n, sha(os.path.join(H, n)))
print("data hash:", sha(os.path.join(R, "data_b24_s20261128.npz")))
sweep = json.load(open(os.path.join(R, "shuffle_sweep_b24.json")))
print("sweep keys:", list(sweep.keys())[:20])
