import json, collections, re
C = r"C:\Fidelity\experiments\chaos-horizon\council"
for name in ("pass9_workflow_result.json", "pass10_workflow_result.json", "pass11_workflow_result.json"):
    d = json.load(open(C + "\\" + name, encoding="utf-8"))
    print("==", name, "top keys:", list(d.keys())[:12] if isinstance(d, dict) else type(d).__name__)
    def walk(o, out):
        if isinstance(o, dict):
            if "severity" in o and ("summary" in o or "finding" in o or "title" in o or "claim" in o):
                out.append(o)
            for v in o.values():
                walk(v, out)
        elif isinstance(o, list):
            for v in o:
                walk(v, out)
    rows = []
    walk(d, rows)
    print("  rows with severity:", len(rows), collections.Counter(str(r.get("severity")) for r in rows))
    kept = [r for r in rows if str(r.get("kept", r.get("verdict", ""))).lower() in ("true", "kept", "confirmed", "yes")]
    print("  kept-ish:", len(kept), collections.Counter(str(r.get("severity")) for r in kept))
    keys = set()
    for r in rows[:3]:
        keys |= set(r.keys())
    print("  sample keys:", sorted(keys)[:20])
txt = open(C + r"\owner_words_v2.md", encoding="utf-8").read()
for q in ["yes please do it to the best of your ability using the skill", "Explicit License to Falsify", "Go with `k = 8, 12, 16, 20` for the shuffle control"]:
    print("quote present:", q[:50], q in txt)
