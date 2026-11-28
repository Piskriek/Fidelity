"""CD4 helper: sets one key in a scratch copy of a record. Usage: forge.py <file> <key> <json value>. Scratch only."""
import json
import sys

path, key, value = sys.argv[1], sys.argv[2], json.loads(sys.argv[3])
with open(path, encoding="utf-8") as fh:
    rec = json.load(fh)
print("before:", key, "=", rec.get(key))
rec[key] = value
with open(path, "w", encoding="utf-8") as fh:
    json.dump(rec, fh, indent=2)
print("after :", key, "=", value)
