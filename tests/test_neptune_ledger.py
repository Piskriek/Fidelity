"""Neptune hash-chained ledger tests."""
from __future__ import annotations

import errno
import json
import os
import threading
import unittest
from unittest import mock

from neptune import ledger as nl
from neptune.ledger import (
    GENESIS, ChainAnchor, LedgerError, LedgerLockTimeout, append_event, compute_event_hash, encode_row,
    open_ledger, verify_chain, verify_chain_bytes,
)
from schemas import primitives
from schemas.primitives import UnsafeFileError, canonical_json_bytes
from tests.janus_support import TempDirCase

T = "2026-11-29T16:55:22Z"


class LedgerCase(TempDirCase):
    def setUp(self) -> None:
        super().setUp()
        self.ledger = self.path("ledger.jsonl")

    def seed(self, n: int = 3) -> list[dict]:
        rows = []
        for i in range(n):
            rows.append(append_event(self.ledger, "honest_null", {"i": i, "note": "ünïcode ok"},
                                     long_count=i // 2, timestamp_utc=T))
        return rows

    def raw(self) -> bytes:
        with open(self.ledger, "rb") as fh:
            return fh.read()

    def put(self, data: bytes) -> None:
        with open(self.ledger, "wb") as fh:
            fh.write(data)

    def lines(self) -> list[bytes]:
        return self.raw().split(b"\n")[:-1]


class Nominal(LedgerCase):
    def test_empty_and_missing_ledger(self) -> None:
        head = verify_chain(self.ledger)
        self.assertEqual((head.seq, head.event_hash, head.long_count), (0, GENESIS, 0))
        self.assertFalse(os.path.exists(self.ledger))            # verifying never creates a ledger

    def test_append_and_verify_round_trip(self) -> None:
        rows = self.seed(3)
        self.assertEqual([r["seq"] for r in rows], [1, 2, 3])
        self.assertEqual(rows[0]["prev_hash"], GENESIS)
        self.assertEqual(rows[1]["prev_hash"], rows[0]["event_hash"])
        self.assertEqual(rows[2]["prev_hash"], rows[1]["event_hash"])
        for row in rows:
            self.assertEqual(row["event_hash"], compute_event_hash(row))
        head = verify_chain(self.ledger)
        self.assertEqual((head.seq, head.event_hash, head.long_count), (3, rows[2]["event_hash"], 1))
        data = self.raw()
        self.assertNotIn(b"\r", data)
        self.assertTrue(data.endswith(b"\n"))
        self.assertEqual(data, b"".join(encode_row(r) for r in rows))  # canonical bytes, LF only

    def test_row_shape_and_canonical_hash(self) -> None:
        row = self.seed(1)[0]
        self.assertEqual(set(row), {"seq", "long_count", "timestamp_utc", "event_type", "payload", "prev_hash",
                                    "event_hash"})
        body = {k: v for k, v in row.items() if k != "event_hash"}
        import hashlib
        self.assertEqual(row["event_hash"], hashlib.sha256(json.dumps(
            body, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
        ).encode("utf-8")).hexdigest())

    def test_default_timestamp_is_utc(self) -> None:
        row = append_event(self.ledger, "cartridge_created", {}, long_count=0)
        self.assertTrue(row["timestamp_utc"].endswith("Z"))

    def test_writer_session_appends_several_rows_atomically(self) -> None:
        with open_ledger(self.ledger) as writer:
            a = writer.append("archive_created", {"x": 1}, long_count=4, timestamp_utc=T)
            b = writer.append("cartridge_evolved", {"pair": a["event_hash"]}, long_count=4, timestamp_utc=T)
            self.assertEqual(writer.head.seq, 2)
        self.assertEqual(b["prev_hash"], a["event_hash"])
        self.assertEqual(verify_chain(self.ledger).seq, 2)
        with self.assertRaisesRegex(LedgerError, "closed"):
            writer.append("honest_null", {}, long_count=4)


class AppendRefusals(LedgerCase):
    def test_bad_event_payload_and_long_count(self) -> None:
        self.seed(3)                                             # head long_count is 1
        before = self.raw()
        cases = [
            ("not_an_event", {}, 1, T),
            ("honest_null", ["not", "an", "object"], 1, T),
            ("honest_null", {"x": float("nan")}, 1, T),
            ("honest_null", {"x": float("inf")}, 1, T),
            ("honest_null", {1: "int key"}, 1, T),
            ("honest_null", {"x": (1, 2)}, 1, T),
            ("honest_null", {}, 0, T),                           # long_count regression
            ("honest_null", {}, True, T),                        # bool as int
            ("honest_null", {}, -1, T),
            ("honest_null", {}, 1, "2026-11-29T18:55:22+02:00"),
        ]
        for event_type, payload, long_count, stamp in cases:
            with self.subTest(event_type=event_type, payload=payload, long_count=long_count, stamp=stamp):
                with self.assertRaises(LedgerError):
                    append_event(self.ledger, event_type, payload, long_count=long_count, timestamp_utc=stamp)
        self.assertEqual(self.raw(), before)                     # nothing was written by a refused append

    def test_never_appends_to_a_broken_chain(self) -> None:
        self.seed(2)
        torn = self.raw()[:-5]
        self.put(torn)
        with self.assertRaisesRegex(LedgerError, "does not end with LF"):
            append_event(self.ledger, "honest_null", {}, long_count=5)
        self.assertEqual(self.raw(), torn)

    def test_huge_long_count_is_refused_before_touching_disk(self) -> None:          # L1
        for bad in (10**5000, (1 << 63)):
            with self.subTest(bits=bad.bit_length()), self.assertRaisesRegex(LedgerError, "above the maximum"):
                append_event(self.ledger, "honest_null", {}, long_count=bad)
        self.assertFalse(os.path.exists(self.ledger))            # refused before the ledger was even created
        self.seed(1)
        before = self.raw()
        with open_ledger(self.ledger) as writer, self.assertRaisesRegex(LedgerError, "above the maximum"):
            writer.append("honest_null", {}, long_count=10**5000)
        self.assertEqual(self.raw(), before)
        row = append_event(self.ledger, "honest_null", {}, long_count=(1 << 63) - 1)  # the bound is inclusive
        self.assertEqual(verify_chain(self.ledger).long_count, row["long_count"])

    def test_deeply_nested_payload_raises_ledger_error(self) -> None:                 # L4
        payload: dict = {}
        for _ in range(primitives.MAX_JSON_DEPTH):               # passes the payload check, one level too deep
            payload = {"a": payload}                              # once it is nested inside the row
        primitives.ensure_json_value(payload, "payload")
        self.seed(1)
        before = self.raw()
        with open_ledger(self.ledger) as writer:
            with self.assertRaises(LedgerError) as ctx:
                writer.append("honest_null", payload, long_count=0)
            self.assertIn("deeper than", str(ctx.exception))
            writer.append("honest_null", {"after": "refusal"}, long_count=0)   # a refusal does not poison
        self.assertEqual(self.raw()[:len(before)], before)
        self.assertEqual(verify_chain(self.ledger).seq, 2)

    def test_symlinked_ledger_is_refused(self) -> None:
        self.seed(1)
        link = self.path("link.jsonl")
        self.symlink_or_skip(self.ledger, link)
        with self.assertRaises(UnsafeFileError):
            append_event(link, "honest_null", {}, long_count=0)
        with self.assertRaises(UnsafeFileError):
            verify_chain(link)

    def test_symlink_appearing_between_lstat_and_create_is_refused(self) -> None:
        target = self.write("elsewhere.jsonl", b"")
        self.symlink_or_skip(target, self.ledger)
        real_lstat = os.lstat
        calls = {"n": 0}

        def absent_first(p, *args, **kwargs):          # the pre-open lstat sees "no file yet"
            calls["n"] += 1
            if calls["n"] == 1:
                raise FileNotFoundError(p)
            return real_lstat(p, *args, **kwargs)

        with mock.patch.object(primitives.os, "lstat", side_effect=absent_first):
            # Windows follows the link in os.open, so the post-open lstat must catch it; POSIX O_NOFOLLOW fails
            # the open itself. Either way nothing may be appended through the link.
            with self.assertRaises(OSError):
                append_event(self.ledger, "honest_null", {}, long_count=0)
        with open(target, "rb") as fh:
            self.assertEqual(fh.read(), b"")

    def test_lock_excludes_a_second_writer(self) -> None:
        self.seed(1)
        with open_ledger(self.ledger):
            with self.assertRaises(LedgerLockTimeout):
                append_event(self.ledger, "honest_null", {}, long_count=0, lock_timeout=0.2)
        append_event(self.ledger, "honest_null", {}, long_count=0, lock_timeout=0.2)
        self.assertEqual(verify_chain(self.ledger).seq, 2)

    def test_concurrent_writers_never_fork_the_chain(self) -> None:
        errors: list[BaseException] = []

        def worker(k: int) -> None:
            try:
                for i in range(10):
                    append_event(self.ledger, "honest_null", {"worker": k, "i": i}, long_count=0,
                                 lock_timeout=30.0)
            except BaseException as e:                           # surfaced by the assertion below
                errors.append(e)

        threads = [threading.Thread(target=worker, args=(k,)) for k in range(4)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(errors, [])
        self.assertEqual(verify_chain(self.ledger).seq, 40)


class WriterPoisoning(LedgerCase):                                                      # M1
    def assert_released(self, fd: int) -> None:
        with self.assertRaises(OSError) as ctx:                  # the OS fd was closed by open_ledger
            os.fstat(fd)
        self.assertEqual(ctx.exception.errno, errno.EBADF)
        try:                                                     # the lock can be taken again at once
            verify_chain(self.ledger, lock_timeout=1)
        except LedgerLockTimeout:
            self.fail("the ledger lock was not released")
        except LedgerError:
            pass                                                 # a torn tail is expected after a partial write

    def test_partial_write_poisons_the_writer(self) -> None:
        self.seed(2)
        before = self.raw()
        real_write_all = nl.write_all

        def half_then_enospc(fd: int, data: bytes) -> None:
            real_write_all(fd, data[: len(data) // 2])
            raise OSError(errno.ENOSPC, "No space left on device (simulated)")

        with open_ledger(self.ledger) as writer:
            fd = writer._fd
            head = writer.head
            with mock.patch.object(nl, "write_all", side_effect=half_then_enospc):
                with self.assertRaises(OSError):
                    writer.append("honest_null", {"try": 1}, long_count=1, timestamp_utc=T)
            torn = self.raw()
            self.assertGreater(len(torn), len(before))
            self.assertEqual(writer.head, head)                  # the head was never advanced
            with self.assertRaisesRegex(LedgerError, "poisoned"):
                writer.append("honest_null", {"try": 2}, long_count=1, timestamp_utc=T)
            self.assertEqual(self.raw(), torn)                   # the retry wrote nothing
        self.assert_released(fd)
        with self.assertRaisesRegex(LedgerError, "does not end with LF"):   # the torn tail is diagnosable
            verify_chain(self.ledger)

    def test_fsync_failure_poisons_the_writer(self) -> None:
        self.seed(2)
        before = self.raw()
        with open_ledger(self.ledger) as writer:
            fd = writer._fd
            with mock.patch.object(nl.os, "fsync", side_effect=OSError(errno.EIO, "I/O error (simulated)")):
                with self.assertRaises(OSError):
                    writer.append("honest_null", {"try": 1}, long_count=1, timestamp_utc=T)
            after_failure = self.raw()
            self.assertEqual(after_failure.count(b"\n"), before.count(b"\n") + 1)   # unsynced row may be there
            with self.assertRaisesRegex(LedgerError, "poisoned"):
                writer.append("honest_null", {"try": 2}, long_count=1, timestamp_utc=T)
            self.assertEqual(self.raw(), after_failure)          # no second row
        self.assert_released(fd)
        self.assertEqual(verify_chain(self.ledger).seq, 3)
        append_event(self.ledger, "honest_null", {"fresh": "writer"}, long_count=1)  # a re-open works again
        self.assertEqual(verify_chain(self.ledger).seq, 4)

    def test_interrupt_during_write_poisons_the_writer(self) -> None:
        self.seed(1)
        with open_ledger(self.ledger) as writer:
            fd = writer._fd
            with mock.patch.object(nl, "write_all", side_effect=KeyboardInterrupt):
                with self.assertRaises(KeyboardInterrupt):
                    writer.append("honest_null", {}, long_count=0)
            with self.assertRaisesRegex(LedgerError, "poisoned"):
                writer.append("honest_null", {}, long_count=0)
        self.assert_released(fd)


class TamperDetection(LedgerCase):
    def assert_broken(self, data: bytes, pattern: str) -> None:
        self.put(data)
        with self.assertRaisesRegex(LedgerError, pattern):
            verify_chain(self.ledger)
        with self.assertRaisesRegex(LedgerError, pattern):
            verify_chain_bytes(data)

    def test_payload_edit(self) -> None:
        self.seed(3)
        self.assert_broken(self.raw().replace(b'"i":1', b'"i":7'), "event_hash does not match")

    def test_edit_with_recomputed_hash_breaks_the_next_link(self) -> None:
        self.seed(3)
        lines = self.lines()
        row = json.loads(lines[1])
        row["payload"]["i"] = 99
        row["event_hash"] = compute_event_hash(row)
        lines[1] = canonical_json_bytes(row)
        self.assert_broken(b"\n".join(lines) + b"\n", "line 3: prev_hash")

    def test_crlf(self) -> None:
        self.seed(2)
        self.assert_broken(self.raw().replace(b"\n", b"\r\n"), "CR byte")
        self.seed_fresh_and_break_one_line()

    def seed_fresh_and_break_one_line(self) -> None:
        os.remove(self.ledger)
        self.seed(3)
        lines = self.lines()
        lines[0] = lines[0] + b"\r"
        self.assert_broken(b"\n".join(lines) + b"\n", "line 1: CR byte")

    def test_torn_final_line(self) -> None:
        self.seed(3)
        data = self.raw()
        self.assert_broken(data[:-1], "does not end with LF")    # only the final LF lost
        self.assert_broken(data[:-20], "does not end with LF")   # half a JSON object

    def test_torn_line_followed_by_more_rows(self) -> None:
        self.seed(3)
        lines = self.lines()
        lines[1] = lines[1][:30]
        self.assert_broken(b"\n".join(lines) + b"\n", "line 2")

    def test_blank_line(self) -> None:
        self.seed(2)
        lines = self.lines()
        self.assert_broken(lines[0] + b"\n\n" + lines[1] + b"\n", "blank line")

    def test_sequence_gap_and_reorder(self) -> None:
        self.seed(3)
        lines = self.lines()
        self.assert_broken(lines[0] + b"\n" + lines[2] + b"\n", "seq 3 where 2")
        self.assert_broken(lines[1] + b"\n" + lines[0] + b"\n" + lines[2] + b"\n", "seq 2 where 1")

    def test_long_count_regression_even_with_valid_hashes(self) -> None:
        rows = []
        prev = GENESIS
        for seq, long_count in ((1, 3), (2, 2)):
            body = {"seq": seq, "long_count": long_count, "timestamp_utc": T, "event_type": "honest_null",
                    "payload": {}, "prev_hash": prev}
            body["event_hash"] = compute_event_hash(body)
            prev = body["event_hash"]
            rows.append(encode_row(body))
        self.assert_broken(b"".join(rows), "long_count 2 regresses below 3")

    def test_reformatted_but_semantically_identical_line(self) -> None:
        self.seed(1)
        row = json.loads(self.lines()[0])
        pretty = json.dumps(row, sort_keys=True, ensure_ascii=False).encode("utf-8") + b"\n"
        self.assert_broken(pretty, "canonical")

    def test_shape_and_type_traps(self) -> None:
        self.seed(1)
        base = json.loads(self.lines()[0])
        for mutate, pattern in (
            (lambda r: r.update(extra=1), "unknown keys"),
            (lambda r: r.pop("payload"), "missing keys"),
            (lambda r: r.update(seq=True), "bool"),
            (lambda r: r.update(long_count=False), "bool"),
            (lambda r: r.update(event_type="rewrite_history"), "event_type"),
            (lambda r: r.update(payload=[1]), "payload"),
            (lambda r: r.update(prev_hash="0" * 64), "prev_hash"),
            (lambda r: r.update(event_hash="E" * 64), "event_hash"),
            (lambda r: r.update(timestamp_utc="yesterday"), "timestamp"),
        ):
            row = json.loads(json.dumps(base))
            mutate(row)
            with self.subTest(pattern=pattern):
                self.assert_broken(json.dumps(row, sort_keys=True, separators=(",", ":"),
                                              ensure_ascii=False).encode("utf-8") + b"\n", pattern)

    def test_nan_duplicate_keys_and_non_utf8(self) -> None:
        self.seed(1)
        line = self.lines()[0]
        self.assert_broken(line.replace(b'"payload":{', b'"payload":{"x":NaN,') + b"\n", "non-finite")
        self.assert_broken(line.replace(b'"seq":1', b'"seq":1,"seq":1') + b"\n", "duplicate")
        self.assert_broken(line.replace(b"\xc3\xbc", b"\xff") + b"\n", "unreadable")

    def test_whole_row_truncation_needs_an_anchor(self) -> None:
        rows = self.seed(3)
        anchor = ChainAnchor(seq=3, event_hash=rows[2]["event_hash"])
        self.assertEqual(verify_chain(self.ledger, anchor=anchor).seq, 3)
        lines = self.lines()
        self.put(b"\n".join(lines[:2]) + b"\n")
        self.assertEqual(verify_chain(self.ledger).seq, 2)       # internally valid: honest limitation
        with self.assertRaisesRegex(LedgerError, "anchor"):
            verify_chain(self.ledger, anchor=anchor)
        os.remove(self.ledger)
        with self.assertRaisesRegex(LedgerError, "anchor"):
            verify_chain(self.ledger, anchor=anchor)
        with self.assertRaisesRegex(LedgerError, "anchor"):
            append_event(self.ledger, "honest_null", {}, long_count=0, anchor=anchor)

    def test_size_cap(self) -> None:
        self.seed(1)
        original = nl.MAX_LEDGER_BYTES
        try:
            nl.MAX_LEDGER_BYTES = 10
            with self.assertRaisesRegex(LedgerError, "cap"):
                verify_chain(self.ledger)
        finally:
            nl.MAX_LEDGER_BYTES = original


if __name__ == "__main__":
    unittest.main()
