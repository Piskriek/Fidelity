"""One-off (council CH1 #7, #9): append two corrections; never rewrites an earlier line.
1. Ledger: a `correction` row for the `owner_decision` row. Its time was approximate (09:25Z); the owner's message is
   stamped 09:22:42.177Z in the session record, and its words used "[pasted]" where a cut marker "[…]" belongs.
2. commands.log: a correction line. The 09:37:03Z note wrote "harness\\backfill_ledger.py" through a shell that turned
   "\\b" into a backspace character, so the line shows "harnessackfill_ledger.py".
Guard: refuses to run if a correction row with source_script "backfill_ledger4" already exists."""
import json
import os
from datetime import datetime, timezone

R = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "results"))
LEDGER = os.path.join(R, "results_ledger.jsonl")
LOG = os.path.join(R, "commands.log")

with open(LEDGER, encoding="utf-8") as fh:
    rows = [json.loads(line) for line in fh if line.strip()]
if any(r.get("source_script") == "backfill_ledger4" for r in rows):
    raise SystemExit("backfill_ledger4 already ran; nothing changed")
owner = [r for r in rows if r.get("event") == "owner_decision"]
if len(owner) != 1:
    raise SystemExit(f"expected exactly one owner_decision row, found {len(owner)}; nothing changed")

now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
row = {"utc": now, "experiment": "chaos-horizon", "b": 24, "seed": 20261128, "event": "correction",
       "phase": "record", "verdict": "CORRECTED", "source_script": "backfill_ledger4",
       "corrects": {"event": "owner_decision", "utc": owner[0].get("utc")},
       "decided_utc": "2026-11-28T09:22:42Z",
       "note": "the owner's message is stamped 09:22:42.177Z in the session record (the row said about 09:25Z); in its "
               "owner_words the marker \"[pasted]\" stands for text cut from the message and should read \"[…]\"; "
               "the meaning is unchanged (council CH1 #7)"}
with open(LEDGER, "a", encoding="utf-8") as fh:
    fh.write(json.dumps(row, ensure_ascii=False) + "\n")
    fh.flush()
    os.fsync(fh.fileno())
with open(LOG, "a", encoding="utf-8") as fh:
    fh.write(f"{now}  correction (appended, council CH1 #9): the 09:37:03Z note above shows 'harness' followed by two "
             f"backspace characters; it means harness\\backfill_ledger.py and harness\\backfill_ledger2.py (a shell "
             f"turned the backslash-b into a backspace)\n")
print("appended 1 ledger correction row and 1 commands.log correction line at", now)
