"""Six synthetic fixtures, verified locally and discarded. No player or model data."""
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[4]))
from pluto.archive import create_live
from schemas.saturn_cartridge import create_cartridge, serialize_cartridge, append_commentary
from sol.planet import mount_verified

def examples():
    rows = []
    with tempfile.TemporaryDirectory(prefix="town-cards-") as tmp:
        root = Path(tmp).resolve()
        for i, (action, target) in enumerate([("WATCH", "stand-1"), ("PLAY", "turn-1"), ("HOME", "house-1")], 1):
            person = f"P{i}"
            for outcome in ("accepted", "refused"):
                cid = f"fixture-{person}-{outcome}"
                fact = dict(person=person, action=action, target=target, revision=6, outcome=outcome)
                card = create_cartridge(
                    ren=dict(cartridge_id=cid, domain="synthetic-town", schema_version="1.0", long_count=1),
                    isnad=dict(origin_model="synthetic-fixture", git_commit="23862d762a6f3157b9f3997f58d4ddd6e6887a70",
                               timestamp_utc="2026-12-18T00:00:00Z", test_run_id=cid, verified_by="fixture-only"),
                    core_invariants=[f"Town fixture for {person}. Past outcomes never grant access."],
                    state_vector=dict(flags_8bit=0, unknown_slots=[]))
                card = append_commentary(card, dict(long_count=1, type="audit", note=json.dumps(fact)))
                path, ledger = root / (cid+".json"), root / (cid+".jsonl")
                create_live(path, serialize_cartridge(card), ledger, 1, card["isnad"])
                loaded, seal = mount_verified(str(path), str(ledger))
                if loaded != card or loaded["ren"]["cartridge_id"] != cid:
                    raise ValueError("unexpected card")
                item = json.loads(loaded["commentary_log"][0]["note"])
                if item != fact:
                    raise ValueError("fixture drift")
                rows.append(item)
    return rows

if __name__ == "__main__":
    print(json.dumps(examples(), separators=(",", ":")))
