import sys, os, json
H = os.path.join(os.path.dirname(os.path.abspath(__file__)), "experiments", "chaos-horizon", "harness")
sys.path.insert(0, H)
import run as R
R.RESULTS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "results"); os.makedirs(R.RESULTS, exist_ok=True)
L = os.path.join(R.RESULTS, "results_ledger.jsonl")
def rows(*rs):
    with open(L, "wb") as f:
        for r in rs: f.write((json.dumps({"b": 24, "seed": 1, **r}) + "\n").encode())
def st(label):
    g = R.last_ledger(24, 1, "gates", "PASS"); c = R.last_ledger(24, 1, "controls", "PASS")
    print(f"P3 {label:62s} gates={'VALID' if g else 'INVALID'} controls={'VALID' if c else 'INVALID'}")
G = {"event": "gates", "verdict": "PASS", "phase": "prepare", "gates_sha256": "g"}
C = {"event": "controls", "verdict": "PASS", "phase": "controls", "controls_sha256": "c"}
H = lambda ph, **k: {"event": "halt", "phase": ph, "verdict": "HALTED", **k}
A = lambda ph: {"event": "archive", "phase": ph, "verdict": "ARCHIVED"}
rows(G, C, H("controls", invalidates_seal=1)); st("marker=1 (int)")
rows(G, C, H("controls", invalidates_seal="true")); st('marker="true"')
rows(G, C, H("controls", invalidates_seal=True)); st("marker=True (controls halt)")
rows(G, C, H("ladder", invalidates_seal=True)); st("marker=True but phase=ladder")
rows(G, C, H("plan", invalidates_seal=True)); st("marker=True but phase=plan (mid-run gate change at plan)")
rows(G, C, A("controls"), H("controls")); st("REAL controls flow: archive then unmarked halt (guard/FP/code-changed)")
rows(G, C, A("prepare"), H("prepare")); st("REAL prepare flow: archive then unmarked halt")
rows(G, C, A("controls"), H("controls"), C); st("archive, halt, new PASS controls")
rows(G, C, H("prepare", invalidates_seal=True), G); st("marker halt then new gates PASS only (controls stale?)")
rows(G, C, H("controls", invalidates_seal=True), C); st("marker halt then new controls PASS")
rows(G, C, {"event": "halt", "phase": "controls", "verdict": "HALTED", "invalidates_seal": True, "b": 25}); st("marker for other b (must stay valid)")
# round-trip through production ledger_append
R.CURRENT.update(b=24, seed=1, code="x", locked=False, phase="controls")
rows(G, C)
try:
    R.halt("controls", "synthetic", None, invalidates_seal=True)
except SystemExit: pass
st("production halt(invalidates_seal=True) -> JSON on disk -> last_ledger")
print("P3 last row on disk:", open(L, "rb").read().splitlines()[-1].decode()[-80:])
