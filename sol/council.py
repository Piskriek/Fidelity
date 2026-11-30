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

**Phase 4B hardening (additive; every Phase 4 name keeps its exact bytes so a Phase 4 replay stays identical).**

* ``check_invariant_leakage`` is the deterministic Mars anti-leakage check. It runs before any Referee call and
  refuses a candidate rule that quotes a literal mapping (``1.015 -> 101``, ``X => Y``, ``input=... output=...``),
  repeats a number written with two or more digits (a zero-padded token such as ``00`` counts and is normalised
  to 0, a known false-positive source) or a string literal that occurs in the failure diagnostics / forbidden
  literals but not in the general task specification, or has a lookup-table shape (``if amount == '1.015'``, a
  dict literal, three or more enumerated constants). ``sol.evolve`` logs a refusal as ``honest_null`` kind
  ``mars_leakage_refused`` and feeds it back to the distiller like every other refusal (the B1 fix) when the Mana
  tier allows another candidate.
* ``HARDENED_RISKS`` adds ``"leakage"``; ``HARDENED_REFEREE_SCHEMA`` / ``HARDENED_REFEREE_SYSTEM_PROMPT`` /
  ``hardened_referee_prompt`` tell Voice B to reject any rule that quotes concrete failure examples or test values,
  or is a narrow patch that could break a sibling edge case of the same cartridge. ``ClaudeReferee(hardened=True)``
  uses them.
"""
from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Any, Final

from mercury.claude_adapter import ClaudeAuthError, ClaudeCliAdapter, ClaudeRateLimited
from mercury.router import DEFAULT_OLLAMA_HOST, MercuryError
from neptune.ledger import DEFAULT_LOCK_TIMEOUT_S, LedgerRow, open_ledger
from schemas.primitives import IntegrityError, strict_json_loads

__all__ = [
    "RISKS", "REFEREE_SCHEMA", "REFEREE_SYSTEM_PROMPT", "VOICE_C_OFFLINE", "ReviewContext", "VoiceVerdict",
    "ChorusVerdict", "referee_prompt", "parse_verdict", "ClaudeReferee", "OllamaVoice", "probe_ollama_models",
    "run_chorus_review", "HARDENED_RISKS", "HARDENED_REFEREE_SCHEMA", "HARDENED_REFEREE_SYSTEM_PROMPT",
    "hardened_referee_prompt", "LeakageVerdict", "check_invariant_leakage", "diagnostic_literals",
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

# ---------------------------------------------------------------------------------------- Phase 4B hardening
HARDENED_RISKS: Final = ("none", "leakage", "overfit", "collision", "bloat")
HARDENED_REFEREE_SCHEMA: Final[Mapping[str, Any]] = {
    "type": "object", "additionalProperties": False, "required": ["approve", "risk", "rationale"],
    "properties": {"approve": {"type": "boolean"}, "risk": {"type": "string", "enum": list(HARDENED_RISKS)},
                   "rationale": {"type": "string"}},
}
HARDENED_REFEREE_SYSTEM_PROMPT: Final = (
    "You are an adversarial referee with no tools, no files and no prior conversation. You are shown a candidate "
    "procedural rule that a learning system wants to add to ONE skill cartridge (the memory of one workflow, shared "
    "by several sibling tasks with different inputs). Your job is to find reasons to REJECT it. Reject with risk "
    "'leakage' if the rule quotes any concrete failure example, test input, test output, id, name, magic number or an "
    "input->output mapping from the failing cases (even as an 'e.g.' illustration). Reject with risk 'overfit' if it "
    "is a narrow patch for the shown cases (special cases, lookup branches, conditions on particular values) that "
    "could break a sibling edge case of the same cartridge. Reject with 'collision' if it contradicts an existing rule "
    "or would wrongly change another workflow's behaviour; 'bloat' if it is vague, redundant or not falsifiable. "
    "Approve (risk 'none') only a general, minimal, falsifiable procedure stated without example values. Reply with "
    "the JSON verdict only.")
GENERIC_NUMBERS: Final = frozenset({"10", "100", "1000", "10000", "16", "255", "256", "65535", "65536", "0.5"})
GENERIC_WORDS: Final = frozenset({
    "valueerror", "none", "null", "true", "false", "case", "args", "expected", "got", "ok", "raises", "mutated",
    "all", "import_error", "results", "verifier", "id", "ids", "ts", "hex", "int", "str", "list", "dict"})
MAX_ENUMERATED_CONSTANTS: Final = 2
_NUM_RE: Final = re.compile(r"(?<![\w.])-?\d+(?:\.\d+)?(?!\w)")
_QUOTED_RE: Final = re.compile(r'"((?:[^"\\]|\\.){1,120})"')
_ARROW_RE: Final = re.compile(r"(\S{1,48}?)\s*(?:->|=>|→|⇒|↦|⟶|⟹)\s*(\S{1,48})")
_IO_IN_RE: Final = re.compile(r"(?i)\b(?:input|inputs|args?|arguments|given)\s*[:=]")
_IO_OUT_RE: Final = re.compile(r"(?i)\b(?:output|outputs|expected|returns?|result|got|gives|yields)\s*[:=]")
_LOOKUP_RE: Final = re.compile(r"(?i)\b(?:if|when|for|case|unless)\b[^.;]{0,48}?(?:==|!=|\bequals?\b|\bis\b)\s*"
                               r"(\"[^\"]{1,64}\"|'[^']{1,64}'|-?\d+(?:\.\d+)?)")
_DICT_RE: Final = re.compile(r"\{\s*(?:\"[^\"]*\"|'[^']*'|-?\d[\d.]*)\s*:")


def hardened_referee_prompt(context: ReviewContext) -> str:
    body = json.dumps(context.as_json(), indent=2, sort_keys=True, ensure_ascii=False)
    return ("Review this candidate memory update. The rule(s) will be shown to a coding worker on every future task "
            "routed to this ONE skill cartridge; sibling tasks of the cartridge use different inputs and edge cases. "
            "'failing_cases' are diagnostic verifier cases the worker failed before the update (input, expected, "
            "got). REJECT (risk 'leakage') any rule that quotes these cases, their values, ids or names, or an "
            "input->output mapping. REJECT (risk 'overfit') a narrow patch that only makes these cases pass and "
            "could break a sibling edge case of the same cartridge.\n\n"
            f"{body}\n\nReturn {{\"approve\": bool, \"risk\": one of {list(HARDENED_RISKS)}, \"rationale\": short "
            "text}.")


@dataclass(frozen=True)
class LeakageVerdict:
    rule: str
    leaked: bool
    reasons: tuple[str, ...]

    def as_json(self) -> dict[str, Any]:
        return {"rule": self.rule, "leaked": self.leaked, "reasons": list(self.reasons)}


def _norm_number(token: str) -> str:
    try:
        d = Decimal(token)
    except InvalidOperation:
        return token
    return format(d.normalize(), "f") if d == d.to_integral_value() or "." in token else token


def _digit_count(token: str) -> int:
    return sum(ch.isdigit() for ch in token)


def _literals_from(obj: object) -> tuple[set[str], set[str]]:
    """``(strings, numbers)`` that occur as values anywhere in ``obj``. Mapping keys are schema, not literals; a string
    that is clipped JSON text (``[...``/``{...``, as verifier failures are clipped) is scanned for its own literals."""
    strings: set[str] = set()
    numbers: set[str] = set()

    def walk(v: object, depth: int) -> None:
        if depth > 16 or v is None or isinstance(v, bool):
            return
        if isinstance(v, (int, float)):
            numbers.add(_norm_number(repr(v) if isinstance(v, float) else str(v)))
        elif isinstance(v, str):
            t = v.strip()
            if not t:
                return
            if t[0] in "[{":
                strings.update(m.group(1).strip() for m in _QUOTED_RE.finditer(t) if m.group(1).strip())
            else:
                strings.add(t)
            numbers.update(_norm_number(n) for n in _NUM_RE.findall(t))
        elif isinstance(v, Mapping):
            for x in v.values():
                walk(x, depth + 1)
        elif isinstance(v, (list, tuple, set, frozenset)):
            for x in v:
                walk(x, depth + 1)

    walk(obj, 0)
    return strings, numbers


def diagnostic_literals(values: Iterable[object]) -> tuple[str, ...]:
    """Every string and number literal in ``values`` (diagnostic case inputs / expected outputs), sorted."""
    strings: set[str] = set()
    numbers: set[str] = set()
    for v in values:
        s, n = _literals_from(v)
        strings |= s
        numbers |= n
    return tuple(sorted(strings | numbers))


def _word_in(needle: str, haystack: str) -> bool:
    return re.search(r"(?<![\w])" + re.escape(needle) + r"(?![\w])", haystack, re.IGNORECASE) is not None


def check_invariant_leakage(candidate_rule: str, failure_diagnostics: Sequence[object] | object,
                            forbidden_literals: Iterable[object] = (), *, allowed_text: str = "") -> LeakageVerdict:
    """Deterministic Mars anti-leakage check for ONE candidate rule (runs before any Referee call).

    ``failure_diagnostics`` are the failing diagnostic cases the distiller saw; ``forbidden_literals`` are extra
    literals (for example every diagnostic input/output value of the task); ``allowed_text`` is the general task
    specification, whose own literals (``0x7E``, ``65535``, field names) a rule may repeat. Returns a verdict with every
    reason found; ``leaked`` is True when there is at least one.
    """
    if not isinstance(candidate_rule, str):
        raise CouncilError("candidate_rule must be text")
    rule = " ".join(candidate_rule.split())
    diag_strings, diag_numbers = _literals_from(failure_diagnostics)
    for lit in forbidden_literals:
        s, n = _literals_from(lit)
        diag_strings |= s
        diag_numbers |= n
    allowed_numbers = set(GENERIC_NUMBERS) | {_norm_number(n) for n in _NUM_RE.findall(allowed_text)}
    reasons: list[str] = []

    for m in _ARROW_RE.finditer(rule):
        left, right = m.group(1), m.group(2)
        if any(ch.isdigit() or ch in "'\"" for ch in left + right) or \
                any(_word_in(s, left + " " + right) for s in diag_strings if len(s) >= 2 and s.casefold()
                    not in GENERIC_WORDS and not _word_in(s, allowed_text)):
            reasons.append(f"literal input->output mapping {m.group(0)!r}")
    if _IO_IN_RE.search(rule) and _IO_OUT_RE.search(rule):
        reasons.append("quotes an input=/output= example pair")
    for m in _LOOKUP_RE.finditer(rule):
        lit = m.group(1).strip("'\"")
        if _digit_count(lit) >= 2 or m.group(1)[0] in "'\"":
            if not (_NUM_RE.fullmatch(lit) and _norm_number(lit) in allowed_numbers) and not _word_in(lit, allowed_text):
                reasons.append(f"hardcoded lookup branch on the literal {m.group(1)!r}")
    if _DICT_RE.search(rule):
        reasons.append("contains a literal lookup table (dict literal)")

    rule_numbers = [n for n in _NUM_RE.findall(rule) if _digit_count(n) >= 2]
    foreign = sorted({_norm_number(n) for n in rule_numbers} - allowed_numbers)
    for n in foreign:
        if n in diag_numbers:
            reasons.append(f"repeats the diagnostic test number {n}")
    if len(foreign) > MAX_ENUMERATED_CONSTANTS:
        reasons.append(f"enumerates {len(foreign)} specific constants {foreign[:5]} (lookup-table shape)")
    folded = rule.casefold()
    for s in sorted(diag_strings):
        if len(s) < 3 or s.casefold() in GENERIC_WORDS or _NUM_RE.fullmatch(s):
            continue
        if _word_in(s, allowed_text):
            continue
        if _word_in(s, rule) or (len(s) >= 6 and s.casefold() in folded):
            reasons.append(f"repeats the diagnostic literal {s[:40]!r}")
    seen: set[str] = set()
    unique = tuple(r for r in reasons if not (r in seen or seen.add(r)))  # type: ignore[func-returns-value]
    return LeakageVerdict(rule, bool(unique), unique)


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


def parse_verdict(obj: object, voice: str, *, risks: Sequence[str] = RISKS) -> VoiceVerdict:
    """Strict verdict: exactly the three keys with the right types; approve + risk != none is dissent."""
    if not isinstance(obj, Mapping) or set(obj) != {"approve", "risk", "rationale"}:
        raise CouncilError(f"voice {voice}: verdict must have exactly approve/risk/rationale, got {obj!r}"[:300])
    approve, risk, rationale = obj["approve"], obj["risk"], obj["rationale"]
    if type(approve) is not bool or risk not in risks or not isinstance(rationale, str):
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
                 timeout_s: float = 90.0, scratch_parent: str | None = None, hardened: bool = False) -> None:
        self.hardened = hardened
        self.schema = HARDENED_REFEREE_SCHEMA if hardened else REFEREE_SCHEMA
        self.risks = HARDENED_RISKS if hardened else RISKS
        self.prompt_fn = hardened_referee_prompt if hardened else referee_prompt
        system = HARDENED_REFEREE_SYSTEM_PROMPT if hardened else REFEREE_SYSTEM_PROMPT
        self.adapter = adapter or ClaudeCliAdapter(model=model, effort=effort, timeout_s=timeout_s,
                                                   json_schema=self.schema, system_prompt=system,
                                                   scratch_parent=scratch_parent)
        self.last_reply: dict[str, Any] | None = None

    def __call__(self, context: ReviewContext) -> VoiceVerdict:
        try:
            reply = self.adapter.ask(self.prompt_fn(context), json_schema=self.schema)
        except (ClaudeRateLimited, ClaudeAuthError):
            raise
        except MercuryError as e:
            return VoiceVerdict("B", True, False, "none", f"referee unavailable, conservative dissent: {e}"[:600])
        self.last_reply = reply.as_json()
        try:
            verdict = parse_verdict(reply.structured, "B", risks=self.risks)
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
