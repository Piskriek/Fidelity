#!/usr/bin/env python3
"""Local mock-server tests for the optional model adapter; no provider is contacted."""
from __future__ import annotations

from http.server import BaseHTTPRequestHandler, HTTPServer
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
ADAPTER = HERE / "fidelity_model_adapter.py"
ENGINE = HERE / "fidelity_fractal.py"
NODE = ROOT / "packages/triad-369/src/arena_node.mjs"
TASK = {"schema": "fidelity-model-task-v1", "task": "reduce", "instructions": [], "data": {}}


class AdapterTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(prefix="fidelity-model-test-")
        self.addCleanup(self.temp.cleanup)
        self.dir = Path(self.temp.name)
        self.calls: list[dict] = []
        calls = self.calls

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                raw = self.rfile.read(int(self.headers.get("Content-Length", "0")))
                calls.append({"path": self.path, "authorization": self.headers.get("Authorization"), "body": json.loads(raw)})
                if self.path == "/redirect":
                    self.send_response(302)
                    self.send_header("Location", f"http://127.0.0.1:{self.server.server_port}/stolen")
                    self.end_headers()
                    return
                if self.path == "/error":
                    payload = b'{"error":"DO_NOT_ECHO_PROVIDER_SECRET"}'
                    self.send_response(401)
                elif self.path == "/invalid":
                    payload = b'{"unexpected":true}'
                    self.send_response(200)
                elif self.path == "/oversize":
                    payload = b'x' * (513 * 1024)
                    self.send_response(200)
                elif self.path == "/content-large":
                    payload = json.dumps({"choices": [{"message": {"content": "x" * (65 * 1024)}}]}).encode("utf-8")
                    self.send_response(200)
                else:
                    task = json.loads(calls[-1]["body"]["messages"][1]["content"])
                    if task["task"] == "arena-reasoner":
                        query = task["data"]["request"]["query"]
                        content = json.dumps({
                            "query_id": query["id"], "query_sha256": query["sha256"],
                            "answer": "Mock HTTP provider response; no real model was contacted.",
                            "density_review": [{"rung": f"D{i}", "assessment": "Mock review; unmeasured."} for i in range(1, 8)],
                            "four_floats": {name: None for name in ("Pxd", "Vtx", "Lx", "Aq")},
                            "four_floats_basis": "No measurements in this mock.",
                        })
                    elif task["task"] == "reduce":
                        content = "A model-proposed purpose and test; unverified."
                    else:
                        content = "A model-proposed regrowth layer; unverified."
                    payload = json.dumps({"choices": [{"message": {"content": content}}]}).encode("utf-8")
                    self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                try:
                    self.wfile.write(payload)
                except (BrokenPipeError, ConnectionResetError):
                    pass

        self.server = HTTPServer(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.addCleanup(self.stop_server)
        self.url = f"http://127.0.0.1:{self.server.server_port}/v1/chat/completions"
        self.env = os.environ.copy()
        for key in ("FIDELITY_MODEL_URL", "FIDELITY_MODEL_NAME", "FIDELITY_MODEL_API_KEY", "FIDELITY_MODEL_API_KEY_FILE", "FIDELITY_LLM_CMD"):
            self.env.pop(key, None)
        self.env.update({"FIDELITY_MODEL_URL": self.url, "FIDELITY_MODEL_NAME": "local-mock", "PYTHONIOENCODING": "utf-8"})

    def stop_server(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=3)

    def call_adapter(self, *, env: dict | None = None) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, str(ADAPTER)], cwd=ROOT, input=json.dumps(TASK), text=True,
                              encoding="utf-8", capture_output=True, env=env or self.env, timeout=10)

    def test_explicit_configuration_and_endpoint_security(self) -> None:
        no_config = {**self.env, "FIDELITY_MODEL_URL": ""}
        result = self.call_adapter(env=no_config)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")
        self.assertIn("FIDELITY_MODEL_URL", result.stderr)
        insecure = {**self.env, "FIDELITY_MODEL_URL": "http://example.org/v1/chat/completions"}
        result = self.call_adapter(env=insecure)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("loopback", result.stderr)
        embedded = {**self.env, "FIDELITY_MODEL_URL": "https://user:secret@example.org/v1/chat/completions"}
        result = self.call_adapter(env=embedded)
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn("secret", result.stderr)
        self.assertEqual(self.calls, [])

    def test_key_file_and_redirects_do_not_leak_credentials(self) -> None:
        key_file = self.dir / "key"
        key_file.write_text("fake-private-key\n", encoding="utf-8")
        env = {**self.env, "FIDELITY_MODEL_API_KEY_FILE": str(key_file)}
        result = self.call_adapter(env=env)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.calls[-1]["authorization"], "Bearer fake-private-key")
        self.assertNotIn("fake-private-key", result.stdout + result.stderr)
        duplicate = self.call_adapter(env={**env, "FIDELITY_MODEL_API_KEY": "another-key"})
        self.assertNotEqual(duplicate.returncode, 0)
        empty_key = self.dir / "empty-key"
        empty_key.write_text("\n", encoding="utf-8")
        self.assertNotEqual(self.call_adapter(env={**env, "FIDELITY_MODEL_API_KEY_FILE": str(empty_key)}).returncode, 0)
        redirect = self.call_adapter(env={**env, "FIDELITY_MODEL_URL": self.url.rsplit("/v1/", 1)[0] + "/redirect"})
        self.assertNotEqual(redirect.returncode, 0)
        self.assertNotIn("fake-private-key", redirect.stdout + redirect.stderr)
        self.assertEqual([call["path"] for call in self.calls], ["/v1/chat/completions", "/redirect"])

    def test_provider_errors_and_malformed_responses_fail_closed(self) -> None:
        base = self.url.rsplit("/v1/", 1)[0]
        for path in ("/error", "/invalid", "/oversize", "/content-large"):
            with self.subTest(path=path):
                result = self.call_adapter(env={**self.env, "FIDELITY_MODEL_URL": base + path})
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(result.stdout, "")
                self.assertNotIn("DO_NOT_ECHO_PROVIDER_SECRET", result.stderr)

    def test_cycle_carries_model_reduction_into_regrowth_through_mock_http(self) -> None:
        env = {**self.env, "FIDELITY_LLM_CMD": json.dumps([sys.executable, str(ADAPTER)]),
               "FIDELITY_MODEL_API_KEY": "fake-private-key"}
        result = subprocess.run([sys.executable, str(ENGINE), "cycle", "--input", "-", "--depth", "1", "--target-fidelity", "2"],
                                cwd=ROOT, input="Purpose: keep a counter safe.\n`counter` must stay nonnegative.\n",
                                capture_output=True, text=True, encoding="utf-8", env=env, timeout=20)
        self.assertEqual(result.returncode, 0, result.stderr)
        cycle = json.loads(result.stdout)
        self.assertEqual(cycle["seed"]["model_proposal"]["status"], "unverified")
        self.assertTrue(all(layer["model_proposal"]["status"] == "unverified" for layer in cycle["regrown"]["layers"]))
        tasks = [json.loads(call["body"]["messages"][1]["content"]) for call in self.calls]
        self.assertEqual([task["task"] for task in tasks], ["reduce", "regrow", "regrow"])
        self.assertEqual(tasks[1]["data"]["seed_core"]["model_proposal"], cycle["seed"]["model_proposal"])
        self.assertEqual(tasks[2]["data"]["prior_layer"]["model_proposal"], cycle["regrown"]["layers"][0]["model_proposal"])
        self.assertEqual(self.calls[0]["body"]["model"], "local-mock")
        self.assertIn("untrusted", self.calls[0]["body"]["messages"][0]["content"])
        self.assertNotIn("fake-private-key", result.stdout + result.stderr)

    @unittest.skipUnless(shutil.which("node"), "Node.js is needed for the adapter integration test")
    def test_node4_to_engine_to_mock_http_provider(self) -> None:
        sync = self.dir / "sync"
        sync.mkdir()
        question = "What is really known? 🧭\n"
        (sync / "triad_telemetry.json").write_text(json.dumps({"query": {"id": "http-mock", "question": question}}), encoding="utf-8")
        env = {**self.env, "FIDELITY_LLM_CMD": json.dumps([sys.executable, str(ADAPTER)]),
               "ARENA_REASONER_EXEC": sys.executable, "ARENA_REASONER_ARGS": json.dumps([str(ENGINE), "arena-reasoner"]),
               "ARENA_REASONER_TIMEOUT_MS": "15000"}
        result = subprocess.run(["node", str(NODE), "--sync-dir", str(sync)], cwd=ROOT, env=env,
                                capture_output=True, text=True, encoding="utf-8", timeout=20)
        self.assertEqual(result.returncode, 0, result.stderr)
        response = json.loads((sync / "arena_telemetry.json").read_text(encoding="utf-8"))["lastQueryResponse"]
        self.assertEqual(response["status"], "completed")
        self.assertEqual(response["query_sha256"], hashlib.sha256(question.encode("utf-8")).hexdigest())
        self.assertIn("Mock HTTP provider", response["answer"])
        self.assertEqual(len(self.calls), 1)
        task = json.loads(self.calls[0]["body"]["messages"][1]["content"])
        self.assertEqual(task["task"], "arena-reasoner")
        self.assertEqual(task["required_response_shape"]["query_id"], "http-mock")


if __name__ == "__main__":
    unittest.main(verbosity=2)
