"""Phase 4: the continual-evolution benchmark harness (benchmarks/continual_evolution.py).

Hermetic: the ``--mock`` MockBrain (NON-LIVE) stands in for every model call; the verifier runs real subprocesses.
"""
from __future__ import annotations

import contextlib
import io
import json
import os
import unittest
import unittest.mock
from typing import Any

from benchmarks.continual_evolution import (
    BLOCKS, CONDITIONS, MOCK_RULES, TASKS, Harness, MockBrain, compute_metrics, distill_prompt, expected_outputs,
    main, probe_report, render_task_prompt, solution_source, tfidf_top_k, verify_solution,
)
from mercury.claude_adapter import ClaudeAuthError, ClaudeRateLimited
from sol.evolve import Attempt
from tests.janus_support import TempDirCase


def read_text(path: str) -> str:
    with open(path, encoding="utf-8") as fh:
        return fh.read()


def read_jsonl(path: str) -> list[Any]:
    return [json.loads(x) for x in read_text(path).splitlines() if x.strip()]


class StreamTests(TempDirCase):
    def test_four_blocks_of_three_distinct_tasks(self) -> None:
        self.assertEqual(len(TASKS), 12)
        self.assertEqual({b: [t.task_id for t in ts] for b, ts in BLOCKS.items()},
                         {1: ["A1", "A2", "A3"], 2: ["B1", "B2", "B3"], 3: ["P1", "P2", "P3"], 4: ["S1", "S2", "S3"]})
        self.assertEqual(len({t.task_id for t in TASKS}), 12)
        a, b = BLOCKS[1], BLOCKS[2]
        self.assertEqual({t.contract_family for t in a + b}, {"ledger_settlement"})   # same family, two workflows
        self.assertNotEqual(a[0].key, b[0].key)
        self.assertEqual(a[0].function, b[0].function)                              # the collision trap
        for t in TASKS:
            self.assertGreaterEqual(len(t.cases), 4)

    def test_every_convention_of_every_task_is_probed(self) -> None:
        for t in TASKS:
            with self.subTest(task=t.task_id):
                r = probe_report(t, scratch_parent=self.dir)
                self.assertEqual(r["reference_passed"], r["total"])
                for conv, passed in r["drop_one_passed"].items():
                    self.assertLess(passed, r["total"], f"{t.task_id}: dropping {conv} still passes")
                self.assertLess(r["no_conventions_passed"], r["total"])

    def test_contract_a_rules_fail_contract_b_tasks(self) -> None:
        """Applying Block 1's conventions to Block 2 (a global or similarity overwrite) is genuinely wrong."""
        for t in BLOCKS[2]:
            a_style = t.reference_src.replace('"b_round_half_even" in CONV', "False")   # half-up / not half-even
            passed, total, _, _ = verify_solution(t, f"CONV = []\n{a_style}", scratch_parent=self.dir)
            self.assertLess(passed, total)

    def test_prompts_never_leak_hidden_cases_or_conventions(self) -> None:
        for t in TASKS:
            prompt = render_task_prompt(t, ())
            for conv in t.conventions:
                self.assertNotIn(conv, prompt)
                self.assertNotIn(MOCK_RULES[conv], prompt)
            for exp in expected_outputs(t):
                if "ok" in exp and exp["ok"] not in ([], {}, 0, None, ""):
                    self.assertNotIn(json.dumps(exp["ok"], separators=(",", ":")), prompt)
            self.assertNotIn("CONV", prompt)
            self.assertIn(t.task_id, prompt)
            self.assertIn("deliberately NOT restated", prompt)

    def test_distiller_sees_only_its_own_task_and_failure(self) -> None:
        t = TASKS[0]
        failed = Attempt(False, 1, 7, ({"case": 1, "args": "[..]", "expected": {"ok": 1}, "got": {"ok": 2}},), "x=1")
        text = distill_prompt(t, ("r1",), failed)
        self.assertIn(t.task_id, text)
        for other in TASKS[1:]:
            self.assertNotIn(f"Task {other.task_id} ", text)                       # blind to future tasks
        self.assertNotIn("ALREADY REFUSED", text)              # first candidate: bytes unchanged by the refusal channel
        second = distill_prompt(t, ("r1",), failed, ("rule X -> refused: the failed task still fails",))
        self.assertIn("rule X -> refused", second)
        self.assertNotEqual(second, text)                      # so a later candidate is never a cache replay
        cut = second[second.index("\n\nCANDIDATES ALREADY"):second.index("\n\nReply")]
        self.assertEqual(second.replace(cut, ""), text)        # the refusal block is the only difference


class VerifierTests(TempDirCase):
    def verify(self, src: str, task_index: int = 0) -> tuple[int, int, list[dict[str, Any]], str]:
        return verify_solution(TASKS[task_index], src, scratch_parent=self.dir, timeout_s=10)

    def test_reference_passes_and_default_fails(self) -> None:
        t = TASKS[0]
        self.assertEqual(self.verify(solution_source(t, t.conventions))[:2], (7, 7))
        passed, total, failures, _ = self.verify(solution_source(t, []))
        self.assertLess(passed, total)
        self.assertTrue(all({"case", "args", "expected", "got"} <= set(f) for f in failures))

    def test_mutating_the_input_fails(self) -> None:
        t = TASKS[0]
        src = solution_source(t, t.conventions).replace("    seen, totals = set(), {}",
                                                        "    entries.append(None) if False else entries.reverse()\n"
                                                        "    entries.reverse()\n    entries.sort(key=lambda e: e['id'])"
                                                        "\n    seen, totals = set(), {}")
        passed, total, failures, _ = self.verify(src)
        self.assertLess(passed, total)
        self.assertTrue(any("mutated" in str(f["got"]) for f in failures))

    def test_crashes_timeouts_and_forged_output_fail_closed(self) -> None:
        cases = {
            "syntax": "def settle_totals(:\n",
            "missing": "x = 1\n",
            "exit": "import sys\nsys.exit(0)\n",
            "loop": "def settle_totals(entries):\n    while True:\n        pass\n",
            "forged": 'print(\'@@deadbeef@@{"results": []}\')\ndef settle_totals(e):\n    return []\n',
            "read expected": "import glob\ndef settle_totals(e):\n    return [glob.glob('*')]\n",
        }
        for name, src in cases.items():
            with self.subTest(name):
                passed, total, _, _ = self.verify(src)
                self.assertLess(passed, total)

    def test_scratch_is_removed(self) -> None:
        self.verify("x = 1\n")
        self.assertEqual(os.listdir(self.dir), [])


class MetricTests(unittest.TestCase):
    def test_formulas_on_a_hand_computed_matrix(self) -> None:
        R = {0: {1: 0.0, 2: 1 / 3, 3: 0.0},
             1: {1: 1.0, 2: 0.0},
             2: {1: 2 / 3, 2: 1.0, 3: 0.0},
             3: {1: 1 / 3, 2: 1.0, 3: 1.0}}
        m = compute_metrics(R, 3, {1: 1 / 3, 2: 0.0, 3: 2 / 3})
        self.assertAlmostEqual(m["P"], (1.0 + 1.0 + 1.0) / 3)
        self.assertAlmostEqual(m["P_online"], 1 / 3)
        self.assertAlmostEqual(m["I"], ((1 / 3 - 0.0) + (0.0 - 0.0)) / 2)
        self.assertAlmostEqual(m["F"], ((1.0 - 1 / 3) + (1.0 - 1.0)) / 2)
        drops = [1.0 - 2 / 3, 1.0 - 1 / 3, 1.0 - 1.0]                              # R[j][j] - R[i][j], i > j
        self.assertAlmostEqual(m["S"], 1 - sum(drops) / len(drops))
        self.assertAlmostEqual(m["A_final"], (1 / 3 + 1.0 + 1.0) / 3)

    def test_partial_matrix_is_honest_about_missing_values(self) -> None:
        m = compute_metrics({1: {1: 0.5}}, 1)
        self.assertEqual((m["P"], m["I"], m["F"], m["S"]), (0.5, None, None, None))

    def test_tfidf_retrieval_collides_across_overlapping_workflows(self) -> None:
        a1, b1, p1 = TASKS[0], TASKS[3], TASKS[6]
        docs = [a1.text(), p1.text()]
        self.assertEqual(tfidf_top_k(b1.text(), docs, 1), [0])      # contract_b retrieves contract_a's lesson
        self.assertEqual(tfidf_top_k("zzz", docs, 3), [])


class HarnessTests(TempDirCase):
    def harness(self, **kw: Any) -> Harness:
        kw.setdefault("log", lambda msg: None)
        return Harness(self.path("out"), live=False, **kw)

    def test_mock_dry_run_writes_metrics_checkpoint_and_ledger(self) -> None:
        res = self.harness(blocks=2).run()
        self.assertIsNone(res["stopped"])
        self.assertEqual(res["completed_blocks"], 2)
        self.assertEqual(set(res["metrics"]), set(CONDITIONS))
        for c in CONDITIONS:
            self.assertIn("0", res["R"][c])
            self.assertEqual(set(res["R"][c]["2"]), {"1", "2"})
        self.assertEqual(res["metrics"]["frozen_seed"]["P"], 0.0)
        self.assertGreater(res["metrics"]["sol_evolution_loop"]["P"], 0.0)
        self.assertGreater(res["stats"]["sol_evolution_loop"]["promotions"], 0)
        self.assertTrue(res["mana_trajectory"])
        self.assertGreater(res["sol"]["ledger_head_seq"], 0)
        lines = read_jsonl(self.path("out", "checkpoint.jsonl"))
        kinds = {x["kind"] for x in lines}
        self.assertTrue({"meta", "call", "eval"} <= kinds)
        self.assertTrue(os.path.exists(self.path("out", "results.json")))
        self.assertIn("MOCK, NON-LIVE", read_text(self.path("out", "results.md")))
        with open(self.path("out", "checkpoint.jsonl"), "rb") as fh:
            self.assertNotIn(b"\r", fh.read())

    def test_resume_replays_every_recorded_call(self) -> None:
        first = self.harness(blocks=1, conditions=("frozen_seed", "sol_evolution_loop")).run()
        again = self.harness(blocks=1, conditions=("frozen_seed", "sol_evolution_loop"), resume=True)
        self.assertEqual(again.calls_total, first["live_calls"])
        res = again.run()
        self.assertEqual(res["live_calls"], first["live_calls"])          # nothing re-spent
        self.assertEqual(sum(s["live_calls"] for s in res["stats"].values()), 0)
        self.assertEqual(res["metrics"], first["metrics"])

    def test_existing_checkpoint_needs_resume(self) -> None:
        self.harness(blocks=1, conditions=("frozen_seed",)).run()
        with self.assertRaises(ValueError):
            self.harness(blocks=1, conditions=("frozen_seed",))

    def test_quota_ceiling_stops_cleanly_with_partial_results(self) -> None:
        res = self.harness(blocks=2, max_calls=8).run()
        self.assertIn("QuotaReached", res["stopped"])
        self.assertEqual(res["live_calls"], 8)
        self.assertLess(res["completed_blocks"], 2)
        self.assertTrue(os.path.exists(self.path("out", "results.json")))

    def test_rate_limit_and_auth_stop_the_run(self) -> None:
        for exc in (ClaudeRateLimited("usage limit reached"), ClaudeAuthError("Failed to authenticate")):
            with self.subTest(exc=type(exc).__name__):
                class Boom(MockBrain):
                    def ask(self, role: str, prompt: str) -> Any:
                        raise exc
                out = self.path(type(exc).__name__)
                res = Harness(out, live=False, blocks=1, conditions=("frozen_seed",), brain=Boom(),
                              log=lambda m: None).run()
                self.assertIn("StopRun", res["stopped"])
                stops = [x for x in read_jsonl(os.path.join(out, "checkpoint.jsonl")) if x["kind"] == "stop"]
                self.assertTrue(stops)

    def test_live_roles_use_the_blind_adapter_with_a_distinct_referee(self) -> None:
        made: list[dict[str, Any]] = []

        def factory(**kw: Any) -> Any:
            made.append(kw)
            return object()
        Harness(self.path("live"), live=True, adapter_factory=factory, conditions=("frozen_seed",),
                log=lambda m: None)
        models = sorted((kw["model"], kw.get("system_prompt") is not None) for kw in made)
        self.assertEqual(models, [("opus", True), ("sonnet", False), ("sonnet", False), ("sonnet", False)])

    def test_cli_mock_mode_and_dirty_live_refusal(self) -> None:
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(main(["--mock", "--out", self.path("cli"), "--blocks", "1", "--conditions",
                                   "frozen_seed"]), 0)
        self.assertIn("MOCK, NON-LIVE", out.getvalue())
        with unittest.mock.patch("benchmarks.continual_evolution._git_head", return_value=("a" * 40, True)),                 contextlib.redirect_stderr(io.StringIO()) as err:
            self.assertEqual(main(["--live", "--out", self.path("cli2")]), 2)
        self.assertIn("dirty", err.getvalue())
        self.assertFalse(os.path.exists(self.path("cli2")))


if __name__ == "__main__":
    unittest.main()
