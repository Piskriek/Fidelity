"""Bob telemetry tests (Guna axes, circuit breaker, Jubilee) and the full Venus -> Earth -> Bob round trip."""
from __future__ import annotations

import os

from bob.telemetry import (
    BobError, BreakerConfig, GunaReading, HistoryEntry, compute_clarity, compute_drag, evaluate_breaker, observe,
    observe_expand, run_jubilee,
)
from earth.expand import BaTask, BaUsage, Field, FravashiCheck, Ka, Ren, Spectrum, expand, record_kintsugi_regression
from neptune.ledger import EVENT_TYPES, LedgerError, append_event, verify_chain
from pluto import archive as pa
from pluto.archive import create_live, verify_live
from schemas.primitives import sha256_hex
from schemas.saturn_cartridge import parse_cartridge_bytes, read_verified_cartridge, serialize_cartridge
from tests.janus2_support import COURSE_TS, GOLF_PY, JanusCase, isnad
from tests.janus_support import ISNAD, make_cartridge
from venus.reduce import reduce_to_cartridge

NAN, INF = float("nan"), float("inf")


class Axes(JanusCase):
    def test_reading_rejects_bool_nan_inf_and_out_of_range(self) -> None:
        for bad in (True, False, NAN, INF, -INF, -0.1, 1.0001, "0.5", None):
            with self.subTest(axis="clarity", bad=bad), self.assertRaises(BobError):
                GunaReading(bad, 0, 0.0)                                          # type: ignore[arg-type]
        for bad in (True, False, -1, 1.0, "1", None):
            with self.subTest(axis="churn", bad=bad), self.assertRaises(BobError):
                GunaReading(0.5, bad, 0.0)                                        # type: ignore[arg-type]
        for bad in (True, False, NAN, INF, -1.0, "1", None):
            with self.subTest(axis="drag", bad=bad), self.assertRaises(BobError):
                GunaReading(0.5, 0, bad)                                          # type: ignore[arg-type]
        ok = GunaReading(1, 0, 0)
        self.assertEqual((ok.clarity, ok.drag), (1.0, 0.0))
        self.assertIs(type(ok.clarity), float)

    def test_zero_delta_drag_guard(self) -> None:                                # Check 5
        self.assertEqual(compute_drag(500, 0), (500.0, True))
        self.assertEqual(compute_drag(0, 0), (0.0, True))
        self.assertEqual(compute_drag(500, 4), (125.0, False))
        for cost, deltas in ((NAN, 1), (INF, 1), (-1, 1), (True, 1), (1, True), (1, -1), (1, 1.0)):
            with self.subTest(cost=cost, deltas=deltas), self.assertRaises(BobError):
                compute_drag(cost, deltas)                                        # type: ignore[arg-type]

    def test_clarity(self) -> None:
        self.assertEqual(compute_clarity(0, 0), 0.0)                              # no evidence, no clarity
        self.assertEqual(compute_clarity(3, 4), 0.75)
        for passed, total in ((5, 4), (-1, 2), (True, 2), (1, 2.0)):
            with self.subTest(passed=passed, total=total), self.assertRaises(BobError):
                compute_clarity(passed, total)                                    # type: ignore[arg-type]


class Breaker(JanusCase):
    def test_pure_rules_and_boundaries(self) -> None:
        cfg = BreakerConfig(max_churn=3, max_drag=100.0, max_consecutive_null=3)
        self.assertFalse(evaluate_breaker(GunaReading(1.0, 3, 100.0), "PASS", [], cfg).tripped)   # == is ok
        churn = evaluate_breaker(GunaReading(1.0, 4, 0.0), "PASS", [], cfg)
        self.assertEqual(churn.reasons, ("churn 4 > max_churn 3",))
        self.assertIn("HALT", churn.recommendation)
        self.assertEqual(evaluate_breaker(GunaReading(1.0, 0, 100.5), "PASS", [], cfg).reasons,
                         ("drag 100.5 > max_drag 100.0",))
        nulls = [HistoryEntry("HONEST_NULL", 0.5), HistoryEntry("HONEST_NULL", 0.5)]
        stuck = evaluate_breaker(GunaReading(0.5, 0, 0.0), "HONEST_NULL", nulls, cfg)
        self.assertTrue(stuck.tripped)
        self.assertEqual(stuck.null_streak, 3)
        improving = evaluate_breaker(GunaReading(0.75, 0, 0.0), "HONEST_NULL", nulls, cfg)
        self.assertFalse(improving.tripped)                                       # clarity gain: keep going
        broken = evaluate_breaker(GunaReading(0.5, 0, 0.0), "HONEST_NULL",
                                  [HistoryEntry("HONEST_NULL", 0.5), HistoryEntry("PASS", 1.0),
                                   HistoryEntry("HONEST_NULL", 0.5)], cfg)
        self.assertEqual(broken.null_streak, 2)
        self.assertFalse(broken.tripped)
        for bad in ({"max_churn": True}, {"max_churn": -1}, {"max_drag": NAN}, {"max_drag": -1.0},
                    {"max_consecutive_null": 0}, {"max_consecutive_null": True}):
            with self.subTest(bad=bad), self.assertRaises(BobError):
                BreakerConfig(**bad)                                              # type: ignore[arg-type]
        with self.assertRaises(BobError):
            evaluate_breaker(GunaReading(0.5, 0, 0.0), "MAYBE", [], cfg)          # type: ignore[arg-type]

    def test_pass12_spinning_trips_and_never_touches_the_cartridge(self) -> None:
        create_live(self.cart, serialize_cartridge(make_cartridge()), self.ledger, 0, ISNAD)
        before = self.read(self.cart)
        tripped_at: list[int] = []
        for attempt in range(1, 13):                                              # a Pass-12 style loop
            obs = observe(self.ledger, subject="golf:unit_tests", run_id=f"run-{attempt}", status="HONEST_NULL",
                          clarity=0.5, cost=1_000, verified_deltas=0)
            self.assertEqual(obs.reading.churn, attempt - 1)
            self.assertTrue(obs.reading.zero_delta)
            self.assertEqual(obs.reading.drag, 1000.0)
            if obs.decision.tripped:
                tripped_at.append(attempt)
                self.assertIsNotNone(obs.breaker_event)
        self.assertEqual(tripped_at[0], 3)                                        # 3 nulls without clarity gain
        self.assertEqual(tripped_at, list(range(3, 13)))
        rows = self.rows()
        breaker_rows = [r for r in rows if r["event_type"] == "circuit_breaker_tripped"]
        self.assertEqual(len(breaker_rows), 10)
        self.assertIn("churn 4 > max_churn 3", breaker_rows[2]["payload"]["reasons"])       # attempt 5
        self.assertEqual(self.read(self.cart), before)                            # observer only
        verify_live(self.cart, self.ledger)
        other = observe(self.ledger, subject="golf:markdown_spec", run_id="r", status="PASS", clarity=1.0,
                        cost=10, verified_deltas=1)
        self.assertEqual(other.reading.churn, 0)                                  # history is per subject
        self.assertFalse(other.decision.tripped)

    def test_observe_refusals_write_nothing(self) -> None:
        append_event(self.ledger, "honest_null", {}, long_count=0)
        before = self.read(self.ledger)
        for kw in ({"clarity": True}, {"clarity": NAN}, {"cost": INF}, {"verified_deltas": -1},
                   {"status": "OK"}, {"subject": " "}):
            args = dict(subject="s", run_id="r", status="PASS", clarity=1.0, cost=1.0, verified_deltas=1)
            args.update(kw)
            with self.subTest(kw=kw), self.assertRaises(BobError):
                observe(self.ledger, **args)                                      # type: ignore[arg-type]
        self.assertEqual(self.read(self.ledger), before)


class NeptuneAdditions(JanusCase):
    def test_new_events_are_allowed_but_untracked(self) -> None:
        for event in ("expand_passed", "telemetry_recorded", "circuit_breaker_tripped", "jubilee_completed"):
            self.assertIn(event, EVENT_TYPES)
            self.assertNotIn(event, pa._TRACKED_EVENTS)
        self.assertEqual(pa._TRACKED_EVENTS, frozenset({"cartridge_created", "archive_created",
                                                        "cartridge_evolved", "commentary_appended"}))
        create_live(self.cart, serialize_cartridge(make_cartridge()), self.ledger, 0, ISNAD)
        live = pa.canonical_live_path(self.cart)
        for event in ("expand_passed", "telemetry_recorded", "circuit_breaker_tripped", "jubilee_completed"):
            append_event(self.ledger, event, {"live_path": live, "new_sha256": "0" * 64}, long_count=0)
        verify_live(self.cart, self.ledger)                                       # replay ignored them


class Jubilee(JanusCase):
    def make_live(self, name: str, cid: str, *, commentary: int = 0, pointers: list | None = None) -> str:
        path = self.path(name)
        log = [{"long_count": 0, "type": "audit", "note": f"audit pass {i}"} for i in range(commentary)]
        cartridge = make_cartridge(ren={"cartridge_id": cid, "domain": "golf_manager_2026", "schema_version": "1.0",
                                        "long_count": 0}, commentary_log=log, pointers=pointers or [])
        create_live(path, serialize_cartridge(cartridge), self.ledger, 0, ISNAD, validate_new=parse_cartridge_bytes)
        return path

    def test_prunes_with_archive_and_identical_core(self) -> None:
        live = self.make_live("golf.saturn.json", "golf", commentary=10)
        before_bytes = self.read(live)
        before = read_verified_cartridge(live).cartridge
        report = run_jubilee(self.ledger, archive_dir=self.vault, retention_cap=4)
        self.assertEqual(report.status, "OK")
        (check,) = report.cartridges
        self.assertEqual((check.status, check.pruned), ("verified", 7))
        assert check.archive_path is not None
        self.assertEqual(self.read(check.archive_path), before_bytes)             # zero silent erasure
        after = read_verified_cartridge(live).cartridge
        self.assertEqual(after["core_checksum"], before["core_checksum"])
        self.assertEqual(after["core_invariants"], before["core_invariants"])
        self.assertEqual(after["ren"], before["ren"])
        self.assertEqual(len(after["commentary_log"]), 4)
        self.assertEqual(after["commentary_log"][:3], before["commentary_log"][-3:])
        self.assertTrue(after["commentary_log"][-1]["note"].startswith("jubilee: pruned 7 commentary entries"))
        verify_live(live, self.ledger)
        self.assertEqual(self.events()[-3:], ["archive_created", "commentary_appended", "jubilee_completed"])
        summary = self.rows()[-1]["payload"]
        self.assertEqual(summary["counts"]["commentary_pruned"], 7)
        again = run_jubilee(self.ledger, archive_dir=self.vault, retention_cap=4)  # now within the cap
        self.assertEqual(again.cartridges[0].pruned, 0)
        self.assertEqual(len(os.listdir(self.vault)), 1)
        with self.assertRaises(BobError):
            run_jubilee(self.ledger, archive_dir=self.vault, retention_cap=1)

    def test_ark_pointers_and_degraded_cartridges(self) -> None:
        wellness = self.make_live("wellness.saturn.json", "wellness-core")
        well_sha = verify_live(wellness, self.ledger).sha256
        well_core = read_verified_cartridge(wellness).cartridge["core_checksum"]
        self.make_live("golf.saturn.json", "golf", pointers=[
            {"target_cartridge": "wellness-core", "sha256": well_sha, "relation": "sibling"},
            {"target_cartridge": "wellness-core", "sha256": well_core, "relation": "core-sibling"},
            {"target_cartridge": "wellness-core", "sha256": "1" * 64, "relation": "stale"},
            {"target_cartridge": "ghost", "sha256": "2" * 64, "relation": "missing"},
        ])
        tampered = self.make_live("tour.saturn.json", "tour", commentary=9)
        with open(tampered, "ab") as fh:
            fh.write(b" ")
        tampered_bytes = self.read(tampered)
        gone = self.make_live("gone.saturn.json", "gone")
        os.chmod(gone, 0o666)
        os.unlink(gone)

        report = run_jubilee(self.ledger, archive_dir=self.vault, retention_cap=4)
        self.assertEqual(report.status, "DEGRADED")
        by_name = {os.path.basename(c.live_path): c for c in report.cartridges}
        self.assertEqual(by_name["gone.saturn.json"].status, "missing")
        self.assertEqual(by_name["tour.saturn.json"].status, "failed")
        self.assertEqual(by_name["tour.saturn.json"].pruned, 0)                    # never prune unverified bytes
        self.assertEqual(self.read(tampered), tampered_bytes)
        statuses = [(p.relation, p.status, p.match) for p in by_name["golf.saturn.json"].pointers]
        self.assertEqual(statuses, [("sibling", "ok", "file_sha256"), ("core-sibling", "ok", "core_checksum"),
                                    ("stale", "drifted", "none"), ("missing", "missing", "none")])
        counts = self.rows()[-1]["payload"]["counts"]
        self.assertEqual((counts["tracked"], counts["verified"], counts["missing"], counts["failed"],
                          counts["pointers_ok"], counts["pointers_flagged"]), (4, 2, 1, 1, 2, 2))
        self.assertEqual(os.listdir(self.vault), [])

    def test_pointer_dir_fallback(self) -> None:
        cold = make_cartridge(ren={"cartridge_id": "cold", "domain": "d", "schema_version": "1.0", "long_count": 0})
        ark = self.path("ark")
        os.mkdir(ark)
        cold_bytes = serialize_cartridge(cold)
        with open(os.path.join(ark, "cold.saturn.json"), "wb") as fh:
            fh.write(cold_bytes)
        self.make_live("golf.saturn.json", "golf", pointers=[
            {"target_cartridge": "cold", "sha256": sha256_hex(cold_bytes), "relation": "ark-pair"},
            {"target_cartridge": "../escape", "sha256": "3" * 64, "relation": "bad"},
        ])
        report = run_jubilee(self.ledger, archive_dir=self.vault, pointer_dir=ark)
        self.assertEqual([(p.status, p.match) for p in report.cartridges[0].pointers],
                         [("ok", "file_sha256"), ("invalid_target", "none")])

    def test_broken_chain_raises_and_writes_nothing(self) -> None:
        self.make_live("golf.saturn.json", "golf", commentary=10)
        with open(self.ledger, "ab") as fh:
            fh.write(b"torn")
        torn = self.read(self.ledger)
        with self.assertRaises(LedgerError):
            run_jubilee(self.ledger, archive_dir=self.vault, retention_cap=4)
        self.assertEqual(self.read(self.ledger), torn)
        self.assertEqual(os.listdir(self.vault), [])


class RoundTrip(JanusCase):
    """Venus (.py + .ts) -> Saturn -> Pluto -> Neptune -> Earth -> Bob, including idempotent re-reduce."""

    def test_full_round_trip(self) -> None:
        self.put("src/golf.py", GOLF_PY)
        self.put("src/course.ts", COURSE_TS)
        args = dict(cartridge_path=self.cart, ledger_path=self.ledger, archive_dir=self.vault,
                    cartridge_id="golf-manager-core", domain="golf_manager_2026", isnad=isnad(), root=self.dir,
                    test_log="Ran 101 tests in 3.2s\n\nOK\n", diff_text="+++ b/src/course.ts\n")
        venus = reduce_to_cartridge([self.src], **args)                          # type: ignore[arg-type]
        self.assertEqual(venus.status, "created")
        self.assertEqual(reduce_to_cartridge([self.src], **args).status, "unchanged")  # type: ignore[arg-type]
        ts_invariant = "src/course.ts :: export function holePar( hole: Hole, fallback: number = 4, ): number"
        self.assertIn(ts_invariant, venus.cartridge["core_invariants"])

        def ba(task: BaTask) -> BaUsage:
            self.assertIn(ts_invariant, task.element["core_invariants"])
            with open(os.path.join(task.staging_dir, "holePar.test.ts"), "w", encoding="utf-8",
                      newline="\n") as fh:
                fh.write("import { holePar } from './course';\nexport function testPar(): boolean {\n"
                         "  return holePar({ number: 1, par: 4 }) === 4;\n}\n")
            return BaUsage(120, 0.002)

        def mentions_holepar(staged):
            return any(b"holePar" in data for data in staged.files.values())

        def par_window(staged):
            return (b"=== 4" in staged.files["holePar.test.ts"], "checks a par inside 3..5")

        fld = Field(checks=(FravashiCheck("mentions_holePar", mentions_holepar),), kill_criteria=("no holePar test",),
                    invariant_checks=((ts_invariant, par_window),))
        spectrum = Spectrum(self.dir, ("src/course.ts",), "holePar regression test")
        ka = Ka(max_tokens=50_000, context_window_tokens=50_000, max_output_tokens=2_000, max_cost=0.5,
                timeout_s=5.0)
        passed = expand(Ren("rt-1", "golf-manager-core"), self.cart, ka, ba, spectrum, "typescript_code", fld,
                        ledger_path=self.ledger)
        self.assertEqual(passed.status, "PASS", passed.failures)
        obs = observe_expand(self.ledger, passed)
        self.assertEqual((obs.reading.clarity, obs.reading.churn, obs.decision.tripped), (1.0, 0, False))
        self.assertEqual(obs.reading.drag, float(passed.prompt_tokens + 120))

        strict = Field(checks=(FravashiCheck("needs_python", lambda s: any(k.endswith(".py") for k in s.files)),),
                       kill_criteria=("not python",))
        failed = expand(Ren("rt-2", "golf-manager-core"), self.cart, ka, ba, spectrum, "typescript_code", strict,
                        ledger_path=self.ledger)
        self.assertEqual(failed.status, "HONEST_NULL")
        obs2 = observe_expand(self.ledger, failed)
        self.assertEqual((obs2.reading.churn, obs2.reading.clarity, obs2.reading.zero_delta), (1, 0.5, True))
        core = read_verified_cartridge(self.cart).cartridge["core_checksum"]
        record_kintsugi_regression(failed, self.ledger, archive_dir=self.vault)
        self.assertEqual(read_verified_cartridge(self.cart).cartridge["core_checksum"], core)

        jubilee = run_jubilee(self.ledger, archive_dir=self.vault)
        self.assertEqual(jubilee.status, "OK")
        head = verify_chain(self.ledger)
        self.assertEqual(self.events(), [
            "cartridge_created", "expand_passed", "telemetry_recorded", "honest_null", "telemetry_recorded",
            "archive_created", "commentary_appended", "jubilee_completed"])
        self.assertEqual(head.seq, 8)
        self.assertEqual(reduce_to_cartridge([self.src], **args).status, "unchanged")  # type: ignore[arg-type]
        self.assertEqual(read_verified_cartridge(self.cart).cartridge["commentary_log"][-1]["type"],
                         "kintsugi_regression")
