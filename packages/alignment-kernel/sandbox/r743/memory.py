"""Recreate synthetic histories and prove continuity through a temporary role preview."""
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[4]))
from pluto.archive import create_live
from schemas.saturn_cartridge import create_cartridge, serialize_cartridge, append_commentary
from sol.planet import mount_verified

def examples(transitions):
    rows = []
    with tempfile.TemporaryDirectory(prefix="guide-") as tmp:
        root = Path(tmp).resolve()
        for i in range(8):
            person = cid = f"M{i}"
            fact = dict(owner=person, friend=f"F{i}", recipient=f"N{i}", history=[
                dict(wish="watch", response="show"), dict(wish="solve", response="hint"),
                dict(wish="solo", response="wait")])
            card = create_cartridge(
                ren=dict(cartridge_id=cid, domain="synthetic-town", schema_version="1.0", long_count=1),
                isnad=dict(origin_model="synthetic-fixture", git_commit="575a3c6ae23c825a86acc6f36ca462a2dab83c6f",
                           timestamp_utc="2026-12-18T00:00:00Z", test_run_id=cid, verified_by="fixture-only"),
                core_invariants=[f"Resident {person}, free to rest or return."],
                state_vector=dict(flags_8bit=0, unknown_slots=[]))
            card = append_commentary(card, dict(long_count=1, type="audit", note=json.dumps(fact)))
            if transitions is not None:
                change = transitions[i]
                if change["owner"] != person or change["activity"] not in ("rest", "studio", "guide") or change["back"] != "guide":
                    raise ValueError("wrong resident or activity")
                card = append_commentary(card, dict(long_count=1, type="audit", note=json.dumps(change)))
            path, ledger = root / (cid+".json"), root / (cid+".jsonl")
            create_live(path, serialize_cartridge(card), ledger, 1, card["isnad"])
            loaded, _ = mount_verified(str(path), str(ledger))
            if loaded != card or loaded["ren"]["cartridge_id"] != cid:
                raise ValueError("unexpected card")
            notes = [json.loads(e["note"]) for e in loaded["commentary_log"]]
            if notes != ([fact] if transitions is None else [fact, change]):
                raise ValueError("history changed")
            rows.append(notes[0] if transitions is None else dict(card=notes[0], transition=notes[1]))
    return rows

if __name__ == "__main__":
    print(json.dumps(examples(json.load(sys.stdin)), separators=(",", ":")))
