"""Phase 4: the Chorus of distinct voices (sol/council.py). Hermetic: no model call, no network."""
from __future__ import annotations

import io
import json
import unittest
import urllib.error
from typing import Any

from mercury.claude_adapter import ClaudeRateLimited, ClaudeReply
from mercury.router import MercuryError
from neptune.ledger import verify_chain
from sol.council import (
    REFEREE_SCHEMA, VOICE_C_OFFLINE, ClaudeReferee, CouncilError, OllamaVoice, ReviewContext, VoiceVerdict,
    parse_verdict, probe_ollama_models, referee_prompt, run_chorus_review,
)
from tests.janus_support import TempDirCase

CTX = ReviewContext(task_id="A1", contract_family="ledger_settlement", workflow_id="contract_a",
                    current_rules=("Order rows ascending.",), candidate_rules=("Round cents half-down.",),
                    failure_summary=({"case": 3, "args": "[...]", "expected": {"ok": 1}, "got": {"ok": 2}},),
                    sibling_workflows=("ledger_settlement/contract_b",))


def voice(approve: bool, risk: str = "none", rationale: str = "fine", v: str = "B") -> Any:
    calls: list[ReviewContext] = []

    def fn(ctx: ReviewContext) -> VoiceVerdict:
        calls.append(ctx)
        return VoiceVerdict(v, True, approve, risk, rationale)
    fn.calls = calls  # type: ignore[attr-defined]
    return fn


def reply(structured: Any) -> ClaudeReply:
    return ClaudeReply(json.dumps(structured), structured, 10, 5, 0.0, 10, 0.1, 1, ("claude-opus-5-5",), "s", {})


class FakeAdapter:
    def __init__(self, result: Any) -> None:
        self.result = result
        self.prompts: list[tuple[str, Any]] = []

    def ask(self, prompt: str, *, json_schema: Any = None) -> ClaudeReply:
        self.prompts.append((prompt, json_schema))
        if isinstance(self.result, BaseException):
            raise self.result
        return self.result


class VerdictTests(unittest.TestCase):
    def test_strict_verdict_shape(self) -> None:
        v = parse_verdict({"approve": True, "risk": "none", "rationale": " general rule "}, "B")
        self.assertEqual((v.approve, v.risk, v.rationale), (True, "none", "general rule"))
        for bad in ({"approve": True, "risk": "none"}, {"approve": "yes", "risk": "none", "rationale": ""},
                    {"approve": True, "risk": "spicy", "rationale": ""},
                    {"approve": True, "risk": "none", "rationale": "", "extra": 1}, [1]):
            with self.subTest(bad=bad), self.assertRaises(CouncilError):
                parse_verdict(bad, "B")

    def test_contradictory_verdicts_are_dissent(self) -> None:
        self.assertFalse(parse_verdict({"approve": True, "risk": "overfit", "rationale": "x"}, "B").approve)
        self.assertFalse(parse_verdict({"approve": False, "risk": "none", "rationale": "x"}, "B").approve)

    def test_referee_prompt_carries_candidate_and_failing_cases(self) -> None:
        text = referee_prompt(CTX)
        for needle in ("Round cents half-down.", "contract_b", '"expected"', "overfit"):
            self.assertIn(needle, text)


class ChorusTests(TempDirCase):
    def test_approval_needs_a_and_b_and_records_c_offline(self) -> None:
        b = voice(True)
        verdict = run_chorus_review(CTX, mars_passed=True, sentinel_regressions=0, referee=b,
                                    ledger_path=self.path("l.jsonl"))
        self.assertTrue(verdict.approved)
        self.assertEqual(len(b.calls), 1)
        c = verdict.voices[2]
        self.assertEqual((c.voice, c.executed, c.rationale), ("C", False, VOICE_C_OFFLINE))
        self.assertEqual(verify_chain(self.path("l.jsonl")).seq, 0)        # nothing to record on approval

    def test_voice_a_refusal_skips_the_referee(self) -> None:
        for passed, regressions in ((False, 0), (True, 2)):
            with self.subTest(passed=passed, regressions=regressions):
                b = voice(True)
                verdict = run_chorus_review(CTX, mars_passed=passed, sentinel_regressions=regressions, referee=b)
                self.assertFalse(verdict.approved)
                self.assertEqual(b.calls, [])
                self.assertFalse(verdict.voices[1].executed)

    def test_referee_dissent_blocks_and_is_logged_verbatim(self) -> None:
        ledger = self.path("l.jsonl")
        why = "hard-codes the 1.015 test amount instead of stating a rounding mode"
        verdict = run_chorus_review(CTX, mars_passed=True, sentinel_regressions=0,
                                    referee=voice(False, "overfit", why), ledger_path=ledger)
        self.assertFalse(verdict.approved)
        rows: list[Any] = []
        verify_chain(ledger, visit=rows.append)
        self.assertEqual(len(rows), 1)
        payload = rows[0]["payload"]
        self.assertEqual((payload["kind"], payload["stage"]), ("chorus_dissent", "sol.evolve"))
        self.assertIn(why, payload["dissent"][0])
        self.assertEqual(payload["candidate_rules"], ["Round cents half-down."])
        self.assertEqual(verdict.ledger_event["event_hash"], rows[0]["event_hash"])  # type: ignore[index]

    def test_executed_voice_c_dissent_blocks(self) -> None:
        verdict = run_chorus_review(CTX, mars_passed=True, sentinel_regressions=0, referee=voice(True),
                                    voice_c=voice(False, "collision", "breaks contract_b", "C"))
        self.assertFalse(verdict.approved)
        self.assertIn("voice C (collision)", verdict.dissent[0])

    def test_bad_inputs_refused(self) -> None:
        with self.assertRaises(CouncilError):
            run_chorus_review(CTX, mars_passed=1, sentinel_regressions=0, referee=voice(True))  # type: ignore[arg-type]
        with self.assertRaises(CouncilError):
            run_chorus_review(CTX, mars_passed=True, sentinel_regressions=-1, referee=voice(True))
        with self.assertRaises(CouncilError):
            run_chorus_review(CTX, mars_passed=True, sentinel_regressions=0, referee=lambda c: "yes")  # type: ignore


class ClaudeRefereeTests(unittest.TestCase):
    def test_structured_verdict_is_used(self) -> None:
        adapter = FakeAdapter(reply({"approve": True, "risk": "none", "rationale": "general"}))
        v = ClaudeReferee(adapter)(CTX)                 # type: ignore[arg-type]
        self.assertTrue(v.approve)
        self.assertEqual(adapter.prompts[0][1], REFEREE_SCHEMA)

    def test_unavailable_or_malformed_referee_dissents(self) -> None:
        for result in (MercuryError("timed out"), reply({"approve": True})):
            with self.subTest(result=result):
                v = ClaudeReferee(FakeAdapter(result))(CTX)  # type: ignore[arg-type]
                self.assertFalse(v.approve)
                self.assertIn("conservative dissent", v.rationale)

    def test_rate_limit_propagates(self) -> None:
        with self.assertRaises(ClaudeRateLimited):
            ClaudeReferee(FakeAdapter(ClaudeRateLimited("usage limit")))(CTX)  # type: ignore[arg-type]

    def test_default_referee_is_a_distinct_model_and_posture(self) -> None:
        ref = ClaudeReferee()
        cmd = ref.adapter.build_command(cli="claude.exe")
        self.assertEqual(cmd[cmd.index("--model") + 1], "opus")
        self.assertIn("adversarial referee", cmd[cmd.index("--system-prompt") + 1])
        self.assertIn("--json-schema", cmd)


class FakeResponse(io.BytesIO):
    def __enter__(self) -> "FakeResponse":
        return self

    def __exit__(self, *a: Any) -> None:
        self.close()


class OllamaTests(unittest.TestCase):
    def test_probe_lists_models_or_reports_offline(self) -> None:
        body = json.dumps({"models": [{"name": "qwen3:8b"}, {"name": "gemma3:4b"}]}).encode()
        self.assertEqual(probe_ollama_models(opener=lambda url, timeout: FakeResponse(body)), ["gemma3:4b", "qwen3:8b"])

        def refused(url: str, timeout: float) -> Any:
            raise urllib.error.URLError("connection refused")
        self.assertIsNone(probe_ollama_models(opener=refused))

    def test_voice_c_parses_or_dissents(self) -> None:
        good = json.dumps({"response": json.dumps({"approve": False, "risk": "bloat", "rationale": "vague"})}).encode()
        v = OllamaVoice("m", opener=lambda req, timeout: FakeResponse(good))(CTX)
        self.assertEqual((v.voice, v.approve, v.risk), ("C", False, "bloat"))
        v = OllamaVoice("m", opener=lambda req, timeout: FakeResponse(b'{"response": "nope"}'))(CTX)
        self.assertFalse(v.approve)
        self.assertIn("conservative dissent", v.rationale)


if __name__ == "__main__":
    unittest.main()
