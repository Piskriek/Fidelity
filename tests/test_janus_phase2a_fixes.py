"""Janus Phase 2A surgical-fix regressions.

#1 NTFS junction / symlink escape from Mars staging and promotion (+ Mutation M10, the non-regular-file guard);
#2 optimistic compare-and-swap ``expected_prior_sha256`` in Pluto and its three callers (Probe P5 reproduction);
#3-#9 the surgical lows. Phase 1 test files are not touched; these tests only add coverage.
"""
from __future__ import annotations

import os
import stat
import subprocess
import unittest
from typing import Any
from unittest import mock

from bob import telemetry as bt
from bob.telemetry import run_jubilee
from earth import expand as ee
from earth.expand import (
    BaTask, BaUsage, EarthError, Field, FravashiCheck, Ka, MountRefused, Ren, Spectrum, StagedOutput, expand,
    record_kintsugi_regression,
)
from pluto import archive as pa
from pluto.archive import ArchiveError, archive_and_replace, create_live, verify_live
from schemas.primitives import sha256_hex
from schemas.saturn_cartridge import (
    append_commentary, evolve_core, parse_cartridge_bytes, read_verified_cartridge, serialize_cartridge,
)
from tests.janus2_support import GOLF_PY, JanusCase, isnad
from tests.janus_support import INVARIANTS, ISNAD, make_cartridge
from venus import reduce as vr
from venus.reduce import blank_js_comments_and_strings, extract_js, reduce_to_cartridge

WINDOWS = os.name == "nt"
TEST_FILE = ("import unittest\n\n\nclass T(unittest.TestCase):\n    def test_x(self) -> None:\n"
             "        self.assertTrue(True)\n")
SECRET = b"import unittest\n\n\nclass S(unittest.TestCase):\n    def test_secret(self) -> None:\n        pass\n"
WIDE = dict(max_tokens=100_000, context_window_tokens=100_000, max_output_tokens=1_000, max_cost=1.0, timeout_s=5.0)
CONCURRENT_NOTE = "probe-p5: concurrent commentary append"


def make_junction(link: str, target: str) -> None:
    """A real NTFS directory junction (no admin rights or Developer Mode needed)."""
    proc = subprocess.run(["cmd", "/c", "mklink", "/J", link, target], capture_output=True, text=True,
                          errors="replace", check=False)
    if proc.returncode != 0:
        raise OSError(f"mklink /J failed ({proc.returncode}): {proc.stdout.strip()} {proc.stderr.strip()}")


def write_text(path: str, text: str) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


def has_test(s: StagedOutput) -> bool:
    return any(os.path.basename(k).startswith("test_") for k in s.files)


def never(s: StagedOutput) -> tuple[bool, str]:
    return False, "kill criterion: no regression test for the score floor"


FIELD = Field(checks=(FravashiCheck("has_test_file", has_test),), kill_criteria=("any pre-registered check fails",))
FAILING = Field(checks=(FravashiCheck("score_floor", never),), kill_criteria=("score_floor regression test missing",))


def writer(name: str = "test_golf.py", text: str = TEST_FILE):
    def ba(task: BaTask) -> BaUsage:
        write_text(os.path.join(task.staging_dir, *name.split("/")), text)
        return BaUsage(1, 0.0)
    return ba


class EarthFixCase(JanusCase):
    def setUp(self) -> None:
        super().setUp()
        self.put("src/golf.py", GOLF_PY)
        self.cartridge = make_cartridge()
        create_live(self.cart, serialize_cartridge(self.cartridge), self.ledger, 0, ISNAD,
                    validate_new=parse_cartridge_bytes)
        self.ren = Ren("run-fix", "golf-manager-core")
        self.spectrum = Spectrum(self.dir, ("src/golf.py",), "score() regression tests")
        self.outside = self.path("outside")
        os.mkdir(self.outside)
        self.secret = os.path.join(self.outside, "test_secret.py")
        with open(self.secret, "wb") as fh:
            fh.write(SECRET)
        self.mars = self.path("mars")
        os.mkdir(self.mars)

    def run_expand(self, ba, *, fld: Field = FIELD, **kw: Any):
        return expand(self.ren, self.cart, Ka(**WIDE), ba, self.spectrum, "unit_tests", fld,
                      ledger_path=self.ledger, staging_parent=self.mars, **kw)

    def assert_outside_untouched(self) -> None:
        self.assertEqual(os.listdir(self.outside), ["test_secret.py"])
        self.assertEqual(self.read(self.secret), SECRET)
        self.assertEqual(os.listdir(self.mars), [])                               # Mars removed, link included
        self.assertNotIn(sha256_hex(SECRET), self.read(self.ledger).decode("utf-8"))   # never hashed into a row


# ============================================================================== #1 junction / link escape
class StagingEscape(EarthFixCase):
    def spy_field(self) -> tuple[Field, list[list[str]]]:
        seen: list[list[str]] = []

        def spy(s: StagedOutput) -> bool:
            seen.append(sorted(s.files))
            return True
        return Field(checks=(FravashiCheck("spy", spy),), kill_criteria=("k",)), seen

    @unittest.skipUnless(WINDOWS, "NTFS junctions exist only on Windows")
    def test_ntfs_junction_inside_staging_is_refused_and_never_followed(self) -> None:
        def ba(task: BaTask) -> BaUsage:
            write_text(os.path.join(task.staging_dir, "test_ok.py"), TEST_FILE)
            make_junction(os.path.join(task.staging_dir, "escape"), self.outside)
            return BaUsage(1, 0.0)
        fld, seen = self.spy_field()
        out = self.path("out")
        os.mkdir(out)
        reads: list[str] = []
        real_read = ee.read_regular_bytes

        def tracking_read(p: str, **kw: Any) -> bytes:
            reads.append(os.fspath(p))
            return real_read(p, **kw)
        with mock.patch.object(ee, "read_regular_bytes", side_effect=tracking_read):
            result = self.run_expand(ba, fld=fld, promote_dir=out)
        self.assertEqual((result.status, result.stage), ("HONEST_NULL", "gate"))
        self.assertEqual(result.failures, ("staging_unsafe: escape is a symlinked directory or junction (never "
                                           "followed)",))
        self.assertEqual(seen, [["test_ok.py"]])                                  # the gate never saw it
        self.assertFalse(any(r.endswith("test_secret.py") for r in reads), reads)  # never read
        self.assertEqual(dict(result.artifacts), {})
        self.assertEqual(os.listdir(out), [])                                     # never promoted
        self.assertEqual(self.rows()[-1]["payload"]["artifacts"], {})
        self.assert_outside_untouched()

    @unittest.skipUnless(WINDOWS, "NTFS junctions exist only on Windows")
    def test_staging_root_swapped_for_a_junction_is_refused(self) -> None:
        def ba(task: BaTask) -> BaUsage:
            os.rmdir(task.staging_dir)
            make_junction(task.staging_dir, self.outside)
            return BaUsage(1, 0.0)
        fld, seen = self.spy_field()
        out = self.path("out")
        os.mkdir(out)
        result = self.run_expand(ba, fld=fld, promote_dir=out)
        self.assertEqual((result.status, result.stage), ("HONEST_NULL", "gate"))
        self.assertEqual(result.failures[0], "staging_unsafe: the staging root was replaced by a symlink, junction "
                                             "or non-directory")
        self.assertEqual(seen, [[]])
        self.assertEqual(dict(result.artifacts), {})
        self.assertEqual(os.listdir(out), [])
        self.assert_outside_untouched()

    @unittest.skipUnless(WINDOWS, "NTFS junctions exist only on Windows")
    def test_promote_dir_junctions_are_refused(self) -> None:
        linked_root = self.path("out_link")
        make_junction(linked_root, self.outside)
        result = self.run_expand(writer("pkg/test_golf.py"), promote_dir=linked_root)
        self.assertEqual((result.status, result.stage), ("HONEST_NULL", "promotion"))
        self.assertIn("symlinks and junctions are refused", result.failures[0])
        out = self.path("out")
        os.mkdir(out)
        make_junction(os.path.join(out, "pkg"), self.outside)
        result = self.run_expand(writer("pkg/test_golf.py"), promote_dir=out)
        self.assertEqual((result.status, result.stage), ("HONEST_NULL", "promotion"))
        self.assertIn("is a symlink or junction inside promote_dir", result.failures[0])
        self.assert_outside_untouched()

    def test_symlinked_staged_file_is_refused_by_the_regular_file_guard(self) -> None:
        def ba(task: BaTask) -> BaUsage:
            write_text(os.path.join(task.staging_dir, "test_ok.py"), TEST_FILE)
            self.symlink_or_skip(self.secret, os.path.join(task.staging_dir, "test_link.py"))
            return BaUsage(1, 0.0)
        out = self.path("out")
        os.mkdir(out)
        result = self.run_expand(ba, promote_dir=out)
        self.assertEqual((result.status, result.stage), ("HONEST_NULL", "gate"))
        self.assertEqual(result.failures, ("staging_unsafe: test_link.py is not a regular file",))
        self.assertEqual(os.listdir(out), [])
        self.assert_outside_untouched()


class StagedFileGuard(JanusCase):
    def test_non_regular_entry_is_refused_before_any_read(self) -> None:         # kills Mutation M10
        staging = self.path("mars-m10")
        write_text(os.path.join(staging, "test_ok.py"), TEST_FILE)
        special = os.path.join(staging, "special.py")
        write_text(special, "x = 1\n")
        real_lstat = os.lstat

        def fifo_lstat(p: Any, *args: Any, **kw: Any) -> os.stat_result:
            st = real_lstat(p, *args, **kw)
            if os.path.normcase(os.fspath(p)) == os.path.normcase(special):
                fields = list(st[:10])
                fields[0] = stat.S_IFIFO | 0o644                                  # a special file, not a link
                return os.stat_result(fields)
            return st
        reads: list[str] = []
        real_read = ee.read_regular_bytes

        def tracking_read(p: str, **kw: Any) -> bytes:
            reads.append(os.path.normcase(os.fspath(p)))
            return real_read(p, **kw)
        with mock.patch("os.lstat", fifo_lstat), \
                mock.patch.object(ee, "read_regular_bytes", side_effect=tracking_read):
            files, failures = ee._collect_staged(staging)
        self.assertEqual(failures, ["staging_unsafe: special.py is not a regular file"])
        self.assertEqual(sorted(files), ["test_ok.py"])
        self.assertNotIn(os.path.normcase(special), reads)

    def test_is_link_or_junction_helper(self) -> None:
        plain = self.path("plain")
        os.mkdir(plain)
        self.assertFalse(ee._is_link_or_junction(plain))
        self.assertFalse(ee._is_link_or_junction(self.path("absent")))
        if WINDOWS:
            make_junction(self.path("j"), plain)
            self.assertTrue(ee._is_link_or_junction(self.path("j")))
            self.assertFalse(os.path.islink(self.path("j")))                      # why the helper exists


# ========================================================================================= #2 Pluto CAS
class PlutoCas(JanusCase):
    def setUp(self) -> None:
        super().setUp()
        self.cartridge = make_cartridge()
        self.v0 = serialize_cartridge(self.cartridge)
        create_live(self.cart, self.v0, self.ledger, 0, ISNAD, validate_new=parse_cartridge_bytes)
        self.v1 = serialize_cartridge(append_commentary(self.cartridge, {"long_count": 0, "type": "audit",
                                                                         "note": "cas"}))

    def replace(self, **kw: Any):
        return archive_and_replace(self.cart, self.v1, self.ledger, 0, {"why": "cas"}, archive_dir=self.vault,
                                   transition_event="commentary_appended", validate_new=parse_cartridge_bytes, **kw)

    def test_matching_expected_prior_replaces(self) -> None:
        receipt = self.replace(expected_prior_sha256=sha256_hex(self.v0))
        self.assertEqual((receipt.prior_sha256, receipt.new_sha256), (sha256_hex(self.v0), sha256_hex(self.v1)))
        self.assertEqual(self.read(self.cart), self.v1)
        verify_live(self.cart, self.ledger)

    def test_mismatch_refuses_before_vault_or_live_and_logs(self) -> None:
        stale = "a" * 64
        with self.assertRaisesRegex(ArchiveError, "compare-and-swap refused"):
            self.replace(expected_prior_sha256=stale)
        self.assertEqual(self.read(self.cart), self.v0)
        self.assertEqual(os.listdir(self.vault), [])
        self.assertEqual(sorted(os.listdir(self.dir)), sorted(["golf.saturn.json", "ledger.jsonl", "src", "vault"]))
        self.assertEqual(self.events(), ["cartridge_created", "verification_failed"])
        payload = self.rows()[-1]["payload"]
        self.assertEqual((payload["stage"], payload["expected_prior_sha256"], payload["observed_prior_sha256"]),
                         ("archive", stale, sha256_hex(self.v0)))
        verify_live(self.cart, self.ledger)                                       # history still consistent
        self.replace(expected_prior_sha256=sha256_hex(self.v0))                   # and the honest retry works

    def test_invalid_expected_prior_is_refused_and_writes_nothing(self) -> None:
        ledger_before = self.read(self.ledger)
        for bad in ("A" * 64, "a" * 63, "g" * 64, "", 64, True, b"a" * 64):
            with self.subTest(bad=bad), self.assertRaisesRegex(ArchiveError, "expected_prior_sha256"):
                self.replace(expected_prior_sha256=bad)                           # type: ignore[arg-type]
        self.assertEqual(self.read(self.ledger), ledger_before)
        self.assertEqual(self.read(self.cart), self.v0)
        self.assertEqual(os.listdir(self.vault), [])


def racing_replace(seen: list[dict[str, Any]]):
    """Probe P5: a concurrent commentary append commits between the caller's read and its replace."""
    real = pa.archive_and_replace

    def race(live_path: str, new_bytes: bytes, ledger: str, long_count: int, meta: dict[str, Any], **kw: Any):
        seen.append(dict(kw))
        current = read_verified_cartridge(live_path).cartridge
        concurrent = append_commentary(current, {"long_count": current["ren"]["long_count"], "type": "audit",
                                                 "note": CONCURRENT_NOTE})
        real(live_path, serialize_cartridge(concurrent), ledger, long_count, {"stage": "probe-p5.concurrent"},
             archive_dir=kw["archive_dir"], transition_event="commentary_appended",
             validate_new=parse_cartridge_bytes)
        return real(live_path, new_bytes, ledger, long_count, meta, **kw)
    return race


class ProbeP5(JanusCase):
    def assert_stale_writer_failed_closed(self, seen: list[dict[str, Any]], stale_sha: str) -> None:
        self.assertEqual(len(seen), 1)
        self.assertEqual(seen[0].get("expected_prior_sha256"), stale_sha)        # the caller passed its read
        live_sha = sha256_hex(self.read(self.cart))
        after = read_verified_cartridge(self.cart).cartridge
        self.assertEqual(after["commentary_log"][-1]["note"], CONCURRENT_NOTE)   # concurrent entry intact
        verify_live(self.cart, self.ledger)
        failed = [r for r in self.rows() if r["event_type"] == "verification_failed"]
        self.assertEqual(len(failed), 1)
        payload = failed[0]["payload"]
        self.assertEqual((payload["expected_prior_sha256"], payload["observed_prior_sha256"]), (stale_sha, live_sha))
        self.assertIn("compare-and-swap refused", payload["error"])
        events = self.events()
        i = events.index("verification_failed")
        self.assertEqual(events[i - 2:i + 1], ["archive_created", "commentary_appended", "verification_failed"])
        self.assertEqual(len(os.listdir(self.vault)), 1)                          # only the concurrent archive

    def test_kintsugi_append_loses_the_race_and_fails_closed(self) -> None:
        self.put("src/golf.py", GOLF_PY)
        create_live(self.cart, serialize_cartridge(make_cartridge()), self.ledger, 0, ISNAD,
                    validate_new=parse_cartridge_bytes)
        result = expand(Ren("run-p5", "golf-manager-core"), self.cart, Ka(**WIDE), writer(),
                        Spectrum(self.dir, ("src/golf.py",), "p5"), "unit_tests", FAILING, ledger_path=self.ledger)
        self.assertEqual(result.status, "HONEST_NULL")
        stale = sha256_hex(self.read(self.cart))
        seen: list[dict[str, Any]] = []
        with mock.patch.object(ee, "archive_and_replace", side_effect=racing_replace(seen)), \
                self.assertRaisesRegex(ArchiveError, "compare-and-swap refused"):
            record_kintsugi_regression(result, self.ledger, archive_dir=self.vault)
        self.assert_stale_writer_failed_closed(seen, stale)
        log = read_verified_cartridge(self.cart).cartridge["commentary_log"]
        self.assertFalse(any(e["type"] == "kintsugi_regression" for e in log))

    def test_jubilee_prune_loses_the_race_and_fails_closed(self) -> None:
        log = [{"long_count": 0, "type": "audit", "note": f"audit pass {i}"} for i in range(10)]
        create_live(self.cart, serialize_cartridge(make_cartridge(commentary_log=log, pointers=[])), self.ledger, 0,
                    ISNAD, validate_new=parse_cartridge_bytes)
        stale = sha256_hex(self.read(self.cart))
        seen: list[dict[str, Any]] = []
        with mock.patch.object(bt, "archive_and_replace", side_effect=racing_replace(seen)):
            report = run_jubilee(self.ledger, archive_dir=self.vault, retention_cap=4)
        self.assertEqual(report.status, "DEGRADED")
        (check,) = report.cartridges
        self.assertEqual((check.status, check.pruned, check.archive_path), ("failed", 0, None))
        self.assertIn("compare-and-swap refused", check.detail)
        self.assert_stale_writer_failed_closed(seen, stale)
        self.assertEqual(len(read_verified_cartridge(self.cart).cartridge["commentary_log"]), 11)  # nothing pruned
        self.assertEqual(self.events()[-1], "jubilee_completed")

    def test_venus_evolution_loses_the_race_and_fails_closed(self) -> None:
        self.put("src/golf.py", GOLF_PY)
        args: dict[str, Any] = dict(cartridge_path=self.cart, ledger_path=self.ledger, archive_dir=self.vault,
                                    cartridge_id="golf-manager-core", domain="golf_manager_2026", isnad=isnad(),
                                    root=self.dir)
        first = reduce_to_cartridge([self.src], **args)
        self.assertEqual(first.status, "created")
        stale = sha256_hex(self.read(self.cart))
        self.put("src/golf.py", GOLF_PY + "\n\ndef penalty(strokes: int) -> int:\n    return strokes + 1\n")
        seen: list[dict[str, Any]] = []
        with mock.patch.object(vr, "archive_and_replace", side_effect=racing_replace(seen)), \
                self.assertRaisesRegex(ArchiveError, "compare-and-swap refused"):
            reduce_to_cartridge([self.src], **args)
        self.assert_stale_writer_failed_closed(seen, stale)
        live = read_verified_cartridge(self.cart).cartridge
        self.assertEqual((live["core_checksum"], live["ren"]["long_count"]),
                         (first.cartridge["core_checksum"], 0))                   # the stale evolution never landed


# ============================================================================================ #3 / #4 / #7 / #9
class MountLogging(EarthFixCase):
    def tamper(self) -> None:
        with open(self.cart, "ab") as fh:
            fh.write(b"\n")

    def test_interrupts_are_never_swallowed_into_mount_refused(self) -> None:     # #3
        self.tamper()
        for interrupt in (KeyboardInterrupt, SystemExit):
            with self.subTest(interrupt=interrupt.__name__), \
                    mock.patch.object(ee, "_log", side_effect=interrupt()), self.assertRaises(interrupt):
                self.run_expand(writer())
        with mock.patch.object(ee, "_log", side_effect=OSError("disk full")), \
                self.assertRaises(MountRefused) as ctx:
            self.run_expand(writer())
        self.assertTrue(any("honest_null could not be recorded: OSError: disk full" in n
                            for n in getattr(ctx.exception, "__notes__", [])))

    def test_missing_ledger_is_never_created_by_a_pre_mount_refusal(self) -> None:   # #4
        ghost = self.path("ghost")
        os.mkdir(ghost)
        ledger = os.path.join(ghost, "ledger.jsonl")
        untracked = os.path.join(ghost, "untracked.saturn.json")
        with open(untracked, "wb") as fh:
            fh.write(serialize_cartridge(make_cartridge()))
        for cart in (os.path.join(ghost, "absent.saturn.json"), untracked):
            with self.subTest(cart=os.path.basename(cart)), self.assertRaises(MountRefused) as ctx:
                expand(self.ren, cart, Ka(**WIDE), writer(), self.spectrum, "unit_tests", FIELD,
                       ledger_path=ledger)
            self.assertTrue(any("honest_null not recorded" in n for n in getattr(ctx.exception, "__notes__", [])))
            self.assertEqual(os.listdir(ghost), ["untracked.saturn.json"])        # zero orphan ledger files
        self.tamper()                                                             # an existing ledger still logs
        with self.assertRaises(MountRefused):
            self.run_expand(writer())
        self.assertEqual((self.rows()[-1]["event_type"], self.rows()[-1]["payload"]["end_stage"]),
                         ("honest_null", "pre_mount"))


class CheckIsolation(EarthFixCase):
    def test_each_check_gets_its_own_deep_copy_of_element(self) -> None:         # #7
        expected = {"core_invariants": list(self.cartridge["core_invariants"]),
                    "state_vector": dict(self.cartridge["state_vector"]),
                    "pointers": [dict(p) for p in self.cartridge["pointers"]]}

        def vandal(s: StagedOutput) -> bool:
            s.element["core_invariants"].append("tainted")                         # type: ignore[index]
            s.element["state_vector"]["flags_8bit"] = 255                          # type: ignore[index]
            s.element["pointers"].clear()                                          # type: ignore[index]
            return True

        def pristine(s: StagedOutput) -> tuple[bool, str]:
            element = {k: s.element[k] for k in s.element}
            return element == expected, f"element seen: {element!r}"
        fld = Field(checks=(FravashiCheck("vandal", vandal), FravashiCheck("pristine", pristine)),
                    kill_criteria=("k",), invariant_checks=((INVARIANTS[0], pristine),))
        result = self.run_expand(writer(), fld=fld)
        self.assertEqual(result.status, "PASS", result.failures)
        self.assertEqual([c.passed for c in result.checks], [True, True, True, True])


class KintsugiCore(EarthFixCase):
    def test_refuses_when_the_live_core_evolved_past_the_run(self) -> None:       # #9, kills Mutation M12
        result = self.run_expand(writer(), fld=FAILING)
        self.assertEqual(result.status, "HONEST_NULL")
        current = read_verified_cartridge(self.cart).cartridge
        evolved = evolve_core(current, [*INVARIANTS, "score >= 0 on every completed hole"], ISNAD)
        self.assertNotEqual(evolved["core_checksum"], result.core_checksum)
        archive_and_replace(self.cart, serialize_cartridge(evolved), self.ledger, 1, {"why": "evolve"},
                            archive_dir=self.vault, validate_new=parse_cartridge_bytes)
        ledger_before, live_before, vault_before = self.read(self.ledger), self.read(self.cart), os.listdir(self.vault)
        with self.assertRaisesRegex(EarthError, "core changed since this run"):
            record_kintsugi_regression(result, self.ledger, archive_dir=self.vault)
        self.assertEqual(self.read(self.ledger), ledger_before)
        self.assertEqual(self.read(self.cart), live_before)
        self.assertEqual(os.listdir(self.vault), vault_before)
        self.assertFalse(any(e["type"] == "kintsugi_regression"
                             for e in read_verified_cartridge(self.cart).cartridge["commentary_log"]))


# ==================================================================================================== #5 / #6
class JubileePointers(JanusCase):
    def make_live(self, name: str, cid: str, *, pointers: list | None = None, invariants: list | None = None) -> str:
        path = self.path(name)
        cartridge = make_cartridge(ren={"cartridge_id": cid, "domain": "golf_manager_2026", "schema_version": "1.0",
                                        "long_count": 0}, pointers=pointers or [],
                                   core_invariants=invariants or list(INVARIANTS))
        create_live(path, serialize_cartridge(cartridge), self.ledger, 0, ISNAD, validate_new=parse_cartridge_bytes)
        return path

    def tamper_parseably(self, path: str) -> bytes:
        """Rewrite with valid cartridge bytes Pluto never committed (state_vector is outside core_checksum)."""
        c = read_verified_cartridge(path).cartridge
        data = serialize_cartridge({**c, "state_vector": {"flags_8bit": 7, "unknown_slots": []}})
        os.chmod(path, 0o666)
        with open(path, "wb") as fh:
            fh.write(data)
        return data

    def test_failed_target_never_resolves_through_pointer_dir(self) -> None:     # #5
        tour = self.make_live("tour.saturn.json", "tour")
        tour_bytes = self.tamper_parseably(tour)
        renamed = self.make_live("cup.saturn.json", "cup-v2")                     # id differs from the file stem
        cup_bytes = self.tamper_parseably(renamed)
        ark = self.path("ark")
        os.mkdir(ark)
        with open(os.path.join(ark, "tour.saturn.json"), "wb") as fh:            # an untracked copy elsewhere
            fh.write(tour_bytes)
        self.make_live("golf.saturn.json", "golf", pointers=[
            {"target_cartridge": "tour", "sha256": sha256_hex(tour_bytes), "relation": "tampered-sibling"},
            {"target_cartridge": "cup", "sha256": sha256_hex(cup_bytes), "relation": "tampered-by-path"},
        ])
        for pointer_dir in (self.dir, ark):
            with self.subTest(pointer_dir=os.path.basename(pointer_dir)):
                report = run_jubilee(self.ledger, archive_dir=self.vault, pointer_dir=pointer_dir)
                self.assertEqual(report.status, "DEGRADED")
                golf = next(c for c in report.cartridges if c.live_path.endswith("golf.saturn.json"))
                tour_ptr = golf.pointers[0]
                self.assertEqual((tour_ptr.status, tour_ptr.match), ("invalid_target", "none"))
                self.assertIn("failed verify_live", tour_ptr.detail)
                if pointer_dir == self.dir:
                    cup_ptr = golf.pointers[1]
                    self.assertEqual((cup_ptr.status, cup_ptr.match), ("invalid_target", "none"))
                    self.assertIn("tracked live path that failed verify_live", cup_ptr.detail)

    def test_duplicate_cartridge_ids_are_ambiguous_and_degraded(self) -> None:   # #6
        a = self.make_live("a.saturn.json", "wellness-core")
        b = self.make_live("b.saturn.json", "wellness-core", invariants=["wellness >= 0"])
        b_sha = verify_live(b, self.ledger).sha256
        self.make_live("golf.saturn.json", "golf", pointers=[
            {"target_cartridge": "wellness-core", "sha256": b_sha, "relation": "sibling"}])
        report = run_jubilee(self.ledger, archive_dir=self.vault)
        self.assertEqual(report.status, "DEGRADED")
        self.assertEqual(dict(report.duplicate_cartridge_ids), {"wellness-core": (pa.canonical_live_path(a),
                                                                                  pa.canonical_live_path(b))})
        golf = next(c for c in report.cartridges if c.live_path.endswith("golf.saturn.json"))
        self.assertEqual([(p.status, p.match) for p in golf.pointers], [("ambiguous", "none")])
        self.assertIn("claimed by 2 tracked paths", golf.pointers[0].detail)
        self.assertTrue(all(c.status == "verified" for c in report.cartridges))
        summary = self.rows()[-1]["payload"]
        self.assertEqual(summary["status"], "DEGRADED")
        self.assertEqual(summary["counts"]["duplicate_cartridge_ids"], 1)
        self.assertEqual(sorted(summary["duplicate_cartridge_ids"]), ["wellness-core"])

    def test_unique_ids_stay_ok(self) -> None:
        well = self.make_live("wellness.saturn.json", "wellness-core")
        self.make_live("golf.saturn.json", "golf", pointers=[
            {"target_cartridge": "wellness-core", "sha256": verify_live(well, self.ledger).sha256,
             "relation": "sibling"}])
        report = run_jubilee(self.ledger, archive_dir=self.vault)
        self.assertEqual((report.status, dict(report.duplicate_cartridge_ids)), ("OK", {}))


# ============================================================================================ #8 TS scanner
class TsScanner(unittest.TestCase):
    def test_regex_literal_with_a_quote_keeps_line_numbers_accurate(self) -> None:
        src = ("const QUOTE_RE = /'/g;\n"
               "// invariant: quotes are normalised before scoring\n"
               "export function after(): void {}\n"
               'const DQ_RE = /"/;\n'
               "/* invariant: block comment on line 5 */\n")
        blanked, comments, balanced = blank_js_comments_and_strings(src)
        self.assertTrue(balanced)
        self.assertEqual((len(blanked), blanked.count("\n")), (len(src), src.count("\n")))
        self.assertEqual([line for line, _ in comments], [2, 5])
        anchors, notes = extract_js("src/quote.ts", src)
        self.assertEqual(notes, [])
        found = {(a.kind, a.text): a.line for a in anchors}
        self.assertEqual(found[("comment", "comment: invariant: quotes are normalised before scoring")], 2)
        self.assertEqual(found[("comment", "comment: invariant: block comment on line 5")], 5)
        self.assertEqual(found[("export", "export function after(): void")], 3)

    def test_enum_anonymous_default_and_reexports(self) -> None:
        src = ("export enum Color { Red, Green }\n"
               "export const enum Dir { Up = 1 }\n"
               "export declare enum Legacy { A }\n"
               "export default function (strokes: number): number {\n"
               "  return strokes;\n"
               "}\n"
               "export { holePar, MAX_PAR as PAR_CAP };\n"
               'export type { Hole } from "./course";\n'
               "export {\n"
               "  scoreRound, // re-exported for the scorer\n"
               "} from './round';\n")
        anchors, notes = extract_js("src/exports.ts", src)
        self.assertEqual(notes, [])
        exports = {a.text: a.line for a in anchors if a.kind == "export"}
        self.assertEqual(exports, {
            "export enum Color": 1, "export const enum Dir": 2, "export declare enum Legacy": 3,
            "export default function (strokes: number): number": 4,
            "export { holePar, MAX_PAR as PAR_CAP }": 7, 'export type { Hole } from "./course"': 8,
            "export { scoreRound, } from './round'": 9,
        })
        self.assertEqual([a for a in anchors if a.kind == "constant"], [])        # `const enum` is not a const


if __name__ == "__main__":
    unittest.main()
