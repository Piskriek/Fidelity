"""Sol Phase 5: structured-output fix, Ollama Voice C, 3-voice Chorus, "00" leakage fix, consolidating router,
zero cross-stage caching and the external SQL / API benchmark. Hermetic: no subprocess, socket or model is used."""
from __future__ import annotations

import contextlib
import io
import json
import os
import re
import socket
import subprocess
import unittest
import unittest.mock
import urllib.error
from typing import Any

from benchmarks import external_continual_stream as p5
from benchmarks.continual_evolution import DISTILL_SCHEMA, GLOBAL_SCHEMA
from benchmarks.external_sql_api import (
    API_CONV, API_NAIVE, API_TEMPLATES, SQL_CONV, SQL_NAIVE, SQL_TEMPLATES, ApiSimulator, SqlError, api_probe_ok,
    gen_api_scenarios, judge_plan, reference_plan, reference_sql, run_sql, sql_probe_ok,
)
from mercury.claude_adapter import (
    ClaudeCliAdapter, ClaudeStructuredOutputError, enforce_bounds, wire_schema,
)
from mercury.ollama_adapter import OllamaAdapter, strip_think
from mercury.router import MercuryError
from neptune.ledger import verify_chain
from sol.council import (
    HARDENED_RISKS, OllamaReferee, ReviewContext, VoiceVerdict, check_invariant_leakage, run_chorus_review,
    significant_digits, voice_agreement,
)
from sol.evolve import SkillWorkspace
from sol.router import NEW_CARTRIDGE, PHASE5_CUE_LEXICON, BlindContractRouter, BlindRouteError, consolidation_prompt
from tests.janus_support import TempDirCase

FAKE_CLI = r"C:\fake\claude.exe"


# ======================================================================================== adapter structured fix
def envelope(**over: Any) -> bytes:
    body: dict[str, Any] = {
        "type": "result", "subtype": "success", "is_error": False, "result": '{"rules": ["r"]}',
        "usage": {"input_tokens": 10, "output_tokens": 7}, "total_cost_usd": 0.0, "duration_ms": 5, "num_turns": 2,
        "session_id": "s", "modelUsage": {"claude-sonnet-5-5": {}}, "permission_denials": [],
        "terminal_reason": "completed", "stop_reason": "tool_use"}
    body.update(over)
    return json.dumps(body).encode("utf-8")


MAX_TURNS_FAIL = envelope(is_error=True, subtype="error_max_turns", terminal_reason="max_turns", result=None,
                          errors=["Reached maximum number of turns (3)"], num_turns=4)


class SeqRunner:
    def __init__(self, *outs: tuple[bytes, int]) -> None:
        self.outs = list(outs)
        self.cmds: list[list[str]] = []

    def __call__(self, cmd: list[str], **kw: Any) -> subprocess.CompletedProcess[bytes]:
        self.cmds.append(list(cmd))
        out, code = self.outs.pop(0)
        return subprocess.CompletedProcess(cmd, code, out, b"")


class StructuredOutputFixTests(TempDirCase):
    def adapter(self, runner: Any, **kw: Any) -> ClaudeCliAdapter:
        return ClaudeCliAdapter(cli_path=None, scratch_parent=self.dir, runner=runner, **kw)

    def ask(self, adapter: ClaudeCliAdapter, schema: Any) -> Any:
        with unittest.mock.patch("mercury.claude_adapter.resolve_claude_cli", return_value=FAKE_CLI):
            return adapter.ask("hello", json_schema=schema)

    def test_wire_schema_strips_upper_bounds_and_enforce_bounds_clamps(self) -> None:
        self.assertNotIn("maxLength", json.dumps(wire_schema(GLOBAL_SCHEMA)))
        self.assertNotIn("maxItems", json.dumps(wire_schema(DISTILL_SCHEMA)))
        self.assertEqual(wire_schema(DISTILL_SCHEMA)["properties"]["rules"]["minItems"], 1)   # lower bounds stay
        value = {"rules": ["x" * 400, "y", "z", "w"]}
        clamped, n = enforce_bounds(value, DISTILL_SCHEMA)
        self.assertEqual([len(r) for r in clamped["rules"]], [300, 1, 1])
        self.assertEqual(n, 2)
        self.assertEqual(len(value["rules"]), 4)                                           # caller input untouched

    def test_command_sends_relaxed_schema_unless_disabled(self) -> None:
        cmd = self.adapter(None).build_command(json_schema=GLOBAL_SCHEMA, cli=FAKE_CLI)
        sent = json.loads(cmd[cmd.index("--json-schema") + 1])
        self.assertEqual(sent, wire_schema(GLOBAL_SCHEMA))
        cmd = self.adapter(None, relax_schema_bounds=False).build_command(json_schema=GLOBAL_SCHEMA, cli=FAKE_CLI)
        self.assertEqual(json.loads(cmd[cmd.index("--json-schema") + 1]), json.loads(json.dumps(GLOBAL_SCHEMA)))
        self.assertNotIn("--bare", cmd)

    def test_error_max_turns_is_retried_once_and_logged(self) -> None:
        runner = SeqRunner((MAX_TURNS_FAIL, 1), (envelope(structured_output={"rules": ["a" * 350]}), 0))
        reply = self.ask(self.adapter(runner), DISTILL_SCHEMA)
        self.assertEqual(len(runner.cmds), 2)
        self.assertEqual(reply.meta["structured_retries"], 1)
        self.assertIn("error_max_turns", reply.meta["first_error"])
        self.assertEqual(len(reply.structured["rules"][0]), 300)
        self.assertEqual(reply.meta["bounds_clamped"], 1)
        self.assertEqual(os.listdir(self.dir), [])

    def test_persistent_error_max_turns_raises_typed_error_with_subtype(self) -> None:
        runner = SeqRunner((MAX_TURNS_FAIL, 1), (MAX_TURNS_FAIL, 1))
        with self.assertRaises(ClaudeStructuredOutputError) as cm:
            self.ask(self.adapter(runner), GLOBAL_SCHEMA)
        self.assertIn("subtype='error_max_turns'", str(cm.exception))
        self.assertIn("stop_reason='tool_use'", str(cm.exception))
        self.assertEqual(len(runner.cmds), 2)

    def test_unbounded_schema_is_sent_unchanged_and_property_names_are_kept(self) -> None:
        schema = {"type": "object", "properties": {"maxLength": {"type": "integer"}, "x": {"type": "string"}},
                  "required": ["maxLength"]}
        relaxed = self.adapter(None).build_command(json_schema=schema, cli=FAKE_CLI)
        strict = self.adapter(None, relax_schema_bounds=False).build_command(json_schema=schema, cli=FAKE_CLI)
        self.assertEqual(relaxed, strict)                                       # byte-identical to Phase 4B
        bounded = {"type": "object", "maxProperties": 2,
                   "properties": {"maxItems": {"type": "array", "maxItems": 2}}}
        self.assertEqual(wire_schema(bounded), {"type": "object", "maxProperties": 2,
                                                "properties": {"maxItems": {"type": "array"}}})
        runner = SeqRunner((MAX_TURNS_FAIL, 1), (MAX_TURNS_FAIL, 1))
        with self.assertRaises(ClaudeStructuredOutputError) as cm:
            self.ask(self.adapter(runner), DISTILL_SCHEMA)
        self.assertEqual(cm.exception.attempts, 2)

    def test_no_schema_means_no_retry_and_stop_reason_tool_use_alone_is_success(self) -> None:
        runner = SeqRunner((MAX_TURNS_FAIL, 1))
        with self.assertRaises(MercuryError):
            self.ask(self.adapter(runner), None)
        self.assertEqual(len(runner.cmds), 1)
        reply = self.ask(self.adapter(SeqRunner((envelope(structured_output={"rules": ["ok"]}), 0))),
                         DISTILL_SCHEMA)
        self.assertEqual(reply.meta["stop_reason"], "tool_use")
        self.assertNotIn("structured_retries", reply.meta)
        with self.assertRaises(MercuryError):
            ClaudeCliAdapter(structured_retries=9)


# ================================================================================================ Ollama adapter
class FakeResp:
    def __init__(self, body: bytes) -> None:
        self.body = io.BytesIO(body)

    def read(self, n: int = -1) -> bytes:
        return self.body.read(n)

    def __enter__(self) -> "FakeResp":
        return self

    def __exit__(self, *a: Any) -> None:
        return None


class FakeOpener:
    def __init__(self, body: bytes | None = None, exc: BaseException | None = None) -> None:
        self.body, self.exc = body, exc
        self.requests: list[Any] = []

    def __call__(self, req: Any, timeout: float) -> FakeResp:
        self.requests.append((req, timeout))
        if self.exc is not None:
            raise self.exc
        assert self.body is not None
        return FakeResp(self.body)


def chat(content: str, **over: Any) -> bytes:
    body = {"model": "qwen3.5:9b", "message": {"role": "assistant", "content": content}, "done": True,
            "done_reason": "stop", "prompt_eval_count": 40, "eval_count": 12, "total_duration": 1000}
    body.update(over)
    return json.dumps(body).encode("utf-8")


class OllamaAdapterTests(unittest.TestCase):
    def test_request_is_stateless_deterministic_json_chat(self) -> None:
        op = FakeOpener(chat('{"approve": true}'))
        reply = OllamaAdapter(opener=op, timeout_s=33).ask("review", system="sys", json_format={"type": "object"})
        req, timeout = op.requests[0]
        body = json.loads(req.data)
        self.assertTrue(req.full_url.endswith("/api/chat"))
        self.assertEqual(timeout, 33.0)
        self.assertEqual((body["model"], body["stream"], body["think"], body["options"]["temperature"]),
                         ("qwen3.5:9b", False, False, 0.0))
        self.assertEqual(body["format"], {"type": "object"})
        self.assertEqual([m["role"] for m in body["messages"]], ["system", "user"])
        self.assertEqual(dict(reply.structured or {}), {"approve": True})
        self.assertEqual((reply.prompt_tokens, reply.output_tokens, reply.think_stripped), (40, 12, False))

    def test_think_blocks_are_stripped(self) -> None:
        self.assertEqual(strip_think("<think>plan</think>\n{\"a\": 1}"), '{"a": 1}')
        self.assertEqual(strip_think("<THINK>a</think>x<think>b</think>y"), "xy")
        self.assertEqual(strip_think("<think>never closed {\"a\": 1}"), "")
        reply = OllamaAdapter(opener=FakeOpener(chat('<think>hmm</think>{"a": 2}'))).ask("q", json_format="json")
        self.assertEqual(dict(reply.structured or {}), {"a": 2})
        self.assertTrue(reply.think_stripped)

    def test_every_defect_is_a_mercury_error(self) -> None:
        http = urllib.error.HTTPError("http://x/api/chat", 500, "boom", {}, io.BytesIO(b"model crashed"))  # type: ignore[arg-type]
        cases = [
            ("http 500", FakeOpener(exc=http)),
            ("refused", FakeOpener(exc=urllib.error.URLError(ConnectionRefusedError()))),
            ("timeout", FakeOpener(exc=socket.timeout("timed out"))),
            ("timeout2", FakeOpener(exc=TimeoutError())),
            ("not json", FakeOpener(b"garbage")),
            ("error field", FakeOpener(json.dumps({"error": "model not found"}).encode())),
            ("no content", FakeOpener(json.dumps({"message": {}, "done": True}).encode())),
            ("partial", FakeOpener(chat("{}", done=False))),
            ("content not json", FakeOpener(chat("sure, approve"))),
            ("content not object", FakeOpener(chat("[1, 2]"))),
            ("oversized", FakeOpener(chat("{}" + " " * 5000))),
        ]
        for name, op in cases:
            with self.subTest(name), self.assertRaises(MercuryError):
                OllamaAdapter(opener=op, max_response_bytes=4000).ask("q", json_format="json")
        with self.assertRaises(MercuryError):
            OllamaAdapter(opener=FakeOpener(chat("{}"))).ask("   ")
        with self.assertRaises(MercuryError):
            OllamaAdapter(model="bad model!")

    def test_probe_reports_digest_and_none_when_offline(self) -> None:
        tags = {"models": [{"name": "qwen3.5:9b", "digest": "abc", "size": 1, "details": {}}]}
        self.assertEqual(OllamaAdapter(opener=FakeOpener(json.dumps(tags).encode())).probe()["digest"], "abc")
        self.assertIsNone(OllamaAdapter(opener=FakeOpener(exc=urllib.error.URLError("down"))).probe())


# ============================================================================================ 3-voice Chorus
CTX = ReviewContext("t1", "k01", "main", (), ("Only settled transactions count as revenue.",),
                    ({"case": 1, "expected_rows": [[1, 10]], "got": [[1, 12]]},))


def voice(name: str, approve: bool, model: str) -> Any:
    def v(_: ReviewContext) -> VoiceVerdict:
        return VoiceVerdict(name, True, approve, "none" if approve else "overfit",
                            "fine" if approve else f"{name} rejects", {"voice_id": name, "model": model})
    return v


class ThreeVoiceChorusTests(TempDirCase):
    def ledger_rows(self) -> list[Any]:
        rows: list[Any] = []
        verify_chain(self.path("ledger.jsonl"), visit=rows.append)
        return rows

    def review(self, b: bool, c: bool | None, **kw: Any) -> Any:
        return run_chorus_review(CTX, mars_passed=True, sentinel_regressions=0, referee=voice("B", b, "claude-opus-5-5"),
                                 voice_c=None if c is None else voice("C", c, "qwen3.5:9b"),
                                 ledger_path=self.path("ledger.jsonl"), require_voice_c=True, **kw)

    def test_all_three_approve_promotes(self) -> None:
        v = self.review(True, True)
        self.assertTrue(v.approved)
        self.assertEqual(v.dissent, ())
        self.assertFalse(os.path.exists(self.path("ledger.jsonl")))

    def test_voice_c_dissent_vetoes_even_when_voice_b_approves(self) -> None:
        v = self.review(True, False)
        self.assertFalse(v.approved)
        row = self.ledger_rows()[-1]
        self.assertEqual(row["payload"]["kind"], "chorus_dissent")
        self.assertEqual(row["payload"]["dissent_voices"], [{"voice_id": "C", "model": "qwen3.5:9b",
                                                             "risk": "overfit", "rationale": "C rejects"}])

    def test_voice_b_dissent_vetoes_even_when_voice_c_approves(self) -> None:
        v = self.review(False, True)
        self.assertFalse(v.approved)
        self.assertEqual([d["voice_id"] for d in self.ledger_rows()[-1]["payload"]["dissent_voices"]], ["B"])
        self.assertEqual(self.ledger_rows()[-1]["payload"]["dissent_voices"][0]["model"], "claude-opus-5-5")

    def test_missing_required_voice_c_is_a_dissent_and_phase4_default_is_unchanged(self) -> None:
        v = self.review(True, None)
        self.assertFalse(v.approved)
        self.assertIn("required Voice C", v.dissent[0])
        legacy = run_chorus_review(CTX, mars_passed=True, sentinel_regressions=0, referee=voice("B", True, "m"))
        self.assertTrue(legacy.approved)                 # Phase 4: an offline Voice C is recorded, not a veto
        self.assertFalse(legacy.voices[2].executed)

    def test_mars_refusal_skips_both_model_voices(self) -> None:
        called: list[str] = []

        def spy(_: ReviewContext) -> VoiceVerdict:
            called.append("x")
            return VoiceVerdict("B", True, True, "none", "")
        v = run_chorus_review(CTX, mars_passed=True, sentinel_regressions=1, referee=spy, voice_c=spy,
                              require_voice_c=True)
        self.assertFalse(v.approved)
        self.assertEqual(called, [])

    def test_ollama_referee_parses_and_dissents_conservatively(self) -> None:
        good = {"approve": True, "risk": "none", "rationale": "general"}
        ref = OllamaReferee(OllamaAdapter(opener=FakeOpener(chat(json.dumps(good)))))
        v = ref(CTX)
        self.assertTrue(v.approve)
        self.assertEqual(v.detail["model"], "qwen3.5:9b")
        self.assertEqual(v.detail["voice_id"], "C")
        for opener in (FakeOpener(exc=urllib.error.URLError("down")),
                       FakeOpener(chat(json.dumps({"approve": True, "risk": "leakage", "rationale": "x"}))),
                       FakeOpener(chat(json.dumps({"approve": True})))):
            v = OllamaReferee(OllamaAdapter(opener=opener))(CTX)
            self.assertFalse(v.approve)
            self.assertTrue(v.executed)
        self.assertIn("leakage", HARDENED_RISKS)

    def test_inter_voice_agreement(self) -> None:
        reviews = [self.review(True, True), self.review(True, False), self.review(False, True),
                   self.review(False, False)]
        a = voice_agreement(reviews)
        self.assertEqual(a["reviews_both_executed"], 4)
        self.assertEqual((a["agree"], a["voice_c_only_dissent"], a["voice_b_only_dissent"], a["both_dissent"]),
                         (2, 1, 1, 1))
        self.assertAlmostEqual(a["agreement_rate"], 0.5)
        self.assertIsNone(voice_agreement([])["agreement_rate"])

        def broken(_: ReviewContext) -> VoiceVerdict:
            return VoiceVerdict("C", True, False, "none", "voice C unavailable", {"voice_id": "C", "error": True})
        errored = run_chorus_review(CTX, mars_passed=True, sentinel_regressions=0,
                                    referee=voice("B", False, "claude-opus-5-5"), voice_c=broken, require_voice_c=True)
        self.assertFalse(errored.approved)                                      # still a conservative dissent
        a = voice_agreement([*reviews, errored])
        self.assertEqual((a["reviews_both_executed"], a["reviews_with_voice_error"]), (4, 1))
        self.assertAlmostEqual(a["agreement_rate"], 0.5)                        # an error is not agreement


# ================================================================================================= "00" leakage
class LeakageZeroPaddingTests(unittest.TestCase):
    def test_trivial_zero_padded_constants_are_not_leaks(self) -> None:
        diag = [{"args": ["7E0000"], "expected": "00"}, {"args": [""], "expected": 0}]
        for rule in ("The empty payload checksum is 00.", "When the payload is empty the checksum is 00.",
                     "Use 0 for missing totals and 1 for a single page; pad months as 04."):
            v = check_invariant_leakage(rule, diag, ["00", "0", "1"], allowed_text="Frame checksum spec.")
            self.assertFalse(v.leaked, (rule, v.reasons))
        self.assertEqual([significant_digits(t) for t in ("00", "007", "-01", "1.015", "10", "0.5")],
                         [1, 1, 1, 4, 2, 2])

    def test_real_literals_and_mappings_are_still_caught(self) -> None:
        diag = [{"args": ["1.015"], "expected": 101}, {"args": ["4500"], "expected": 45}]
        self.assertTrue(check_invariant_leakage("Round half-even, e.g. 1.015 -> 101", diag, allowed_text="spec").leaked)
        self.assertTrue(check_invariant_leakage("Totals of 4500 mills are special.", diag, allowed_text="spec").leaked)
        self.assertTrue(check_invariant_leakage("if amount == '1.015' return 101", diag, allowed_text="spec").leaked)


# ======================================================================================= consolidating router
A1 = "Ledger report: transactions per region. Figures are on the net basis used for the audited close."
A2 = "Ledger report: transactions per quarter. Use the fiscal view of the finance office."
A3 = "Ledger report: transactions per account. Prepared for the controller's month-end pack."
B1 = "Ledger report: transactions per region. Figures are on the gross basis used for the sales pipeline."
B2 = "Ledger report: transactions per account. Use the calendar-quarter view of the sales office."
B3 = "Ledger report: transactions per quarter. Prepared for the revenue-operations weekly pack."
API1 = "Stateful API workflow: log in, refresh the token, read pages by cursor, run batches with idempotency keys."


class ConsolidatingRouterTests(TempDirCase):
    def setUp(self) -> None:
        super().setUp()
        self.ws = SkillWorkspace(self.path("ws"))
        self.ws.init()

    def router(self, classifier: Any = None) -> BlindContractRouter:
        return BlindContractRouter(self.ws, classifier=classifier, consolidation_mode=True, lexicon=PHASE5_CUE_LEXICON)

    def train(self, text: str, classifier: Any = None) -> tuple[str, str]:
        r = self.router(classifier)
        d = r.route(text)
        if d.is_new:
            key, _ = r.create_cartridge(text)
            return key.cartridge_id, d.method
        r.note_routed(d.predicted_cartridge, text)
        return d.predicted_cartridge, d.method

    def test_compatible_tasks_merge_and_contradicting_convention_b_isolates(self) -> None:
        picks: list[str] = []

        def classifier(prompt: str) -> dict[str, Any]:
            body = json.loads(prompt.split("\n\n")[1])
            mems = body["existing_skill_memories"]
            # a blind classifier that prefers the memory whose cues share the task's sales/finance vocabulary
            want = "basis:gross" if "sales" in body["new_task"] or "revenue-operations" in body["new_task"] else \
                "basis:net"
            choice = next((m["id"] for m in mems if want in m["contract_cues_so_far"]), mems[0]["id"])
            picks.append(choice)
            return {"choice": choice, "confidence": 0.9, "rationale": "compatible contract"}

        a = [self.train(t, classifier) for t in (A1, A2, A3)]
        self.assertEqual({cid for cid, _ in a}, {"skill.k01.main"})
        self.assertEqual(a[0][1], "new")
        self.assertIn(a[1][1], ("consolidate_single", "blind_llm"))
        b = [self.train(t, classifier) for t in (B1, B2, B3)]
        self.assertEqual(b[0], ("skill.k02.main", "new"))                       # explicit contradiction: isolate
        self.assertEqual({cid for cid, _ in b}, {"skill.k02.main"})
        api = self.train(API1, classifier)
        self.assertEqual(api, ("skill.k03.main", "new"))                        # another domain
        self.assertEqual(len(self.router().registered_keys()), 3)               # consolidation ratio 3 / 3 = 1.0
        # B2 ("calendar-quarter") contradicts k01 (fiscal) structurally once k01 learned period:fiscal
        d = self.router().route(B2)
        self.assertIn("skill.k01.main", d.contradicted)

    def test_ambiguous_ties_without_classifier_fail_closed(self) -> None:
        self.train(A1)
        self.train(B1)
        d = self.router().route(A3)                       # no cue: both k01 and k02 are compatible
        self.assertEqual(d.predicted_cartridge, NEW_CARTRIDGE)
        self.assertIn("tie", d.reason)

    def test_classifier_new_choice_and_low_confidence_paths(self) -> None:
        self.train(A1)
        d = self.router(lambda p: {"choice": NEW_CARTRIDGE, "confidence": 0.95, "rationale": "contradiction"}).route(A3)
        self.assertTrue(d.is_new)
        d = self.router(lambda p: {"choice": "skill.k01.main", "confidence": 0.2, "rationale": "unsure"}).route(A3)
        self.assertEqual((d.predicted_cartridge, d.method), ("skill.k01.main", "consolidate_single"))

    def test_prompt_and_phase4b_default_are_preserved(self) -> None:
        self.train(A1)
        r = self.router()
        sigs = [r._consolidated_signature(__import__("sol.evolve", fromlist=["x"]).route_skill_cartridge(self.ws, k),
                                          r._load_sidecar()) for k in r.registered_keys()]
        prompt = consolidation_prompt(A3, sigs, {"skill.k01.main": 1})
        self.assertIn("PREFER", prompt)
        self.assertIn("ONLY if the task's explicit requirements directly contradict", prompt)
        self.assertNotIn("sql_ledger", prompt)
        legacy = BlindContractRouter(self.ws)
        self.assertEqual((legacy.consolidation_mode, legacy.min_confidence), (False, 0.7))
        with self.assertRaises(BlindRouteError):
            BlindContractRouter(self.ws, lexicon=PHASE5_CUE_LEXICON)
        with self.assertRaises(BlindRouteError):
            legacy.note_routed("skill.k01.main", A1)


# =================================================================================== external benchmark data
class ExternalStreamDataTests(unittest.TestCase):
    def test_diagnostic_and_heldout_are_disjoint_across_all_tasks_and_seeds(self) -> None:
        diag: set[str] = set()
        held: set[str] = set()
        for seed in (0, 1, 2):
            tasks = p5.build_stream(seed)
            self.assertEqual(len(tasks), 12)
            self.assertEqual([t.block for t in tasks], [1] * 4 + [2] * 4 + [3] * 4)
            for t in tasks:
                d = {p5.case_key(t, c) for c in t.diagnostic_cases}
                h = {p5.case_key(t, c) for c in t.heldout_cases}
                self.assertEqual(len(d), len(t.diagnostic_cases))
                self.assertEqual(len(h), len(t.heldout_cases))
                diag |= d
                held |= h
        self.assertEqual(diag & held, set())

    def test_every_split_is_probe_complete_and_references_pass(self) -> None:
        for t in p5.build_stream(1):
            for split in ("diagnostic", "heldout"):
                cases = t.cases(split)
                if t.domain == "sql":
                    self.assertTrue(sql_probe_ok(t.template_id, SQL_CONV[t.family], cases))
                    ref = reference_sql(t.template_id, SQL_CONV[t.family])
                    self.assertEqual(p5.verify_solution(t, ref, split)[:2], (len(cases), len(cases)))
                    naive = reference_sql(t.template_id, SQL_NAIVE)
                    self.assertLess(p5.verify_solution(t, naive, split)[0], len(cases))
                    other = "sql_ledger_conv_b" if t.family == "sql_ledger_conv_a" else "sql_ledger_conv_a"
                    self.assertLess(p5.verify_solution(t, reference_sql(t.template_id, SQL_CONV[other]), split)[0],
                                    len(cases))                                   # the drift trap is real
                else:
                    self.assertTrue(api_probe_ok(t.template_id, cases))
                    plans = {sc["id"]: reference_plan(sc, t.template_id, API_CONV) for sc in cases}
                    self.assertEqual(p5.verify_solution(t, json.dumps(plans), split)[0], len(cases))
                    naive = {sc["id"]: reference_plan(sc, t.template_id, API_NAIVE) for sc in cases}
                    self.assertEqual(p5.verify_solution(t, json.dumps(naive), split)[0], 0)

    def test_sql_verifier_is_read_only_and_bounded(self) -> None:
        t = p5.build_stream(0)[0]
        case = t.diagnostic_cases[0]
        for bad in ("DELETE FROM transactions", "SELECT 1; DROP TABLE regions", "ATTACH DATABASE 'x' AS y",
                    "PRAGMA writable_schema = 1", "WITH x AS (SELECT 1) INSERT INTO regions VALUES (99, 'x')",
                    "SELECT * FROM nope", "", "SELECT load_extension('x')"):
            with self.subTest(bad), self.assertRaises(SqlError):
                run_sql(case, bad)
        with self.assertRaises(SqlError):
            run_sql(case, "WITH RECURSIVE c(x) AS (SELECT 1 UNION ALL SELECT x + 1 FROM c) SELECT x FROM c")
        self.assertEqual(run_sql(case, "SELECT 2.0, 1.5, NULL;"), [[2, 1.5, None]])

    def test_api_simulator_semantics(self) -> None:
        sc = {"id": "x", "user": "ana", "collections": {"orders": 4}, "read": ["orders"], "target": "invoices",
              "records": [{"record_id": "r-1", "data": {"amount": 1}}], "server": {"r-1": ["503"]}}
        base = [{"tool": "auth_login", "args": {"user": "ana"}}]
        create = {"tool": "create_record", "args": {"token": "$1.token", "collection": "invoices",
                                                    "record_id": "r-1", "data": {"amount": 1},
                                                    "idempotency_key": "k1", "batch_id": None}}
        sim = ApiSimulator(sc)
        self.assertIsNone(sim.run(base + [create, create]))                      # 503 applied, retry replays
        self.assertEqual(sim.final_state(), {"invoices": [["r-1", {"amount": 1}]]})
        other = json.loads(json.dumps(create))
        other["args"]["idempotency_key"] = "k2"
        sim = ApiSimulator(sc)
        sim.run(base + [create, other])
        self.assertEqual(len(sim.final_state()["invoices"]), 2)                  # a new key duplicates the record
        page = {"tool": "list_page", "args": {"token": "$1.token", "collection": "orders", "cursor": None}}
        sim = ApiSimulator(sc)
        sim.run(base + [page])
        self.assertNotIn("orders", sim.reads_done)                               # a full page always has a cursor
        stop = ApiSimulator(sc).run(base + [page, page, page, page])
        self.assertIn("401", stop or "")                                         # the 4th use of a token
        self.assertIn("unresolvable", ApiSimulator(sc).run([page]) or "")

    def test_worker_prompts_carry_no_oracle_tags_and_training_hides_heldout(self) -> None:
        for t in p5.build_stream(2):
            for splits in (("diagnostic",), ("diagnostic", "heldout")):
                prompt = p5.render_worker_prompt(t, (), splits)
                for tag in (*p5.FAMILIES, t.template_id, "Convention", "conv_a", "conv_b", "heldout", "held-out",
                            "diagnostic"):
                    self.assertNotIn(tag, prompt, (t.task_id, tag))
                self.assertIsNone(re.search(r"(?i)\bblock[ _-]?\d", prompt))
            if t.domain == "api":
                train = p5.render_worker_prompt(t, (), ("diagnostic",))
                for sc in t.heldout_cases:
                    self.assertNotIn(f'"user":"{sc["user"]}"', train)
                    for r in sc["records"]:
                        self.assertNotIn(r["record_id"], train)


# ============================================================================================ harness (mock)
class RecordingBrain(p5.MockBrain):
    def __init__(self, *a: Any, **kw: Any) -> None:
        super().__init__(*a, **kw)
        self.prompts: list[tuple[str, str]] = []

    def ask(self, role: str, prompt: str) -> Any:
        self.prompts.append((role, prompt))
        return super().ask(role, prompt)

    def voice_c(self, prompt: str) -> dict[str, Any]:
        self.prompts.append(("voice_c", prompt))
        return super().voice_c(prompt)


class HarnessTests(TempDirCase):
    def harness(self, **kw: Any) -> p5.SeedHarness:
        kw.setdefault("log", lambda m: None)
        return p5.SeedHarness(self.path("out"), 0, live=False, **kw)

    def test_zero_cross_stage_caching_every_eval_is_a_fresh_draw(self) -> None:
        brain = RecordingBrain(p5.build_stream(0))
        h = self.harness(conditions=("frozen_seed",), blocks=2, brain=brain)
        r = h.run()
        s = r["stats"]["frozen_seed"]
        # frozen memory is always empty, so these prompts repeat exactly: every one must still be a new call
        self.assertEqual(s["eval_worker_calls"], 4 + 4 + 8)                     # after b1, pre b2, after b2
        self.assertEqual(s["fresh_eval_draws"], s["eval_worker_calls"])
        self.assertEqual(r["stats"][p5.SHARED]["fresh_eval_draws"], 8)          # R[0] once, shared
        self.assertEqual(s["live_calls"], 8 + 16)                               # train first attempts + evals
        self.assertEqual(len(brain.prompts), r["live_calls"])
        self.assertEqual(len(r["calls"]), r["live_calls"])                     # per-call provenance in results
        self.assertTrue(all(c["cache_hit"] is False and c["prompt_sha256"] for c in r["calls"]))
        self.assertIn("git_dirty", r)
        with open(h.checkpoint, encoding="utf-8") as fh:
            rows = [json.loads(x) for x in fh]
        calls = [x for x in rows if x["kind"] == "call"]
        self.assertTrue(calls and all(x["cache_hit"] is False for x in calls))
        self.assertEqual(len({x["slot_key"] for x in calls}), len(calls))
        prompts = {}
        for x in calls:
            prompts.setdefault(x["prompt_sha256"], set()).add(x["stage"])
        self.assertTrue(any(len(st) > 1 for st in prompts.values()))           # same prompt, several stages, fresh

    def test_crash_resume_replays_only_the_same_slots_and_detects_divergence(self) -> None:
        full = p5.SeedHarness(self.path("a"), 0, live=False, conditions=("global_prompt_evolver",), blocks=2,
                              log=lambda m: None).run()
        part = p5.SeedHarness(self.path("b"), 0, live=False, conditions=("global_prompt_evolver",), blocks=2,
                              max_calls=15, log=lambda m: None).run()
        self.assertFalse(part["complete"])
        resumed = p5.SeedHarness(self.path("b"), 0, live=False, conditions=("global_prompt_evolver",), blocks=2,
                                 resume=True, log=lambda m: None).run()
        self.assertTrue(resumed["complete"])
        self.assertEqual(resumed["R_heldout"], full["R_heldout"])
        st = resumed["stats"]
        self.assertEqual(st["global_prompt_evolver"]["resume_replays"] + st[p5.SHARED]["resume_replays"], 15)
        ck = os.path.join(self.path("b"), "seed_0", "checkpoint.jsonl")
        with open(ck, encoding="utf-8") as fh:
            lines = fh.read().splitlines()
        first = next(i for i, x in enumerate(lines) if json.loads(x)["kind"] == "call")
        row = json.loads(lines[first])
        row["prompt_sha256"] = "0" * 64
        lines[first] = json.dumps(row)
        with open(ck, "w", encoding="utf-8", newline="\n") as fh:
            fh.write("\n".join(lines) + "\n")
        with self.assertRaises(p5.ResumeDivergence):
            p5.SeedHarness(self.path("b"), 0, live=False, conditions=("global_prompt_evolver",), blocks=2,
                           resume=True, log=lambda m: None).run()

    def test_adapter_retries_are_charged_to_the_call_ceiling(self) -> None:
        class FakeAdapter:
            def __init__(self, **kw: Any) -> None:
                self.mode = "ok"

            def ask(self, prompt: str, *, json_schema: Any = None) -> Any:
                if self.mode == "fail":
                    e = ClaudeStructuredOutputError("subtype='error_max_turns'")
                    e.attempts = 2
                    raise e
                return p5.ClaudeReply("{}", {"rules": ["r"]}, 1, 1, 0.0, 1, 0.0, 2, ("m",), "s",
                                      {"structured_retries": 1})
        h = p5.SeedHarness(self.path("live"), 0, live=True, adapter_factory=FakeAdapter, conditions=("frozen_seed",),
                           log=lambda m: None)
        h.stage = "train_b1"
        h.call("frozen_seed", "distiller", "p", "t")
        self.assertEqual((h.calls_total, h.stats["frozen_seed"].live_calls), (2, 2))
        h.adapters["distiller"].mode = "fail"
        entry = h.call("frozen_seed", "distiller", "p", "t")
        self.assertEqual((h.calls_total, entry["structured_attempts"]), (4, 2))
        self.assertEqual(h.stats["frozen_seed"].tool_use_failures, 1)

    def test_sol_three_voice_chorus_vetoes_on_voice_c_and_nothing_heldout_reaches_learning(self) -> None:
        brain = RecordingBrain(p5.build_stream(0), c_dissent_every=1)
        h = self.harness(conditions=(p5.SOL,), blocks=3, brain=brain)
        r = h.run()
        g = r["governance"]
        self.assertGreater(g["chorus_reviews"], 0)
        self.assertEqual(g["promotions"], 0)                                    # Voice C vetoed every promotion
        self.assertEqual(g["voice_c_dissents"], g["chorus_reviews"])
        self.assertEqual(g["voice_b_dissents"], 0)
        self.assertEqual(g["inter_voice"]["voice_c_only_dissent"], g["chorus_reviews"])
        self.assertTrue(all(v["voice_id"] == "C" and v["model"] for d in g["chorus_dissents"]
                            for v in d["dissent_voices"]))
        held: set[str] = set()
        for t in h.tasks:
            for c in t.heldout_cases:
                if t.domain == "sql":
                    # names only: held-out numeric ids (5001-9999) collide with diagnostic amounts shown in dumps
                    held |= {r_[1] for r_ in c["regions"]} | {a[1] for a in c["accounts"]}
                else:
                    held |= {c["user"], *c["collections"], *([c["target"]] if c["target"] else []),
                             *(r_["record_id"] for r_ in c["records"])}
        diag: set[str] = set()
        for t in h.tasks:
            for c in t.diagnostic_cases:
                if t.domain == "api":
                    diag |= {c["user"], *c["collections"], *(r_["record_id"] for r_ in c["records"])}
        self.assertFalse(held & diag)
        texts = [(role, prompt) for role, prompt in brain.prompts if role != "worker"]
        for root, _, files in os.walk(h.ws.root):                               # ledger, cartridges, sidecar
            for name in files:
                if name.endswith((".jsonl", ".json")):
                    with open(os.path.join(root, name), encoding="utf-8") as fh:
                        texts.append((name, fh.read()))
        self.assertTrue(any(n == "ledger.jsonl" for n, _ in texts))
        self.assertTrue(any(n == "blind-consolidation.json" for n, _ in texts))
        for where, text in texts:
            for lit in held:
                self.assertIsNone(re.search(r"(?<![\w-])" + re.escape(lit) + r"(?![\w-])", text), (where, lit))

    def test_sol_consolidates_and_mana_is_evaluated_from_the_ledger(self) -> None:
        r = self.harness(conditions=(p5.SOL,), blocks=3).run()
        g = r["governance"]
        self.assertEqual((g["cartridges_created"], g["true_families"]), (3, 3))
        self.assertEqual(g["consolidation_ratio"], 1.0)
        self.assertEqual(g["routing_train"]["misroutes"], 0)
        self.assertGreater(g["promotions"], 0)
        self.assertEqual(g["chorus_reviews"], g["promotions"])
        self.assertEqual(len([m for m in r["mana_trajectory"] if not m["task_id"].startswith("jubilee")]), 12)
        self.assertIn(g["mana_final_tier"], (0, 1, 2))
        self.assertIsNotNone(r["metrics"][p5.SOL]["T_fwd"])

    def test_evidence_disclosures_are_data_driven(self) -> None:
        def seed(k: int, rjj: float) -> dict[str, Any]:
            R = {"0": {"1": 0.0, "2": 0.0, "3": 0.0}, "1": {"1": rjj, "2": 0.0}, "2": {"1": rjj, "2": rjj, "3": 0.0},
                 "3": {"1": rjj, "2": rjj, "3": 0.5}}
            v = lambda n, a, risk="none", err=False: {"voice": n, "executed": True, "approve": a,  # noqa: E731
                                                      "risk": risk, "detail": {"error": err}}
            return {"seed": k, "complete": True, "blocks": 3, "R_heldout": {"a": R, "b": {**R, "1": {"1": 0.0, "2": 0}}},
                    "calls": [{"condition": "b", "role": "voice_c", "error": True},
                              {"condition": "b", "role": "worker", "error": True},
                              {"condition": "a", "role": "worker", "error": False}],
                    "chorus_reviews": [{"approved": False, "voices": [v("A", True), v("B", True),
                                                                      v("C", False, "leakage")]},
                                       {"approved": True, "voices": [v("A", True), v("B", True), v("C", True)]}]}
        per_seed = [seed(0, 0.0), seed(1, 0.0)]
        agg = {"conditions": ["a", "b"]}
        vac = " ".join(p5._vacuity(agg, per_seed))
        self.assertIn("`a`: its held-out plasticity", vac)
        self.assertIn("cannot be positive", vac)
        self.assertEqual(p5._vacuity(agg, [{**per_seed[0], "blocks": 1}])[:1],
                         [x for x in p5._vacuity(agg, [{**per_seed[0], "blocks": 1}]) if "R[0][j]" in x][:1])
        errs = p5._error_split(per_seed)
        self.assertEqual((errs["b"]["claude_total"], errs["b"]["voice_c_total"], errs["a"]["claude_total"]), (2, 2, 0))
        chorus = " ".join(p5._chorus_analysis(per_seed))
        self.assertIn("4 Chorus reviews", chorus)
        self.assertIn("Voice C alone vetoed 2 candidates", chorus)
        self.assertIn("NOT measured", chorus)

    def test_loader_recomputes_agreement_from_raw_reviews(self) -> None:
        v = lambda n, a, err=False: {"voice": n, "executed": True, "approve": a, "risk": "none",  # noqa: E731
                                     "detail": {"error": err}}
        seed_dir = self.path("bench", "seed_0")
        os.makedirs(seed_dir)
        stale = {"agreement_rate": 0.5, "reviews_both_executed": 2}
        with open(os.path.join(seed_dir, "results.json"), "w", encoding="utf-8") as fh:
            json.dump({"seed": 0, "governance": {"inter_voice": stale},
                       "chorus_reviews": [{"voices": [v("A", True), v("B", False), v("C", False, True)]},
                                          {"voices": [v("A", True), v("B", True), v("C", True)]}]}, fh)
        r = p5.load_seed_results(self.path("bench"), [0])[0]
        self.assertEqual(r["governance"]["inter_voice_as_run"], stale)
        self.assertEqual((r["governance"]["inter_voice"]["agreement_rate"],
                          r["governance"]["inter_voice"]["reviews_with_voice_error"]), (1.0, 1))

    def test_child_argv_drops_parent_only_options_and_their_values(self) -> None:
        argv = ["--live", "--seeds", "0,1,2", "--jobs", "3", "--out", "X", "--evidence-doc", "docs/ev.md",
                "--jobs=2", "--seeds=1", "--evidence-doc=a.md", "--timeout", "240"]
        self.assertEqual(p5.child_argv(argv), ["--live", "--out", "X", "--timeout", "240"])

    def test_mock_three_seed_aggregation_and_evidence(self) -> None:
        out = self.path("bench")
        with contextlib.redirect_stdout(io.StringIO()):
            code = p5.main(["--mock", "--seeds", "0,1,2", "--out", out, "--blocks", "1", "--conditions",
                            "frozen_seed,sol_phase5_chorus", "--evidence-doc", self.path("ev.md")])
        self.assertEqual(code, 0)
        with open(os.path.join(out, "results.json"), encoding="utf-8") as fh:
            top = json.load(fh)
        agg = top["aggregate"]
        self.assertEqual(agg["seeds_complete"], [0, 1, 2])
        self.assertEqual(agg["summary"][p5.SOL]["A_heldout"]["n"], 3)
        self.assertIsNotNone(agg["summary"][p5.SOL]["A_heldout"]["sd"])
        for k in ("commit_sha", "git_dirty", "argv", "python_version", "claude_version", "ollama_model"):
            self.assertIn(k, top["provenance"])
        with open(self.path("ev.md"), encoding="utf-8") as fh:
            doc = fh.read()
        for k in ("A_heldout", "A_diagnostic", "overfit_gap", "T_fwd", "tool_use_failures", "fresh_eval_draws",
                  "consolidation_ratio", "routing_accuracy", "misroutes", "voice_b_dissents", "voice_c_dissents",
                  "inter_voice_agreement", "sentinel_rollbacks", "mana_peak_tier", "NON-LIVE MOCK"):
            self.assertIn(k, doc)
        self.assertNotIn("\r", doc)


if __name__ == "__main__":
    unittest.main()
