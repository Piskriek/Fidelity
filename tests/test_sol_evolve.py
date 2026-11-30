"""Phase 4: localized Skill Cartridges, the structural router and the Kintsugi anti-regression loop (sol/evolve.py).

Hermetic: the Mars trial, distiller and referee are deterministic fakes (no model, no subprocess).
"""
from __future__ import annotations

import os
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from neptune.ledger import verify_chain
from pluto.archive import verify_live
from schemas.primitives import read_regular_bytes, sha256_hex
from schemas.saturn_cartridge import read_verified_cartridge
from sol.council import ReviewContext, VoiceVerdict
from sol.evolve import (
    INDEX_ID, MAX_NEW_RULES, Attempt, EvolveError, RouteError, SkillKey, SkillWorkspace, parse_route_header,
    registered_sentinels, route_skill_cartridge, train_step, validate_rules,
)
from sol.mana import LOCAL_EVOLVE, evaluate_mana
from tests.janus_support import TempDirCase

KEY_A = SkillKey("ledger_settlement", "contract_a")
KEY_B = SkillKey("ledger_settlement", "contract_b")


@dataclass(frozen=True)
class FakeTask:
    task_id: str
    contract_family: str
    workflow_id: str
    needs: tuple[str, ...] = ()                  # memory substrings required to pass
    breaks_on: tuple[str, ...] = ()              # memory substrings that make it fail


def task(tid: str, key: SkillKey = KEY_A, needs: Sequence[str] = (), breaks_on: Sequence[str] = ()) -> FakeTask:
    return FakeTask(tid, key.contract_family, key.workflow_id, tuple(needs), tuple(breaks_on))


class Fakes:
    def __init__(self, rules: Sequence[Any] = (("fix rounding",),), approve: bool = True,
                 rationale: str = "general convention", approvals: Sequence[bool] = ()) -> None:
        self.rules = [r if isinstance(r, BaseException) else list(r) for r in rules]
        self.approve, self.rationale = approve, rationale
        self.approvals = list(approvals)             # per-review verdicts (falls back to ``approve``)
        self.trials: list[tuple[str, tuple[str, ...]]] = []
        self.distills: list[tuple[str, tuple[str, ...]]] = []
        self.reviews: list[ReviewContext] = []
        self.tasks: dict[str, FakeTask] = {}
        self.refused: list[tuple[str, ...]] = []

    def trial(self, t: FakeTask, memory: tuple[str, ...]) -> Attempt:
        self.trials.append((t.task_id, memory))
        text = "\n".join(memory)
        ok = all(n in text for n in t.needs) and not any(b in text for b in t.breaks_on)
        return Attempt(ok, 3 if ok else 1, 3, () if ok else ({"case": 2, "expected": {"ok": 1}, "got": {"ok": 0}},),
                       "def f(): pass\n", 120)

    def distill(self, t: FakeTask, rules: tuple[str, ...], failed: Attempt, refused: tuple[str, ...]) -> list[str]:
        self.distills.append((t.task_id, rules))
        self.refused.append(refused)
        nxt = self.rules.pop(0) if self.rules else ["nothing new"]
        if isinstance(nxt, BaseException):           # e.g. a distiller call that failed
            raise nxt
        return nxt

    def referee(self, ctx: ReviewContext) -> VoiceVerdict:
        self.reviews.append(ctx)
        ok = self.approvals.pop(0) if self.approvals else self.approve
        return VoiceVerdict("B", True, ok, "none" if ok else "overfit", self.rationale)

    def lookup(self, tid: str) -> FakeTask:
        return self.tasks[tid]


class EvolveCase(TempDirCase):
    def setUp(self) -> None:
        super().setUp()
        self.ws = SkillWorkspace(self.path("ws"), run_id="unit")
        self.ws.init()

    def step(self, fakes: Fakes, t: FakeTask) -> Any:
        fakes.tasks[t.task_id] = t
        return train_step(self.ws, t, preconditions=f"task.workflow == {t.contract_family}/{t.workflow_id}",
                          trial=fakes.trial, distill=fakes.distill, referee=fakes.referee, task_lookup=fakes.lookup)

    def rows(self) -> list[Any]:
        out: list[Any] = []
        verify_chain(self.ws.ledger_path, visit=out.append)
        return out

    def kinds(self) -> list[str]:
        return [r["payload"].get("kind") for r in self.rows()
                if r["event_type"] == "honest_null" and r["payload"].get("stage") == "sol.evolve"]

    def file_sha(self, key: SkillKey) -> str:
        return sha256_hex(read_regular_bytes(self.ws.path_for(key.cartridge_id), max_bytes=1 << 20))


class RouterTests(EvolveCase):
    def test_seed_routes_with_empty_memory_and_a_strict_header(self) -> None:
        fakes = Fakes()
        self.step(fakes, task("A1"))                  # passes with no needs: seed created, untouched
        mounted = route_skill_cartridge(self.ws, KEY_A)
        self.assertEqual(mounted.memory(), ())
        header = parse_route_header(mounted.cartridge["core_invariants"])
        self.assertEqual((header["contract_family"], header["workflow_id"]), ("ledger_settlement", "contract_a"))
        verify_live(mounted.path, self.ws.ledger_path)
        verify_live(self.ws.index_path, self.ws.ledger_path)

    def test_overlapping_vocabulary_contracts_never_collide(self) -> None:
        fakes = Fakes(rules=[["ledger settlement totals: round half-down, reject duplicate ids"],
                             ["ledger settlement totals: round half-even, merge duplicate ids"]])
        self.assertEqual(self.step(fakes, task("A1", KEY_A, needs=["half-down"])).status, "PROMOTED")
        a_sha = self.file_sha(KEY_A)
        # B1 is first tried with contract_b's own (empty) memory: the overlapping contract_a rule never leaks in
        self.assertEqual(self.step(fakes, task("B1", KEY_B, needs=["half-even"], breaks_on=["half-down"])).status,
                         "PROMOTED")
        self.assertEqual(fakes.trials[-2], ("B1", ()))
        self.assertEqual(self.file_sha(KEY_A), a_sha)                  # B's promotion never touched A's bytes
        a = route_skill_cartridge(self.ws, KEY_A)
        b = route_skill_cartridge(self.ws, KEY_B)
        self.assertEqual(a.rules, ("ledger settlement totals: round half-down, reject duplicate ids",))
        self.assertEqual(b.rules, ("ledger settlement totals: round half-even, merge duplicate ids",))
        self.assertTrue(all("half-even" not in line for line in a.memory()))
        self.assertTrue(all("half-down" not in line for line in b.memory()))

    def test_unknown_key_is_refused(self) -> None:
        with self.assertRaises(RouteError):
            route_skill_cartridge(self.ws, SkillKey("wire_protocol", "frame_v1"))

    def test_tampered_skill_bytes_are_refused(self) -> None:
        self.step(Fakes(), task("A1"))
        path = self.ws.path_for(KEY_A.cartridge_id)
        with open(path, "rb") as fh:
            data = fh.read()
        os.chmod(path, 0o666)
        with open(path, "wb") as fh:
            fh.write(data.replace(b"contract_a", b"contract_A", 1))
        with self.assertRaises(RouteError):
            route_skill_cartridge(self.ws, KEY_A)

    def test_header_must_be_exact(self) -> None:
        with self.assertRaises(RouteError):
            parse_route_header(["route:workflow_id=x", "route:contract_family=y", "route:preconditions=z"])
        with self.assertRaises(RouteError):
            parse_route_header(["route:contract_family=a", "route:workflow_id=b", "route:preconditions=c",
                                "route:workflow_id=d"])

    def test_invalid_keys_refused(self) -> None:
        for fam, wf in (("Ledger", "a"), ("a b", "c"), ("x", ""), ("x", "../y")):
            with self.subTest(fam=fam, wf=wf), self.assertRaises(EvolveError):
                SkillKey(fam, wf)


class LoopTests(EvolveCase):
    def test_pass_records_outcome_and_preserves_the_cartridge(self) -> None:
        fakes = Fakes()
        self.step(fakes, task("A0"))
        before = self.file_sha(KEY_A)
        result = self.step(fakes, task("A1"))
        self.assertEqual(result.status, "PASS")
        self.assertEqual(self.file_sha(KEY_A), before)                 # zero needless churn
        self.assertEqual(fakes.distills, [])
        self.assertEqual([s[0] for s in registered_sentinels(self.ws)], ["A0", "A1"])

    def test_failure_heals_through_a_clean_pluto_promotion(self) -> None:
        fakes = Fakes(rules=[["Round cents half-down (ties toward zero)."]])
        prior = self.step(fakes, task("A0")) and self.file_sha(KEY_A)
        result = self.step(fakes, task("A1", needs=["half-down"]))
        self.assertEqual(result.status, "PROMOTED")
        self.assertTrue(result.final_passed)
        mounted = route_skill_cartridge(self.ws, KEY_A)
        self.assertEqual(mounted.rules, ("Round cents half-down (ties toward zero).",))
        self.assertEqual(mounted.cartridge["ren"]["long_count"], 1)
        self.assertIn("healed and promoted", mounted.scars[-1])
        verify_live(mounted.path, self.ws.ledger_path)
        vault = os.listdir(self.ws.vault_dir)
        self.assertTrue(any(prior in name for name in vault))          # prior bytes archived, never erased
        record = result.candidates[0]
        self.assertEqual((record["outcome"], record["sentinels_rerun"], record["sentinel_regressions"]),
                         ("promoted", ["A0"], []))
        self.assertTrue(record["chorus"]["approved"])
        self.assertEqual(fakes.reviews[0].candidate_rules, ("Round cents half-down (ties toward zero).",))
        evolved = [r for r in self.rows() if r["event_type"] == "cartridge_evolved"
                   and r["payload"]["meta"].get("stage") == "sol.evolve.promote"]
        self.assertEqual(len(evolved), 1)
        self.assertEqual(evolved[0]["payload"]["prior_sha256"], prior)

    def test_sentinel_regression_blocks_promotion(self) -> None:
        fakes = Fakes(rules=[["Always merge duplicate ids (fixes A2, breaks A0)."]])
        self.step(fakes, task("A0", breaks_on=["merge duplicate"]))      # registered sentinel
        before = route_skill_cartridge(self.ws, KEY_A)
        result = self.step(fakes, task("A2", needs=["merge"]))
        self.assertEqual(result.status, "HONEST_NULL")
        self.assertFalse(result.final_passed)
        after = route_skill_cartridge(self.ws, KEY_A)
        self.assertEqual(after.cartridge["core_checksum"], before.cartridge["core_checksum"])  # core untouched
        self.assertEqual(after.rules, ())
        self.assertIn("sentinel regression", after.scars[-1])          # permanent Kintsugi scar
        self.assertEqual(result.candidates[0]["outcome"], "sentinel_regression")
        self.assertIn("A0", result.candidates[0]["sentinel_regressions"][0])
        self.assertIn("sentinel_regression", self.kinds())
        self.assertEqual(fakes.reviews, [])                             # Voice B never asked after Voice A refused
        self.assertEqual(evaluate_mana(self.ws.ledger_path).tier, 0)

    def test_sentinels_of_other_cartridges_are_isolated_not_rerun(self) -> None:
        fakes = Fakes(rules=[["Round half-even."]])
        self.step(fakes, task("A0", KEY_A))
        result = self.step(fakes, task("B1", KEY_B, needs=["half-even"]))
        self.assertEqual(result.status, "PROMOTED")
        self.assertEqual(result.candidates[0]["sentinels_isolated"], ["A0"])
        self.assertNotIn(("A0", ("RULE: Round half-even.",)), fakes.trials)

    def test_chorus_dissent_blocks_promotion_and_is_logged(self) -> None:
        fakes = Fakes(rules=[["If amount is 1.015 return 101."]], approve=False,
                      rationale="hard-codes a test case")
        before = self.step(fakes, task("A0")) and route_skill_cartridge(self.ws, KEY_A)
        result = self.step(fakes, task("A1", needs=["1.015"]))
        self.assertEqual(result.status, "HONEST_NULL")
        self.assertEqual(route_skill_cartridge(self.ws, KEY_A).cartridge["core_checksum"],
                         before.cartridge["core_checksum"])
        dissent = [r for r in self.rows() if r["payload"].get("kind") == "chorus_dissent"]
        self.assertEqual(len(dissent), 1)
        self.assertIn("hard-codes a test case", dissent[0]["payload"]["dissent"][0])
        self.assertIn("chorus dissent", route_skill_cartridge(self.ws, KEY_A).scars[-1])

    def test_candidate_that_does_not_flip_the_target_is_refused(self) -> None:
        fakes = Fakes(rules=[["Sort ascending."]])
        result = self.step(fakes, task("A1", needs=["half-down"]))
        self.assertEqual((result.status, result.candidates[0]["outcome"]), ("HONEST_NULL", "candidate_failed_target"))
        self.assertIn("candidate_failed_target", self.kinds())
        self.assertIn("task_failed", self.kinds())
        self.assertEqual(route_skill_cartridge(self.ws, KEY_A).rules, ())

    def test_refused_distiller_output_is_an_honest_null(self) -> None:
        fakes = Fakes(rules=[["x" * 401]])
        result = self.step(fakes, task("A1", needs=["never"]))
        self.assertEqual(result.candidates[0]["outcome"], "distill_refused")
        self.assertIn("promotion_refused", self.kinds())

    def test_earned_tier_one_allows_a_second_candidate(self) -> None:
        fakes = Fakes(rules=[["wrong rule"], ["Round half-down."]])
        for i in range(3):
            self.step(fakes, task(f"A{i}"))
        self.assertEqual(evaluate_mana(self.ws.ledger_path).tier, LOCAL_EVOLVE)
        result = self.step(fakes, task("A9", needs=["half-down"]))
        self.assertEqual(result.status, "PROMOTED")
        self.assertEqual([c["outcome"] for c in result.candidates], ["candidate_failed_target", "promoted"])
        self.assertEqual(fakes.refused[-2], ())                         # the first candidate sees no refusals
        self.assertEqual(len(fakes.refused[-1]), 1)                     # the second sees the first one's refusal
        self.assertIn("wrong rule -> refused", fakes.refused[-1][0])

    def test_cas_refuses_a_concurrent_change(self) -> None:
        fakes = Fakes(rules=[["Round half-down."]])
        self.step(fakes, task("A0"))
        original = fakes.trial

        def racing_trial(t: FakeTask, memory: tuple[str, ...]) -> Attempt:
            if memory and t.task_id == "A1":     # a concurrent writer annotates the cartridge mid-evaluation
                from sol.evolve import _append_scar
                _append_scar(self.ws, route_skill_cartridge(self.ws, KEY_A), "concurrent note")
            return original(t, memory)
        fakes.trial = racing_trial  # type: ignore[method-assign]
        with self.assertRaises(Exception):
            self.step(fakes, task("A1", needs=["half-down"]))
        failed = [r for r in self.rows() if r["event_type"] == "verification_failed"]
        self.assertTrue(failed and "compare-and-swap" in failed[-1]["payload"]["error"])


class RefusalFeedbackTests(EvolveCase):
    """B2: every rejection branch feeds the next candidate a refusal note, so its distiller input always differs
    (a prompt-hash cache can never replay the refused candidate)."""

    def second_candidate(self, fakes: Fakes, target: FakeTask, *, sentinel_breaks: Sequence[str] = ()) -> Any:
        for i, breaks in enumerate([tuple(sentinel_breaks), (), ()]):
            self.step(fakes, task(f"A{i}", breaks_on=breaks))       # three qualifying passes: Tier 1
        self.assertEqual(evaluate_mana(self.ws.ledger_path).tier, LOCAL_EVOLVE)
        result = self.step(fakes, target)
        first, second = fakes.refused[-2], fakes.refused[-1]
        self.assertEqual(first, ())
        self.assertEqual(len(second), 1)
        self.assertNotEqual(first, second)                             # distinct distiller input bytes
        return result, second[0]

    def test_refused_distiller_output_is_fed_back(self) -> None:
        fakes = Fakes(rules=[["x" * 401], ["Round half-down."]])
        result, note = self.second_candidate(fakes, task("A9", needs=["half-down"]))
        self.assertEqual([c["outcome"] for c in result.candidates], ["distill_refused", "promoted"])
        self.assertIn("refused: distiller output not usable", note)
        self.assertIn("401 chars", note)
        self.assertTrue(note.startswith("x" * 50))                    # the refused text itself is shown

    def test_failed_distiller_call_is_fed_back(self) -> None:
        fakes = Fakes(rules=[EvolveError("distiller call failed: MercuryError: timed out"), ["Round half-down."]])
        result, note = self.second_candidate(fakes, task("A9", needs=["half-down"]))
        self.assertEqual([c["outcome"] for c in result.candidates], ["distill_refused", "promoted"])
        self.assertIn("(no usable distiller output)", note)
        self.assertIn("timed out", note)

    def test_sentinel_regression_is_fed_back(self) -> None:
        fakes = Fakes(rules=[["poison fix"], ["clean fix"]])
        result, note = self.second_candidate(fakes, task("A9", needs=["fix"]), sentinel_breaks=["poison"])
        self.assertEqual([c["outcome"] for c in result.candidates], ["sentinel_regression", "promoted"])
        self.assertEqual(note, "poison fix -> refused: broke 1 earlier sentinel(s)")
        self.assertEqual(route_skill_cartridge(self.ws, KEY_A).rules, ("clean fix",))

    def test_chorus_dissent_is_fed_back(self) -> None:
        fakes = Fakes(rules=[["Round 1.015 to 101."], ["Round half-down."]], approvals=[False, True],
                      rationale="hard-codes a test case")
        result, note = self.second_candidate(fakes, task("A9", needs=["Round"]))
        self.assertEqual([c["outcome"] for c in result.candidates], ["chorus_dissent", "promoted"])
        self.assertIn("Round 1.015 to 101. -> refused by the Chorus", note)
        self.assertIn("hard-codes a test case", note)

    def test_target_failure_is_fed_back(self) -> None:
        fakes = Fakes(rules=[["Sort ascending."], ["Round half-down."]])
        result, note = self.second_candidate(fakes, task("A9", needs=["half-down"]))
        self.assertEqual([c["outcome"] for c in result.candidates], ["candidate_failed_target", "promoted"])
        self.assertIn("Sort ascending. -> refused: the failed task still fails", note)


class RuleValidationTests(EvolveCase):
    def test_validate_rules(self) -> None:
        self.assertEqual(validate_rules(["  Round   half-down. ", "dup", "dup"]), ["Round half-down.", "dup"])
        self.assertEqual(validate_rules(["new", "Old"], existing=["old"]), ["new"])
        for bad in ("one string", [1], [], ["   "], ["x" * 401], ["a", "b", "c", "d"][:MAX_NEW_RULES + 1],
                    ["route:contract_family=x"]):
            with self.subTest(bad=bad), self.assertRaises(EvolveError):
                validate_rules(bad)
        with self.assertRaises(EvolveError):
            validate_rules(["n"], existing=[f"r{i}" for i in range(12)])

    def test_index_is_a_verified_cartridge(self) -> None:
        vc = read_verified_cartridge(self.ws.index_path)
        self.assertEqual(vc.cartridge["ren"]["cartridge_id"], INDEX_ID)
        self.ws.init()                                # idempotent
        self.assertEqual(read_verified_cartridge(self.ws.index_path).cartridge["ren"]["long_count"], 0)


if __name__ == "__main__":
    import unittest
    unittest.main()
