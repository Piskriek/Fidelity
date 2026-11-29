"""Phase 2B: the Golf Manager 2027 round-trip harness (benchmarks/golf_manager_roundtrip.py) and the L1 fix.

Hermetic by default: a throwaway git repository stands in for GolfManager2027, a deterministic ``FakeGate`` stands
in for tsc/node, and every Ollama call goes to a mocked opener (zero network). One integration class runs the real
gate against the real F:\\Repos\\GolfManager2027 (read-only) and is skipped where that checkout or Node is absent.
"""
from __future__ import annotations

import json
import os
import subprocess
import unittest
import urllib.error
from collections.abc import Mapping
from typing import Any

from benchmarks import golf_manager_roundtrip as gm
from benchmarks.golf_manager_roundtrip import (
    BenchError, BenchTarget, FixtureWorker, GateCalibrationError, GateStep, MalformedWorkerOutput, OllamaWorker,
    WorkerUnavailable, Workspace, compose_worker_prompt, consume_response, export_bundle, ka_for_handoff,
    ka_for_ollama, parse_file_blocks, pick_model, prepare, probe_ollama, purity_violations, run_expand,
)
from bob.telemetry import run_jubilee
from earth.expand import BaTask
from pluto.archive import create_live
from schemas.primitives import sha256_hex
from schemas.saturn_cartridge import parse_cartridge_bytes, read_verified_cartridge, serialize_cartridge
from tests.janus2_support import JanusCase
from tests.janus_support import ISNAD, TempDirCase, make_cartridge

MODULE = "src/score.ts"
TEST = "tests/score.test.ts"
GOOD_TS = """// A tiny pure scorer (unit-test stand-in for a GolfManager2027 module).
export type Hole = { par: number; strokes: number };
export const MAX_HOLES: number = 18;
export function toPar(h: Hole): number {
  return h.strokes - h.par;
}
"""
TEST_TS = """import { test } from 'node:test';
import assert from 'node:assert/strict';
import { toPar } from '../src/score';
test('toPar', () => { assert.equal(toPar({ par: 4, strokes: 5 }), 1); });
"""
LOST_API_TS = "export type Hole = { par: number; strokes: number };\nexport const MAX_HOLES: number = 18;\n"
STAMP = "2026-11-29T18:00:00Z"


def read_json(path: str) -> Any:
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def block(text: str, path: str = MODULE) -> str:
    return f"Sure, here it is.\n=== FILE: {path} ===\n```ts\n{text}```\n=== END FILE ===\n"


class FakeGate:
    """Deterministic, non-live stand-in for tsc + node:test: passes exactly the modules it was told are good."""
    live = False
    label = "fake gate (unit tests only, NON-LIVE)"

    def __init__(self, good: set[bytes]) -> None:
        self.good = good
        self.calls: list[str] = []
        self.logs: list[dict[str, Any]] = []

    def typecheck(self, module_bytes: bytes) -> GateStep:
        self.calls.append("typecheck")
        ok = b"TYPE_ERROR" not in module_bytes
        return GateStep(ok, "fake tsc: ok" if ok else "fake tsc: TYPE_ERROR marker")

    def run_tests(self, module_bytes: bytes) -> GateStep:
        self.calls.append("run_tests")
        ok = module_bytes in self.good
        log = f"# tests 1\n# pass {int(ok)}\n# fail {int(not ok)}\n"
        return GateStep(ok, f"fake node:test: pass {int(ok)}/1", log)


def git(repo: str, *args: str) -> str:
    proc = subprocess.run(["git", "-c", "safe.directory=*", "-c", "core.autocrlf=false", "-c", "user.name=janus",
                           "-c", "user.email=janus@example.invalid", "-c", "commit.gpgsign=false", "-C", repo,
                           *args], capture_output=True, stdin=subprocess.DEVNULL, check=True)
    return proc.stdout.decode("utf-8").strip()


class RoundTripCase(TempDirCase):
    """A throwaway source repo (committed module + test) and an isolated bench workspace."""

    def setUp(self) -> None:
        super().setUp()
        self.repo = self.path("srcrepo")
        os.makedirs(self.repo)
        git(self.repo, "init", "-q")
        self.put_repo(MODULE, GOOD_TS)
        self.put_repo(TEST, TEST_TS)
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "fixture")
        self.commit = git(self.repo, "rev-parse", "HEAD")
        self.target = BenchTarget(repo=self.repo, module=MODULE, test=TEST, expected_tests=1,
                                  cartridge_id="golf_manager_2027", domain="golf_manager_2027",
                                  description="a unit-test stand-in scorer")
        self.gate = FakeGate({GOOD_TS.encode()})
        self.out = self.path("bench")

    def put_repo(self, rel: str, text: str) -> None:
        p = os.path.join(self.repo, *rel.split("/"))
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)

    def factory(self, pinned: Mapping[str, bytes], ws: Workspace) -> FakeGate:
        self.assertEqual(set(pinned), {TEST})                                     # the module is never pinned
        return self.gate

    def prep(self, out: str | None = None) -> gm.Prepared:
        return prepare(self.target, out or self.out, gate_factory=self.factory, timestamp_utc=STAMP)

    def events(self, out: str | None = None) -> list[str]:
        ledger = Workspace.at(out or self.out).ledger
        with open(ledger, "rb") as fh:
            return [json.loads(line)["event_type"] for line in fh.read().split(b"\n")[:-1]]


class FixtureRoundTrip(RoundTripCase):
    def test_pass_venus_saturn_earth_bob_jubilee(self) -> None:
        prep = self.prep()
        self.assertEqual(prep.reduced.status, "created")
        cart = prep.reduced.cartridge
        self.assertIn(f"{MODULE} :: export function toPar(h: Hole): number", cart["core_invariants"])
        self.assertIn(f"GolfManager2027@{self.commit}", cart["isnad"]["git_commit"])
        self.assertIn("fidelity@", cart["isnad"]["git_commit"])
        self.assertTrue(cart["state_vector"]["flags_8bit"] & (1 << 4))          # control log: zero failures
        worker = FixtureWorker(block(GOOD_TS))
        out = run_expand(prep, worker, ka_for_ollama(), run_id="fx-pass")
        self.assertEqual(out.result.status, "PASS", out.result.failures)
        self.assertEqual(out.result.unchecked_invariants, ())                    # every invariant had a check
        self.assertTrue(all(c.passed for c in out.result.checks))
        self.assertEqual(out.observation.reading.as_json(),
                         {"clarity": 1.0, "churn": 0, "drag": float(out.result.prompt_tokens
                                                                    + out.result.output_tokens),
                          "zero_delta": False})
        self.assertEqual(out.jubilee.status, "OK")
        self.assertEqual(self.events(), ["cartridge_created", "expand_passed", "telemetry_recorded",
                                         "jubilee_completed"])
        prompt = worker.prompts[0]
        self.assertNotIn("return h.strokes - h.par", prompt)                     # clean room: body withheld
        self.assertIn("toPar", prompt)
        self.assertIn("assert.equal(toPar({ par: 4, strokes: 5 }), 1)", prompt)  # the pinned test is in Spectrum
        report = read_json(out.report_path)
        self.assertEqual((report["verdict"], report["worker"]["live"], report["control_gate"]["live"]),
                         ("PASS", False, False))                                  # fixture + fake: labelled non-live
        self.assertEqual(report["artifacts_sha256"], {MODULE: sha256_hex(GOOD_TS.encode())})
        with self.assertRaises(BenchError):                                       # run ids are single-use
            run_expand(prep, worker, ka_for_ollama(), run_id="fx-pass")
        self.assertEqual(self.prep().reduced.status, "unchanged")                # re-reduce is idempotent

    def test_honest_null_records_kintsugi_and_keeps_core(self) -> None:
        prep = self.prep()
        core = prep.reduced.cartridge["core_checksum"]
        out = run_expand(prep, FixtureWorker(block(LOST_API_TS)), ka_for_ollama(), run_id="fx-null")
        self.assertEqual((out.result.status, out.result.stage), ("HONEST_NULL", "gate"))
        joined = " | ".join(out.result.failures)
        self.assertIn("API surface lost export function toPar", joined)
        self.assertIn("pinned_node_tests", joined)
        self.assertEqual(dict(out.result.artifacts), {})                          # nothing promoted
        after = read_verified_cartridge(prep.ws.cartridge).cartridge
        self.assertEqual(after["core_checksum"], core)
        self.assertEqual(after["commentary_log"][-1]["type"], "kintsugi_regression")
        self.assertIn("fx-null", after["commentary_log"][-1]["note"])
        self.assertEqual(out.report["kintsugi"]["core_checksum_unchanged"], True)
        self.assertTrue(out.observation.reading.zero_delta)
        self.assertLess(out.observation.reading.clarity, 1.0)
        self.assertEqual(self.events(), ["cartridge_created", "honest_null", "archive_created",
                                         "commentary_appended", "telemetry_recorded", "jubilee_completed"])
        again = run_expand(self.prep(), FixtureWorker(block(LOST_API_TS)), ka_for_ollama(), run_id="fx-null-2")
        self.assertEqual(again.observation.reading.churn, 1)                     # the retry is counted

    def test_malformed_replies_fail_closed_at_the_worker_stage(self) -> None:
        prep = self.prep()
        bad = {"no-block": "I cannot do that.",
               "extra-path": block(GOOD_TS) + block("x\n", "tests/score.test.ts"),
               "unterminated": f"=== FILE: {MODULE} ===\n{GOOD_TS}",
               "escape": block(GOOD_TS, "../evil.ts")}
        for i, (name, reply) in enumerate(bad.items()):
            with self.subTest(name=name):
                out = run_expand(prep, FixtureWorker(reply), ka_for_ollama(), run_id=f"fx-bad-{i}")
                self.assertEqual((out.result.status, out.result.stage), ("HONEST_NULL", "worker"))
                self.assertIn("MalformedWorkerOutput", out.result.failures[0])
        self.assertEqual(self.gate.calls, ["typecheck", "run_tests"])            # only the control ever ran
        self.assertEqual(os.listdir(prep.ws.mars), [])                           # Mars is discarded

    def test_impure_module_is_never_executed(self) -> None:
        prep = self.prep()
        evil = GOOD_TS + "export const leak = (): string => `${process.env.PATH}`;\n"
        self.gate.good.add(evil.encode())
        calls_before = len(self.gate.calls)
        out = run_expand(prep, FixtureWorker(block(evil)), ka_for_ollama(), run_id="fx-evil")
        self.assertEqual(out.result.status, "HONEST_NULL")
        checks = {c.name: c for c in out.result.checks}
        self.assertFalse(checks["purity"].passed)
        self.assertIn("not run: purity failed", checks["pinned_node_tests"].detail)
        self.assertNotIn("run_tests", self.gate.calls[calls_before:])

    def test_gate_calibration_refuses_before_reduce(self) -> None:
        self.gate.good.clear()                                                   # the gate fails the reference
        with self.assertRaises(GateCalibrationError):
            self.prep()
        self.assertFalse(os.path.exists(Workspace.at(self.out).cartridge))

    def test_snapshot_reads_the_committed_tree_only(self) -> None:
        self.put_repo(MODULE, GOOD_TS + "export const DIRTY = 1;\n")            # uncommitted edit
        prep = self.prep()
        self.assertFalse(any("DIRTY" in inv for inv in prep.reduced.cartridge["core_invariants"]))
        with open(os.path.join(self.repo, *MODULE.split("/")), encoding="utf-8") as fh:
            self.assertIn("DIRTY", fh.read())                                    # the source repo is untouched
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "dirty")
        with self.assertRaises(BenchError):                                       # same workspace, new bytes
            prepare(self.target, self.out, gate_factory=self.factory)


class WorkerProtocol(unittest.TestCase):
    def test_parse_file_blocks_rules(self) -> None:
        allowed = {MODULE}
        crlf = f"=== FILE: {MODULE} ===\r\n\r\nexport const A = 1;\r\n\r\n=== END FILE ===\r\n"
        self.assertEqual(parse_file_blocks(crlf, allowed), {MODULE: b"export const A = 1;\n"})
        self.assertEqual(parse_file_blocks(block("export const A = 1;\n"), allowed),
                         {MODULE: b"export const A = 1;\n"})                      # one wrapping fence removed
        for name, reply in {
            "none": "nothing", "end-first": "=== END FILE ===\n",
            "nested": f"=== FILE: {MODULE} ===\n=== FILE: {MODULE} ===\n=== END FILE ===\n",
            "dup": block("a\n") + block("b\n"), "empty": f"=== FILE: {MODULE} ===\n\n=== END FILE ===\n",
            "other": block("a\n", "src/other.ts"), "indented": f"  === FILE: {MODULE} ===\na\n=== END FILE ===\n",
        }.items():
            with self.subTest(name=name), self.assertRaises(MalformedWorkerOutput):
                parse_file_blocks(reply, allowed)
        with self.assertRaises(MalformedWorkerOutput):
            parse_file_blocks(block("a\n"), {MODULE, "src/b.ts"})                  # a required block is missing

    def test_purity(self) -> None:
        self.assertEqual(purity_violations(GOOD_TS), [])
        self.assertEqual(purity_violations("// process, eval and import are fine in comments\n"
                                           "export const s = 'process';\n"), [])
        for src in ("import x from 'y';", "const a = eval('1');", "const r = require('fs');",
                    "const t = `${globalThis.x}`;", "setTimeout(() => 0, 1);",
                    "const f = (0).constructor;"):
            with self.subTest(src=src):
                self.assertTrue(purity_violations(src))

    def test_prompt_is_self_contained(self) -> None:
        p = compose_worker_prompt('{"task":1}', (MODULE,))
        self.assertIn(f"=== FILE: {MODULE} ===", p)
        self.assertTrue(p.rstrip().endswith('{"task":1}'))
        self.assertIn("no prior conversation", p)


class FakeResp:
    def __init__(self, body: bytes) -> None:
        self.body = body

    def __enter__(self) -> FakeResp:
        return self

    def __exit__(self, *exc: object) -> bool:
        return False

    def read(self, n: int = -1) -> bytes:
        return self.body


def ollama_reply(text: str, **extra: Any) -> dict[str, Any]:
    return {"model": "qwen2.5-coder:7b", "response": text, "done": True, "done_reason": "stop",
            "prompt_eval_count": 2100, "eval_count": 180, **extra}


class OllamaAdapter(RoundTripCase):
    def opener(self, reply: Any) -> Any:
        self.requests: list[Any] = []

        def open_(req: Any, timeout: float) -> FakeResp:
            self.requests.append((req, timeout))
            if isinstance(reply, BaseException):
                raise reply
            return FakeResp(json.dumps(reply).encode())
        return open_

    def test_payload_is_stateless_and_deterministic(self) -> None:
        w = OllamaWorker("qwen2.5-coder:7b", num_ctx=8192)
        p = w.build_payload("PROMPT", 512)
        self.assertEqual(p, {"model": "qwen2.5-coder:7b", "prompt": "PROMPT", "stream": False,
                             "options": {"num_ctx": 8192, "num_predict": 512, "temperature": 0, "seed": 0}})
        self.assertNotIn("context", p)                                            # zero conversation history
        self.assertNotIn("messages", p)

    def test_token_counts_are_extracted_never_guessed(self) -> None:
        text, prompt_n, eval_n, meta = OllamaWorker.extract(ollama_reply("hi"))
        self.assertEqual((text, prompt_n, eval_n, meta["eval_count"]), ("hi", 2100, 180, 180))
        for bad in (ollama_reply("hi", eval_count=None), ollama_reply("hi", prompt_eval_count=-1),
                    ollama_reply("hi", eval_count=True), ollama_reply("hi", done=False),
                    ollama_reply("hi", done_reason="length"), {"response": 1, "done": True}, ["not", "dict"]):
            with self.subTest(bad=bad), self.assertRaises(MalformedWorkerOutput):
                OllamaWorker.extract(bad)
        with self.assertRaises(BenchError):
            OllamaWorker.extract({"error": "model not found"})

    def test_live_style_round_trip_with_mocked_http(self) -> None:
        prep = self.prep()
        worker = OllamaWorker("qwen2.5-coder:7b", opener=self.opener(ollama_reply(block(GOOD_TS))))
        out = run_expand(prep, worker, ka_for_ollama(), run_id="ol-pass")
        self.assertEqual(out.result.status, "PASS", out.result.failures)
        self.assertEqual(out.result.output_tokens, 180)                           # Ollama's eval_count
        self.assertEqual(out.report["worker"]["reply"]["meta"]["prompt_eval_count"], 2100)
        self.assertTrue(out.report["worker"]["reply"]["tokens_measured"])
        req, timeout = self.requests[0]
        self.assertEqual((req.full_url, req.get_method(), timeout),
                         ("http://127.0.0.1:11434/api/generate", "POST", 900.0))
        sent = json.loads(req.data)
        self.assertEqual(sha256_hex(sent["prompt"].encode()), out.report["worker"]["prompt_sha256"])

    def test_malformed_and_unreachable_fail_closed(self) -> None:
        prep = self.prep()
        cases = {"malformed": ollama_reply("no blocks here"),
                 "truncated": ollama_reply(block(GOOD_TS), done_reason="length"),
                 "overflow": ollama_reply(block(GOOD_TS), prompt_eval_count=16_000, eval_count=900),
                 "unreachable": urllib.error.URLError(ConnectionRefusedError(10061, "refused")),
                 "http-500": urllib.error.HTTPError("http://127.0.0.1:11434/api/generate", 500, "boom", {}, None)}
        expect = {"malformed": "MalformedWorkerOutput", "truncated": "MalformedWorkerOutput",
                  "overflow": "MalformedWorkerOutput", "unreachable": "WorkerUnavailable", "http-500": "HTTP 500"}
        for i, (name, reply) in enumerate(cases.items()):
            with self.subTest(name=name):
                worker = OllamaWorker("m", opener=self.opener(reply))
                out = run_expand(prep, worker, ka_for_ollama(), run_id=f"ol-bad-{i}")
                self.assertEqual((out.result.status, out.result.stage), ("HONEST_NULL", "worker"))
                self.assertIn(expect[name], out.result.failures[0])
        self.assertEqual(read_verified_cartridge(prep.ws.cartridge).cartridge["core_checksum"],
                         prep.reduced.cartridge["core_checksum"])

    def test_probe_and_model_choice(self) -> None:
        tags = {"models": [{"name": "llama3.2:3b"}, {"name": "qwen2.5-coder:7b"}]}
        self.assertEqual(probe_ollama(opener=self.opener(tags)), ["llama3.2:3b", "qwen2.5-coder:7b"])
        self.assertEqual(self.requests[0][1], 2.0)                                # short probe timeout
        with self.assertRaises(WorkerUnavailable):
            probe_ollama(opener=self.opener(urllib.error.URLError("timed out")))
        with self.assertRaises(WorkerUnavailable):
            probe_ollama(opener=self.opener(TimeoutError("timed out")))
        with self.assertRaises(BenchError):
            probe_ollama(opener=self.opener({"nope": []}))
        self.assertEqual(pick_model(["a", "b-coder"], None), "b-coder")
        self.assertEqual(pick_model(["a", "b"], None), "a")
        self.assertIsNone(pick_model([], None))
        self.assertIsNone(pick_model(["a"], "missing"))
        self.assertEqual(pick_model(["a", "x"], "x"), "x")


class Handoff(RoundTripCase):
    def reply_file(self, name: str, text: str) -> str:
        p = self.path(name)
        with open(p, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
        return p

    def test_export_then_consume_pass_and_fail(self) -> None:
        for label, reply, verdict in (("pass", block(GOOD_TS), "PASS"), ("fail", block(LOST_API_TS), "HONEST_NULL")):
            with self.subTest(label=label):
                out_dir = self.path(f"bench-{label}")
                prep = self.prep(out_dir)
                manifest = export_bundle(prep, ka_for_handoff(), run_id=f"hand-{label}")
                with open(manifest["bundle_md"], encoding="utf-8") as fh:
                    md = fh.read()
                self.assertIn("<!-- BEGIN PROMPT -->", md)
                self.assertIn(manifest["prompt_sha256"], md)
                self.assertGreaterEqual(manifest["free_headroom_ratio"], 0.30)
                self.assertNotIn("return h.strokes - h.par", md)                  # clean room in the bundle too
                self.assertEqual(self.events(out_dir), ["cartridge_created"])     # export logs no run
                with self.assertRaises(BenchError):
                    export_bundle(prep, ka_for_handoff(), run_id="again")         # never overwrites a bundle
                out = consume_response(self.target, out_dir, self.reply_file(f"{label}.txt", reply),
                                       gate_factory=self.factory)
                self.assertEqual(out.result.status, verdict, out.result.failures)
                self.assertEqual(out.report["run_id"], f"hand-{label}")
                self.assertFalse(out.report["worker"]["reply"]["tokens_measured"])  # estimated, labelled so
                self.assertEqual(out.report["worker"]["prompt_sha256"], manifest["prompt_sha256"])
                if verdict == "HONEST_NULL":
                    self.assertEqual(out.report["kintsugi"]["core_checksum_unchanged"], True)

    def tamper_manifest(self, prep: gm.Prepared, edit: Any) -> dict[str, Any]:
        """Rewrite the exported manifest through ``edit(manifest)``; returns the original for restoring."""
        manifest_path = os.path.join(prep.ws.root, gm.BUNDLE_JSON)
        original = read_json(manifest_path)
        manifest = json.loads(json.dumps(original))
        edit(manifest)
        self.write_manifest(prep, manifest)
        return original

    def write_manifest(self, prep: gm.Prepared, manifest: Mapping[str, Any]) -> None:
        manifest_path = os.path.join(prep.ws.root, gm.BUNDLE_JSON)
        os.unlink(manifest_path)
        with open(manifest_path, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(manifest, fh)

    def assert_nothing_run(self, prep: gm.Prepared) -> None:
        """A refused consume logs no model run, writes no report/response and leaves the cartridge untouched."""
        self.assertEqual(self.events(), ["cartridge_created"])                   # no honest_null, no telemetry
        self.assertEqual(os.listdir(prep.ws.reports), [])
        self.assertEqual(os.listdir(prep.ws.responses), [])
        log = read_verified_cartridge(prep.ws.cartridge).cartridge["commentary_log"]
        self.assertNotIn("kintsugi_regression", [e["type"] for e in log])

    def test_prompt_drift_is_refused_before_expand(self) -> None:          # Phase 2B referee Low #1
        prep = self.prep()
        export_bundle(prep, ka_for_handoff(), run_id="hand-drift")
        original = self.tamper_manifest(prep, lambda m: m.update(prompt_sha256="0" * 64))
        reply = self.reply_file("r.txt", block(LOST_API_TS))                     # would be HONEST_NULL if run
        with self.assertRaisesRegex(BenchError, "prompt drift.*nothing was run"):
            consume_response(self.target, self.out, reply, gate_factory=self.factory)
        self.assert_nothing_run(prep)
        self.assertEqual(self.gate.calls, ["typecheck", "run_tests"] * 2)        # only the two control gates ran
        self.write_manifest(prep, original)                                      # the run id was not consumed
        out = consume_response(self.target, self.out, self.reply_file("ok.txt", block(GOOD_TS)),
                               gate_factory=self.factory)
        self.assertEqual((out.result.status, out.report["run_id"]), ("PASS", "hand-drift"))

    def test_run_id_path_traversal_is_refused(self) -> None:                 # Phase 2B referee Low #2
        prep = self.prep()
        export_bundle(prep, ka_for_handoff(), run_id="hand-ok")
        for bad in ("../../ESCAPED", "..", ".", "a/b", "a\\b", "C:x", "", "x" * 129, "résumé", 7, None):
            with self.subTest(run_id=bad):
                self.tamper_manifest(prep, lambda m: m.update(run_id=bad))
                with self.assertRaisesRegex(BenchError, "run_id"):
                    consume_response(self.target, self.out, self.reply_file("r.txt", block(GOOD_TS)),
                                     gate_factory=self.factory)
                self.assert_nothing_run(prep)
        escaped = os.path.normpath(os.path.join(prep.ws.reports, "..", "..", "ESCAPED"))
        for ext in (".json", ".txt"):
            self.assertFalse(os.path.lexists(escaped + ext))
        with self.assertRaisesRegex(BenchError, "run_id"):
            run_expand(prep, FixtureWorker(block(GOOD_TS)), ka_for_ollama(), run_id="../../ESCAPED")
        with self.assertRaisesRegex(BenchError, "run_id"):
            export_bundle(self.prep(self.path("bench2")), ka_for_handoff(), run_id="../x")
        for ok in ("gm27-handoff-20261129T190704Z", "a", "x" * 128, "v1.2_rc-3"):
            self.assertEqual(gm.check_run_id(ok), ok)

    def test_tampered_manifest_ka_is_refused(self) -> None:                  # Phase 2B referee Low #3
        prep = self.prep()
        export_bundle(prep, ka_for_handoff(), run_id="hand-ka")
        tampers = {
            "max_cost raised": lambda ka: ka.update(max_cost=2.0),
            "max_cost int not float": lambda ka: ka.update(max_cost=1),
            "max_tokens above window": lambda ka: ka.update(max_tokens=ka["max_tokens"] + 1),
            "timeout_s stretched": lambda ka: ka.update(timeout_s=86_400.0),
            "unexpected key": lambda ka: ka.update(lock_timeout=5),
            "missing key": lambda ka: ka.pop("max_cost"),
            "bool window": lambda ka: ka.update(context_window_tokens=True, max_tokens=True),
            "string window": lambda ka: ka.update(context_window_tokens="1048576"),
        }
        for name, edit in tampers.items():
            with self.subTest(tamper=name):
                self.tamper_manifest(prep, lambda m, edit=edit: edit(m["ka"]))
                with self.assertRaisesRegex(BenchError, "manifest ka"):      # BenchError, never a bare TypeError
                    consume_response(self.target, self.out, self.reply_file("r.txt", block(GOOD_TS)),
                                     gate_factory=self.factory)
                self.assert_nothing_run(prep)
        self.tamper_manifest(prep, lambda m: m.update(ka=[1, 2]))
        with self.assertRaisesRegex(BenchError, "manifest ka"):
            consume_response(self.target, self.out, self.reply_file("r.txt", block(GOOD_TS)),
                             gate_factory=self.factory)
        with self.assertRaisesRegex(BenchError, "manifest ka"):                  # export refuses a non-handoff Ka
            export_bundle(self.prep(self.path("bench2")), ka_for_ollama(), run_id="hand-ollama-ka")
        self.assertEqual(gm.handoff_ka_from_json(gm._ka_json(ka_for_handoff(200_000, 8192))),
                         ka_for_handoff(200_000, 8192))

    def test_invariant_breakdown_separates_module_from_structural(self) -> None:   # Phase 2B referee Low #4
        prep = self.prep()
        classes = [gm.invariant_class(inv, self.target) for inv in prep.reduced.cartridge["core_invariants"]]
        self.assertEqual((classes.count("module"), classes.count("structural")), (3, 2))
        out = run_expand(prep, FixtureWorker(block(GOOD_TS)), ka_for_ollama(), run_id="fx-breakdown")
        self.assertEqual(out.report["invariant_breakdown"],
                         {"module": {"passed": 3, "total": 3}, "structural": {"passed": 2, "total": 2}})
        self.assertEqual(read_json(out.report_path)["invariant_breakdown"], out.report["invariant_breakdown"])
        line = next(ln for ln in gm._summary_lines(out) if "invariant checks" in ln)
        self.assertIn("3/3 module invariants + 2/2 structural", line)
        self.assertNotIn("5/5", line)                                            # never one undifferentiated count
        lost = run_expand(prep, FixtureWorker(block(LOST_API_TS)), ka_for_ollama(), run_id="fx-breakdown-lost")
        self.assertEqual(lost.report["invariant_breakdown"],
                         {"module": {"passed": 2, "total": 3}, "structural": {"passed": 2, "total": 2}})
        self.assertEqual(gm.invariant_class("no separator", self.target), "unmapped")
        self.assertEqual(gm.invariant_class("src/other.ts :: export const X", self.target), "unmapped")
        mixed = gm.invariant_breakdown([{"kind": "invariant", "name": "invariant:elsewhere :: x", "passed": False},
                                        {"kind": "fravashi", "name": "purity", "passed": True}], self.target)
        self.assertEqual(mixed["unmapped"], {"passed": 0, "total": 1})
        self.assertEqual(mixed["module"]["total"] + mixed["structural"]["total"], 0)

    def test_ma_preflight_refuses_a_cramped_window(self) -> None:
        prep = self.prep()
        with self.assertRaisesRegex(BenchError, "ma_headroom"):
            export_bundle(prep, ka_for_handoff(context_window_tokens=4096, max_output_tokens=2048), run_id="ma")
        self.assertFalse(os.path.exists(os.path.join(prep.ws.root, gm.BUNDLE_MD)))
        self.assertFalse(os.path.exists(os.path.join(prep.ws.root, gm.BUNDLE_JSON)))

    def test_cli_refuses_an_out_dir_inside_the_source_repo(self) -> None:
        self.assertEqual(gm.main(["--mode", "reduce", "--gm-repo", self.repo, "--out-dir",
                                  os.path.join(self.repo, "out")]), 3)
        self.assertFalse(os.path.exists(os.path.join(self.repo, "out")))


class PointerIdMismatch(JanusCase):
    """L1: a pointer_dir file is accepted only if its own ren.cartridge_id is the pointer's target."""

    def test_renamed_cartridge_fails_even_when_its_sha256_matches(self) -> None:
        ark = self.path("ark")
        os.mkdir(ark)
        impostor = serialize_cartridge(make_cartridge(ren={"cartridge_id": "Y", "domain": "d",
                                                           "schema_version": "1.0", "long_count": 0}))
        with open(os.path.join(ark, "X.saturn.json"), "wb") as fh:            # file X claims to be cartridge Y
            fh.write(impostor)
        honest = serialize_cartridge(make_cartridge(ren={"cartridge_id": "Z", "domain": "d",
                                                         "schema_version": "1.0", "long_count": 0}))
        with open(os.path.join(ark, "Z.saturn.json"), "wb") as fh:
            fh.write(honest)
        pointing = make_cartridge(pointers=[
            {"target_cartridge": "X", "sha256": sha256_hex(impostor), "relation": "ark-pair"},
            {"target_cartridge": "Z", "sha256": sha256_hex(honest), "relation": "ark-pair"}])
        create_live(self.cart, serialize_cartridge(pointing), self.ledger, 0, ISNAD,
                    validate_new=parse_cartridge_bytes)
        report = run_jubilee(self.ledger, archive_dir=self.vault, pointer_dir=ark)
        pointers = report.cartridges[0].pointers
        self.assertEqual([(p.target_cartridge, p.status, p.match) for p in pointers],
                         [("X", "id_mismatch", "none"), ("Z", "ok", "file_sha256")])
        self.assertIn("claims cartridge_id 'Y'", pointers[0].detail)
        self.assertEqual(report.status, "DEGRADED")
        self.assertEqual(self.rows()[-1]["payload"]["counts"]["pointers_flagged"], 1)


def _real_gm27() -> str | None:
    repo = os.environ.get("JANUS_GM27_REPO", gm.DEFAULT_GM_REPO)
    try:
        gm.discover_toolchain(repo)
        gm.resolve_commit(repo)
    except (BenchError, OSError):
        return None
    return repo


_GM27 = _real_gm27()


@unittest.skipUnless(_GM27, "GolfManager2027 checkout + Node toolchain not available here")
class RealGateIntegration(TempDirCase):
    """The real gate (tsc strict + esbuild + node:test, read-only GM2027 toolchain) both passes and fails."""

    def test_reference_passes_and_a_mutant_fails(self) -> None:
        assert _GM27 is not None
        target = gm.gm27_travel(_GM27)
        factory = gm._node_gate_factory(target, 180.0)
        prep = prepare(target, self.path("bench"), gate_factory=factory, timestamp_utc=STAMP)
        self.assertEqual(len(prep.reduced.cartridge["core_invariants"]), 15)
        reference = gm.read_blob(target.repo, prep.commit, target.module).decode("utf-8")
        ok = run_expand(prep, FixtureWorker(block(reference, target.module)), ka_for_ollama(), run_id="real-ref")
        self.assertEqual(ok.result.status, "PASS", ok.result.failures)
        mutant = reference.replace("'Walk to your car first'", "'Walk to the car first'")
        self.assertNotEqual(mutant, reference)
        bad = run_expand(prep, FixtureWorker(block(mutant, target.module)), ka_for_ollama(), run_id="real-mut")
        self.assertEqual(bad.result.status, "HONEST_NULL")
        checks = {c.name: c for c in bad.result.checks}
        self.assertTrue(checks["tsc_strict"].passed)
        self.assertFalse(checks["pinned_node_tests"].passed)
        self.assertIn("fail 1", checks["pinned_node_tests"].detail)
        typo = reference.replace("export function waitsFor", "function waitsFor")
        bad2 = run_expand(prep, FixtureWorker(block(typo, target.module)), ka_for_ollama(), run_id="real-typo")
        checks2 = {c.name: c for c in bad2.result.checks}
        self.assertFalse(checks2["tsc_strict"].passed)                            # the test's import breaks
        self.assertIn("API surface lost", " ".join(bad2.result.failures))


if __name__ == "__main__":
    unittest.main()
