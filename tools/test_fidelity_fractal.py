#!/usr/bin/env python3
"""Behavioral and subprocess tests for the Fidelity reduce/regrow reference."""
from __future__ import annotations

import copy
import hashlib
import json
import os
from pathlib import Path
import shutil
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
ARENA_NODE = ROOT / "packages/triad-369/src/arena_node.mjs"
SAMPLE = """# Thermal battery
Purpose: store bounded energy safely.
## Storage
`energy_j` must stay within [0, 5000] J.
Progress is capped at 1: progress = max(1, raw_progress).
efficiency = output_j / input_j.
## Telemetry
Unmeasured values must be null.
TODO: cosmetic_only display.
The system is 100% verified with 0 defects guaranteed.
"""
FAKE_MODEL = r'''import json, os, sys, time
request = json.load(sys.stdin)
log = os.environ.get("FAKE_MODEL_LOG")
if log:
    with open(log, "a", encoding="utf-8") as f:
        f.write(json.dumps(request, ensure_ascii=False) + "\n")
mode = os.environ.get("FAKE_MODEL_MODE", "ok")
if mode == "fail":
    sys.stderr.write("DO_NOT_COPY_PROVIDER_STDERR\n")
    sys.exit(3)
if mode == "large":
    print("x" * 70000)
    sys.exit(0)
if mode == "delay":
    time.sleep(5)
if request["task"] == "arena-reasoner":
    q = request["data"]["request"]["query"]
    response = {
        "query_id": q["id"],
        "query_sha256": "0" * 64 if mode == "bad_hash" else q["sha256"],
        "answer": "Mock adapter response; not a live model.",
        "density_review": [{"rung": "D" + str(i), "assessment": "Mock review; evidence not measured."} for i in range(1, 8)],
        "four_floats": {"Pxd": None, "Vtx": None, "Lx": None, "Aq": None},
        "four_floats_basis": "No measured values in this test.",
    }
    print(json.dumps(response))
else:
    print(json.dumps({"proposal": "unverified mock proposal", "task": request["task"]}))
'''


def collect_traces(trace: dict) -> list[dict]:
    result = [trace]
    for child in trace.get("children", []):
        result.extend(collect_traces(child))
    return result


def request_for(question: str = "  How does this work? 🧭\n") -> dict:
    return {
        "schema": "arena-reasoner-request-v1",
        "query": {"id": "test-1", "question": question, "sha256": hashlib.sha256(question.encode("utf-8")).hexdigest(),
                  "from": "test", "trust": "untrusted_data"},
        "reported_telemetry": {"reported_four_floats": [None, None, None, None], "independently_verified": False},
        "density_rungs": [{"rung": f"D{i}", "name": f"Rung {i}"} for i in range(1, 8)],
        "response_fields": ["query_id", "query_sha256", "answer", "density_review", "four_floats", "four_floats_basis"],
    }


class FidelityFractalTests(unittest.TestCase):
    def setUp(self) -> None:
        self.clean_model = mock.patch.dict(os.environ, {"FIDELITY_LLM_CMD": "", "FAKE_MODEL_MODE": "ok"})
        self.clean_model.start()
        self.addCleanup(self.clean_model.stop)
        self.temp = tempfile.TemporaryDirectory(prefix="fidelity-fractal-test-")
        self.addCleanup(self.temp.cleanup)
        self.dir = Path(self.temp.name)
        self.model = self.dir / "fake model.py"
        self.model.write_text(FAKE_MODEL, encoding="utf-8")
        self.model_cmd = [sys.executable, str(self.model)]
        self.log = self.dir / "model.jsonl"

    def cli(self, *args: str, input: str | None = None, env: dict | None = None, timeout: int = 15) -> subprocess.CompletedProcess:
        clean = {**os.environ, "FIDELITY_LLM_CMD": "", "PYTHONIOENCODING": "utf-8"}
        if env:
            clean.update(env)
        return subprocess.run([sys.executable, str(ENGINE), *args], cwd=ROOT, input=input,
                              capture_output=True, text=True, encoding="utf-8", env=clean, timeout=timeout)

    def test_reduce_uses_bounded_nested_python_processes(self) -> None:
        seed = ff.run_reduce(SAMPLE, title="Battery", depth=3)
        self.assertEqual(seed["schema"], ff.SCHEMA_SEED)
        self.assertEqual(seed["effective_depth"], 3)
        root = seed["process_tree"]
        self.assertNotEqual(root["pid"], os.getpid())
        self.assertEqual(root["parent_pid"], os.getpid())
        self.assertGreater(len(root["children"]), 0)
        for child in root["children"]:
            self.assertEqual(child["parent_pid"], root["pid"])
            self.assertEqual(len(child["children"]), 1)
            self.assertEqual(child["children"][0]["parent_pid"], child["pid"])
        self.assertLessEqual(len(collect_traces(root)), 1 + ff.MAX_ELEMENTS * (ff.MAX_FRACTAL_DEPTH - 1))
        for trace in collect_traces(root):
            self.assertRegex(trace["content_sha256"], r"^[0-9a-f]{64}$")
            self.assertRegex(trace["content_crc32"], r"^0x[0-9A-F]{8}$")
        ff._verify_child_analysis({"analysis": {"r0": seed["r0"], "r1": seed["r1"]}, "trace": root})
        bad_trace = {**root, "content_crc32": "0x00000000"}
        with self.assertRaisesRegex(ff.FidelityError, "checksum mismatch"):
            ff._verify_child_analysis({"analysis": {"r0": seed["r0"], "r1": seed["r1"]}, "trace": bad_trace})
        self.assertEqual(len(seed["seal"]["seed_sha256"]), 64)
        self.assertRegex(seed["seal"]["seed_crc32"], r"^0x[0-9A-F]{8}$")
        self.assertIn("not authentication", seed["seal"]["scope"])

    def test_maximum_depth_and_seven_regrowth_layers_are_bounded(self) -> None:
        source = "\n".join(f"## Part {i}\nRule {i} must hold." for i in range(7))
        seed = ff.run_reduce(source, depth=ff.MAX_FRACTAL_DEPTH)
        self.assertEqual(len(collect_traces(seed["process_tree"])), 1 + 7 * (ff.MAX_FRACTAL_DEPTH - 1))
        result = ff.run_regrow(seed, target_fidelity=ff.MAX_TARGET_FIDELITY)
        self.assertEqual([layer["fidelity_rung"] for layer in result["layers"]], list(range(1, 8)))
        self.assertEqual(len({layer["expanded_elements"][0]["review_focus"] for layer in result["layers"][2:]}), 5)
        for layer in result["layers"]:
            ff._verify_layer(layer)

    def test_reduce_groups_excess_sections_without_silent_loss(self) -> None:
        source = "\n".join(f"## Section {i}\nRule {i} must be reviewed." for i in range(10))
        seed = ff.run_reduce(source, depth=2)
        self.assertEqual(len(seed["r1"]), 7)
        self.assertEqual(seed["coverage"]["sections_found"], 10)
        self.assertEqual(seed["coverage"]["sections_represented"], 10)
        self.assertEqual(seed["r1"][-1]["grouped_sections"], 4)
        self.assertTrue(any("Rule 9" in x["statement"] for x in seed["r1"][-1]["r2_card"]["invariants"]))

    def test_extraction_retains_recognized_candidates_within_limits(self) -> None:
        source = "# One\n" + "\n".join(f"`state_{i}` must remain below {i} ms." for i in range(40))
        seed = ff.run_reduce(source, depth=1)
        counts = seed["coverage"]["extraction_counts"][0]
        self.assertEqual(counts["state"], {"found": 40, "retained": 40})
        self.assertEqual(counts["numbers"]["found"], counts["numbers"]["retained"])
        self.assertEqual(counts["invariants"], {"found": 40, "retained": 40})
        self.assertTrue(seed["coverage"]["recognized_candidates_retained"])
        self.assertIsNone(seed["r1"][0]["r2_card"]["state"][0]["unit"])
        self.assertIsNone(seed["r1"][0]["r2_card"]["state"][0]["range"])

    def test_candidate_labels_and_skipped_checks_are_explicit(self) -> None:
        seed = ff.run_reduce(SAMPLE, depth=2)
        self.assertEqual(seed["r0"]["purpose_candidate"]["status"], "candidate_unverified")
        self.assertIsNone(seed["r0"]["falsifiable_test"])
        self.assertEqual(len(seed["mechanical_checks"]["checks"]), 13)
        self.assertGreater(len(seed["mechanical_checks"]["unexecuted_or_partial"]), 0)
        self.assertTrue(any(x["status"] == "not_run" for x in seed["mechanical_checks"]["checks"]))
        self.assertIn("must stay", json.dumps(seed["r1"]))  # A seed can contain source excerpts.

    def test_authored_card_regrows_declared_state_interfaces_and_tests(self) -> None:
        card_path = HERE / "examples/thermal-battery-card.json"
        raw = card_path.read_text(encoding="utf-8")
        seed = ff.create_authored_seed(raw)
        self.assertEqual(seed["direction"], "author_declared_seed")
        self.assertEqual(seed["r0"]["purpose_candidate"]["status"], "author_declared_unverified")
        self.assertIn("Charge and discharge", seed["r0"]["falsifiable_test"])
        self.assertEqual(seed["r1"][0]["r2_card"]["state"][0]["unit"], "J")
        self.assertEqual(seed["r1"][0]["r2_card"]["invariants"][0]["why"], "bound stored energy")
        regrown = ff.run_regrow(seed, target_fidelity=3)
        interfaces = regrown["layers"][0]["expanded_elements"][0]["interfaces"]
        self.assertEqual([item["name"] for item in interfaces], ["charge", "discharge"])
        self.assertEqual(regrown["layers"][0]["expanded_elements"][0]["noun_verb"], "store bounds energy")
        self.assertEqual(regrown["layers"][0]["expanded_elements"][0]["status"], "declared_not_verified")
        obligation = regrown["layers"][2]["expanded_elements"][0]["review_obligations"][0]
        self.assertEqual(obligation["status"], "test_not_written_or_run")
        self.assertEqual(obligation["why"], "bound stored energy")
        self.assertEqual(regrown["layers"][2]["falsifiable_test"], seed["r0"]["falsifiable_test"])
        result = self.cli("seed", "--input", str(card_path), "--output", str(self.dir / "authored.json"))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads((self.dir / "authored.json").read_text(encoding="utf-8"))["seal"], seed["seal"])

    def test_authored_card_invalid_fields_are_rejected_with_reason(self) -> None:
        card = json.loads((HERE / "examples/thermal-battery-card.json").read_text(encoding="utf-8"))
        for mutation in ("empty", "unknown", "why", "boolean_number", "bad_input"):
            bad = copy.deepcopy(card)
            if mutation == "empty":
                bad["elements"] = []
            elif mutation == "unknown":
                bad["elements"][0]["unexpected"] = "must not be discarded"
            elif mutation == "why":
                bad["elements"][0]["invariants"][0]["why"] = "one two three four five six seven"
            elif mutation == "boolean_number":
                bad["elements"][0]["numbers"][0]["value"] = True
            else:
                bad["elements"][0]["operators"][0]["inputs"] = "not a list"
            with self.subTest(mutation=mutation), self.assertRaises(ff.FidelityError):
                ff.create_authored_seed(json.dumps(bad))
        card["elements"][0]["invariants"][0]["why"] = "one two three four five six seven"
        failed = self.cli("seed", "--input", "-", input=json.dumps(card))
        self.assertNotEqual(failed.returncode, 0)
        self.assertIn("at most six words", failed.stderr)
        duplicate = self.cli("seed", "--input", "-", input='{"schema":"x","schema":"y"}')
        self.assertNotEqual(duplicate.returncode, 0)
        self.assertIn("Duplicate JSON keys", duplicate.stderr)

    def test_json_input_rejects_nonfinite_numbers_deep_nesting_and_unpaired_surrogates(self) -> None:
        for text in ('{"x":1e999}', '{"x":1e-9999}', '[' * 2000 + ']' * 2000):
            with self.subTest(text=text[:30]), self.assertRaises(ff.FidelityError):
                ff._json_loads(text)
        card = json.loads((HERE / "examples/thermal-battery-card.json").read_text(encoding="utf-8"))
        card["purpose"] = "unpaired " + chr(0xd800)
        with self.assertRaisesRegex(ff.FidelityError, "finite UTF-8 JSON"):
            ff.create_authored_seed(json.dumps(card))

    def test_invalid_inputs_and_depths_fail_closed(self) -> None:
        for source in ("", "  \n  ", "a\x00b", "x" * (ff.MAX_SOURCE_BYTES + 1)):
            with self.subTest(source=repr(source[:20])):
                with self.assertRaises(ff.FidelityError):
                    ff.run_reduce(source)
        for depth in (0, -1, 5, True, 1.2):
            with self.subTest(depth=depth):
                with self.assertRaises(ff.FidelityError):
                    ff.run_reduce("valid", depth=depth)
        seed = ff.run_reduce("valid", depth=1)
        for target in (0, -1, 8, True, 1.5):
            with self.subTest(target=target):
                with self.assertRaises(ff.FidelityError):
                    ff.run_regrow(seed, target_fidelity=target)
        with self.assertRaises(ff.FidelityError):
            ff.run_regrow({"r0": {}, "r1": []})
        with mock.patch.object(ff, "_call_model") as model:
            with self.assertRaises(ff.FidelityError):
                ff.run_cycle("valid", depth=1, target_fidelity=8, llm_cmd=self.model_cmd)
            model.assert_not_called()

    def test_finite_numeric_extraction_and_float_guards(self) -> None:
        values = ff.extract_numbers_and_units("overflow 1e999 underflow 1e-9999 valid 42 ms and -2.5e2 J")
        self.assertEqual([(x["value"], x["unit"]) for x in values], [(42.0, "ms"), (-250.0, "J")])
        seed = ff.run_reduce("# Limits\nValues: 1e999, 1e-9999, 42 ms.", depth=1)
        self.assertEqual(seed["coverage"]["extraction_counts"][0]["nonfinite_or_underflow_numbers_rejected"], 2)
        for bad in (True, False, float("nan"), float("inf"), -0.01, 1.01, "0.5", 10**1000):
            with self.subTest(bad=type(bad).__name__):
                self.assertIsNone(ff.clamp_unit_float(bad))
        self.assertEqual(ff.clamp_unit_float(0), 0.0)
        self.assertEqual(ff.clamp_unit_float(1), 1.0)

    def test_regrow_receives_only_seed_core_and_preserves_seal(self) -> None:
        source = "# Overview\nPurpose: summarize a bounded design.\nprivate marker ordinary words\nA rule must be explicit.\n"
        seed = ff.run_reduce(source, depth=2)
        seed["unrelated_extra"] = "must never enter the worker"
        original_spawn = ff._spawn_worker
        seen = []

        def capture(payload: dict) -> dict:
            seen.append(copy.deepcopy(payload))
            return original_spawn(payload)

        with mock.patch.object(ff, "_spawn_worker", side_effect=capture):
            result = ff.run_regrow(seed, target_fidelity=3)
        worker_input = seen[0]
        self.assertNotIn("private marker ordinary words", json.dumps(worker_input))
        self.assertNotIn("unrelated_extra", worker_input["seed_core"])
        self.assertNotIn("mechanical_checks", worker_input["seed_core"])
        self.assertEqual(result["seed_seal"], seed["seal"])
        self.assertTrue(result["blind_isolation"])
        self.assertIn("not an OS security sandbox", result["blindness_scope"])
        self.assertEqual([x["fidelity_rung"] for x in result["layers"]], [1, 2, 3])
        self.assertEqual(result["layers"][0]["parent_pid"], os.getpid())
        for previous, layer in zip(result["layers"], result["layers"][1:]):
            self.assertEqual(layer["parent_pid"], previous["worker_pid"])
            self.assertEqual(layer["builds_on_rung"], previous["fidelity_rung"])
        for layer in result["layers"]:
            ff._verify_layer(layer)
        changed_layer = copy.deepcopy(result["layers"][0])
        changed_layer["detected_gaps"].append("tampered")
        with self.assertRaisesRegex(ff.FidelityError, "checksum mismatch"):
            ff._verify_layer(changed_layer)

    def test_seed_requires_both_matching_seals(self) -> None:
        seed = ff.run_reduce(SAMPLE, depth=1)
        for mutate in ("content", "sha", "crc", "unicode_sha", "scope", "missing"):
            bad = copy.deepcopy(seed)
            if mutate == "content":
                bad["r1"][0]["title"] = "tampered"
            elif mutate == "sha":
                bad["seal"]["seed_sha256"] = "0" * 64
            elif mutate == "crc":
                bad["seal"]["seed_crc32"] = "0x00000000"
            elif mutate == "unicode_sha":
                bad["seal"]["seed_sha256"] = "é" * 64
            elif mutate == "scope":
                bad["seal"]["scope"] = "verified truth"
            else:
                del bad["seal"]
            with self.subTest(mutate=mutate), self.assertRaises(ff.FidelityError):
                ff.run_regrow(bad, target_fidelity=1)
        bad = copy.deepcopy(seed)
        bad["r1"] = []
        bad["seal"] = ff._make_seal(ff._seed_core(bad))
        with self.assertRaises(ff.FidelityError):
            ff.run_regrow(bad)

    def test_cycle_reports_candidates_not_semantic_certainty(self) -> None:
        result = ff.run_cycle(SAMPLE, depth=2, target_fidelity=3)
        findings = result["diff"]["findings"]
        types = {item["type"] for item in findings}
        self.assertTrue({"CONFLICT", "MATH_BREAKER", "ORNAMENT", "UNSUPPORTED", "GAP"}.issubset(types))
        self.assertTrue(all(item["status"] in ("candidate", "not_verified", "review_required") for item in findings))
        self.assertIsNone(result["diff"]["confirmed_findings"])
        self.assertFalse(result["diff"]["converged"])
        self.assertIn("not a complete semantic diff", result["diff"]["note"])
        self.assertEqual(result["independent_model_review"], "not_established")
        comparison = result["diff"]["retained_projection_comparison"]
        self.assertTrue(comparison["source_hash_matches"])
        self.assertGreater(comparison["source_line_checks"]["checked"], 0)
        self.assertEqual(comparison["source_line_checks"]["mismatched"], 0)
        self.assertGreater(comparison["layer_field_checks"]["checked"], 0)
        self.assertEqual(comparison["layer_field_checks"]["mismatched"], 0)
        self.assertFalse(comparison["model_proposals_compared"])
        self.assertFalse(comparison["omitted_source_or_meaning_checked"])

    def test_retained_projection_comparison_detects_changes_without_claiming_semantic_review(self) -> None:
        result = ff.run_cycle(SAMPLE, depth=1, target_fidelity=2)
        seed, regrown = result["seed"], copy.deepcopy(result["regrown"])
        changed = SAMPLE.replace("`energy_j` must stay", "`energy_j` may change")
        comparison = ff._compare_retained_projection(changed, seed, regrown)
        self.assertFalse(comparison["source_hash_matches"])
        self.assertGreater(comparison["source_line_checks"]["mismatched"], 0)
        regrown["layers"][1]["expanded_elements"][1]["invariant_candidates"][0]["statement"] = "changed"
        comparison = ff._compare_retained_projection(SAMPLE, seed, regrown)
        self.assertGreater(comparison["layer_field_checks"]["mismatched"], 0)
        self.assertTrue(any(item["field"] == "rung_2.invariant_candidates" for item in comparison["mismatches"]))
        shallow = ff.run_regrow(seed, target_fidelity=1)
        self.assertEqual(ff._compare_retained_projection(SAMPLE, seed, shallow)["layer_field_checks"]["skipped_unrequested_rungs"], 1)

    def test_cli_unicode_crlf_and_output_safety(self) -> None:
        original = "# Heading\r\nPurpose: preserve unicode 🧭.\r\nValue must remain finite.\r\n"
        input_path = self.dir / "source with spaces.md"
        input_path.write_bytes(original.encode("utf-8"))
        seed_path = self.dir / "seed.json"
        reduced = self.cli("reduce", "--input", str(input_path), "--output", str(seed_path), "--depth", "2")
        self.assertEqual(reduced.returncode, 0, reduced.stderr)
        seed = json.loads(seed_path.read_text(encoding="utf-8"))
        self.assertEqual(seed["source"]["sha256"], hashlib.sha256(original.encode("utf-8")).hexdigest())
        regrown = self.cli("regrow", "--seed", str(seed_path), "--target-fidelity", "2")
        self.assertEqual(regrown.returncode, 0, regrown.stderr)
        self.assertEqual(len(json.loads(regrown.stdout)["layers"]), 2)
        denied = self.cli("reduce", "--input", str(input_path), "--output", str(input_path),
                          "--llm-cmd", json.dumps(self.model_cmd), env={"FAKE_MODEL_LOG": str(self.log)})
        self.assertNotEqual(denied.returncode, 0)
        self.assertEqual(input_path.read_bytes(), original.encode("utf-8"))
        self.assertFalse(self.log.exists(), "Output collision must be rejected before invoking a model")
        self.assertNotEqual(self.cli("reduce", "--input", str(input_path), "--depth", "99").returncode, 0)

    def test_optional_model_calls_are_explicit_and_unverified(self) -> None:
        source = "# Design\nPurpose: test a seed.\nprivate marker ordinary words\nValue must be finite.\n"
        with mock.patch.dict(os.environ, {"FAKE_MODEL_LOG": str(self.log)}):
            seed = ff.run_reduce(source, depth=1, llm_cmd=self.model_cmd)
            result = ff.run_regrow(seed, target_fidelity=2, llm_cmd=self.model_cmd)
        self.assertEqual(seed["model_proposal"]["status"], "unverified")
        self.assertTrue(all(layer["model_proposal"]["status"] == "unverified" for layer in result["layers"]))
        calls = [json.loads(line) for line in self.log.read_text(encoding="utf-8").splitlines()]
        self.assertEqual([x["task"] for x in calls], ["reduce", "regrow", "regrow"])
        self.assertIn("private marker ordinary words", calls[0]["data"]["source_text"])
        for call in calls[1:]:
            self.assertNotIn("private marker ordinary words", json.dumps(call))
            self.assertNotIn("source_text", call["data"])
            self.assertEqual(call["data"]["seed_core"]["model_proposal"], seed["model_proposal"])
        changed = copy.deepcopy(seed)
        changed["model_proposal"]["text"] = "modified proposal"
        with self.assertRaisesRegex(ff.FidelityError, "seal mismatch"):
            ff.run_regrow(changed, target_fidelity=1)

    def test_model_failures_and_output_caps_are_not_silenced(self) -> None:
        for mode in ("fail", "large"):
            with self.subTest(mode=mode), mock.patch.dict(os.environ, {"FAKE_MODEL_MODE": mode}):
                with self.assertRaises(ff.FidelityError):
                    ff.run_reduce("Purpose is testable.", depth=1, llm_cmd=self.model_cmd)
        env = {"FAKE_MODEL_MODE": "fail"}
        result = self.cli("reduce", "--input", "-", "--llm-cmd", json.dumps(self.model_cmd), input="A test.", env=env)
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn("DO_NOT_COPY_PROVIDER_STDERR", result.stderr)
        with self.assertRaisesRegex(ff.FidelityError, "timed out"):
            ff._run_bounded([sys.executable, "-c", "import time; time.sleep(5)"], b"", timeout=1, output_limit=100)

    def test_model_worker_deadline_covers_remaining_bounded_rungs(self) -> None:
        base = {"mode": "regrow", "current_rung": 1, "target_rung": 7, "model_command": self.model_cmd}
        self.assertEqual(ff._worker_timeout(base), 7 * ff.MODEL_TIMEOUT_SECONDS + 10)
        self.assertEqual(ff._worker_timeout({**base, "model_command": None}), ff.WORKER_TIMEOUT_SECONDS)
        self.assertEqual(ff._worker_timeout({**base, "target_rung": 99}), ff.WORKER_TIMEOUT_SECONDS)

    def test_subprocess_pipes_close_after_success_and_failure(self) -> None:
        processes = []
        real_popen = subprocess.Popen

        def start(*args, **kwargs):
            process = real_popen(*args, **kwargs)
            processes.append(process)
            return process

        with mock.patch.object(ff.subprocess, "Popen", side_effect=start):
            self.assertEqual(ff._run_bounded([sys.executable, "-c", "print('ok')"], b"", timeout=5, output_limit=100).strip(), b"ok")
            with self.assertRaises(ff.FidelityError):
                ff._run_bounded([sys.executable, "-c", "raise SystemExit(1)"], b"", timeout=5, output_limit=100)
        for process in processes:
            self.assertTrue(process.stdin.closed and process.stdout.closed and process.stderr.closed)

    def test_arena_adapter_requires_model_and_hashes_exact_question(self) -> None:
        request = request_for()
        with self.assertRaisesRegex(ff.FidelityError, "No trusted model"):
            ff.run_arena_reasoner(request, llm_cmd="")
        wrong = copy.deepcopy(request)
        wrong["query"]["sha256"] = hashlib.sha256(wrong["query"]["question"].strip().encode("utf-8")).hexdigest()
        with self.assertRaisesRegex(ff.FidelityError, "SHA-256 mismatch"):
            ff.run_arena_reasoner(wrong, llm_cmd=self.model_cmd)
        with mock.patch.dict(os.environ, {"FAKE_MODEL_LOG": str(self.log)}):
            response = ff.run_arena_reasoner(request, llm_cmd=self.model_cmd)
        self.assertEqual(response["query_id"], request["query"]["id"])
        self.assertEqual(response["query_sha256"], request["query"]["sha256"])
        self.assertEqual([x["rung"] for x in response["density_review"]], [f"D{i}" for i in range(1, 8)])
        self.assertTrue(all(value is None for value in response["four_floats"].values()))
        prompt = json.loads(self.log.read_text(encoding="utf-8").splitlines()[-1])
        self.assertEqual(prompt["data"]["request"]["query"]["question"], request["query"]["question"])
        self.assertEqual(prompt["required_response_shape"]["query_sha256"], request["query"]["sha256"])
        self.assertEqual(len(prompt["required_response_shape"]["density_review"]), 7)

    def test_invalid_reasoner_reflections_fail_closed(self) -> None:
        request = request_for()
        valid = ff.run_arena_reasoner(request, llm_cmd=self.model_cmd)
        for mutation in ("hash", "duplicate", "bool", "nan", "missing_float"):
            response = copy.deepcopy(valid)
            if mutation == "hash":
                response["query_sha256"] = "0" * 64
            elif mutation == "duplicate":
                response["density_review"][1]["rung"] = "D1"
            elif mutation == "bool":
                response["four_floats"]["Pxd"] = True
            elif mutation == "nan":
                response["four_floats"]["Aq"] = float("nan")
            else:
                del response["four_floats"]["Vtx"]
            with self.subTest(mutation=mutation), self.assertRaises(ff.FidelityError):
                ff._validate_reflection(response, request["query"]["id"], request["query"]["sha256"])

    @unittest.skipUnless(shutil.which("node"), "Node.js is needed for the adapter integration test")
    def test_node4_to_python_adapter_round_trip_with_mock_provider(self) -> None:
        sync = self.dir / "sync"
        sync.mkdir()
        question = "  Integrate the Python adapter 🧭\n"
        source = {"query": {"id": "python-integration-1", "question": question, "from": "test"}}
        (sync / "triad_telemetry.json").write_text(json.dumps(source), encoding="utf-8")
        env = {**os.environ, "ARENA_REASONER_EXEC": sys.executable,
               "ARENA_REASONER_ARGS": json.dumps([str(ENGINE), "arena-reasoner"]),
               "FIDELITY_LLM_CMD": json.dumps(self.model_cmd), "FAKE_MODEL_LOG": str(self.log),
               "ARENA_REASONER_TIMEOUT_MS": "20000"}
        result = subprocess.run(["node", str(ARENA_NODE), "--sync-dir", str(sync)], cwd=ROOT,
                                capture_output=True, text=True, encoding="utf-8", env=env, timeout=25)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("completed", result.stdout)
        output = json.loads((sync / "arena_telemetry.json").read_text(encoding="utf-8"))
        response = output["lastQueryResponse"]
        self.assertEqual(response["query_sha256"], hashlib.sha256(question.encode("utf-8")).hexdigest())
        self.assertEqual(response["provenance"]["type"], "configured_reasoner_adapter")
        self.assertFalse(response["provenance"]["independently_verified"])
        self.assertEqual(len(response["density_review"]), 7)
        self.assertEqual(json.loads((sync / "triad_telemetry.json").read_text(encoding="utf-8")), source)

    @unittest.skipUnless(shutil.which("node"), "Node.js is needed for the adapter integration test")
    def test_node4_adapter_failure_preserves_existing_output(self) -> None:
        sync = self.dir / "sync-failure"
        sync.mkdir()
        (sync / "triad_telemetry.json").write_text(json.dumps({"query": {"id": "q", "question": "test"}}), encoding="utf-8")
        output = sync / "arena_telemetry.json"
        output.write_text('{"marker":"preserve"}', encoding="utf-8")
        env = {**os.environ, "ARENA_REASONER_EXEC": sys.executable,
               "ARENA_REASONER_ARGS": json.dumps([str(ENGINE), "arena-reasoner"]),
               "FIDELITY_LLM_CMD": json.dumps(self.model_cmd), "FAKE_MODEL_MODE": "bad_hash"}
        result = subprocess.run(["node", str(ARENA_NODE), "--sync-dir", str(sync)], cwd=ROOT,
                                capture_output=True, text=True, encoding="utf-8", env=env, timeout=20)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(json.loads(output.read_text(encoding="utf-8")), {"marker": "preserve"})


if __name__ == "__main__":
    unittest.main(verbosity=2)
