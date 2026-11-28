"""CD4: confirms the recorded code hash still matches the code on disk (read-only)."""
import json
import sys

HARNESS = r"C:\Fidelity\experiments\chaos-horizon\harness"
RECORDS = r"C:\Fidelity\experiments\chaos-horizon\results\controls_b24_s20261128.json"
sys.path.insert(0, HARNESS)
import run as R  # noqa: E402

rec = json.load(open(RECORDS, encoding="utf-8"))
now = R.code_hash()
print("recorded code_sha256:", rec["code_sha256"])
print("current  code_hash() :", now)
print("match:", rec["code_sha256"] == now)
