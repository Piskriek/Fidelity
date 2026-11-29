"""Pluto archive-before-replace tests (with the Neptune ledger and Saturn cartridges)."""
from __future__ import annotations

import hashlib
import json
import os
import stat
import unittest
from unittest import mock

from neptune.ledger import LedgerError, append_event, verify_chain
from pluto import archive as pa
from pluto.archive import ArchiveError, archive_and_replace, archive_file_name, create_live
from schemas.primitives import UnsafeFileError
from schemas.saturn_cartridge import (
    BarzakhError, append_commentary, evolve_core, parse_cartridge_bytes, read_verified_cartridge,
    serialize_cartridge,
)
from tests.janus_support import ISNAD, TempDirCase, make_cartridge

STAMP = "20261129T165522403989Z"


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class PlutoCase(TempDirCase):
    def setUp(self) -> None:
        super().setUp()
        self.ledger = self.path("ledger.jsonl")
        self.vault = self.path("vault")
        os.mkdir(self.vault)
        self.live = self.path("golf.saturn.json")

    def rows(self) -> list[dict]:
        verify_chain(self.ledger)
        with open(self.ledger, "rb") as fh:
            return [json.loads(line) for line in fh.read().split(b"\n")[:-1]]

    def read(self, p: str) -> bytes:
        with open(p, "rb") as fh:
            return fh.read()

    def put_live(self, data: bytes) -> None:
        with open(self.live, "wb") as fh:
            fh.write(data)

    def snapshot(self) -> tuple[bytes, list[str], bytes]:
        ledger = self.read(self.ledger) if os.path.exists(self.ledger) else b""
        return self.read(self.live), sorted(os.listdir(self.vault)), ledger


class Nominal(PlutoCase):
    def test_full_saturn_lifecycle(self) -> None:
        v0 = make_cartridge()
        b0 = serialize_cartridge(v0)
        created = create_live(self.live, b0, self.ledger, 0, ISNAD, validate_new=parse_cartridge_bytes)
        self.assertEqual(created["event_type"], "cartridge_created")
        self.assertEqual(self.read(self.live), b0)

        v1 = evolve_core(v0, ["counter_value >= 0", "counter_value <= 100"], ISNAD)
        b1 = serialize_cartridge(v1)
        r1 = archive_and_replace(self.live, b1, self.ledger, 1, ISNAD, archive_dir=self.vault,
                                 validate_new=parse_cartridge_bytes)
        self.assertEqual(self.read(r1.archive_path), b0)          # prior bytes preserved exactly
        self.assertEqual(self.read(self.live), b1)
        self.assertEqual(read_verified_cartridge(self.live).cartridge, v1)

        v2 = append_commentary(v1, {"long_count": 1, "type": "audit", "note": "referee pass"})
        b2 = serialize_cartridge(v2)
        r2 = archive_and_replace(self.live, b2, self.ledger, 1, {"reason": "commentary"},
                                 archive_dir=self.vault, transition_event="commentary_appended")
        self.assertEqual(self.read(r2.archive_path), b1)
        self.assertEqual(v2["core_checksum"], v1["core_checksum"])

        rows = self.rows()
        self.assertEqual([r["event_type"] for r in rows],
                         ["cartridge_created", "archive_created", "cartridge_evolved", "archive_created",
                          "commentary_appended"])
        self.assertEqual([r["long_count"] for r in rows], [0, 1, 1, 1, 1])
        self.assertEqual(rows[2]["payload"]["archive_event_hash"], rows[1]["event_hash"])   # paired
        self.assertEqual(rows[1]["payload"]["prior_sha256"], sha(b0))
        self.assertEqual(rows[2]["payload"]["new_sha256"], sha(b1))
        self.assertEqual(rows[1]["payload"]["pending_new_sha256"], sha(b1))
        self.assertEqual(rows[2]["payload"]["meta"], ISNAD)
        self.assertEqual(sorted(os.listdir(self.vault)), sorted([os.path.basename(r1.archive_path),
                                                                  os.path.basename(r2.archive_path)]))
        self.assertEqual(r1.archive_event, rows[1])
        self.assertEqual(r1.transition_event, rows[2])

    def test_archive_name_is_timestamped_and_content_addressed(self) -> None:
        self.put_live(b"old")
        with mock.patch.object(pa, "_archive_stamp", return_value=STAMP):
            receipt = archive_and_replace(self.live, b"new", self.ledger, 0, {"k": "v"}, archive_dir=self.vault)
        self.assertEqual(os.path.basename(receipt.archive_path),
                         archive_file_name(STAMP, sha(b"old"), "golf.saturn.json"))
        self.assertEqual(os.path.basename(receipt.archive_path), f"{STAMP}_{sha(b'old')}_golf.saturn.json")

    def test_archive_is_read_only(self) -> None:
        self.put_live(b"old")
        receipt = archive_and_replace(self.live, b"new", self.ledger, 0, {"k": "v"}, archive_dir=self.vault)
        self.assertFalse(os.stat(receipt.archive_path).st_mode & stat.S_IWRITE)
        with self.assertRaises(PermissionError):
            open(receipt.archive_path, "wb").close()
        self.assertEqual(self.read(receipt.archive_path), b"old")

    def test_raw_bytes_are_preserved_exactly(self) -> None:
        old = b"a\r\nb\rc\n\x1a\x00\xff tail"                    # CRLF, CR, Ctrl-Z, NUL, non-UTF-8
        new = b"x\r\n\x1a\r\n\x00y"
        self.put_live(old)
        receipt = archive_and_replace(self.live, new, self.ledger, 0, {"k": "v"}, archive_dir=self.vault)
        self.assertEqual(self.read(receipt.archive_path), old)
        self.assertEqual(self.read(self.live), new)
        self.assertEqual(receipt.prior_sha256, sha(old))
        self.assertEqual(receipt.new_sha256, sha(new))

    def test_no_temp_files_are_left_behind(self) -> None:
        self.put_live(b"old")
        archive_and_replace(self.live, b"new", self.ledger, 0, {"k": "v"}, archive_dir=self.vault)
        self.assertEqual(sorted(os.listdir(self.dir)), ["golf.saturn.json", "ledger.jsonl", "vault"])


class Refusals(PlutoCase):
    def test_refuses_to_overwrite_an_existing_archive(self) -> None:
        self.put_live(b"old")
        occupied = os.path.join(self.vault, archive_file_name(STAMP, sha(b"old"), "golf.saturn.json"))
        with open(occupied, "wb") as fh:
            fh.write(b"an earlier archive that must survive")
        before_live, before_vault, _ = self.snapshot()
        with mock.patch.object(pa, "_archive_stamp", return_value=STAMP):
            with self.assertRaisesRegex(ArchiveError, "refusing to overwrite"):
                archive_and_replace(self.live, b"new", self.ledger, 0, {"k": "v"}, archive_dir=self.vault)
        self.assertEqual(self.read(occupied), b"an earlier archive that must survive")
        self.assertEqual(self.read(self.live), before_live)
        self.assertEqual(sorted(os.listdir(self.vault)), before_vault)
        rows = self.rows()
        self.assertEqual([r["event_type"] for r in rows], ["verification_failed"])
        self.assertEqual(rows[0]["payload"]["stage"], "archive")

    def test_symlinked_live_file_is_refused_untouched(self) -> None:
        target = self.path("real.saturn.json")
        with open(target, "wb") as fh:
            fh.write(b"real")
        self.symlink_or_skip(target, self.live)
        with self.assertRaises(UnsafeFileError):
            archive_and_replace(self.live, b"new", self.ledger, 0, {"k": "v"}, archive_dir=self.vault)
        self.assertTrue(os.path.islink(self.live))
        self.assertEqual(self.read(target), b"real")
        self.assertEqual(os.listdir(self.vault), [])
        self.assertEqual([r["event_type"] for r in self.rows()], ["verification_failed"])

    def test_symlinked_archive_dir_is_refused(self) -> None:
        self.put_live(b"old")
        link = self.path("vault-link")
        self.symlink_or_skip(self.vault, link)
        with self.assertRaises(UnsafeFileError):
            archive_and_replace(self.live, b"new", self.ledger, 0, {"k": "v"}, archive_dir=link)
        self.assertEqual(self.read(self.live), b"old")

    def test_missing_live_file(self) -> None:
        with self.assertRaises(FileNotFoundError):
            archive_and_replace(self.live, b"new", self.ledger, 0, {"k": "v"}, archive_dir=self.vault)
        self.assertEqual(os.listdir(self.vault), [])

    def test_identical_bytes_are_refused(self) -> None:
        self.put_live(b"same")
        with self.assertRaisesRegex(ArchiveError, "identical"):
            archive_and_replace(self.live, b"same", self.ledger, 0, {"k": "v"}, archive_dir=self.vault)
        self.assertEqual(os.listdir(self.vault), [])

    def test_validator_rejection_touches_nothing(self) -> None:
        self.put_live(serialize_cartridge(make_cartridge()))
        before = self.snapshot()
        with self.assertRaises(BarzakhError):
            archive_and_replace(self.live, b'{"ren": {}}', self.ledger, 0, ISNAD, archive_dir=self.vault,
                                validate_new=parse_cartridge_bytes)
        self.assertEqual(self.snapshot(), before)
        self.assertFalse(os.path.exists(self.ledger))

    def test_input_type_traps(self) -> None:
        self.put_live(b"old")
        for kwargs in ({"new_bytes": "text, not bytes"}, {"long_count": True}, {"long_count": -1},
                       {"isnad_or_meta": {}}, {"isnad_or_meta": {"x": float("nan")}},
                       {"transition_event": "archive_created"}):
            args = {"new_bytes": b"new", "long_count": 0, "isnad_or_meta": {"k": "v"},
                    "transition_event": "cartridge_evolved"}
            args.update(kwargs)
            with self.subTest(kwargs=kwargs), self.assertRaises(ArchiveError):
                archive_and_replace(self.live, args["new_bytes"], self.ledger, args["long_count"],
                                    args["isnad_or_meta"], archive_dir=self.vault,
                                    transition_event=args["transition_event"])
        self.assertEqual(self.read(self.live), b"old")
        self.assertEqual(os.listdir(self.vault), [])

    def test_broken_ledger_blocks_everything(self) -> None:
        self.put_live(b"old")
        append_event(self.ledger, "honest_null", {}, long_count=0)
        with open(self.ledger, "ab") as fh:
            fh.write(b'{"torn":')
        before = self.snapshot()
        with self.assertRaises(LedgerError):
            archive_and_replace(self.live, b"new", self.ledger, 0, {"k": "v"}, archive_dir=self.vault)
        self.assertEqual(self.snapshot(), before)

    def test_long_count_regression_is_refused_and_recorded(self) -> None:
        self.put_live(b"old")
        append_event(self.ledger, "honest_null", {}, long_count=5)
        with self.assertRaisesRegex(ArchiveError, "regresses"):
            archive_and_replace(self.live, b"new", self.ledger, 4, {"k": "v"}, archive_dir=self.vault)
        self.assertEqual(self.read(self.live), b"old")
        rows = self.rows()
        self.assertEqual([r["event_type"] for r in rows], ["honest_null", "verification_failed"])
        self.assertEqual(rows[1]["long_count"], 5)

    def test_live_changed_after_archiving_is_not_replaced(self) -> None:
        self.put_live(b"old")
        real_read = pa.read_regular_bytes
        calls = {"live": 0}

        def racing_read(p, *, max_bytes):
            if os.fspath(p) == self.live:
                calls["live"] += 1
                if calls["live"] == 2:                           # the pre-replace re-check
                    with open(self.live, "wb") as fh:
                        fh.write(b"concurrent edit")
            return real_read(p, max_bytes=max_bytes)

        with mock.patch.object(pa, "read_regular_bytes", side_effect=racing_read):
            with self.assertRaisesRegex(ArchiveError, "changed after it was archived"):
                archive_and_replace(self.live, b"new", self.ledger, 0, {"k": "v"}, archive_dir=self.vault)
        self.assertEqual(self.read(self.live), b"concurrent edit")   # never clobbered
        archived = os.listdir(self.vault)
        self.assertEqual(len(archived), 1)
        self.assertEqual(self.read(os.path.join(self.vault, archived[0])), b"old")
        self.assertEqual([r["event_type"] for r in self.rows()], ["archive_created", "verification_failed"])
        self.assertEqual(sorted(os.listdir(self.dir)), ["golf.saturn.json", "ledger.jsonl", "vault"])

    def test_archive_verification_failure_keeps_live_and_is_recorded(self) -> None:
        self.put_live(b"old")
        real_read = pa.read_regular_bytes

        def corrupt_archive_read(p, *, max_bytes):
            if os.path.dirname(os.fspath(p)) == self.vault:
                return b"bit rot"
            return real_read(p, max_bytes=max_bytes)

        with mock.patch.object(pa, "read_regular_bytes", side_effect=corrupt_archive_read):
            with self.assertRaisesRegex(ArchiveError, "does not hold the prior bytes"):
                archive_and_replace(self.live, b"new", self.ledger, 0, {"k": "v"}, archive_dir=self.vault)
        self.assertEqual(self.read(self.live), b"old")
        self.assertEqual([r["event_type"] for r in self.rows()], ["verification_failed"])


class CreateLive(PlutoCase):
    def test_create_refuses_an_existing_live_file(self) -> None:
        self.put_live(b"existing")
        with self.assertRaisesRegex(ArchiveError, "already exists"):
            create_live(self.live, b"new", self.ledger, 0, {"k": "v"})
        self.assertEqual(self.read(self.live), b"existing")
        self.assertEqual([r["event_type"] for r in self.rows()], ["verification_failed"])

    def test_create_refuses_a_dangling_symlink(self) -> None:
        self.symlink_or_skip(self.path("nowhere"), self.live)
        with self.assertRaisesRegex(ArchiveError, "already exists"):
            create_live(self.live, b"new", self.ledger, 0, {"k": "v"})
        self.assertFalse(os.path.exists(self.path("nowhere")))

    def test_create_then_replace_round_trip(self) -> None:
        row = create_live(self.live, b"v0", self.ledger, 0, {"k": "v"})
        self.assertEqual(row["payload"]["new_sha256"], sha(b"v0"))
        receipt = archive_and_replace(self.live, b"v1", self.ledger, 0, {"k": "v"}, archive_dir=self.vault)
        self.assertEqual(self.read(receipt.archive_path), b"v0")
        self.assertEqual(verify_chain(self.ledger).seq, 3)
        self.assertEqual(sorted(os.listdir(self.dir)), ["golf.saturn.json", "ledger.jsonl", "vault"])


if __name__ == "__main__":
    unittest.main()
