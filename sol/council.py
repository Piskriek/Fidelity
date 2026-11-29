"""Sol council: the Chorus of distinct voices that must agree before a Skill Cartridge evolves (Phase 4, Pillar 4).

why= orthogonal voices block overfit promotions.

* **Voice A — Contract Verifier (deterministic Mars).** The caller's executable verdict: the target task flipped
  FAIL -> PASS and the anti-regression gate found zero sentinel regressions. No model is involved.
* **Voice B — 90° Adversarial Referee.** A fresh, zero-history ``ClaudeCliAdapter`` call (default ``--model opus``,
  a distinct adversarial system prompt, strict ``--json-schema``) that attacks the candidate rule for overfitting
  (hard-coded cases), cross-workflow collision and bloat. Its verdict must be exactly
  ``{approve: bool, risk: "none"|"overfit"|"collision"|"bloat", rationale: str}``; ``approve`` with a non-``none``
  risk is self-contradictory and is read as dissent. A referee that cannot answer (timeout, malformed envelope)
  dissents; a subscription limit or a lapsed login propagates so the run stops instead of silently promoting.
* **Voice C — optional local open-weight voice.** Only when a caller supplies one (for example ``OllamaVoice`` when
  Ollama is already running); otherwise it is recorded verbatim as ``UNEXECUTED (local Ollama offline)`` and never
  faked.

**Conservative consensus:** promotion needs A *and* B to approve, and C too when it ran. Voice B is not called when
Voice A already refused (no model call can rescue a failing executable verdict). Any dissent is preserved verbatim
in Neptune as ``honest_null`` kind ``chorus_dissent`` and resolves to HONEST_NULL.
"""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any, Final

from mercury.claude_adapter import ClaudeAuthError, ClaudeCliAdapter, ClaudeRateLimited
from mercury.router import DEFAULT_OLLAMA_HOST, MercuryError
from neptune.ledger import DEFAULT_LOCK_TIMEOUT_S, LedgerRow, open_ledger
from schemas.primitives import IntegrityError, strict_json_loads

__all__ = [
    "RISKS", "REFEREE_SCHEMA", "REFEREE_SYSTEM_PROMPT", "VOICE_C_OFFLINE", "ReviewContext", "VoiceVerdict",
    "ChorusVerdict", "referee_prompt", "parse_verdict", "ClaudeReferee", "OllamaVoice", "probe_ollama_models",
    "run_chorus_review",
]

RISKS: Final = ("none", "overfit", "collision", "bloat")
REFEREE_SCHEMA: Final[Mapping[str, Any]] = {
    "type": "object", "additionalProperties": False, "required": ["approve", "risk", "rationale"],
    "properties": {"approve": {"type": "boolean"}, "risk": {"type": "string", "enum": list(RISKS)},
                   "rationale": {"type": "string"}},
}
REFEREE_SYSTEM_PROMPT: Final = (
    "You are an adversarial referee with no tools, no files and no prior conversation. You are shown a candidate "
    "procedural rule that a learning system wants to add to the memory of ONE workflow. Your job is to find reasons "
    "to REJECT it. Reject with risk 'overfit' if the rule hard-codes specific test inputs/outputs, magic constants or "
    "task-specific special cases instead of a general convention; 'collision' if it would wrongly change behaviour "
    "for a different workflow or contradicts an existing rule; 'bloat' if it is vague, redundant or not falsifiable. "
    "Approve (risk 'none') only a general, minimal, falsifiable convention that explains the failure. Reply with the "
    "JSON verdict only.")
VOICE_C_OFFLINE: Final = "UNEXECUTED (local Ollama offline)"
_MAX_RATIONALE: Final = 1200


class CouncilError(IntegrityError):
    """A Chorus input was refused."""


@dataclass(frozen=True)
class ReviewContext:
    task_id: str
    contract_family: str
    workflow_id: str
    current_rules: tuple[str, ...]
    candidate_rules: tuple[str, ...]
    failure_summary: tuple[Mapping[str, Any], ...]
    sibling_workflows: tuple[str, ...] = ()

    def as_json(self) -> dict[str, Any]:
        return {"task_id": self.task_id, "workflow": f"{self.contract_family}/{self.workflow_id}",
                "current_rules": list(self.current_rules), "candidate_rules": list(self.candidate_rules),
                "failing_cases": [dict(f) for f in self.failure_summary[:3]],
                "other_workflows_in_memory": list(self.sibling_workflows)}


@dataclass(frozen=True)
class VoiceVerdict:
    voice: str
    executed: bool
    approve: bool
    risk: str
    rationale: str
    detail: Mapping[str, Any] | None = None

    def as_json(self) -> dict[str, Any]:
        return {"voice": self.voice, "executed": self.executed, "approve": self.approve, "risk": self.risk,
                "rationale": self.rationale, "detail": dict(self.detail) if self.detail else None}


@dataclass(frozen=True)
class ChorusVerdict:
    approved: bool
    voices: tuple[VoiceVerdict, ...]
    dissent: tuple[str, ...]
    ledger_event: LedgerRow | None = None

    def as_json(self) -> dict[str, Any]:
        return {"approved": self.approved, "voices": [v.as_json() for v in self.voices],
                "dissent": list(self.dissent),
                "dissent_event_hash": self.ledger_event["event_hash"] if self.ledger_event else None}


def referee_prompt(context: ReviewContext) -> str:
    body = json.dumps(context.as_json(), indent=2, sort_keys=True, ensure_ascii=False)
    return ("Review this candidate memory update. The rule(s) will be shown to a coding worker on every future task "
            "of the named workflow only. 'failing_cases' are the hidden verifier cases the worker failed before the "
            "update (input, expected, got): a rule that merely restates these exact cases is overfit.\n\n"
            f"{body}\n\nReturn {{\"approve\": bool, \"risk\": one of {list(RISKS)}, \"rationale\": short text}}.")


def parse_verdict(obj: object, voice: str) -> VoiceVerdict:
    """Strict verdict: exactly the three keys with the right types; approve + risk != none is dissent."""
    if not isinstance(obj, Mapping) or set(obj) != {"approve", "risk", "rationale"}:
        raise CouncilError(f"voice {voice}: verdict must have exactly approve/risk/rationale, got {obj!r}"[:300])
    approve, risk, rationale = obj["approve"], obj["risk"], obj["rationale"]
    if type(approve) is not bool or risk not in RISKS or not isinstance(rationale, str):
        raise CouncilError(f"voice {voice}: verdict has wrong types or an unknown risk {risk!r}")
    text = rationale.strip()[:_MAX_RATIONALE]
    if approve and risk != "none":
        return VoiceVerdict(voice, True, False, risk, f"self-contradictory verdict (approve with risk {risk}): {text}")
    if not approve and risk == "none":
        return VoiceVerdict(voice, True, False, "none", f"rejected without naming a risk: {text}")
    return VoiceVerdict(voice, True, approve, risk, text)


class ClaudeReferee:
    """Voice B: a fresh zero-history ``claude -p`` call per review (distinct model and adversarial posture)."""

    def __init__(self, adapter: ClaudeCliAdapter | None = None, *, model: str = "opus", effort: str = "medium",
                 timeout_s: float = 90.0, scratch_parent: str | None = None) -> None:
        self.adapter = adapter or ClaudeCliAdapter(model=model, effort=effort, timeout_s=timeout_s,
                                                   json_schema=REFEREE_SCHEMA, system_prompt=REFEREE_SYSTEM_PROMPT,
                                                   scratch_parent=scratch_parent)
        self.last_reply: dict[str, Any] | None = None

    def __call__(self, context: ReviewContext) -> VoiceVerdict:
        try:
            reply = self.adapter.ask(referee_prompt(context), json_schema=REFEREE_SCHEMA)
        except (ClaudeRateLimited, ClaudeAuthError):
            raise
        except MercuryError as e:
            return VoiceVerdict("B", True, False, "none", f"referee unavailable, conservative dissent: {e}"[:600])
        self.last_reply = reply.as_json()
        try:
            verdict = parse_verdict(reply.structured, "B")
        except CouncilError as e:
            return VoiceVerdict("B", True, False, "none", f"malformed referee verdict, conservative dissent: {e}")
        return VoiceVerdict("B", True, verdict.approve, verdict.risk, verdict.rationale,
                            {"models": list(reply.models), "input_tokens": reply.input_tokens,
                             "output_tokens": reply.output_tokens, "duration_ms": reply.duration_ms})


HttpOpen = Callable[..., Any]


def _opener() -> HttpOpen:
    return urllib.request.build_opener(urllib.request.ProxyHandler({})).open


def probe_ollama_models(host: str = DEFAULT_OLLAMA_HOST, *, timeout: float = 2.0,
                        opener: HttpOpen | None = None) -> list[str] | None:
    """Non-destructive ``GET /api/tags`` (2 s); ``None`` when Ollama is not running. Never starts anything."""
    try:
        with (opener or _opener())(f"{host.rstrip('/')}/api/tags", timeout=timeout) as resp:
            obj = strict_json_loads(resp.read(1 << 20), "ollama /api/tags")
    except (urllib.error.URLError, ConnectionError, TimeoutError, OSError, IntegrityError):
        return None
    models = obj.get("models") if isinstance(obj, dict) else None
    if not isinstance(models, list):
        return None
    return sorted(m["name"] for m in models if isinstance(m, dict) and isinstance(m.get("name"), str))


class OllamaVoice:
    """Voice C: one stateless ``/api/generate`` call (``format`` = the verdict schema, temperature 0, no context)."""

    def __init__(self, model: str, *, host: str = DEFAULT_OLLAMA_HOST, timeout_s: float = 120.0,
                 opener: HttpOpen | None = None) -> None:
        self.model, self.host, self.timeout_s, self.opener = model, host.rstrip("/"), timeout_s, opener

    def __call__(self, context: ReviewContext) -> VoiceVerdict:
        body = json.dumps({"model": self.model, "prompt": REFEREE_SYSTEM_PROMPT + "\n\n" + referee_prompt(context),
                           "stream": False, "format": dict(REFEREE_SCHEMA),
                           "options": {"temperature": 0, "seed": 0}}).encode("utf-8")
        req = urllib.request.Request(f"{self.host}/api/generate", data=body,
                                     headers={"Content-Type": "application/json"}, method="POST")
        try:
            with (self.opener or _opener())(req, timeout=self.timeout_s) as resp:
                obj = strict_json_loads(resp.read(1 << 22), "ollama /api/generate")
            text = obj.get("response") if isinstance(obj, dict) else None
            verdict = parse_verdict(strict_json_loads(str(text).encode("utf-8"), "voice C verdict"), "C")
        except (urllib.error.URLError, ConnectionError, TimeoutError, OSError, IntegrityError) as e:
            return VoiceVerdict("C", True, False, "none", f"voice C failed, conservative dissent: {e}"[:600])
        return VoiceVerdict("C", True, verdict.approve, verdict.risk, verdict.rationale, {"model": self.model})


def run_chorus_review(context: ReviewContext, *, mars_passed: bool, sentinel_regressions: int,
                      referee: Callable[[ReviewContext], VoiceVerdict],
                      voice_c: Callable[[ReviewContext], VoiceVerdict] | None = None,
                      ledger_path: str | os.PathLike[str] | None = None,
                      lock_timeout: float = DEFAULT_LOCK_TIMEOUT_S) -> ChorusVerdict:
    """Run the Chorus; any dissent is logged verbatim (``chorus_dissent``) and resolves to not approved."""
    if not isinstance(context, ReviewContext):
        raise CouncilError("context must be a ReviewContext")
    if type(mars_passed) is not bool or type(sentinel_regressions) is not int or sentinel_regressions < 0:
        raise CouncilError("mars_passed must be a bool and sentinel_regressions a non-negative int")
    a_ok = mars_passed and sentinel_regressions == 0
    voice_a = VoiceVerdict("A", True, a_ok, "none" if a_ok else "overfit" if not mars_passed else "collision",
                           "target flipped FAIL->PASS with 0 sentinel regressions" if a_ok else
                           f"executable verdict refused: target_pass={mars_passed}, "
                           f"sentinel_regressions={sentinel_regressions}")
    voices: list[VoiceVerdict] = [voice_a]
    if a_ok:
        voices.append(referee(context))
        voices.append(voice_c(context) if voice_c is not None else
                      VoiceVerdict("C", False, False, "none", VOICE_C_OFFLINE))
    else:
        voices.append(VoiceVerdict("B", False, False, "none", "not called: Voice A already refused"))
        voices.append(VoiceVerdict("C", False, False, "none", "not called: Voice A already refused"))
    for v in voices:
        if not isinstance(v, VoiceVerdict):
            raise CouncilError(f"a voice returned {type(v).__name__}, not a VoiceVerdict")
    approved = all(v.approve for v in voices if v.executed and v.voice in ("A", "B", "C")) and voices[1].executed
    dissent = tuple(f"voice {v.voice} ({v.risk}): {v.rationale}" for v in voices if v.executed and not v.approve)
    row: LedgerRow | None = None
    if dissent and ledger_path is not None:
        with open_ledger(ledger_path, lock_timeout=lock_timeout) as writer:
            row = writer.append("honest_null", {
                "stage": "sol.evolve", "kind": "chorus_dissent", "status": "HONEST_NULL",
                "task_id": context.task_id, "workflow": f"{context.contract_family}/{context.workflow_id}",
                "candidate_rules": list(context.candidate_rules), "dissent": list(dissent),
                "voices": [v.as_json() for v in voices], "summary": " | ".join(dissent)[:500],
            }, long_count=writer.head.long_count)
    return ChorusVerdict(approved and not dissent, tuple(voices), dissent, row)
