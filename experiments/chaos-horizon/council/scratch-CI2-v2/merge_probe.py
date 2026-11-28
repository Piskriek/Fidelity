import json, os, tempfile

def ledger_append(p, row):
    with open(p, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(row) + "\n")
        fh.flush()

def ledger_rows(p):
    out = []
    if os.path.exists(p):
        with open(p, encoding="utf-8") as fh:
            for line in fh:
                try:
                    out.append(json.loads(line))
                except ValueError:
                    pass
    return out

d = tempfile.mkdtemp(prefix="ci2_")
p = os.path.join(d, "ledger.jsonl")
ledger_append(p, {"event": "gates", "verdict": "PASS"})
# simulate a crash mid-write of the controls PASS row (no newline, torn)
with open(p, "a", encoding="utf-8") as fh:
    fh.write('{"event": "controls", "verdict": "PA')
ledger_append(p, {"event": "halt", "verdict": "HALTED"})
print("raw lines:", open(p, encoding="utf-8").read().count("\n"))
print("rows read:", ledger_rows(p))
