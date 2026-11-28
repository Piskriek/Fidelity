"""One-off (council CG1 #2, CG3 #1): ledger rows for the two archive folders made before archive() wrote ledger rows.
Folder contents are read from disk; times are the folder names. Guard: refuses to run twice."""
import json
import os

R = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "results"))
LEDGER = os.path.join(R, "results_ledger.jsonl")
MARK = "backfill_ledger3"
with open(LEDGER, encoding="utf-8") as fh:
    if any(MARK in line for line in fh):
        raise SystemExit("backfill_ledger3 rows already present; not appending twice")
rows = []
for folder, utc in (("archive_20261128T091030Z_prepare", "2026-11-28T09:10:30Z"),
                    ("archive_20261128T092651148895Z_prepare_p16676", "2026-11-28T09:26:51Z")):
    files = sorted(os.listdir(os.path.join(R, folder)))
    rows.append({"utc": utc, "experiment": "chaos-horizon", "b": 24, "seed": 20261128, "logged_afterwards": True,
                 "source_script": MARK, "event": "archive", "phase": "prepare", "verdict": "ARCHIVED",
                 "folder": folder, "files": files,
                 "note": "made by code from before archive() wrote ledger rows (passes 4 and 5)"})
with open(LEDGER, "a", encoding="utf-8") as fh:
    for r in rows:
        fh.write(json.dumps(r) + "\n")
print(f"appended {len(rows)} rows")
