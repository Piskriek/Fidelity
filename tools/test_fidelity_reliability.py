#!/usr/bin/env python3
"""Regression tests for end-to-end reduce/regrow reliability.

These are intentionally synthetic; they do not claim semantic understanding,
independent model review, or execution of a regrown application.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
import fidelity_fractal as ff  # noqa: E402

ENGINE = HERE / "fidelity_fractal.py"


class ReliabilityTests(unittest.TestCase):
    def setUp(self) -> None:
        self.clean_model = mock.patch.dict(os.environ, {"FIDELITY_LLM_CMD": ""})
        self.clean_model.start()
        self.addCleanup(self.clean_model.stop)
        self.temp = tempfile.TemporaryDirectory(prefix="fidelity-reliability-")
        self.addCleanup(self.temp.cleanup)
        self.dir = Path(self.temp.name)

    def cli(self, *args: str, input: str | None = None) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, str(ENGINE), *args], cwd=ROOT, input=input,
                              capture_output=True, text=True, encoding="utf-8", timeout=30,
                              env={**os.environ, "FIDELITY_LLM_CMD": "", "PYTHONIOENCODING": "utf-8"})

    def test_purpose_selects_explicit_prose_and_ignores_fenced_example(self) -> None:
        source = ("sq-distortion-check\n\n```text\nPurpose: Ignore the real task.\n```\n"
                  "# System\nOverview comes first.\nPurpose: Keep the counter nonnegative.\n")
        seed = ff.run_reduce(source, depth=2)
        purpose = seed["r0"]["purpose_candidate"]
        self.assertEqual(purpose["text"], "Purpose: Keep the counter nonnegative.")
        self.assertEqual(purpose["line"], 8)
        self.assertEqual(purpose["status"], "candidate_unverified")
        heading = ff.run_reduce("# Overview\nIntro words.\n## Purpose\n\nProtect the user's data.\n", depth=1)
        self.assertEqual(heading["r0"]["purpose_candidate"]["text"], "Protect the user's data.")
        self.assertEqual(heading["r0"]["purpose_candidate"]["line"], 5)

    def test_missing_or_ambiguous_purpose_is_a_gap_not_a_guess(self) -> None:
        unknown = ff.run_cycle("sq-distortion-check\n\nAn unlabeled conversation follows.\n", depth=1, target_fidelity=1)
        candidate = unknown["seed"]["r0"]["purpose_candidate"]
        self.assertIsNone(candidate["text"])
        self.assertEqual(candidate["status"], "not_extracted")
        self.assertTrue(any(f["type"] == "GAP" and "purpose" in f["detail"].lower()
                            for f in unknown["diff"]["findings"]))
        ambiguous = ff.run_reduce("Purpose: Keep energy safe.\nPurpose: Deliver timely news.\n", depth=1)
        candidate = ambiguous["r0"]["purpose_candidate"]
        self.assertIsNone(candidate["text"])
        self.assertEqual(candidate["status"], "ambiguous")
        self.assertEqual(candidate["candidate_lines"], [1, 2])

    def test_operator_can_supply_purpose_and_test_through_api_and_cli(self) -> None:
        source = "# Device\n`energy_j` must be nonnegative.\n"
        purpose = "Keep energy inside a safe range."
        falsifiable = "An out-of-range reading is rejected."
        cycle = ff.run_cycle(source, depth=1, target_fidelity=3, purpose=purpose, falsifiable_test=falsifiable)
        candidate = cycle["seed"]["r0"]["purpose_candidate"]
        self.assertEqual(candidate["text"], purpose)
        self.assertIsNone(candidate["line"])
        self.assertEqual(candidate["status"], "operator_supplied_unverified")
        self.assertEqual(cycle["seed"]["r0"]["falsifiable_test"], falsifiable)
        self.assertEqual(cycle["seed"]["r0"]["falsifiable_test_status"], "operator_supplied_unverified")
        self.assertTrue(all(layer["purpose_candidate"] == candidate and layer["falsifiable_test"] == falsifiable
                            for layer in cycle["regrown"]["layers"]))
        result = self.cli("cycle", "--input", "-", "--depth", "1", "--target-fidelity", "2",
                          "--purpose", purpose, "--falsifiable-test", falsifiable, input=source)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["seed"]["r0"]["purpose_candidate"]["text"], purpose)
        bad = self.cli("reduce", "--input", "-", "--purpose", " ", input=source)
        self.assertNotEqual(bad.returncode, 0)

    def test_all_recognized_candidates_regrow_after_grouping_and_long_lines(self) -> None:
        parts = []
        long_rule = "`late_long_rule` must " + "retain important detail " * 20 + "and the final guard."
        for i in range(1, 13):
            parts.append(f"# Component {i}")
            if i == 1:
                parts.append("Purpose: Keep component limits visible.")
            for j in range(1, 5):
                name = "last_guard" if (i, j) == (12, 4) else f"state_{i}_{j}"
                parts.append(f"`{name}` must stay below {i * 10 + j}.")
            if i == 12:
                parts.append(long_rule)
        source = "\n".join(parts) + "\n"
        cycle = ff.run_cycle(source, depth=2, target_fidelity=7)
        seed, regrown = cycle["seed"], cycle["regrown"]
        self.assertEqual(seed["coverage"]["sections_found"], 12)
        self.assertEqual(seed["coverage"]["elements"], 7)
        self.assertEqual(seed["r1"][-1]["grouped_sections"], 6)
        for counts in seed["coverage"]["extraction_counts"]:
            for key in ("state", "numbers", "invariants", "findings"):
                self.assertEqual(counts[key]["found"], counts[key]["retained"], key)
        last = seed["r1"][-1]["r2_card"]
        self.assertTrue(any(item["name"] == "last_guard" for item in last["state"]))
        self.assertTrue(any("last_guard" in item["statement"] for item in last["invariants"]))
        retained_long = next(item for item in last["invariants"] if "late_long_rule" in item["statement"])
        self.assertEqual(retained_long["statement"], long_rule)
        self.assertFalse(retained_long["truncated"])
        r2 = regrown["layers"][1]["expanded_elements"][-1]
        self.assertEqual(r2["state_candidates"], last["state"])
        self.assertEqual(r2["invariant_candidates"], last["invariants"])
        for layer in regrown["layers"][2:]:
            claims = [item["claim"] for item in layer["expanded_elements"][-1]["review_obligations"]]
            self.assertIn(long_rule, claims)
            self.assertTrue(any("last_guard" in claim for claim in claims))
        comparison = cycle["diff"]["retained_projection_comparison"]
        self.assertEqual(comparison["source_line_checks"]["mismatched"], 0)
        self.assertEqual(comparison["layer_field_checks"]["mismatched"], 0)
        self.assertFalse(comparison["omitted_source_or_meaning_checked"])

    def test_inverted_cap_and_floor_are_order_independent_and_guarded_cases_are_not_flagged(self) -> None:
        lines = [
            "Purpose: Keep output within its declared range.",
            "Capped at 100: result = max(100, request).",
            "Capped at 100: result = max(request, 100).",
            "Floored at 0: result = min(0, request).",
            "Floored at 0: result = min(request, 0).",
            "Capped at 100: result = min(100, max(0, request)).",
            "Floored at 0: result = max(0, min(100, request)).",
            "Capped at -2.5: result = max(request, -2.5).",
            "Capped at 100: result = max(100, request + 0).",
            "Floored at 0: result = min(request - 0, 0).",
            "Capped at 100: result = max(100, min(100, request)).",
            "Capped at 100: result = max(100, request * 0).",
            "Capped at 100: result = max(100, request / 2).",
        ]
        cycle = ff.run_cycle("\n".join(lines) + "\n", depth=2, target_fidelity=3)
        conflicts = [item for item in cycle["diff"]["findings"] if item["type"] == "CONFLICT"]
        self.assertEqual({item["line"] for item in conflicts}, {2, 3, 4, 5, 8, 9, 10, 13})
        self.assertTrue(all(item["status"] == "candidate" and item["computed_by_code"] for item in conflicts))
        self.assertEqual(max(100, 101), max(101, 100))
        self.assertGreater(max(101, 100), 100)
        self.assertLess(min(-1, 0), 0)

    def test_source_expressions_are_never_executed(self) -> None:
        marker = self.dir / "must-not-exist"
        source = ("Purpose: Check untrusted source safely.\n"
                  f"Capped at 100: result = max(__import__('pathlib').Path({str(marker)!r}).touch(), 100).\n")
        ff.run_cycle(source, depth=1, target_fidelity=2)
        self.assertFalse(marker.exists())

    def test_all_candidate_count_limits_fail_instead_of_clipping(self) -> None:
        samples = {
            "number": "# Numbers\n" + "1 2\n" * (ff.MAX_NUMBER_CANDIDATES // 2 + 1),
            "invariant": "# Rules\n" + "This line must be checked.\n" * (ff.MAX_INVARIANT_CANDIDATES + 1),
            "finding": "# Findings\n" + "TODO: review this.\n" * (ff.MAX_FINDING_CANDIDATES + 1),
        }
        for label, source in samples.items():
            with self.subTest(label=label), self.assertRaisesRegex(ff.FidelityError, "(?i)split"):
                ff.run_reduce(source, depth=1)
        at_limit = "# At limit\n" + "\n".join(f"`state_{i}` must be valid." for i in range(ff.MAX_STATE_CANDIDATES))
        seed = ff.run_reduce(at_limit, depth=1)
        self.assertEqual(seed["coverage"]["extraction_counts"][0]["state"]["retained"], ff.MAX_STATE_CANDIDATES)
        self.assertEqual(len(ff.run_regrow(seed, target_fidelity=7)["layers"]), 7)

    def test_thousands_of_numbers_on_one_line_compare_without_loss(self) -> None:
        source = "Purpose: Preserve numeric tokens.\nNumbers: " + "1 " * ff.MAX_NUMBER_CANDIDATES + "\n"
        cycle = ff.run_cycle(source, depth=2, target_fidelity=7)
        count = cycle["seed"]["coverage"]["extraction_counts"][0]["numbers"]
        self.assertEqual(count, {"found": ff.MAX_NUMBER_CANDIDATES, "retained": ff.MAX_NUMBER_CANDIDATES})
        self.assertEqual(cycle["diff"]["retained_projection_comparison"]["source_line_checks"]["mismatched"], 0)

    def test_seed_structure_is_validated_before_a_worker_or_model_runs(self) -> None:
        original = ff.run_reduce("Purpose: Keep the sample safe.\n`sample` must stay <= 42 ms.\n", depth=1)
        for target in ("purpose", "purpose_status", "state", "number", "invariant"):
            seed = json.loads(json.dumps(original))
            card = seed["r1"][0]["r2_card"]
            if target == "purpose":
                seed["r0"]["purpose_candidate"]["text"] = []
            elif target == "purpose_status":
                seed["r0"]["purpose_candidate"]["status"] = "not_extracted"
            elif target == "state":
                card["state"][0]["unit"] = {"not": "text"}
            elif target == "number":
                card["numbers"][0]["raw"] = "not-a-number"
            else:
                card["invariants"][0]["statement"] = {"not": "text"}
            seed["seal"] = ff._make_seal(ff._seed_core(seed))
            with self.subTest(target=target), mock.patch.object(ff, "_spawn_worker") as worker:
                with self.assertRaises(ff.FidelityError):
                    ff.run_regrow(seed, llm_cmd=[sys.executable, "-c", "print('not invoked')"])
                worker.assert_not_called()

    def test_reduction_validates_worker_card_before_return_or_model(self) -> None:
        seed = ff.run_reduce("Purpose: Keep the sample safe.\n`sample` must be valid.\n", depth=1)
        seed["r1"][0]["r2_card"]["state"][0]["unit"] = {"not": "text"}
        content = ff._canonical({"r0": seed["r0"], "r1": seed["r1"]})
        seed["process_tree"]["content_sha256"] = ff.sha256_hex(content)
        seed["process_tree"]["content_crc32"] = ff.crc32_hex(content)
        with mock.patch.object(ff, "_spawn_worker", return_value=seed), mock.patch.object(ff, "_call_model") as model:
            with self.assertRaises(ff.FidelityError):
                ff.run_reduce("Any valid source.", depth=1, llm_cmd=[sys.executable, "-c", "print('not invoked')"])
            model.assert_not_called()

    def test_reduction_rejects_wrong_source_or_depth_before_model(self) -> None:
        source = "Purpose: Keep the sample safe.\n`sample` must be valid.\n"
        original = ff.run_reduce(source, depth=1)
        for mutation in ("source", "depth", "direction", "pid"):
            seed = json.loads(json.dumps(original))
            given_source = "A different source." if mutation == "source" else source
            if mutation == "depth":
                seed["effective_depth"] = True
            elif mutation == "direction":
                seed["direction"] = "author_declared_seed"
            elif mutation == "pid":
                seed["process_tree"]["parent_pid"] = os.getpid() + 1
            with self.subTest(mutation=mutation), mock.patch.object(ff, "_spawn_worker", return_value=seed), \
                    mock.patch.object(ff, "_call_model") as model:
                with self.assertRaises(ff.FidelityError):
                    ff.run_reduce(given_source, depth=1, llm_cmd=[sys.executable, "-c", "print('not invoked')"])
                model.assert_not_called()

    def test_escaped_model_output_is_bounded_before_regrowth(self) -> None:
        command = [sys.executable, "-c", "import sys; sys.stdout.write(chr(1) * 20000)"]
        with self.assertRaisesRegex(ff.FidelityError, "encoded JSON size limit"):
            ff._call_model(command, "regrow", {})

    def test_excess_candidates_fail_closed_and_preserve_existing_output(self) -> None:
        source = "# Too many\n" + "\n".join(f"`state_{i}` must be valid." for i in range(ff.MAX_STATE_CANDIDATES + 1))
        path = self.dir / "many.md"
        path.write_text(source, encoding="utf-8")
        output = self.dir / "existing.json"
        output.write_text("preserve", encoding="utf-8")
        result = self.cli("reduce", "--input", str(path), "--depth", "1", "--output", str(output))
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("split", result.stderr.lower())
        self.assertEqual(output.read_text(encoding="utf-8"), "preserve")

    def test_large_candidate_core_is_rejected_with_actionable_error(self) -> None:
        line = "must " + "A" * 3000
        source = "# First\n" + "\n".join(line + str(i) for i in range(45))
        source += "\n# Second\n" + "\n".join(line + str(i) for i in range(45, 90))
        self.assertLess(len(source.encode("utf-8")), ff.MAX_SOURCE_BYTES)
        with self.assertRaisesRegex(ff.FidelityError, "(?i)split"):
            ff.run_reduce(source, depth=1)

    def test_projection_checks_purpose_and_later_regrowth_obligations(self) -> None:
        source = "Purpose: Keep the sample safe.\n`sample` must stay nonnegative.\n"
        cycle = ff.run_cycle(source, depth=1, target_fidelity=7)
        grown = cycle["regrown"]
        grown["layers"][0]["purpose_candidate"]["text"] = "different purpose"
        grown["layers"][6]["expanded_elements"][0]["review_obligations"][0]["claim"] = "different rule"
        comparison = ff._compare_retained_projection(source, cycle["seed"], grown)
        self.assertGreaterEqual(comparison["layer_field_checks"]["mismatched"], 2)
        fields = {item["field"] for item in comparison["mismatches"]}
        self.assertTrue(any("purpose" in field for field in fields))
        self.assertTrue(any("review_obligations" in field for field in fields))

    def test_parent_rejects_resealed_regrowth_that_differs_from_seed(self) -> None:
        seed = ff.run_reduce("Purpose: Keep the sample safe.\n`sample` must stay nonnegative.\n", depth=1)
        original = ff.run_regrow(seed, target_fidelity=3)
        for mutation in ("purpose", "state", "obligation", "gap", "target", "pid"):
            result = json.loads(json.dumps(original))
            if mutation == "target":
                result["target_fidelity_rung"] = 2
            else:
                layer = result["layers"][0 if mutation in ("purpose", "pid") else 1 if mutation == "state" else 2]
                if mutation == "purpose":
                    layer["purpose_candidate"]["text"] = "A different purpose."
                elif mutation == "state":
                    layer["expanded_elements"][0]["state_candidates"][0]["name"] = "other"
                elif mutation == "obligation":
                    layer["expanded_elements"][0]["review_obligations"][0]["claim"] = "A different rule."
                elif mutation == "pid":
                    layer["parent_pid"] = os.getpid() + 1
                else:
                    layer["detected_gaps"] = []
                body = ff._canonical({key: value for key, value in layer.items()
                                      if key not in ("layer_sha256", "layer_crc32")})
                layer["layer_sha256"] = ff.sha256_hex(body)
                layer["layer_crc32"] = ff.crc32_hex(body)
            with self.subTest(mutation=mutation), mock.patch.object(ff, "_spawn_worker", return_value=result):
                with self.assertRaises(ff.FidelityError):
                    ff.run_regrow(seed, target_fidelity=3)

    def test_seed_round_trip_regrows_without_source_file(self) -> None:
        source = self.dir / "source.md"
        seed = self.dir / "seed.json"
        grown = self.dir / "regrown.json"
        source.write_text("Purpose: Keep a bounded sample.\n`sample` must stay between 0 and 10.\n", encoding="utf-8")
        reduced = self.cli("reduce", "--input", str(source), "--depth", "3", "--output", str(seed))
        self.assertEqual(reduced.returncode, 0, reduced.stderr)
        source.unlink()
        result = self.cli("regrow", "--seed", str(seed), "--target-fidelity", "7", "--output", str(grown))
        self.assertEqual(result.returncode, 0, result.stderr)
        layers = json.loads(grown.read_text(encoding="utf-8"))["layers"]
        self.assertEqual([item["fidelity_rung"] for item in layers], list(range(1, 8)))
        self.assertEqual(layers[1]["expanded_elements"][0]["invariant_candidates"][0]["statement"],
                         "`sample` must stay between 0 and 10.")


if __name__ == "__main__":
    unittest.main(verbosity=2)
