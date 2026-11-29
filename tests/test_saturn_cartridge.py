"""Saturn cartridge + Barzakh validator tests."""
from __future__ import annotations

import copy
import hashlib
import json
import os
import unittest
from unittest import mock

from schemas import primitives
from schemas.primitives import UnsafeFileError, read_regular_bytes
from schemas.saturn_cartridge import (
    BarzakhError, append_commentary, compute_core_checksum, evolve_core, parse_cartridge_bytes,
    read_verified_cartridge, serialize_cartridge, validate_cartridge,
)
from tests.janus_support import INVARIANTS, ISNAD, TempDirCase, make_cartridge


def tampered(cartridge, mutate):
    out = copy.deepcopy(cartridge)
    mutate(out)
    return out


class ChecksumAndRoundTrip(TempDirCase):
    def test_checksum_is_sha256_of_canonical_invariants(self) -> None:
        canonical = json.dumps(INVARIANTS, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                               allow_nan=False).encode("utf-8")
        self.assertEqual(compute_core_checksum(INVARIANTS), hashlib.sha256(canonical).hexdigest())
        self.assertEqual(make_cartridge()["core_checksum"], hashlib.sha256(canonical).hexdigest())

    def test_checksum_is_order_sensitive_and_non_ascii_safe(self) -> None:
        self.assertNotEqual(compute_core_checksum(["a", "b"]), compute_core_checksum(["b", "a"]))
        expected = hashlib.sha256('["énergie ≥ 0"]'.encode("utf-8")).hexdigest()
        self.assertEqual(compute_core_checksum(["énergie ≥ 0"]), expected)

    def test_nominal_file_round_trip(self) -> None:
        cartridge = make_cartridge()
        data = serialize_cartridge(cartridge)
        self.assertTrue(data.endswith(b"\n") and b"\r" not in data)
        path = self.write("golf.saturn.json", data)
        verified = read_verified_cartridge(path)
        self.assertEqual(verified.cartridge, cartridge)
        self.assertEqual(verified.file_sha256, hashlib.sha256(data).hexdigest())
        self.assertEqual(verified.size, len(data))
        self.assertEqual(serialize_cartridge(verified.cartridge), data)     # deterministic serialization

    def test_core_checksum_tamper_is_rejected(self) -> None:
        cartridge = make_cartridge()
        with self.assertRaisesRegex(BarzakhError, "core_checksum mismatch"):
            validate_cartridge(tampered(cartridge, lambda c: c.update(core_checksum="f" * 64)))
        with self.assertRaisesRegex(BarzakhError, "core_checksum mismatch"):
            validate_cartridge(tampered(cartridge, lambda c: c["core_invariants"].append("a new silent rule")))
        with self.assertRaisesRegex(BarzakhError, "core_checksum mismatch"):
            validate_cartridge(tampered(cartridge, lambda c: c["core_invariants"].reverse()))

    def test_checksum_tamper_in_file_is_rejected(self) -> None:
        data = serialize_cartridge(make_cartridge()).replace(b"counter_value >= 0", b"counter_value >= 1")
        with self.assertRaisesRegex(BarzakhError, "core_checksum mismatch"):
            read_verified_cartridge(self.write("bad.saturn.json", data))

    def test_malformed_checksum_is_rejected(self) -> None:
        cartridge = make_cartridge()
        for bad in ("F" * 64, "f" * 63, "", 7):
            with self.subTest(bad=bad), self.assertRaises(BarzakhError):
                validate_cartridge(tampered(cartridge, lambda c, b=bad: c.update(core_checksum=b)))


class Helpers(unittest.TestCase):
    def test_append_commentary_keeps_core_checksum_and_does_not_mutate(self) -> None:
        cartridge = make_cartridge()
        snapshot = copy.deepcopy(cartridge)
        entry = {"long_count": 0, "type": "audit", "note": "council pass 1: 0 High / 0 Medium"}
        result = append_commentary(cartridge, entry)
        self.assertEqual(result["core_checksum"], cartridge["core_checksum"])
        self.assertEqual(result["core_invariants"], cartridge["core_invariants"])
        self.assertEqual(result["commentary_log"], [entry])
        self.assertEqual(cartridge, snapshot)                        # input untouched
        entry["note"] = "mutated after the call"
        self.assertEqual(result["commentary_log"][0]["note"], "council pass 1: 0 High / 0 Medium")

    def test_append_commentary_enforces_order_and_epoch(self) -> None:
        cartridge = append_commentary(make_cartridge(), {"long_count": 0, "type": "audit", "note": "first"})
        evolved = evolve_core(cartridge, ["a single prime rule"], ISNAD)
        later = append_commentary(evolved, {"long_count": 1, "type": "kintsugi_regression", "note": "seam"})
        with self.assertRaisesRegex(BarzakhError, "regresses"):
            append_commentary(later, {"long_count": 0, "type": "audit", "note": "back-dated"})
        with self.assertRaisesRegex(BarzakhError, "future epoch"):
            append_commentary(later, {"long_count": 2, "type": "audit", "note": "from the future"})
        for bad in ({"long_count": 1, "type": "gossip", "note": "x"},
                    {"long_count": 1, "type": ["audit"], "note": "x"},
                    {"long_count": 1, "type": "audit", "note": "   "},
                    {"long_count": 1, "type": "audit", "note": "x", "extra": 1},
                    {"long_count": 1, "type": "audit"}):
            with self.subTest(entry=bad), self.assertRaises(BarzakhError):
                append_commentary(later, bad)

    def test_evolve_core_increments_long_count_and_rechecksums(self) -> None:
        cartridge = append_commentary(make_cartridge(), {"long_count": 0, "type": "empirical_override",
                                                         "note": "measured beats modeled"})
        snapshot = copy.deepcopy(cartridge)
        new_isnad = dict(ISNAD, timestamp_utc="2026-11-30T09:00:00.123456Z", test_run_id="run-2")
        evolved = evolve_core(cartridge, ["counter_value >= 0", "counter_value <= 100"], new_isnad)
        self.assertEqual(evolved["ren"]["long_count"], 1)
        self.assertEqual(evolved["core_checksum"], compute_core_checksum(["counter_value >= 0",
                                                                          "counter_value <= 100"]))
        self.assertNotEqual(evolved["core_checksum"], cartridge["core_checksum"])
        self.assertEqual(evolved["commentary_log"], cartridge["commentary_log"])
        self.assertEqual(evolved["isnad"], new_isnad)
        self.assertEqual(cartridge, snapshot)
        validate_cartridge(evolved)
        twice = evolve_core(evolved, ["counter_value >= 0"], new_isnad)
        self.assertEqual(twice["ren"]["long_count"], 2)

    def test_evolve_core_validates_new_core_and_isnad(self) -> None:
        cartridge = make_cartridge()
        with self.assertRaises(BarzakhError):
            evolve_core(cartridge, [], ISNAD)
        with self.assertRaises(BarzakhError):
            evolve_core(cartridge, ["dup", "dup"], ISNAD)
        with self.assertRaises(BarzakhError):
            evolve_core(cartridge, ["ok"], dict(ISNAD, verified_by=""))

    def test_helpers_reject_an_invalid_input_cartridge(self) -> None:
        broken = tampered(make_cartridge(), lambda c: c.update(core_checksum="a" * 64))
        with self.assertRaises(BarzakhError):
            append_commentary(broken, {"long_count": 0, "type": "audit", "note": "x"})
        with self.assertRaises(BarzakhError):
            evolve_core(broken, ["x"], ISNAD)


class BarzakhTypeTraps(unittest.TestCase):
    def setUp(self) -> None:
        self.cartridge = make_cartridge()

    def rejects(self, mutate, pattern: str = "") -> None:
        with self.assertRaisesRegex(BarzakhError, pattern):
            validate_cartridge(tampered(self.cartridge, mutate))

    def test_bool_is_not_an_int(self) -> None:
        self.rejects(lambda c: c["state_vector"].update(flags_8bit=True), "bool")
        self.rejects(lambda c: c["state_vector"].update(flags_8bit=False), "bool")
        self.rejects(lambda c: c["ren"].update(long_count=True), "bool")
        self.rejects(lambda c: c["commentary_log"].append({"long_count": False, "type": "audit", "note": "x"}),
                     "bool")

    def test_flags_8bit_range(self) -> None:
        for good in (0, 255):
            validate_cartridge(tampered(self.cartridge, lambda c, g=good: c["state_vector"].update(flags_8bit=g)))
        for bad in (-1, 256, 5.0, "5", None):
            with self.subTest(bad=bad):
                self.rejects(lambda c, b=bad: c["state_vector"].update(flags_8bit=b))

    def test_long_count_floor_and_type(self) -> None:
        for bad in (-1, 1.0, "0", None):
            with self.subTest(bad=bad):
                self.rejects(lambda c, b=bad: c["ren"].update(long_count=b))

    def test_long_count_ceiling(self) -> None:                                         # L1
        top = (1 << 63) - 1
        validate_cartridge(tampered(self.cartridge, lambda c: c["ren"].update(long_count=top)))
        for bad in (top + 1, 10**5000):
            with self.subTest(bits=bad.bit_length()):
                self.rejects(lambda c, b=bad: c["ren"].update(long_count=b), "above the maximum")
                self.rejects(lambda c, b=bad: (c["ren"].update(long_count=b), c["commentary_log"].append(
                    {"long_count": b, "type": "audit", "note": "x"})), "above the maximum")
        at_top = tampered(self.cartridge, lambda c: c["ren"].update(long_count=top))
        with self.assertRaisesRegex(BarzakhError, "above the maximum"):
            evolve_core(at_top, ["x"], ISNAD)                    # cannot evolve past the 64-bit ceiling

    def test_nan_and_infinity_in_memory(self) -> None:
        for bad in (float("nan"), float("inf"), float("-inf")):
            with self.subTest(bad=bad):
                self.rejects(lambda c, b=bad: c["state_vector"].update(flags_8bit=b))
                self.rejects(lambda c, b=bad: c["ren"].update(long_count=b))

    def test_unknown_and_missing_keys_at_every_level(self) -> None:
        self.rejects(lambda c: c.update(extra=1), "unknown keys")
        self.rejects(lambda c: c.pop("pointers"), "missing keys")
        self.rejects(lambda c: c["ren"].update(alias="x"), "unknown keys")
        self.rejects(lambda c: c["isnad"].pop("verified_by"), "missing keys")
        self.rejects(lambda c: c["state_vector"].update(flags_16bit=0), "unknown keys")
        self.rejects(lambda c: c["pointers"][0].update(weight=1), "unknown keys")
        self.rejects(lambda c: c.update({1: "non-string key"}), "unknown keys")

    def test_ren_rules(self) -> None:
        self.rejects(lambda c: c["ren"].update(schema_version="1.1"), "schema_version")
        self.rejects(lambda c: c["ren"].update(schema_version=1.0), "schema_version")
        for key in ("cartridge_id", "domain"):
            for bad in ("", "   ", " padded", "padded ", 3):
                with self.subTest(key=key, bad=bad):
                    self.rejects(lambda c, k=key, b=bad: c["ren"].update({k: b}))

    def test_isnad_rules(self) -> None:
        for key in ("origin_model", "git_commit", "test_run_id", "verified_by"):
            self.rejects(lambda c, k=key: c["isnad"].update({k: ""}))
        for bad in ("2026-11-29T16:55:22", "2026-11-29T16:55:22+02:00", "2026-11-29 16:55:22Z",
                    "2026-02-30T00:00:00Z", "2026-13-01T00:00:00Z", "2026-11-29T16:55:22Z\n",
                    "２０２６-11-29T16:55:22Z", "2026-11-29", 0):
            with self.subTest(bad=bad):
                self.rejects(lambda c, b=bad: c["isnad"].update(timestamp_utc=b), "timestamp")
        for good in ("2026-11-29T16:55:22Z", "2026-11-29T16:55:22.403989Z", "2026-11-29T16:55:22+00:00"):
            validate_cartridge(tampered(self.cartridge, lambda c, g=good: c["isnad"].update(timestamp_utc=g)))

    def test_core_invariant_rules(self) -> None:
        self.rejects(lambda c: c.update(core_invariants=[]), "at least one")
        self.rejects(lambda c: c.update(core_invariants="one rule"), "list")
        self.rejects(lambda c: c.update(core_invariants=("tuple",)), "not a JSON value")
        for bad in ([""], ["  \t"], ["a", "a"], [" a"], [1], ["a\ud800"]):
            with self.subTest(bad=bad), self.assertRaises(BarzakhError):
                compute_core_checksum(bad)

    def test_state_vector_unknown_slots(self) -> None:
        validate_cartridge(tampered(self.cartridge, lambda c: c["state_vector"].update(unknown_slots=[])))
        for bad in ([""], [None], "slot", [" slot"]):
            with self.subTest(bad=bad):
                self.rejects(lambda c, b=bad: c["state_vector"].update(unknown_slots=b))

    def test_pointer_rules(self) -> None:
        validate_cartridge(tampered(self.cartridge, lambda c: c.update(pointers=[])))
        self.rejects(lambda c: c["pointers"][0].update(sha256="A" * 64), "sha256")
        self.rejects(lambda c: c["pointers"][0].update(sha256="a" * 65), "sha256")
        self.rejects(lambda c: c["pointers"][0].update(relation=""))
        self.rejects(lambda c: c.update(pointers={"target_cartridge": "x"}), "list")

    def test_not_an_object(self) -> None:
        for bad in (None, [], "cartridge", 1):
            with self.subTest(bad=bad), self.assertRaises(BarzakhError):
                validate_cartridge(bad)


class StrictJsonParsing(TempDirCase):
    def text(self) -> str:
        return serialize_cartridge(make_cartridge()).decode("utf-8")

    def test_nan_and_infinity_literals_are_rejected(self) -> None:
        for literal in ("NaN", "Infinity", "-Infinity", "1e400"):
            with self.subTest(literal=literal):
                data = self.text().replace('"flags_8bit": 5', f'"flags_8bit": {literal}').encode("utf-8")
                self.assertIn(literal.encode(), data)
                with self.assertRaises(BarzakhError):
                    parse_cartridge_bytes(data)

    def test_duplicate_keys_are_rejected(self) -> None:
        data = self.text().replace('"flags_8bit": 5', '"flags_8bit": 5, "flags_8bit": 7').encode("utf-8")
        with self.assertRaisesRegex(BarzakhError, "duplicate"):
            parse_cartridge_bytes(data)

    def test_bom_and_bad_utf8_are_rejected(self) -> None:
        with self.assertRaises(BarzakhError):
            parse_cartridge_bytes(b"\xef\xbb\xbf" + self.text().encode("utf-8"))
        with self.assertRaises(BarzakhError):
            parse_cartridge_bytes(self.text().encode("utf-8").replace(b"golf", b"g\xffolf"))

    def test_truncated_file_is_rejected(self) -> None:
        data = self.text().encode("utf-8")
        with self.assertRaises(BarzakhError):
            read_verified_cartridge(self.write("torn.saturn.json", data[: len(data) // 2]))

    def test_crlf_file_is_still_the_same_cartridge_but_different_bytes(self) -> None:
        # JSON whitespace is insignificant, so CRLF does not break validation; the file hash records the change.
        lf = self.text().encode("utf-8")
        crlf = lf.replace(b"\n", b"\r\n")
        a = read_verified_cartridge(self.write("lf.saturn.json", lf))
        b = read_verified_cartridge(self.write("crlf.saturn.json", crlf))
        self.assertEqual(a.cartridge, b.cartridge)
        self.assertNotEqual(a.file_sha256, b.file_sha256)

    def test_size_cap(self) -> None:
        path = self.write("big.saturn.json", self.text().encode("utf-8"))
        with self.assertRaisesRegex(BarzakhError, "cap"):
            read_verified_cartridge(path, max_bytes=16)


class RegularFileGuard(TempDirCase):
    def test_symlink_to_valid_cartridge_is_rejected(self) -> None:
        target = self.write("real.saturn.json", serialize_cartridge(make_cartridge()))
        link = self.path("link.saturn.json")
        self.symlink_or_skip(target, link)
        self.assertEqual(read_verified_cartridge(target).cartridge["ren"]["domain"], "golf_manager_2026")
        with self.assertRaises(UnsafeFileError):
            read_verified_cartridge(link)

    def test_dangling_symlink_is_rejected(self) -> None:
        link = self.path("dangling.saturn.json")
        self.symlink_or_skip(self.path("missing.saturn.json"), link)
        with self.assertRaises(UnsafeFileError):
            read_verified_cartridge(link)

    def test_directory_and_missing_file(self) -> None:
        os.mkdir(self.path("adir.saturn.json"))
        with self.assertRaises(UnsafeFileError):
            read_verified_cartridge(self.path("adir.saturn.json"))
        with self.assertRaises(FileNotFoundError):
            read_verified_cartridge(self.path("absent.saturn.json"))

    @unittest.skipUnless(os.name == "nt", "Windows character device")
    def test_windows_nul_device_is_rejected(self) -> None:
        with self.assertRaises(UnsafeFileError):
            read_regular_bytes("NUL", max_bytes=1024)

    @unittest.skipUnless(hasattr(os, "mkfifo"), "POSIX FIFO")
    def test_fifo_is_rejected_without_blocking(self) -> None:
        fifo = self.path("pipe.saturn.json")
        os.mkfifo(fifo)
        with self.assertRaises(UnsafeFileError):
            read_verified_cartridge(fifo)

    def test_identity_swap_during_open_is_rejected(self) -> None:
        first = self.write("a.saturn.json", b"{}")
        other = self.write("b.saturn.json", b"{}")
        real_lstat = os.lstat
        calls = {"n": 0}

        def swapped_lstat(p, *args, **kwargs):
            calls["n"] += 1
            return real_lstat(other if calls["n"] == 1 else p, *args, **kwargs)

        with mock.patch.object(primitives.os, "lstat", side_effect=swapped_lstat):
            with self.assertRaises(UnsafeFileError):
                read_regular_bytes(first, max_bytes=1024)

    def test_raw_bytes_are_invariant_through_the_guard(self) -> None:
        # CRLF, a lone CR, Ctrl-Z (Windows text-mode EOF), NUL and non-UTF-8 must all survive byte-for-byte.
        raw = b"line1\r\nline2\rline3\n\x1a after ctrl-z \x00 \xff\xfe end"
        path = self.write("raw.bin", raw)
        got = read_regular_bytes(path, max_bytes=1024)
        self.assertEqual(got, raw)
        self.assertEqual(hashlib.sha256(got).hexdigest(), hashlib.sha256(raw).hexdigest())

    @unittest.skipUnless(os.name == "nt", "O_BINARY exists only on Windows")
    def test_o_binary_flag_is_passed_on_windows(self) -> None:
        path = self.write("flags.bin", b"x")
        seen: list[int] = []
        real_open = os.open

        def spy(p, flags, *args):
            seen.append(flags)
            return real_open(p, flags, *args)

        with mock.patch.object(primitives.os, "open", side_effect=spy):
            read_regular_bytes(path, max_bytes=16)
        self.assertTrue(seen and all(f & os.O_BINARY for f in seen))


if __name__ == "__main__":
    unittest.main()
