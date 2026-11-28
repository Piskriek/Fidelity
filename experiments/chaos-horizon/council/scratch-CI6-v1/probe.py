import json, os, tempfile
d = tempfile.mkdtemp()
p = os.path.join(d, "results_ledger.jsonl")
with open(p, "w", encoding="utf-8") as fh:
    fh.write(json.dumps({"event": "gates", "verdict": "PASS"}) + "\n")
    fh.write('{"event": "controls", "verdict": "PA')   # torn, no newline
row = {"event": "ladder", "verdict": "DONE", "cliffs_sha256": "abc"}
with open(p, "a", encoding="utf-8") as fh:              # same write as ledger_append (run.py:205-206)
    fh.write(json.dumps(row) + "\n")
rows = []
for line in open(p, encoding="utf-8"):
    try: rows.append(json.loads(line))
    except ValueError: pass                              # same as ledger_rows (run.py:178-182)
print("DONE row visible:", any(r.get("verdict") == "DONE" for r in rows))
print("raw lines:", open(p, encoding="utf-8").read().count("\n"))
