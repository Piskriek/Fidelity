"""Phase 4: the blind ``claude -p`` adapter (mercury/claude_adapter.py). Hermetic: every subprocess is mocked."""
from __future__ import annotations

import json
import os
import subprocess
import unittest
import unittest.mock
from typing import Any

from mercury.claude_adapter import (
    FORBIDDEN_FLAGS, SCRUBBED_ENV, ClaudeAuthError, ClaudeCliAdapter, ClaudeRateLimited, resolve_claude_cli,
    source_blob_sha256, verify_source_sha256,
)
from mercury.router import MercuryError, MercuryRequest
from schemas.primitives import sha256_hex
from tests.janus_support import TempDirCase

FAKE_CLI = r"C:\fake\claude.exe"


def envelope(**over: Any) -> bytes:
    body: dict[str, Any] = {
        "type": "result", "subtype": "success", "is_error": False, "result": "=== FILE: a.py ===\nx = 1\n=== END FILE ===",
        "usage": {"input_tokens": 10, "cache_read_input_tokens": 5, "cache_creation_input_tokens": 2,
                  "output_tokens": 7},
        "total_cost_usd": 0.01, "duration_ms": 1234, "num_turns": 1, "session_id": "s-1",
        "modelUsage": {"claude-sonnet-5-5": {}}, "permission_denials": [], "terminal_reason": "completed",
    }
    body.update(over)
    return json.dumps(body).encode("utf-8")


class FakeRunner:
    def __init__(self, stdout: bytes = b"", returncode: int = 0, stderr: bytes = b"", raise_exc: BaseException | None = None,
                 write_file: bool = False) -> None:
        self.stdout, self.returncode, self.stderr = stdout, returncode, stderr
        self.raise_exc, self.write_file = raise_exc, write_file
        self.calls: list[dict[str, Any]] = []

    def __call__(self, cmd: list[str], **kw: Any) -> subprocess.CompletedProcess[bytes]:
        cwd = kw["cwd"]
        self.calls.append({"cmd": list(cmd), "cwd": cwd, "cwd_listing": sorted(os.listdir(cwd)),
                           "cwd_exists": os.path.isdir(cwd), **{k: v for k, v in kw.items() if k != "cwd"}})
        if self.write_file:
            with open(os.path.join(cwd, "leak.txt"), "w", encoding="utf-8") as fh:
                fh.write("x")
        if self.raise_exc is not None:
            raise self.raise_exc
        return subprocess.CompletedProcess(cmd, self.returncode, self.stdout, self.stderr)


class CommandTests(TempDirCase):
    def adapter(self, **kw: Any) -> ClaudeCliAdapter:
        return ClaudeCliAdapter(cli_path=None, scratch_parent=self.dir, **kw)

    def test_command_is_blind_stateless_and_never_bare(self) -> None:
        cmd = self.adapter(model="sonnet", effort="low").build_command(cli=FAKE_CLI)
        self.assertEqual(cmd[0], FAKE_CLI)
        self.assertIn("-p", cmd)
        self.assertEqual(cmd[cmd.index("--output-format") + 1], "json")
        self.assertEqual(cmd[cmd.index("--tools") + 1], "")            # every built-in tool disabled
        self.assertEqual(cmd[cmd.index("--model") + 1], "sonnet")
        self.assertEqual(cmd[cmd.index("--effort") + 1], "low")
        self.assertEqual(cmd[cmd.index("--setting-sources") + 1], "")
        for flag in ("--no-session-persistence", "--strict-mcp-config", "--disable-slash-commands", "--system-prompt"):
            self.assertIn(flag, cmd)
        for bad in FORBIDDEN_FLAGS:
            self.assertNotIn(bad, cmd)
        self.assertNotIn("--bare", cmd)
        self.assertNotIn("--json-schema", cmd)

    def test_json_schema_and_max_turns_flags(self) -> None:
        schema = {"type": "object", "properties": {"x": {"type": "string"}}}
        cmd = self.adapter(max_turns=2).build_command(json_schema=schema, cli=FAKE_CLI)
        self.assertEqual(json.loads(cmd[cmd.index("--json-schema") + 1]), schema)
        self.assertEqual(cmd[cmd.index("--max-turns") + 1], "2")
        self.assertNotIn("--max-turns", self.adapter(max_turns=None).build_command(cli=FAKE_CLI))

    def test_constructor_refuses_bad_arguments(self) -> None:
        for kw in ({"model": "bad model"}, {"effort": "turbo"}, {"timeout_s": 0}, {"timeout_s": True},
                   {"max_response_bytes": 0}, {"max_turns": 0}, {"system_prompt": " "},
                   {"json_schema": {"type": "array"}}, {"json_schema": {"type": "object", "x": float("nan")}}):
            with self.subTest(kw=kw), self.assertRaises(MercuryError):
                ClaudeCliAdapter(**kw)

    def test_child_env_drops_api_key_and_parent_session(self) -> None:
        with unittest.mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "sk-test", "CLAUDECODE": "1",
                                                   "CLAUDE_CODE_SESSION_ID": "parent", "KEEP_ME": "yes"}):
            env = self.adapter(extra_env={"ANTHROPIC_API_KEY": "again"}).child_env()
        for k in SCRUBBED_ENV:
            self.assertNotIn(k, env)
        self.assertEqual(env["KEEP_ME"], "yes")


class AskTests(TempDirCase):
    def run_ask(self, runner: FakeRunner, **kw: Any):
        adapter = ClaudeCliAdapter(cli_path=None, scratch_parent=self.dir, runner=runner, **kw)
        with unittest.mock.patch("mercury.claude_adapter.resolve_claude_cli", return_value=FAKE_CLI):
            return adapter.ask("hello worker", json_schema=kw.get("json_schema"))

    def test_success_parses_measured_usage_in_an_empty_cwd_that_is_removed(self) -> None:
        runner = FakeRunner(envelope())
        reply = self.run_ask(runner)
        call = runner.calls[0]
        self.assertTrue(call["cwd_exists"])
        self.assertEqual(call["cwd_listing"], [])                       # the worker sees an empty directory
        self.assertTrue(os.path.basename(call["cwd"]).startswith("sol-blind-"))
        self.assertFalse(os.path.exists(call["cwd"]))                   # and it is removed afterwards
        self.assertEqual(call["input"], b"hello worker")                # prompt on stdin, never argv
        self.assertNotIn("hello worker", " ".join(call["cmd"]))
        self.assertEqual(call["timeout"], 90.0)
        self.assertEqual((reply.input_tokens, reply.output_tokens), (17, 7))
        self.assertEqual(reply.models, ("claude-sonnet-5-5",))
        self.assertEqual(reply.duration_ms, 1234)
        self.assertIsNone(reply.structured)

    def test_structured_output_and_text_fallback(self) -> None:
        schema = {"type": "object"}
        reply = self.run_ask(FakeRunner(envelope(structured_output={"approve": True})), json_schema=schema)
        self.assertEqual(dict(reply.structured or {}), {"approve": True})
        reply = self.run_ask(FakeRunner(envelope(result='{"rules": ["r"]}')), json_schema=schema)
        self.assertEqual(dict(reply.structured or {}), {"rules": ["r"]})
        with self.assertRaises(MercuryError):
            self.run_ask(FakeRunner(envelope(result="not json")), json_schema=schema)
        with self.assertRaises(MercuryError):
            self.run_ask(FakeRunner(envelope(structured_output=[1, 2])), json_schema=schema)

    def test_failures_raise_and_never_return_a_fake_reply(self) -> None:
        cases = [
            ("nonzero exit", FakeRunner(envelope(), returncode=1), MercuryError),
            ("is_error", FakeRunner(envelope(is_error=True, result="API Error: 500 internal")), MercuryError),
            ("auth", FakeRunner(envelope(is_error=True, result="Failed to authenticate: login reached its time "
                                                               "limit. Run `claude auth login`"), returncode=1),
             ClaudeAuthError),
            ("rate", FakeRunner(envelope(is_error=True, result="Claude AI usage limit reached|1700000000"),
                                returncode=1), ClaudeRateLimited),
            ("rate stderr", FakeRunner(b"", returncode=1, stderr=b"429 Too Many Requests"), ClaudeRateLimited),
            ("timeout", FakeRunner(raise_exc=subprocess.TimeoutExpired(["claude"], 90)), MercuryError),
            ("not started", FakeRunner(raise_exc=FileNotFoundError("claude.exe")), MercuryError),
            ("not json", FakeRunner(b"garbage {"), MercuryError),
            ("empty", FakeRunner(b""), MercuryError),
            ("duplicate keys", FakeRunner(b'{"type":"result","type":"result"}'), MercuryError),
            ("max turns", FakeRunner(envelope(subtype="error_max_turns")), MercuryError),
            ("wrong type", FakeRunner(envelope(type="assistant")), MercuryError),
            ("no usage", FakeRunner(envelope(usage=None)), MercuryError),
            ("bool tokens", FakeRunner(envelope(usage={"input_tokens": True, "output_tokens": 1})), MercuryError),
            ("tool attempted", FakeRunner(envelope(permission_denials=[{"tool_name": "Read"}])), MercuryError),
            ("file written", FakeRunner(envelope(), write_file=True), MercuryError),
        ]
        for name, runner, exc in cases:
            with self.subTest(name), self.assertRaises(exc):
                self.run_ask(runner)
        self.assertEqual(os.listdir(self.dir), [])                      # every scratch cwd was removed

    def test_oversized_reply_is_refused_as_truncated(self) -> None:
        with self.assertRaises(MercuryError) as cm:
            self.run_ask(FakeRunner(envelope(result="x" * 5000)), max_response_bytes=1000)
        self.assertIn("cap", str(cm.exception))

    def test_empty_prompt_refused_before_any_process(self) -> None:
        runner = FakeRunner(envelope())
        adapter = ClaudeCliAdapter(scratch_parent=self.dir, runner=runner)
        with self.assertRaises(MercuryError):
            adapter.ask("   ")
        self.assertEqual(runner.calls, [])

    def test_respond_implements_the_mercury_adapter_protocol(self) -> None:
        runner = FakeRunner(envelope())
        adapter = ClaudeCliAdapter(scratch_parent=self.dir, runner=runner)
        req = MercuryRequest("r1", '{"task":"t"}', ("a.py",), 100)
        with unittest.mock.patch("mercury.claude_adapter.resolve_claude_cli", return_value=FAKE_CLI):
            reply = adapter.respond(req)
            self.assertTrue(reply.tokens_measured)
            self.assertEqual(reply.output_tokens, 7)
            self.assertEqual(runner.calls[0]["input"], req.worker_prompt().encode("utf-8"))
            with self.assertRaises(MercuryError):
                adapter.respond(MercuryRequest("r1", '{"task":"t"}', ("a.py",), 5))


class CliAndSourceTests(TempDirCase):
    def test_resolve_explicit_and_env(self) -> None:
        exe = self.write("claude.exe", b"MZ")
        self.assertEqual(resolve_claude_cli(exe), os.path.abspath(exe))
        with unittest.mock.patch.dict(os.environ, {"SOL_CLAUDE_CLI": exe}):
            self.assertEqual(resolve_claude_cli(), os.path.abspath(exe))
        with self.assertRaises(MercuryError):
            resolve_claude_cli(self.path("missing.exe"))

    def test_resolve_newest_desktop_bundle(self) -> None:
        for version in ("2.1.9", "2.1.330", "2.1.40"):
            d = self.path("Claude", "claude-code", version, "abc")
            os.makedirs(d)
            self.write(os.path.join("Claude", "claude-code", version, "abc", "claude.exe"), b"MZ")
        env = {"APPDATA": self.dir, "SOL_CLAUDE_CLI": ""}
        with unittest.mock.patch.dict(os.environ, env), unittest.mock.patch("shutil.which", return_value=None):
            self.assertIn(os.path.join("2.1.330", "abc"), resolve_claude_cli())

    def test_source_sha256_pinning(self) -> None:
        p = self.write("src.py", b"print(1)\n")
        self.assertEqual(source_blob_sha256(p), sha256_hex(b"print(1)\n"))
        self.assertEqual(verify_source_sha256(p, sha256_hex(b"print(1)\n")), sha256_hex(b"print(1)\n"))
        with self.assertRaises(MercuryError):
            verify_source_sha256(p, "0" * 64)
        with self.assertRaises(MercuryError):
            verify_source_sha256(p, "not-a-digest")


if __name__ == "__main__":
    unittest.main()
