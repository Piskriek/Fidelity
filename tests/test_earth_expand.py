"""Earth expand tests: Ka/Ma guards, fail-closed mount, Mars staging, the Fravashi/Ase gate and Kintsugi."""
from __future__ import annotations

import os
import threading

from earth.expand import (
    BaTask, BaUsage, EarthError, Field, FravashiCheck, Ka, MountRefused, Ren, Spectrum, StagedOutput,
    check_ma_headroom, estimate_tokens, expand, record_kintsugi_regression,
)
from pluto.archive import create_live, verify_live
from schemas.saturn_cartridge import parse_cartridge_bytes, read_verified_cartridge, serialize_cartridge
from tests.janus2_support import GOLF_PY, JanusCase
from tests.janus_support import INVARIANTS, ISNAD, make_cartridge

TEST_FILE = "import unittest\n\n\nclass T(unittest.TestCase):\n    def test_x(self) -> None:\n        self.assertTrue(True)\n"
WIDE = dict(max_tokens=100_000, context_window_tokens=100_000, max_output_tokens=1_000, max_cost=1.0, timeout_s=5.0)


def writer(name: str, text: str, tokens: int = 50, cost: float = 0.01):
    calls: list[BaTask] = []

    def ba(task: BaTask) -> BaUsage:
        calls.append(task)
        full = os.path.join(task.staging_dir, *name.split("/"))
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
        return BaUsage(tokens, cost)
    return ba, calls


def has_test(s: StagedOutput) -> bool:
    return any(os.path.basename(k).startswith("test_") for k in s.files)


def never(s: StagedOutput) -> tuple[bool, str]:
    return False, "kill criterion: no regression test for the score floor"


FIELD = Field(checks=(FravashiCheck("has_test_file", has_test),), kill_criteria=("any pre-registered check fails",))


class EarthCase(JanusCase):
    def setUp(self) -> None:
        super().setUp()
        self.put("src/golf.py", GOLF_PY)
        self.cartridge = make_cartridge()
        create_live(self.cart, serialize_cartridge(self.cartridge), self.ledger, 0, ISNAD,
                    validate_new=parse_cartridge_bytes)
        self.ren = Ren("run-0001", "golf-manager-core")
        self.spectrum = Spectrum(self.dir, ("src/golf.py",), "score() regression tests")

    def run_expand(self, ba, *, ka: Ka | None = None, fld: Field = FIELD, texture: str = "unit_tests", **kw):
        return expand(self.ren, self.cart, ka or Ka(**WIDE), ba, self.spectrum, texture, fld,  # type: ignore[arg-type]
                      ledger_path=self.ledger, **kw)

    def last(self) -> dict:
        return self.rows()[-1]


class KaValidation(EarthCase):
    def test_rejects_bool_nan_inf_zero_negative_and_text(self) -> None:
        for name in ("max_tokens", "context_window_tokens", "max_output_tokens", "max_cost", "timeout_s"):
            for bad in (True, False, 0, -1, float("nan"), float("inf"), float("-inf"), "10", None):
                with self.subTest(name=name, bad=bad), self.assertRaises(EarthError):
                    Ka(**{**WIDE, name: bad})
            if name in ("max_tokens", "context_window_tokens", "max_output_tokens"):
                with self.subTest(name=name, bad=1.5), self.assertRaises(EarthError):
                    Ka(**{**WIDE, name: 1.5})

    def test_ma_guard_boundaries(self) -> None:
        ka = Ka(max_tokens=1000, context_window_tokens=1000, max_output_tokens=100, max_cost=1.0, timeout_s=1.0)
        self.assertEqual(check_ma_headroom(600, ka)[0], [])                      # exactly 30% free: allowed
        failures, ratio = check_ma_headroom(601, ka)
        self.assertEqual(len(failures), 1)
        self.assertTrue(failures[0].startswith("ma_headroom"))
        self.assertLess(ratio, 0.30)
        over, _ = check_ma_headroom(950, ka)
        self.assertTrue(any(f.startswith("ka_budget_overflow") and "context_window" in f for f in over))
        tight = Ka(max_tokens=500, context_window_tokens=10_000, max_output_tokens=100, max_cost=1.0, timeout_s=1.0)
        self.assertTrue(any("max_tokens 500" in f for f in check_ma_headroom(401, tight)[0]))
        self.assertEqual(check_ma_headroom(400, tight)[0], [])
        for bad in (True, -1, 1.0):
            with self.subTest(bad=bad), self.assertRaises(EarthError):
                check_ma_headroom(bad, ka)                                         # type: ignore[arg-type]

    def test_estimate_tokens(self) -> None:
        self.assertEqual(estimate_tokens(""), 0)
        self.assertEqual(estimate_tokens("abc"), 1)
        self.assertEqual(estimate_tokens("abcd"), 2)


class Mount(EarthCase):
    def test_tampered_cartridge_refused_before_ba(self) -> None:
        with open(self.cart, "ab") as fh:
            fh.write(b"\n")
        ba, calls = writer("test_golf.py", TEST_FILE)
        with self.assertRaisesRegex(MountRefused, "changed outside Pluto"):
            self.run_expand(ba)
        self.assertEqual(calls, [])
        row = self.last()
        self.assertEqual((row["event_type"], row["payload"]["end_stage"], row["payload"]["ba_invoked"]),
                         ("honest_null", "pre_mount", False))

    def test_untracked_and_wrong_identity_refused(self) -> None:
        other = self.path("other.saturn.json")
        with open(other, "wb") as fh:
            fh.write(serialize_cartridge(make_cartridge()))
        ba, calls = writer("test_golf.py", TEST_FILE)
        with self.assertRaisesRegex(MountRefused, "untracked"):
            expand(self.ren, other, Ka(**WIDE), ba, self.spectrum, "unit_tests", FIELD, ledger_path=self.ledger)
        with self.assertRaisesRegex(MountRefused, "expects 'wellness-core'"):
            expand(Ren("run-2", "wellness-core"), self.cart, Ka(**WIDE), ba, self.spectrum, "unit_tests", FIELD,
                   ledger_path=self.ledger)
        self.assertEqual(calls, [])

    def test_ba_receives_a_private_copy(self) -> None:
        def ba(task: BaTask) -> BaUsage:
            task.element["core_invariants"].append("injected")                    # type: ignore[index]
            with open(os.path.join(task.staging_dir, "test_a.py"), "w", encoding="utf-8") as fh:
                fh.write(TEST_FILE)
            return BaUsage(1, 0.0)
        self.assertEqual(self.run_expand(ba).status, "PASS")
        self.assertEqual(read_verified_cartridge(self.cart).cartridge["core_invariants"], INVARIANTS)


class Gate(EarthCase):
    def test_pass_logs_and_promotes(self) -> None:
        ba, calls = writer("pkg/test_golf.py", TEST_FILE)
        out = self.path("out")
        os.mkdir(out)
        result = self.run_expand(ba, promote_dir=out)
        self.assertEqual(result.status, "PASS", result.failures)
        self.assertEqual(len(calls), 1)
        self.assertIn("src/golf.py", calls[0].spectrum_files)
        self.assertFalse(os.path.exists(calls[0].staging_dir))                    # Mars is cleaned up
        self.assertEqual(dict(result.artifacts), {"pkg/test_golf.py": TEST_FILE.encode()})
        self.assertEqual(result.promoted_paths, (os.path.join(out, "pkg", "test_golf.py"),))
        self.assertEqual(self.read(result.promoted_paths[0]), TEST_FILE.encode())
        self.assertEqual(set(result.unchecked_invariants), set(INVARIANTS))       # disclosed, not claimed
        row = self.last()
        self.assertEqual(row["event_type"], "expand_passed")
        self.assertEqual(row["payload"]["field_fingerprint"], FIELD.fingerprint())
        self.assertEqual(row["payload"]["core_checksum"], self.cartridge["core_checksum"])
        self.assertGreaterEqual(row["payload"]["free_headroom_ratio"], 0.30)
        verify_live(self.cart, self.ledger)                                       # Earth rows never break Pluto

    def test_failed_fravashi_is_honest_null_with_kintsugi(self) -> None:
        ba, _ = writer("test_golf.py", TEST_FILE)
        out = self.path("out")
        os.mkdir(out)
        fld = Field(checks=(FravashiCheck("has_test_file", has_test), FravashiCheck("score_floor", never)),
                    kill_criteria=("score_floor regression test missing",))
        result = self.run_expand(ba, fld=fld, promote_dir=out)
        self.assertEqual(result.status, "HONEST_NULL")
        self.assertEqual(result.stage, "gate")
        self.assertEqual(result.failures, ("check_failed: score_floor: kill criterion: no regression test for the "
                                           "score floor",))
        self.assertEqual(dict(result.artifacts), {})
        self.assertEqual(os.listdir(out), [])                                     # promotion refused
        row = self.last()
        self.assertEqual(row["event_type"], "honest_null")
        self.assertEqual(row["payload"]["failures"], list(result.failures))
        self.assertTrue(row["payload"]["ba_invoked"])

        before = self.read(self.cart)
        receipt = record_kintsugi_regression(result, self.ledger, archive_dir=self.vault)
        self.assertEqual(self.read(receipt.archive_path), before)
        after = read_verified_cartridge(self.cart).cartridge
        self.assertEqual(after["core_checksum"], self.cartridge["core_checksum"])
        self.assertEqual(after["core_invariants"], self.cartridge["core_invariants"])
        entry = after["commentary_log"][-1]
        self.assertEqual(entry["type"], "kintsugi_regression")
        self.assertIn("run-0001", entry["note"])
        self.assertIn(row["event_hash"], entry["note"])
        verify_live(self.cart, self.ledger)
        self.assertEqual(self.events()[-3:], ["honest_null", "archive_created", "commentary_appended"])
        with self.assertRaisesRegex(EarthError, "only for an HONEST_NULL"):
            record_kintsugi_regression(self.run_expand(ba), self.ledger, archive_dir=self.vault)

    def test_check_errors_and_non_bool_results_fail(self) -> None:
        def boom(s: StagedOutput) -> bool:
            raise RuntimeError("checker crashed")
        fld = Field(checks=(FravashiCheck("boom", boom), FravashiCheck("int", lambda s: 1),   # type: ignore
                            FravashiCheck("ok", has_test)), kill_criteria=("k",))
        ba, _ = writer("test_golf.py", TEST_FILE)
        result = self.run_expand(ba, fld=fld)
        self.assertEqual(result.status, "HONEST_NULL")
        details = {c.name: (c.passed, c.detail) for c in result.checks}
        self.assertEqual(details["boom"], (False, "raised RuntimeError: checker crashed"))
        self.assertEqual(details["int"], (False, "returned int, not bool or (bool, str)"))
        self.assertTrue(details["ok"][0])

    def test_invariant_checks(self) -> None:
        ba, calls = writer("test_golf.py", TEST_FILE)
        bad = Field(checks=(), kill_criteria=("k",), invariant_checks=(("not a mounted invariant", has_test),))
        result = self.run_expand(ba, fld=bad)
        self.assertEqual((result.status, result.stage), ("HONEST_NULL", "field_contract"))
        self.assertEqual(calls, [])
        violated = Field(checks=(FravashiCheck("ok", has_test),), kill_criteria=("k",),
                         invariant_checks=((INVARIANTS[0], lambda s: (False, "counter went negative")),))
        result = self.run_expand(ba, fld=violated)
        self.assertEqual(result.status, "HONEST_NULL")
        self.assertIn(f"check_failed: invariant:{INVARIANTS[0]}: counter went negative", result.failures)
        strict = Field(checks=(FravashiCheck("ok", has_test),), kill_criteria=("k",),
                       invariant_checks=((INVARIANTS[0], has_test),), require_all_invariants_checked=True)
        result = self.run_expand(ba, fld=strict)
        self.assertEqual((result.status, result.stage), ("HONEST_NULL", "field_contract"))
        self.assertEqual(result.unchecked_invariants, (INVARIANTS[1],))
        full = Field(checks=(), kill_criteria=("k",), require_all_invariants_checked=True,
                     invariant_checks=tuple((inv, has_test) for inv in INVARIANTS))
        result = self.run_expand(ba, fld=full)
        self.assertEqual(result.status, "PASS", result.failures)
        self.assertEqual(result.unchecked_invariants, ())

    def test_ma_refusal_never_calls_ba(self) -> None:
        ba, calls = writer("test_golf.py", TEST_FILE)
        prompt_tokens = 1_000
        ka = Ka(max_tokens=10_000, context_window_tokens=1_400, max_output_tokens=100, max_cost=1.0, timeout_s=1.0)
        result = self.run_expand(ba, ka=ka, token_counter=lambda text: prompt_tokens)
        self.assertEqual((result.status, result.stage), ("HONEST_NULL", "ma_guard"))
        self.assertTrue(result.failures[0].startswith("ma_headroom"))
        self.assertEqual(calls, [])
        overflow = Ka(max_tokens=10_000, context_window_tokens=1_000, max_output_tokens=100, max_cost=1.0,
                      timeout_s=1.0)
        result = self.run_expand(ba, ka=overflow, token_counter=lambda text: prompt_tokens)
        self.assertTrue(any(f.startswith("ka_budget_overflow") for f in result.failures))
        self.assertEqual(calls, [])
        self.assertEqual(self.last()["payload"]["end_stage"], "ma_guard")
        with self.assertRaises(EarthError):
            self.run_expand(ba, token_counter=lambda text: True)

    def test_budget_overrun_after_ba(self) -> None:
        for kw, needle in (({"tokens": 5_000}, "max_output_tokens"), ({"cost": 9.0}, "max_cost")):
            ba, _ = writer("test_golf.py", TEST_FILE, **kw)
            with self.subTest(kw=kw):
                result = self.run_expand(ba)
                self.assertEqual(result.status, "HONEST_NULL")
                self.assertTrue(any(f.startswith("budget_exceeded") and needle in f for f in result.failures))

    def test_worker_failures(self) -> None:
        def raises(task: BaTask) -> BaUsage:
            raise ValueError("model unavailable")
        cases = [
            (raises, "worker_error: ValueError: model unavailable"),
            (lambda t: BaUsage(True, 0.0), "worker_usage_invalid: output_tokens True"),     # type: ignore
            (lambda t: BaUsage(1, float("nan")), "worker_usage_invalid: cost nan"),
            (lambda t: "done", "worker_usage_invalid: Ba returned str"),
        ]
        for ba, prefix in cases:
            with self.subTest(prefix=prefix):
                result = self.run_expand(ba)
                self.assertEqual((result.status, result.stage), ("HONEST_NULL", "worker"))
                self.assertTrue(result.failures[0].startswith(prefix), result.failures)
        dict_usage = self.run_expand(lambda t: (open(os.path.join(t.staging_dir, "test_d.py"), "w",
                                                     encoding="utf-8").close(), {"output_tokens": 1, "cost": 0})[1])
        self.assertEqual(dict_usage.failures, ("check_failed: texture:unit_tests: test_d.py: empty",))

    def test_timeout_is_honest_null(self) -> None:
        release = threading.Event()

        def slow(task: BaTask) -> BaUsage:
            release.wait(10)
            return BaUsage(1, 0.0)
        self.addCleanup(release.set)
        ka = Ka(**{**WIDE, "timeout_s": 0.2})
        result = self.run_expand(slow, ka=ka)
        release.set()
        self.assertEqual((result.status, result.stage), ("HONEST_NULL", "worker"))
        self.assertTrue(result.failures[0].startswith("timeout"))

    def test_textures(self) -> None:
        ok = Field(checks=(FravashiCheck("any", lambda s: True),), kill_criteria=("k",))
        cases = [
            ("python_code", "m.py", "def f(:\n", "SyntaxError"),
            ("python_code", "m.ts", "export const a = 1;\n", "suffix .ts"),
            ("unit_tests", "test_m.py", "x = 1\n", "no test function"),
            ("json_scene", "s.json", "[1, 2]", "not a JSON object"),
            ("json_scene", "s.json", '{"a": NaN}', "non-finite"),
            ("typescript_code", "m.ts", "export function f() {\n", "unbalanced"),
            ("markdown_spec", "spec.md", "no heading here\n", "no Markdown heading"),
        ]
        for texture, name, text, needle in cases:
            with self.subTest(texture=texture, name=name):
                ba, _ = writer(name, text)
                result = self.run_expand(ba, fld=ok, texture=texture)
                self.assertEqual(result.status, "HONEST_NULL")
                self.assertIn(needle, result.failures[0])
        good = [("python_code", "m.py", "X = 1\n"), ("typescript_code", "m.ts", "export const A = '{';\n"),
                ("markdown_spec", "spec.md", "# Spec\n"), ("json_scene", "s.json", '{"scene": []}')]
        for texture, name, text in good:
            with self.subTest(texture=texture, good=True):
                ba, _ = writer(name, text)
                self.assertEqual(self.run_expand(ba, fld=ok, texture=texture).status, "PASS")
        with self.assertRaises(EarthError):
            self.run_expand(writer("a.py", "x")[0], texture="binary_blob")

    def test_promotion_never_overwrites(self) -> None:
        out = self.path("out")
        os.mkdir(out)
        existing = os.path.join(out, "test_golf.py")
        with open(existing, "wb") as fh:
            fh.write(b"keep me")
        ba, _ = writer("test_golf.py", TEST_FILE)
        result = self.run_expand(ba, promote_dir=out)
        self.assertEqual((result.status, result.stage), ("HONEST_NULL", "promotion"))
        self.assertEqual(self.read(existing), b"keep me")


class ContractValidation(EarthCase):
    def test_spectrum_refusals(self) -> None:
        for paths in (("/abs/golf.py",), ("../golf.py",), ("src/./golf.py",), (), ("a.py", "a.py"),
                      tuple(f"f{i}.py" for i in range(33))):
            with self.subTest(paths=paths), self.assertRaises(EarthError):
                Spectrum(self.dir, paths, "x")
        with self.assertRaises(EarthError):
            Spectrum(self.dir, "src/golf.py", "x")                                # type: ignore[arg-type]
        with self.assertRaisesRegex(EarthError, "directory"):
            Spectrum(self.dir, ("src",), "x").read()
        with self.assertRaisesRegex(EarthError, "does not exist"):
            Spectrum(self.dir, ("src/missing.py",), "x").read()

    def test_field_refusals(self) -> None:
        check = FravashiCheck("c", has_test)
        for kwargs in ({"checks": (), "kill_criteria": ("k",)}, {"checks": (check,), "kill_criteria": ()},
                       {"checks": (check, check), "kill_criteria": ("k",)},
                       {"checks": [check], "kill_criteria": ("k",)},
                       {"checks": (check,), "kill_criteria": (" ",)},
                       {"checks": (check,), "kill_criteria": ("k",), "require_all_invariants_checked": 1}):
            with self.subTest(kwargs=kwargs), self.assertRaises(EarthError):
                Field(**kwargs)                                                   # type: ignore[arg-type]
        with self.assertRaises(EarthError):
            FravashiCheck("c", "not callable")                                    # type: ignore[arg-type]
        a = Field(checks=(check,), kill_criteria=("k",))
        b = Field(checks=(check,), kill_criteria=("k2",))
        self.assertNotEqual(a.fingerprint(), b.fingerprint())
        self.assertEqual(a.fingerprint(), Field(checks=(check,), kill_criteria=("k",)).fingerprint())
        with self.assertRaises(EarthError):
            Ren("", "golf")
