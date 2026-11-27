#!/usr/bin/env python3
"""Executable regrowth of the explicitly declared bounded-integer subset."""
from __future__ import annotations

import copy
import hashlib
import json
import os
from pathlib import Path
import random
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
import fidelity_fractal as ff  # noqa: E402
import fidelity_runtime as runtime  # noqa: E402

ENGINE = HERE / "fidelity_fractal.py"
CARD = HERE / "examples/bounded-store-card.json"
SPEC = HERE / "examples/bounded-store-spec.json"


class ExecutableRegrowthTests(unittest.TestCase):
    def setUp(self) -> None:
        self.clean_model = mock.patch.dict(os.environ, {"FIDELITY_LLM_CMD": ""})
        self.clean_model.start()
        self.addCleanup(self.clean_model.stop)
        self.temp = tempfile.TemporaryDirectory(prefix="fidelity-executable-regrowth-")
        self.addCleanup(self.temp.cleanup)
        self.dir = Path(self.temp.name)
        self.card = json.loads(CARD.read_text(encoding="utf-8"))

    def regrown(self, target: int = 3) -> dict:
        seed = ff.create_authored_seed(json.dumps(self.card))
        return ff.run_regrow(seed, target_fidelity=target)

    def cli(self, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, str(ENGINE), *args], cwd=ROOT, capture_output=True,
                              text=True, encoding="utf-8", timeout=30,
                              env={**os.environ, "FIDELITY_LLM_CMD": "", "PYTHONIOENCODING": "utf-8"})

    def test_structured_source_reduces_through_nested_workers_and_executes(self) -> None:
        source = SPEC.read_text(encoding="utf-8")
        seed = ff.run_reduce(source, depth=3, source_format="bounded-store")
        self.assertEqual(seed["direction"], "forward_reduce_structured")
        self.assertEqual(seed["source"]["sha256"], hashlib.sha256(source.encode("utf-8")).hexdigest())
        self.assertEqual(seed["source"]["kind"], "structured_bounded_store")
        root = seed["process_tree"]
        self.assertEqual(root["parent_pid"], os.getpid())
        self.assertEqual(len(root["children"]), 1)
        self.assertEqual(root["children"][0]["parent_pid"], root["pid"])
        self.assertEqual(root["children"][0]["children"][0]["parent_pid"], root["children"][0]["pid"])
        self.assertEqual(seed["r1"][0]["r2_card"]["runtime"], self.card["elements"][0]["runtime"])
        grown = ff.run_regrow(seed, target_fidelity=3)
        self.assertEqual(ff.execute_regrown(grown, "E1", "charge", 10, 40)["after"], 50)
        self.assertEqual(ff.verify_regrown(grown, "E1")["failed"], 0)
        cycle = ff.run_cycle(source, depth=2, target_fidelity=3, source_format="bounded-store")
        comparison = cycle["diff"]["retained_projection_comparison"]
        self.assertTrue(comparison["source_hash_matches"])
        self.assertEqual(comparison["layer_field_checks"]["mismatched"], 0)
        self.assertEqual(ff.execute_regrown(cycle["regrown"], "E1", "discharge", 30, 20)["after"], 10)

    def test_structured_reduce_cli_and_invalid_source_fail_closed(self) -> None:
        seed = self.dir / "source-seed.json"
        result = self.cli("reduce", "--input", str(SPEC), "--format", "bounded-store", "--depth", "2", "--output", str(seed))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(seed.read_text())["source"]["kind"], "structured_bounded_store")
        source = json.loads(SPEC.read_text(encoding="utf-8"))
        for mutation in ("unknown_top", "unknown_state", "unknown_operation", "reversed", "bool", "duplicate", "effect"):
            bad = copy.deepcopy(source)
            if mutation == "unknown_top":
                bad["unhandled_feature"] = True
            elif mutation == "unknown_state":
                bad["state"]["precision"] = "arbitrary"
            elif mutation == "unknown_operation":
                bad["operations"][0]["formula"] = "execute user code"
            elif mutation == "reversed":
                bad["state"]["minimum"] = 9000
            elif mutation == "bool":
                bad["state"]["maximum"] = True
            elif mutation == "duplicate":
                bad["operations"][1]["name"] = bad["operations"][0]["name"]
            else:
                bad["operations"][0]["effect"] = "multiply"
            with self.subTest(mutation=mutation), self.assertRaises(ff.FidelityError):
                ff.run_reduce(json.dumps(bad), depth=1, source_format="bounded-store")
        with self.assertRaises(ff.FidelityError):
            ff.run_reduce(json.dumps(source), depth=1, source_format="bounded-store", purpose="Do something else.")

    def test_nested_regrowth_produces_and_executes_a_bounded_store(self) -> None:
        seed = ff.create_authored_seed(json.dumps(self.card))
        original_runtime = self.card["elements"][0]["runtime"]
        self.assertEqual(seed["r1"][0]["r2_card"]["runtime"], original_runtime)
        grown = ff.run_regrow(seed, target_fidelity=3)
        self.assertEqual(grown["layers"][1]["expanded_elements"][0]["runtime_spec"], original_runtime)
        plan = grown["layers"][2]["expanded_elements"][0]["execution_plan"]
        self.assertEqual(plan["schema"], "fidelity-bounded-store-plan-v1")
        self.assertEqual((plan["state"], plan["unit"], plan["minimum"], plan["maximum"]), ("energy_j", "J", 0, 5000))
        self.assertEqual([op["name"] for op in plan["operations"]], ["charge", "discharge"])
        result = ff.execute_regrown(grown, "E1", "charge", 4990, 10)
        self.assertEqual(result["after"], 5000)
        self.assertEqual(result["before"], 4990)
        self.assertNotEqual(result["worker_pid"], os.getpid())
        self.assertEqual(result["parent_pid"], os.getpid())
        self.assertEqual(ff.execute_regrown(grown, "E1", "discharge", 5000, 5000)["after"], 0)
        with self.assertRaisesRegex(ff.FidelityError, "(?i)bound"):
            ff.execute_regrown(grown, "E1", "charge", 5000, 1)
        with self.assertRaisesRegex(ff.FidelityError, "(?i)bound"):
            ff.execute_regrown(grown, "E1", "discharge", 0, 1)

    def test_nested_runtime_verification_executes_real_boundary_cases(self) -> None:
        result = ff.verify_regrown(self.regrown(), "E1")
        self.assertEqual(result["schema"], "fidelity-bounded-store-verification-v1")
        self.assertGreaterEqual(result["test_count"], 12)
        self.assertEqual(result["passed"], result["test_count"])
        self.assertEqual(result["failed"], 0)
        self.assertTrue(any(case["expected"] == "rejected" for case in result["cases"]))
        self.assertTrue(any(case["expected"] == 5000 for case in result["cases"]))
        self.assertNotEqual(result["worker_pid"], os.getpid())
        self.assertEqual(result["parent_pid"], os.getpid())

    def test_cli_seed_regrow_verify_and_execute(self) -> None:
        seed, grown = self.dir / "seed.json", self.dir / "grown.json"
        run = self.cli("seed", "--input", str(CARD), "--output", str(seed))
        self.assertEqual(run.returncode, 0, run.stderr)
        run = self.cli("regrow", "--seed", str(seed), "--target-fidelity", "3", "--output", str(grown))
        self.assertEqual(run.returncode, 0, run.stderr)
        run = self.cli("verify-runtime", "--regrown", str(grown), "--element", "E1")
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(json.loads(run.stdout)["failed"], 0)
        run = self.cli("run-runtime", "--regrown", str(grown), "--element", "E1", "--operation", "charge",
                       "--value", "4990", "--amount", "10")
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(json.loads(run.stdout)["after"], 5000)
        run = self.cli("run-runtime", "--regrown", str(grown), "--element", "E1", "--operation", "charge",
                       "--value", "5000", "--amount", "1")
        self.assertNotEqual(run.returncode, 0)
        self.assertEqual(run.stdout, "")
        self.assertIn("bound", run.stderr.lower())

    def test_invalid_runtime_declarations_are_rejected(self) -> None:
        for mutation in ("schema", "bool_bound", "reverse_bounds", "state", "range", "effect", "duplicate", "interface", "extra"):
            card = copy.deepcopy(self.card)
            element = card["elements"][0]
            runtime = element["runtime"]
            if mutation == "schema":
                runtime["schema"] = "untrusted-python"
            elif mutation == "bool_bound":
                runtime["maximum"] = True
            elif mutation == "reverse_bounds":
                runtime["minimum"] = 5001
            elif mutation == "state":
                runtime["state"] = "missing"
            elif mutation == "range":
                element["state"][0]["range"] = "0 to 9000"
            elif mutation == "effect":
                runtime["operations"][0]["effect"] = "run_python"
            elif mutation == "duplicate":
                runtime["operations"][1]["name"] = "charge"
            elif mutation == "interface":
                element["operators"][0]["outputs"] = ["different_state"]
            else:
                runtime["script"] = "print('unsafe')"
            with self.subTest(mutation=mutation), self.assertRaises(ff.FidelityError):
                ff.create_authored_seed(json.dumps(card))

    def test_invalid_inputs_and_missing_or_tampered_plans_fail_closed(self) -> None:
        grown = self.regrown()
        for operation, value, amount in (("missing", 0, 1), ("charge", True, 0), ("charge", 0, True),
                                         ("charge", -1, 0), ("charge", 5001, 0), ("charge", 1, -1)):
            with self.subTest(operation=operation, value=value, amount=amount), self.assertRaises(ff.FidelityError):
                ff.execute_regrown(grown, "E1", operation, value, amount)
        with self.assertRaises(ff.FidelityError):
            ff.verify_regrown(self.regrown(target=2), "E1")
        with self.assertRaises(ff.FidelityError):
            ff.verify_regrown(grown, "E7")
        tampered = copy.deepcopy(grown)
        tampered["layers"][2]["expanded_elements"][0]["execution_plan"]["maximum"] = 10000
        with self.assertRaisesRegex(ff.FidelityError, "checksum"):
            ff.verify_regrown(tampered, "E1")

    def test_resealed_malformed_plan_is_still_rejected(self) -> None:
        grown = self.regrown()
        layer = grown["layers"][2]
        layer["expanded_elements"][0]["execution_plan"]["maximum"] = True
        body = ff._canonical({key: value for key, value in layer.items() if key not in ("layer_sha256", "layer_crc32")})
        layer["layer_sha256"] = ff.sha256_hex(body)
        layer["layer_crc32"] = ff.crc32_hex(body)
        with self.assertRaises(ff.FidelityError):
            ff.verify_regrown(grown, "E1")

    def test_resealed_plan_must_match_retained_card_and_interfaces(self) -> None:
        original = self.regrown()
        for mutation in ("effect", "bounds", "unit", "amount_input", "runtime_spec", "interface", "malformed_card",
                         "boolean_rung", "boolean_prior"):
            grown = copy.deepcopy(original)
            r1, r2, r3 = (grown["layers"][index]["expanded_elements"][0] for index in range(3))
            plan = r3["execution_plan"]
            changed_layer = grown["layers"][2]
            if mutation == "effect":
                plan["operations"][0]["effect"] = "subtract"
            elif mutation == "bounds":
                plan["maximum"] = 6000
            elif mutation == "unit":
                plan["unit"] = "kWh"
            elif mutation == "amount_input":
                plan["operations"][0]["amount_input"] = "different_amount"
            elif mutation == "runtime_spec":
                r2["runtime_spec"]["operations"][0]["effect"] = "subtract"
                changed_layer = grown["layers"][1]
            elif mutation == "interface":
                r1["interfaces"][0]["inputs"] = ["energy_j", "wrong_amount"]
                changed_layer = grown["layers"][0]
            elif mutation == "malformed_card":
                r2["state_candidates"][0] = "not an object"
                changed_layer = grown["layers"][1]
            else:
                changed_layer = grown["layers"][0]
                changed_layer["fidelity_rung" if mutation == "boolean_rung" else "builds_on_rung"] = mutation == "boolean_rung"
            body = ff._canonical({key: value for key, value in changed_layer.items()
                                  if key not in ("layer_sha256", "layer_crc32")})
            changed_layer["layer_sha256"] = ff.sha256_hex(body)
            changed_layer["layer_crc32"] = ff.crc32_hex(body)
            with self.subTest(mutation=mutation), mock.patch.object(ff, "_spawn_worker") as worker:
                with self.assertRaises(ff.FidelityError):
                    ff.execute_regrown(grown, "E1", "charge", 10, 1)
                worker.assert_not_called()

    def test_parent_rejects_inconsistent_runtime_worker_responses(self) -> None:
        grown = self.regrown()
        plan = grown["layers"][2]["expanded_elements"][0]["execution_plan"]
        bogus_execution = runtime.execute_plan(plan, "charge", 10, 1)
        bogus_execution.update({"after": 5000, "worker_pid": os.getpid() + 1, "parent_pid": os.getpid()})
        with mock.patch.object(ff, "_spawn_worker", return_value=bogus_execution):
            with self.assertRaisesRegex(ff.FidelityError, "does not match"):
                ff.execute_regrown(grown, "E1", "charge", 10, 1)
        boolean_result = runtime.execute_plan(plan, "charge", 0, 0)
        boolean_result.update({"after": False, "worker_pid": os.getpid() + 1, "parent_pid": os.getpid()})
        with mock.patch.object(ff, "_spawn_worker", return_value=boolean_result):
            with self.assertRaisesRegex(ff.FidelityError, "does not match"):
                ff.execute_regrown(grown, "E1", "charge", 0, 0)
        bogus_report = runtime.verify_plan(plan)
        bogus_report.update({"worker_pid": os.getpid() + 1, "parent_pid": os.getpid(), "failed": 1})
        with mock.patch.object(ff, "_spawn_worker", return_value=bogus_report):
            with self.assertRaisesRegex(ff.FidelityError, "does not match"):
                ff.verify_regrown(grown, "E1")

    def test_unsupported_declared_state_and_operators_are_reported_as_gaps(self) -> None:
        self.card["elements"][0]["state"].append({"name": "temperature", "unit": "K", "range": "0 to 20"})
        self.card["elements"][0]["operators"].append({"name": "cool", "inputs": ["temperature"], "outputs": ["temperature"]})
        grown = self.regrown()
        gaps = grown["layers"][2]["detected_gaps"]
        self.assertTrue(any("cool" in gap and "does not implement" in gap for gap in gaps))
        self.assertTrue(any("temperature" in gap and "does not implement" in gap for gap in gaps))

    def test_exhaustive_small_range_against_independent_arithmetic(self) -> None:
        count = 0
        for low, high in ((-4, -4), (-3, 2), (0, 0), (0, 5), (2, 6)):
            card = copy.deepcopy(self.card)
            element = card["elements"][0]
            element["state"][0]["range"] = f"{low} to {high}"
            element["numbers"] = [{"value": low, "unit": "J"}, {"value": high, "unit": "J"}]
            element["invariants"][0]["statement"] = f"{low} <= energy_j <= {high} J"
            element["runtime"]["minimum"] = low
            element["runtime"]["maximum"] = high
            seed = ff.create_authored_seed(json.dumps(card))
            grown = ff.run_regrow(seed, target_fidelity=3)
            plan = grown["layers"][2]["expanded_elements"][0]["execution_plan"]
            for operation, sign in (("charge", 1), ("discharge", -1)):
                for value in range(low - 1, high + 2):
                    for amount in range(-1, high - low + 2):
                        expected = value + sign * amount
                        valid = low <= value <= high and amount >= 0 and low <= expected <= high
                        if valid:
                            self.assertEqual(runtime.execute_plan(plan, operation, value, amount)["after"], expected)
                        else:
                            with self.assertRaises(runtime.RuntimeContractError):
                                runtime.execute_plan(plan, operation, value, amount)
                        count += 1
        self.assertGreater(count, 300)

    def test_randomized_bounded_plans_match_arithmetic_oracle(self) -> None:
        # Reproducible additional coverage over larger and negative ranges.
        # The oracle is direct arithmetic, not a second implementation or model.
        rng = random.Random(20261103)
        checked = 0
        for _ in range(300):
            low = rng.randint(-3000, 3000)
            high = low + rng.randint(0, 300)
            plan = {
                "schema": runtime.PLAN_SCHEMA,
                "state": "counter", "unit": None, "minimum": low, "maximum": high,
                "operations": [
                    {"name": "inc", "effect": "add", "amount_input": "amount"},
                    {"name": "dec", "effect": "subtract", "amount_input": "amount"},
                ],
                "out_of_bounds": "reject",
            }
            self.assertEqual(runtime.verify_plan(plan)["failed"], 0)
            for _ in range(80):
                operation = rng.choice(("inc", "dec", "missing"))
                value = rng.randint(low - 3, high + 3)
                amount = rng.randint(-3, high - low + 3)
                expected = value + amount if operation == "inc" else value - amount
                valid = (operation in ("inc", "dec") and low <= value <= high and amount >= 0 and
                         low <= expected <= high)
                if valid:
                    self.assertEqual(runtime.execute_plan(plan, operation, value, amount)["after"], expected)
                else:
                    with self.assertRaises(runtime.RuntimeContractError):
                        runtime.execute_plan(plan, operation, value, amount)
                checked += 1
        self.assertEqual(checked, 24_000)

    def test_untrusted_operation_text_is_not_executed(self) -> None:
        grown = self.regrown()
        marker = self.dir / "marker"
        operation = f"__import__('pathlib').Path({str(marker)!r}).touch()"
        with self.assertRaises(ff.FidelityError):
            ff.execute_regrown(grown, "E1", operation, 0, 1)
        self.assertFalse(marker.exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
