"""Venus reduce tests: Nigredo intake, Albedo strip, Citrinitas synthesis and fail-closed Barzakh persistence."""
from __future__ import annotations

import os

from pluto.archive import ArchiveError, archive_and_replace, verify_live
from schemas.saturn_cartridge import (
    append_commentary, parse_cartridge_bytes, read_verified_cartridge, serialize_cartridge, validate_cartridge,
)
from tests.janus2_support import COURSE_TS, GOLF_PY, JanusCase, isnad
from venus.reduce import (
    FLAG_BITS, Anchor, IntakeReport, VenusError, albedo_strip, blank_js_comments_and_strings, compute_flags,
    extract_js, extract_python, nigredo_intake, parse_diff_paths, parse_test_summary, reduce_to_cartridge,
)


def texts(anchors: list[Anchor] | tuple[Anchor, ...], kind: str | None = None) -> list[str]:
    return [a.text for a in anchors if kind is None or a.kind == kind]


class PythonIntake(JanusCase):
    def test_signatures_constants_asserts_docs_comments(self) -> None:
        anchors, notes = extract_python("src/golf.py", GOLF_PY)
        self.assertEqual(notes, [])
        self.assertIn("module src/golf.py", texts(anchors, "module"))
        self.assertEqual(texts(anchors, "class"), ["class Round"])
        self.assertEqual(sorted(texts(anchors, "function")), sorted([
            "def Round.__init__(self, holes: int=MAX_HOLES) -> None",
            "def Round.total(self, strokes: list[int]) -> int",
            "def score(strokes: int, par: int) -> int",
        ]))
        self.assertEqual(texts(anchors, "constant"), ["MAX_HOLES = 18"])           # _PRIVATE_LIMIT is private
        self.assertEqual(sorted(texts(anchors, "assert")), ["assert 1 <= holes <= MAX_HOLES",
                                                            "assert strokes >= 0"])
        self.assertIn("comment: invariant: len(strokes) == self.holes", texts(anchors, "comment"))
        self.assertIn("doc: Score must be >= 0 for every completed hole.", texts(anchors, "doc"))
        self.assertFalse(any("_hidden" in t or "_helper" in t for t in texts(anchors)))

    def test_syntax_error_is_an_unknown_slot_not_a_guess(self) -> None:
        anchors, notes = extract_python("src/bad.py", "def broken(:\n")
        self.assertEqual(anchors, [])
        self.assertEqual(notes, ["parse_error: src/bad.py (SyntaxError line 1)"])

    def test_long_constant_value_is_hashed_not_truncated(self) -> None:
        anchors, _ = extract_python("m.py", "BIG = " + repr("x" * 500) + "\n")
        (const,) = texts(anchors, "constant")
        self.assertRegex(const, r"^BIG = <value sha256:[0-9a-f]{16}, 502 chars>$")


class JsIntake(JanusCase):
    def test_exports_types_constants_and_comments(self) -> None:
        anchors, notes = extract_js("src/course.ts", COURSE_TS)
        self.assertEqual(notes, [])
        exported = texts(anchors, "export")
        self.assertIn("export interface Hole", exported)
        self.assertIn("export type HoleId = `hole-${number}`", exported)
        self.assertIn("export function holePar( hole: Hole, fallback: number = 4, ): number", exported)
        self.assertIn("export default class Course", exported)
        self.assertEqual(sorted(texts(anchors, "constant")), ["const MIN_PAR", "export const MAX_PAR: number"])
        self.assertIn("comment: invariant: every hole par is within 3..5", texts(anchors, "comment"))
        joined = " ".join(texts(anchors))
        self.assertNotIn("notReal", joined)                  # inside a block comment
        self.assertNotIn("fakeInString", joined)             # inside a string literal
        self.assertNotIn("helper", joined)                   # lower-case, non-exported const

    def test_blanking_preserves_offsets_and_reports_balance(self) -> None:
        src = 'a = "x//y"; // c\n/* d\ne */ b'
        blanked, comments, balanced = blank_js_comments_and_strings(src)
        self.assertEqual(len(blanked), len(src))
        self.assertEqual(blanked.count("\n"), src.count("\n"))
        self.assertTrue(balanced)
        self.assertEqual([line for line, _ in comments], [1, 2])
        self.assertFalse(blank_js_comments_and_strings("/* never closed")[2])
        self.assertFalse(blank_js_comments_and_strings("`never closed")[2])
        _, notes = extract_js("x.ts", "export const A = 1; /* open")
        self.assertEqual(notes, ["scan_unbalanced: x.ts (ends inside a comment or string)"])


class DiffAndTests(JanusCase):
    def test_diff_paths(self) -> None:
        diff = ("diff --git a/src/golf.py b/src/golf.py\n--- a/src/golf.py\n+++ b/src/golf.py\n@@ -1 +1 @@\n"
                "diff --git a/old.ts b/new.ts\nrename from old.ts\nrename to new.ts\n"
                "diff --git a/gone.py b/gone.py\n--- a/gone.py\n+++ /dev/null\n")
        self.assertEqual(parse_diff_paths(diff), ("gone.py", "new.ts", "old.ts", "src/golf.py"))
        self.assertEqual(parse_diff_paths(""), ())

    def test_test_summaries(self) -> None:
        cases = {
            "Ran 101 tests in 3.2s\n\nOK (skipped=2)\n": ("unittest", 101, 99, 0, 0, 2),
            "Ran 5 tests in 0.1s\nFAILED (failures=1, errors=2, skipped=1)\n": ("unittest", 5, 1, 1, 2, 1),
            "===== 3 passed, 1 failed, 2 skipped in 0.31s =====\n": ("pytest", 6, 3, 1, 0, 2),
            "# tests 63\n# suites 4\n# pass 61\n# fail 1\n# skipped 1\n": ("node-tap", 63, 61, 1, None, 1),
            "Tests:       1 failed, 60 passed, 61 total\n": ("jest", 61, 60, 1, None, 0),
            "      Tests  2 failed | 58 passed (60)\n": ("vitest", 60, 58, 2, None, 0),
        }
        for log, expected in cases.items():
            with self.subTest(log=log):
                s = parse_test_summary(log)
                assert s is not None
                self.assertEqual((s.format, s.total, s.passed, s.failed, s.errors, s.skipped), expected)
        self.assertIsNone(parse_test_summary("all good, trust me\n"))
        ok = parse_test_summary("Ran 3 tests in 0.0s\nOK\n")
        assert ok is not None
        self.assertTrue(ok.zero_failures())
        none_ran = parse_test_summary("Ran 0 tests in 0.0s\nOK\n")
        assert none_ran is not None
        self.assertFalse(none_ran.zero_failures())           # zero tests is not evidence of zero failures


class Intake(JanusCase):
    def test_directory_walk_missing_inputs_and_unsupported_files(self) -> None:
        self.put("src/golf.py", GOLF_PY)
        self.put("src/course.ts", COURSE_TS)
        self.put("src/notes.txt", "hello")
        self.put("src/node_modules/dep.js", "export function dep() {}\n")
        report = nigredo_intake([self.src], root=self.dir)
        self.assertEqual(report.files, ("src/course.ts", "src/golf.py"))
        self.assertEqual((report.py_files, report.js_files), (1, 1))
        self.assertIsNone(report.changed_paths)
        self.assertIsNone(report.test_summary)
        self.assertEqual(report.unknown_slots, ("git_diff: not provided", "test_output: not provided",
                                                "unsupported_file: src/notes.txt"))

    def test_provided_but_unrecognised_inputs_are_honest_nulls(self) -> None:
        self.put("src/golf.py", GOLF_PY)
        report = nigredo_intake([self.src], root=self.dir, diff_text="no diff here", test_log="looks fine")
        self.assertEqual(report.changed_paths, ())
        self.assertIn("git_diff: provided but names no changed path", report.unknown_slots)
        self.assertIn("test_output: provided but no recognised summary line", report.unknown_slots)

    def test_non_utf8_and_oversize_sources_are_recorded(self) -> None:
        with open(self.path("src", "latin.py"), "wb") as fh:
            fh.write(b"X = '\xe9'\n")
        report = nigredo_intake([self.src], root=self.dir)
        self.assertIn("not_utf8: src/latin.py", report.unknown_slots)
        self.assertIn("sources: no readable .py/.ts/.tsx/.js/.mjs file in scope", report.unknown_slots)

    def test_refusals(self) -> None:
        self.put("src/golf.py", GOLF_PY)
        outside = os.path.dirname(self.dir)
        with self.assertRaisesRegex(VenusError, "outside the reduce root"):
            nigredo_intake([outside], root=self.src)
        with self.assertRaisesRegex(VenusError, "does not exist"):
            nigredo_intake([self.path("src", "nope.py")], root=self.dir)
        with self.assertRaisesRegex(VenusError, "sequence of paths"):
            nigredo_intake(self.src, root=self.dir)          # type: ignore[arg-type]
        with self.assertRaisesRegex(VenusError, "at least one"):
            nigredo_intake([], root=self.dir)

    def test_deterministic(self) -> None:
        self.put("src/golf.py", GOLF_PY)
        self.put("src/course.ts", COURSE_TS)
        self.assertEqual(nigredo_intake([self.src], root=self.dir), nigredo_intake([self.src], root=self.dir))


class Albedo(JanusCase):
    def intake(self, *anchors: Anchor, notes: tuple[str, ...] = ()) -> IntakeReport:
        return IntakeReport(tuple(sorted(anchors)), ("m.py",), 1, 0, None, None, False, notes)

    def test_strip_reasons(self) -> None:
        report = albedo_strip(self.intake(
            Anchor("m.py", 1, "doc", "doc: A lovely module."),
            Anchor("m.py", 2, "doc", "doc: x must be >= 0"),
            Anchor("m.py", 3, "doc", "doc: x must be >= 0"),
            Anchor("m.py", 4, "doc", "doc: X MUST BE >= 0."),
            Anchor("m.py", 5, "doc", "doc: This is guaranteed to never fail"),
            Anchor("m.py", 6, "doc", ""),
            Anchor("m.py", 7, "assert", "assert x >= 0"),
            Anchor("m.py", 8, "constant", "C = " + "9" * 500),
        ))
        reasons = {a.line: r for r, a in report.stripped}
        self.assertEqual(reasons, {1: "decorative_prose", 3: "duplicate", 4: "redundant", 5: "unverified_claim",
                                   6: "blank", 8: "over_length"})
        self.assertEqual(report.invariants, ("m.py :: doc: x must be >= 0", "m.py :: assert x >= 0"))
        self.assertEqual(sum(report.stripped_counts.values()), 6)

    def test_cap_truncates_visibly(self) -> None:
        anchors = [Anchor("m.py", i, "assert", f"assert x{i} >= 0") for i in range(1, 6)]
        report = albedo_strip(self.intake(*anchors), max_invariants=3)
        self.assertEqual(len(report.invariants), 3)
        self.assertTrue(report.truncated)
        self.assertEqual(report.stripped_counts, {"over_cap": 2})
        self.assertIn("invariants_truncated: 2 candidates beyond the 3 cap", report.unknown_slots)
        for bad in (0, -1, True, 2.0):
            with self.subTest(bad=bad), self.assertRaises(VenusError):
                albedo_strip(self.intake(*anchors), max_invariants=bad)  # type: ignore[arg-type]

    def test_flags(self) -> None:
        self.put("src/golf.py", GOLF_PY)
        self.put("src/course.ts", COURSE_TS)
        intake = nigredo_intake([self.src], root=self.dir, diff_text="+++ b/src/golf.py\n",
                                test_log="Ran 2 tests in 0.0s\nOK\n")
        albedo = albedo_strip(intake)
        flags = compute_flags(intake, albedo)
        on = {FLAG_BITS[b] for b in range(8) if flags >> b & 1}
        self.assertEqual(on, {"python_sources_present", "js_ts_sources_present", "git_diff_provided",
                              "test_log_provided", "test_log_parsed_zero_failures", "unverified_claims_stripped"})
        self.assertLessEqual(flags, 255)


class Persist(JanusCase):
    def reduce(self, **kw: object):
        args: dict[str, object] = dict(cartridge_path=self.cart, ledger_path=self.ledger, archive_dir=self.vault,
                                       cartridge_id="golf-manager-core", domain="golf_manager_2026",
                                       isnad=isnad(), root=self.dir)
        args.update(kw)
        return reduce_to_cartridge([self.src], **args)       # type: ignore[arg-type]

    def test_create_unchanged_evolve_lifecycle(self) -> None:
        self.put("src/golf.py", GOLF_PY)
        self.put("src/course.ts", COURSE_TS)
        first = self.reduce(test_log="Ran 2 tests in 0.0s\nOK\n")
        self.assertEqual(first.status, "created")
        self.assertEqual(first.cartridge["ren"]["long_count"], 0)
        self.assertEqual(read_verified_cartridge(self.cart).cartridge, first.cartridge)
        self.assertEqual(first.live.sha256, first.file_sha256)
        self.assertTrue(any(i.startswith("src/course.ts :: ") for i in first.cartridge["core_invariants"]))
        self.assertTrue(any(i.startswith("src/golf.py :: ") for i in first.cartridge["core_invariants"]))
        self.assertEqual(self.events(), ["cartridge_created"])
        meta = self.rows()[0]["payload"]["meta"]
        self.assertEqual(meta["test_summary"]["total"], 2)
        self.assertEqual(meta["files"], ["src/course.ts", "src/golf.py"])

        bytes_before = self.read(self.cart)
        ledger_before = self.read(self.ledger)
        again = self.reduce(test_log="Ran 2 tests in 0.0s\nOK\n",
                            isnad=isnad(timestamp_utc="2026-11-30T09:00:00Z"))   # fresh stamp alone
        self.assertEqual(again.status, "unchanged")
        self.assertEqual(self.read(self.cart), bytes_before)
        self.assertEqual(self.read(self.ledger), ledger_before)                   # no rows, no failures
        self.assertEqual(os.listdir(self.vault), [])                               # no redundant archive

        # Annotate the live version, then change a source: the evolution must carry the commentary over.
        annotated = append_commentary(first.cartridge, {"long_count": 0, "type": "audit", "note": "reviewed"})
        archive_and_replace(self.cart, serialize_cartridge(annotated), self.ledger, 0, {"why": "audit"},
                            archive_dir=self.vault, transition_event="commentary_appended",
                            validate_new=parse_cartridge_bytes)
        annotated_bytes = self.read(self.cart)
        self.put("src/golf.py", GOLF_PY + "\n\ndef penalty(strokes: int) -> int:\n    assert strokes >= 1\n"
                 "    return strokes + 1\n")
        evolved = self.reduce(test_log="Ran 3 tests in 0.0s\nOK\n")
        self.assertEqual(evolved.status, "evolved")
        self.assertEqual(evolved.cartridge["ren"]["long_count"], 1)
        self.assertEqual(evolved.cartridge["commentary_log"], annotated["commentary_log"])
        self.assertIn("src/golf.py :: def penalty(strokes: int) -> int", evolved.cartridge["core_invariants"])
        self.assertNotEqual(evolved.cartridge["core_checksum"], first.cartridge["core_checksum"])
        assert evolved.receipt is not None
        self.assertEqual(self.read(evolved.receipt.archive_path), annotated_bytes)  # prior bytes preserved
        validate_cartridge(read_verified_cartridge(self.cart).cartridge)
        verify_live(self.cart, self.ledger)
        self.assertEqual(self.events(), ["cartridge_created", "archive_created", "commentary_appended",
                                         "archive_created", "cartridge_evolved"])
        self.assertEqual(self.reduce(test_log="Ran 3 tests in 0.0s\nOK\n").status, "unchanged")

    def test_tampered_live_cartridge_is_refused_and_untouched(self) -> None:
        self.put("src/golf.py", GOLF_PY)
        self.reduce()
        with open(self.cart, "ab") as fh:
            fh.write(b" ")
        tampered = self.read(self.cart)
        with self.assertRaisesRegex(ArchiveError, "changed outside Pluto"):
            self.reduce()
        self.assertEqual(self.read(self.cart), tampered)
        self.assertEqual(os.listdir(self.vault), [])

    def test_deleted_live_cannot_be_recreated_from_scratch(self) -> None:
        self.put("src/golf.py", GOLF_PY)
        self.reduce()
        os.unlink(self.cart)
        with self.assertRaisesRegex(ArchiveError, "already committed a version"):
            self.reduce()
        self.assertFalse(os.path.exists(self.cart))
        self.assertEqual(self.events(), ["cartridge_created", "verification_failed"])

    def test_existing_untracked_file_is_refused(self) -> None:
        self.put("src/golf.py", GOLF_PY)
        with open(self.cart, "wb") as fh:
            fh.write(b"{}")
        with self.assertRaisesRegex(ArchiveError, "untracked"):
            self.reduce()
        self.assertEqual(self.read(self.cart), b"{}")

    def test_identity_mismatch_and_empty_core_are_refused(self) -> None:
        self.put("src/golf.py", GOLF_PY)
        self.reduce()
        with self.assertRaisesRegex(VenusError, "different identity"):
            self.reduce(cartridge_id="wellness-core")
        empty = self.path("empty")
        os.mkdir(empty)
        with self.assertRaisesRegex(VenusError, "empty core"):
            reduce_to_cartridge([empty], cartridge_path=self.path("e.saturn.json"), ledger_path=self.ledger,
                                archive_dir=self.vault, cartridge_id="e", domain="d", isnad=isnad(), root=self.dir)
        self.assertFalse(os.path.exists(self.path("e.saturn.json")))

    def test_pointer_change_evolves(self) -> None:
        self.put("src/golf.py", GOLF_PY)
        first = self.reduce()
        pointer = {"target_cartridge": "wellness-core", "sha256": first.file_sha256, "relation": "sibling"}
        second = self.reduce(pointers=[pointer])
        self.assertEqual(second.status, "evolved")
        self.assertEqual(second.cartridge["pointers"], [pointer])
        self.assertEqual(second.cartridge["core_checksum"], first.cartridge["core_checksum"])
        self.assertEqual(self.reduce().status, "unchanged")                        # pointers=None keeps them
