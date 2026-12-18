"""Record one older request per fictional visitor, then read it back from an isolated vault."""
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[4]))
from pluto.archive import create_live
from schemas.saturn_cartridge import create_cartridge, serialize_cartridge, append_commentary
from sol.planet import mount_verified

def memories():
    rows = []
    with tempfile.TemporaryDirectory(prefix="returning-") as tmp:
        root = Path(tmp).resolve()
        for i in range(18):
            cid = f"R{i}"
            fact = dict(owner=cid, last=("SHOW", "HINT", "WAIT")[(i + i // 3) % 3])
            card = create_cartridge(
                ren=dict(cartridge_id=cid, domain="synthetic-town", schema_version="1.0", long_count=1),
                isnad=dict(origin_model="synthetic-fixture", git_commit="dc76a5284cbfa55f6739a776a691d14e92e8706a",
                           timestamp_utc="2026-12-18T00:00:00Z", test_run_id=cid, verified_by="fixture-only"),
                core_invariants=[f"Resident {cid} may change their mind."],
                state_vector=dict(flags_8bit=0, unknown_slots=[]))
            card = append_commentary(card, dict(long_count=1, type="audit", note=json.dumps(fact)))
            path, ledger = root / (cid+".json"), root / (cid+".jsonl")
            create_live(path, serialize_cartridge(card), ledger, 1, card["isnad"])
            loaded, _ = mount_verified(str(path), str(ledger))
            if loaded != card or loaded["ren"]["cartridge_id"] != cid:
                raise ValueError("unexpected card")
            notes = [json.loads(e["note"]) for e in loaded["commentary_log"]]
            if notes != [fact]:
                raise ValueError("changed preference")
            rows.append(notes[0])
    return rows


if __name__ == "__main__":
    print(json.dumps(memories(), separators=(",", ":")))
