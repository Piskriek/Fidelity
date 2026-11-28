import hashlib, os, json, glob
H = r"C:\Fidelity\experiments\chaos-horizon\harness"
R = r"C:\Fidelity\experiments\chaos-horizon\results"
FILES = ("run.py", "chaos_data.py", "chaos_stats.py", "chaos_bayes.py", "chaos_models.py")
h = hashlib.sha256()
for n in FILES:
    with open(os.path.join(H, n), "rb") as fh:
        h.update(n.encode())
        h.update(hashlib.sha256(fh.read()).hexdigest().encode())
print("current code hash", h.hexdigest())
rows = []
with open(os.path.join(R, "results_ledger.jsonl"), encoding="utf-8", errors="replace") as fh:
    for line in fh:
        try:
            rows.append(json.loads(line))
        except ValueError:
            rows.append({"_torn": line[:80]})
print("ledger rows", len(rows))
for r in rows:
    if r.get("event") in ("gates", "controls", "halt", "ladder", "state", "crash", "killed", "owner_decision", "stop", "pause"):
        print(r.get("utc"), r.get("event"), r.get("phase"), r.get("verdict"), str(r.get("code_sha256"))[:16], str(r.get("reason", ""))[:90], r.get("gates_sha256", "")[:12] if r.get("gates_sha256") else "", r.get("controls_sha256", "")[:12] if r.get("controls_sha256") else "")
print("---- files")
for p in sorted(glob.glob(os.path.join(R, "*b24_s20261128*"))) + [os.path.join(R, "run_b24_s20261128.json")]:
    if os.path.exists(p):
        print(os.path.basename(p), os.path.getsize(p))
gp = os.path.join(R, "gates_b24_s20261128.json")
if os.path.exists(gp):
    g = json.load(open(gp, encoding="utf-8"))
    print("gates code_sha256", g.get("code_sha256"), "all_pass", g.get("all_pass"), "finished", g.get("finished_utc"))
rp = os.path.join(R, "run_b24_s20261128.json")
if os.path.exists(rp):
    r = json.load(open(rp, encoding="utf-8"))
    print("run record status", r.get("status"), "pid", r.get("pid"), "phase", r.get("phase"), "updated", r.get("updated_utc"), "reason", str(r.get("reason"))[:120])
