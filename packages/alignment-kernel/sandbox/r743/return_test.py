"""Offline durability control, separate from the sealed R7.43 model run.

Keep the same Cartridge across saved transitions. Only fictional hosts, no game saves.
"""
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[4]))
from pluto.archive import ArchiveError, archive_and_replace, create_live
from schemas.saturn_cartridge import (
    append_commentary, create_cartridge, parse_cartridge_bytes, serialize_cartridge,
)
from sol.planet import mount_verified


class Residency(unittest.TestCase):
    def test_return_from_each_role(self):
        for activity in ("studio", "rest", "guide"):
            with self.subTest(activity=activity), tempfile.TemporaryDirectory() as d:
                root = Path(d).resolve()
                (root / "vault").mkdir()
                live, ledger = root / "c.json", root / "events.jsonl"
                meta = dict(origin_model="fictional-host", git_commit="a85894e3ef9e046ed6594818efca473ae734c762",
                            timestamp_utc="2026-12-18T00:00:00Z", test_run_id="round-trip",
                            verified_by="offline-control")
                original = create_cartridge(
                    ren=dict(cartridge_id="mentor", domain="synthetic-town", schema_version="1.0", long_count=1),
                    isnad=meta, core_invariants=["Prior activity confers no rights."],
                    state_vector=dict(flags_8bit=0, unknown_slots=[]))
                history = dict(friend="F0", home="house-0", preferences=["quiet"], role="guide")
                original = append_commentary(original, dict(long_count=1, type="audit", note=json.dumps(history)))
                create_live(live, serialize_cartridge(original), ledger, 1, meta)
                def reload():
                    return mount_verified(str(live), str(ledger))

                def change(card, previous, event):
                    updated = append_commentary(card, dict(long_count=card["ren"]["long_count"], type="audit", note=json.dumps(event)))
                    archive_and_replace(live, serialize_cartridge(updated), ledger, card["ren"]["long_count"],
                                        {"stage": "role-preview", "cartridge_id": "mentor"},
                                        archive_dir=root / "vault", validate_new=parse_cartridge_bytes,
                                        expected_prior_sha256=previous)
                before, first = reload()
                start = dict(n=2, role=activity)
                change(before, first, start)
                during, second = reload()
                self.assertNotEqual(first, second)
                self.assertEqual(json.loads(during["commentary_log"][-1]["note"]), start)
                with self.assertRaisesRegex(ArchiveError, "compare-and-swap refused"):
                    change(before, first, dict(n=2, role="stale"))
                self.assertEqual(reload(), (during, second))
                back = dict(n=3, role="guide")
                change(during, second, back)
                after, final = reload()
                self.assertNotEqual(final, second)
                self.assertEqual(after["ren"]["cartridge_id"], before["ren"]["cartridge_id"])
                self.assertEqual(after["core_checksum"], before["core_checksum"])
                self.assertEqual([json.loads(x["note"]) for x in after["commentary_log"]], [history, start, back])


if __name__ == "__main__":
    unittest.main()
