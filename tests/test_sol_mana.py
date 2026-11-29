"""Phase 4: earned Mana tiers (sol/mana.py), derived read-only from a verified Neptune chain."""
from __future__ import annotations

import os
from typing import Any

from bob.telemetry import BreakerConfig, observe, run_jubilee
from neptune.ledger import append_event, verify_chain
from sol.mana import (
    CHORUS_EVOLVE, LOCAL_EVOLVE, SANDBOX_ONLY, capabilities, evaluate_mana, record_demotion,
)
from tests.janus_support import TempDirCase


class ManaCase(TempDirCase):
    def setUp(self) -> None:
        super().setUp()
        self.ledger = self.path("ledger.jsonl")
        self.n = 0

    def outcome(self, status: str = "PASS", *, family: str = "fam_a", clarity: float = 1.0, regressions: int = 0,
                retry: bool = False, config: BreakerConfig = BreakerConfig()) -> Any:
        self.n += 1
        subject = f"sol.task:T{self.n if not retry else self.n - 1}"
        return observe(self.ledger, subject=subject, run_id=f"run{self.n}", status=status, clarity=clarity,
                       cost=100.0, verified_deltas=1 if status == "PASS" else 0, config=config,
                       extra={"sol_phase4": "task_outcome", "task_id": subject[9:], "contract_family": family,
                              "workflow_id": "w", "phase": "live", "sentinel_regressions": regressions})

    def event(self, kind: str) -> None:
        append_event(self.ledger, "honest_null", {"stage": "sol.evolve", "kind": kind, "summary": f"test {kind}"},
                     long_count=0)


class TierTests(ManaCase):
    def test_empty_ledger_is_sandbox_only(self) -> None:
        mana = evaluate_mana(self.ledger)
        self.assertEqual((mana.tier, mana.name, mana.ledger_ok), (SANDBOX_ONLY, "SANDBOX_ONLY", True))
        self.assertFalse(os.path.exists(self.ledger))           # read-only: nothing was created

    def test_three_consecutive_qualifying_passes_earn_tier_one(self) -> None:
        self.outcome()
        self.outcome()
        self.assertEqual(evaluate_mana(self.ledger).tier, SANDBOX_ONLY)
        self.outcome()
        mana = evaluate_mana(self.ledger)
        self.assertEqual((mana.tier, mana.streak), (LOCAL_EVOLVE, 3))

    def test_non_qualifying_outcomes_reset_the_streak(self) -> None:
        for status, kw in (("HONEST_NULL", {}), ("PASS", {"clarity": 0.84})):
            with self.subTest(status=status, kw=kw):
                self.outcome(), self.outcome()
                self.outcome(status, **kw)
                self.outcome()
                self.assertEqual(evaluate_mana(self.ledger).streak, 1)
        self.outcome()
        self.outcome(retry=True)                                 # same subject again: churn 1
        self.assertEqual(evaluate_mana(self.ledger).streak, 0)

    def test_tier_two_needs_six_passes_two_families_and_jubilee_ok(self) -> None:
        for _ in range(6):
            self.outcome(family="fam_a")
        self.assertEqual(evaluate_mana(self.ledger).tier, LOCAL_EVOLVE)     # one family, no Jubilee
        run_jubilee(self.ledger, archive_dir=self.dir)
        self.assertEqual(evaluate_mana(self.ledger).tier, LOCAL_EVOLVE)     # still one family
        self.outcome(family="fam_b")
        mana = evaluate_mana(self.ledger)
        self.assertEqual((mana.tier, mana.families_since_demotion), (CHORUS_EVOLVE, ("fam_a", "fam_b")))
        append_event(self.ledger, "jubilee_completed", {"status": "DEGRADED"}, long_count=0)
        self.assertEqual(evaluate_mana(self.ledger).tier, LOCAL_EVOLVE)

    def test_capabilities_per_tier(self) -> None:
        self.assertEqual(capabilities(0)["candidates_per_failure"], 1)
        self.assertEqual(capabilities(0)["max_cartridges_per_promotion"], 1)
        self.assertEqual(capabilities(1)["candidates_per_failure"], 2)
        self.assertEqual(capabilities(2)["max_cartridges_per_promotion"], 3)
        self.assertTrue(all(capabilities(t)["chorus_required"] for t in (0, 1, 2)))
        with self.assertRaises(Exception):
            capabilities(3)


class DemotionTests(ManaCase):
    def earn_tier_one(self) -> None:
        for _ in range(3):
            self.outcome()
        self.assertEqual(evaluate_mana(self.ledger).tier, LOCAL_EVOLVE)

    def test_sentinel_regression_and_chorus_dissent_demote_at_once(self) -> None:
        for kind in ("sentinel_regression", "chorus_dissent"):
            with self.subTest(kind=kind):
                self.earn_tier_one()
                self.event(kind)
                mana = evaluate_mana(self.ledger)
                self.assertEqual((mana.tier, mana.streak, mana.passes_since_demotion), (SANDBOX_ONLY, 0, 0))
                self.assertIn(kind, mana.demotions[-1].reason)

    def test_outcome_with_a_sentinel_regression_demotes(self) -> None:
        self.earn_tier_one()
        self.outcome(regressions=1)
        self.assertEqual(evaluate_mana(self.ledger).tier, SANDBOX_ONLY)

    def test_breaker_trip_demotes(self) -> None:
        self.earn_tier_one()
        obs = self.outcome("PASS", config=BreakerConfig(max_drag=1.0))     # drag 100 > 1: trips
        self.assertTrue(obs.decision.tripped)
        mana = evaluate_mana(self.ledger)
        self.assertEqual(mana.tier, SANDBOX_ONLY)
        self.assertIn("circuit_breaker_tripped", mana.demotions[-1].reason)

    def test_ledger_tamper_fails_closed(self) -> None:
        self.earn_tier_one()
        with open(self.ledger, "rb") as fh:
            data = fh.read()
        with open(self.ledger, "wb") as fh:
            fh.write(data.replace(b'"PASS"', b'"PASs"', 1))
        mana = evaluate_mana(self.ledger)
        self.assertEqual((mana.tier, mana.ledger_ok), (SANDBOX_ONLY, False))
        self.assertIn("ledger_tamper", mana.demotions[0].reason)

    def test_unrelated_and_audit_rows_are_ignored(self) -> None:
        self.earn_tier_one()
        append_event(self.ledger, "honest_null", {"stage": "earth.expand", "kind": "chorus_dissent"}, long_count=0)
        observe(self.ledger, subject="other:subject", run_id="x", status="HONEST_NULL", clarity=0.0, cost=1.0,
                verified_deltas=0)
        self.event("candidate_failed_target")
        self.event("mana_demotion")
        self.assertEqual(evaluate_mana(self.ledger).tier, LOCAL_EVOLVE)

    def test_malformed_task_outcome_fails_closed(self) -> None:
        self.earn_tier_one()
        observe(self.ledger, subject="sol.task:bad", run_id="b", status="PASS", clarity=1.0, cost=1.0,
                verified_deltas=1, extra={"sol_phase4": "task_outcome"})
        self.assertEqual(evaluate_mana(self.ledger).tier, SANDBOX_ONLY)

    def test_record_demotion_only_on_a_drop(self) -> None:
        self.earn_tier_one()
        before = evaluate_mana(self.ledger)
        self.assertIsNone(record_demotion(self.ledger, before, before, context="no drop"))
        self.event("chorus_dissent")
        after = evaluate_mana(self.ledger)
        row = record_demotion(self.ledger, before, after, context="dissent")
        self.assertIsNotNone(row)
        assert row is not None
        self.assertEqual(row["payload"]["kind"], "mana_demotion")
        self.assertIn("LOCAL_EVOLVE -> SANDBOX_ONLY", row["payload"]["summary"])
        self.assertEqual(verify_chain(self.ledger).seq, row["seq"])
        self.assertEqual(evaluate_mana(self.ledger).tier, SANDBOX_ONLY)   # the audit row itself changes nothing


if __name__ == "__main__":
    import unittest
    unittest.main()
