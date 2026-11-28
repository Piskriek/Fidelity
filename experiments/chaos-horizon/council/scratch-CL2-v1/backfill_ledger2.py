"""One-off (council CE1 finding 1): append ledger rows for the gate and control runs between 08:09Z and 09:11Z on
2026-11-28 that the first backfill missed. Two of those runs' files were DELETED by the pre-archive prepare code
(commands.log lines at 08:34:17Z and 08:50:38Z); their values here come from the console output printed in the session
at the time. Rows are marked logged_afterwards and files_status. Guard: refuses to run twice."""
import json
import os

R = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "results"))
LEDGER = os.path.join(R, "results_ledger.jsonl")
MARK = "backfill_ledger2"

with open(LEDGER, encoding="utf-8") as fh:
    if any(MARK in line for line in fh):
        raise SystemExit("backfill_ledger2 rows already present; not appending twice")

base = {"experiment": "chaos-horizon", "b": 24, "seed": 20261128, "logged_afterwards": True, "source_script": MARK}
gate_vals = {"gate1_mismatches": 0, "gate1b_near_cases": 1403, "gate1b_near_recomputed": 10, "gate3_overlap": 0}
ctl_vals = {"shuffle_ks": [16], "control_checks": 11, "planted_label_z": 176.44, "planted_copy5pct_z": 7.8}
rows = [
    {"utc": "2026-11-28T08:09:36Z", "event": "gates", "verdict": "PASS", "code": "after code-council pass 1",
     **gate_vals, "gate4_split": "val", "gate4_bayes": 0.99628,
     "files_status": "DELETED at 08:34:17Z by the next prepare (pre-archive code); values from console output"},
    {"utc": "2026-11-28T08:09:52Z", "event": "controls", "verdict": "PASS", "code": "after code-council pass 1",
     **ctl_vals, "note": "k = 16 was then the code default, chosen without the owner (council CB1)",
     "files_status": "DELETED at 08:34:17Z by the next prepare (pre-archive code); values from console output"},
    {"utc": "2026-11-28T08:34:17Z", "event": "crash", "verdict": "CRASHED", "phase": "prepare",
     "reason": "TypeError: numpy bool not JSON serializable in the gate-4b printout; fixed in chaos_stats.se_half"},
    {"utc": "2026-11-28T08:34:47Z", "event": "gates", "verdict": "PASS", "code": "after code-council pass 2",
     **gate_vals, "gate4_bayes": 0.99628, "gate4b_bayes": 0.50101,
     "files_status": "DELETED at 08:50:38Z by the next prepare (pre-archive code); values from console output"},
    {"utc": "2026-11-28T08:35:03Z", "event": "controls", "verdict": "PASS", "code": "after code-council pass 2",
     **ctl_vals, "note": "k = 16 default; planted check at each control k added",
     "files_status": "DELETED at 08:50:38Z by the next prepare (pre-archive code); values from console output"},
    {"utc": "2026-11-28T08:50:37Z", "event": "gates", "verdict": "PASS", "code": "after code-council pass 3",
     **gate_vals, "gate4_bayes": 0.99628, "gate4b_bayes": 0.50101,
     "files_status": "archived 09:10:30Z in results/archive_20261128T091030Z_prepare/"},
    {"utc": "2026-11-28T08:50:53Z", "event": "controls", "verdict": "PASS", "code": "after code-council pass 3",
     **ctl_vals, "note": "ran on the then-default k = b - 8 = 16, before the no-default rule (council CD1)",
     "files_status": "archived 09:10:30Z in results/archive_20261128T091030Z_prepare/"},
    {"utc": "2026-11-28T09:10:42Z", "event": "refusal", "verdict": "REFUSED", "phase": "controls",
     "reason": "no --shuffle-k given; owner decision pending; nothing changed (exit 2)"},
]
with open(LEDGER, "a", encoding="utf-8") as fh:
    for r in rows:
        fh.write(json.dumps({**base, **r}) + "\n")
print(f"appended {len(rows)} rows")
