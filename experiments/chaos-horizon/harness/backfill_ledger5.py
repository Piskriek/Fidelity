"""One-off: record the owner's confirmation of the shuffle k set (2026-11-28, before the pause), answering the lead's
question "Do you want to keep the k set 8, 12, 16, 20?" asked after the corrections. Appends one ledger row and the
owner's message, verbatim, to council/owner_words_v2.md. The message is read from the session transcript (the last
owner-typed message that contains "yes, keep"). Guard: refuses to run twice. Never rewrites an earlier line."""
import json
import os
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
R = os.path.normpath(os.path.join(HERE, "..", "results"))
LEDGER = os.path.join(R, "results_ledger.jsonl")
WORDS = os.path.normpath(os.path.join(HERE, "..", "council", "owner_words_v2.md"))
SRC = r"C:\Users\Pierro\.claude\projects\C--Fidelity\24e516ff-aafb-492e-9f52-c95999a26d68.jsonl"

with open(LEDGER, encoding="utf-8") as fh:
    if any(json.loads(l).get("source_script") == "backfill_ledger5" for l in fh if l.strip()):
        raise SystemExit("backfill_ledger5 already ran; nothing changed")

msg = ts = line_no = None
with open(SRC, encoding="utf-8") as f:
    for n, line in enumerate(f):
        rec = json.loads(line)
        if rec.get("type") != "user" or rec.get("toolUseResult") is not None:
            continue
        c = (rec.get("message") or {}).get("content")
        texts = [c] if isinstance(c, str) else [x.get("text", "") for x in (c or []) if isinstance(x, dict)
                                               and x.get("type") == "text"]
        for t in texts:
            if "yes, keep `k = 8, 12, 16, 20`" in t and not t.lstrip().startswith("<system-reminder"):
                msg, ts, line_no = t, rec.get("timestamp"), n
if msg is None:
    raise SystemExit("the owner's confirmation was not found in the transcript; nothing changed")

key = ("**yes, keep `k = 8, 12, 16, 20`**. We accept the ~7% family-wise false-alarm exposure across all 26 checks "
       "(and note that the 0% sweep was single-learner only)—we'd rather keep full 4-rung leak coverage than narrow "
       "down to a single rung.")
if key not in msg:
    raise SystemExit("the expected sentence is not in the message word for word; nothing changed")
now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
row = {"utc": now, "experiment": "chaos-horizon", "b": 24, "seed": 20261128, "event": "owner_decision",
       "phase": "controls", "verdict": "CONFIRMED", "source_script": "backfill_ledger5", "decided_utc": ts,
       "transcript_line": line_no, "shuffle_ks": [8, 12, 16, 20],
       "question": "Do you want to keep the k set 8, 12, 16, 20? The 0% false-alarm figures it rested on were measured "
                   "for one learner only. Across all 26 checks, there's about a 7% chance that a clean check halts "
                   "the run by chance.",
       "owner_words": "[…] " + key + " […]",
       "reading": "[reading] the owner pasted a drafted reply and adopts it by sending it, as on 09:22:42Z"}
with open(LEDGER, "a", encoding="utf-8") as fh:
    fh.write(json.dumps(row, ensure_ascii=False) + "\n")
    fh.flush()
    os.fsync(fh.fileno())
with open(WORDS, "a", encoding="utf-8", newline="\n") as g:
    g.write(f"\n## transcript line {line_no}, {ts} (added after the extraction: the owner's confirmation of the k "
            f"set, appended by backfill_ledger5.py)\n\n`````text\n{msg}\n`````\n")
print("appended owner_decision CONFIRMED row at", now, "for the message at", ts, "transcript line", line_no)
