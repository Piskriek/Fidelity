"""Sol blind contract router: route a raw task prompt to a Skill Cartridge with ZERO oracle tags (Sol Phase 4B).

why= find the right memory without being told.

Phase 4 handed Sol an oracle ``(contract_family, workflow_id)`` per task, so "zero forgetting" was true by
construction. ``BlindContractRouter`` removes that crutch. It sees only:

* the raw task prompt text, and
* each registered Skill Cartridge's **contract signature**, read through ``sol.evolve.route_skill_cartridge`` (so
  every byte is ``verify_live`` + ``core_checksum`` verified): the cue predicates recorded when the cartridge was
  created (its ``route:preconditions`` line), the cue predicates of the rules it has learned since, its learned rules
  and its ``core_checksum``. Cartridges created by this router carry opaque keys (``auto/c01``, ``auto/c02`` ...); no
  block id, task id or family name ever enters a signature.

**Cue predicates** (``CUE_LEXICON``) are generic regular expressions over the prose: a behavioural cue belongs to one
category (``rounding``, ``duplicates``, ``ordering``) and a domain cue to a surface domain (``money``, ``bytes``,
``intervals``). The lexicon is hand-written (stated limitation: its synonyms were chosen by the benchmark author, so
it is a structural prior, not a learned one).

**Decision** (``route``; read-only, never creates anything):

1. A cartridge is *same-domain* when its domain set meets the task's dominant domain(s). None -> ``NEW_CARTRIDGE``.
2. A same-domain cartridge *contradicts* the task when, in some behavioural category, the task's cue names a value
   and the cartridge's cues name only other values. Contradicted cartridges are excluded (fail closed: a task is never
   routed onto memory whose stated behaviour it contradicts). All excluded -> ``NEW_CARTRIDGE``.
3. Structural route when exactly one remaining candidate has the highest cue support and that support is >= 1.
4. Otherwise (ambiguous / overlapping vocabulary) a bounded, stateless blind classifier is asked (one
   ``ClaudeCliAdapter`` call: tools disabled, empty cwd, strict JSON ``{choice, confidence, rationale}``) to pick one
   remaining candidate id or ``NEW_CARTRIDGE``. An unknown choice, a classifier error or a confidence below
   ``min_confidence`` isolates the task in a new cartridge instead of overwriting an existing one.

A wrong route onto an existing cartridge is NOT prevented beyond that: its consequence plays out honestly through
Mars's sentinels and the Chorus, which is exactly what Phase 4B measures. The caller records every decision with the
evaluation-only true family to measure routing accuracy and misroutes.

**Phase 5: consolidation mode (opt-in ``consolidation_mode=True``; the default keeps Phase 4B byte-for-byte).**
Phase 4B over-fragmented (every task without a shared cue fell through to a conservative ``NEW_CARTRIDGE``). In
consolidation mode the router treats a cartridge as one *contract family that grows*:

* **Behavioural contract signature.** Each cartridge's signature is its creation cues, plus the cues of every task
  the caller confirmed onto it (``note_routed``, kept in the workspace sidecar ``blind-consolidation.json``), plus the
  cues of its learned rules, plus the rules themselves. Keys are opaque (``k01/main``, ``k02/main`` ...; one opaque
  contract family per cartridge, so Earned Mana can count distinct contracts). No block, task or family name enters
  a signature.
* **Decision.** Same-domain cartridges whose cues do not contradict the task are candidates. ``NEW_CARTRIDGE`` only
  when there is no same-domain cartridge, when every same-domain cartridge contradicts an explicit behavioural cue of
  the task, or when the blind classifier (shown each candidate's conventions so far and told to PREFER an existing
  compatible cartridge and to choose ``NEW_CARTRIDGE`` ONLY on a direct contradiction) chooses it with confidence.
  A unique best cue match routes structurally; a single compatible candidate is joined when the classifier is
  unavailable or unsure (``consolidate_single``); several equally plausible candidates with no confident classifier
  answer still isolate (fail closed).
* ``lexicon`` selects the cue predicates (``PHASE5_CUE_LEXICON`` for the external SQL / API stream; same stated
  limitation as Phase 4B: the lexicon is hand-written, a structural prior, not learned).

**Phase 6: hierarchical routing (opt-in ``HierarchicalMetaRouter``; ``BlindContractRouter`` is unchanged).** Stage 1
routes the raw prompt to the top-1 (top-2 on a tie) Meta-Cartridge cluster (``sol.meta_cartridge``) using only the
clusters' compact structural summaries; the selected branch is priced against the Earth Ma >= 30% headroom guard;
Stage 2 runs the consolidating logic restricted to that branch (``_route_consolidating(restrict_to=...)``).
"""
from __future__ import annotations

import json
import os
import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, Final

from mercury.claude_adapter import ClaudeAuthError, ClaudeCliAdapter, ClaudeRateLimited
from mercury.router import MercuryError
from sol.evolve import (
    MountedSkill, RouteError, SkillKey, SkillWorkspace, ensure_skill, parse_route_header,
    route_skill_cartridge,
)
from sol.planet import mount_verified

__all__ = [
    "NEW_CARTRIDGE", "AUTO_FAMILY", "CUE_LEXICON", "ROUTER_SCHEMA", "ROUTER_SYSTEM_PROMPT", "BlindRouteError",
    "ContractSignature", "RoutingDecision", "extract_cues", "dominant_domains", "signature_line", "parse_signature_line",
    "classifier_prompt", "parse_classifier_reply", "ClaudeClassifier", "BlindContractRouter",
    "PHASE5_CUE_LEXICON", "CONSOLIDATION_FILE", "consolidation_prompt", "HierarchicalDecision",
    "HierarchicalMetaRouter", "RoutingSnapshot", "MA_REFUSED",
]

NEW_CARTRIDGE: Final = "NEW_CARTRIDGE"
MA_REFUSED: Final = "MA_REFUSED"                  # Phase 6: the hierarchical mount did not fit the Ma budget
AUTO_FAMILY: Final = "auto"
DEFAULT_MIN_CONFIDENCE: Final = 0.7
MAX_RULES_SHOWN: Final = 12
_SIG_RE: Final = re.compile(r"^blind-signature v1; domain=([a-z+]+); cues=([a-z_:,]+|none)$")

# cue id -> (category, regex). "domain" cues only select same-domain candidates; the others can contradict.
CUE_LEXICON: Final[Mapping[str, tuple[str, str]]] = {
    "rounding:floor": ("rounding", r"\bfloor\w*|\bround\w* (?:down|toward\w* (?:minus|negative) infinity)|"
                                   r"\bnever round\w*(?: \w+){0,3} up\b|\btruncat\w* toward\w* zero\b"),
    "rounding:half_even": ("rounding", r"\bbanker'?s\b|\bhalf[- ](?:to[- ])?even\b|\bunbiased\b"),
    "rounding:half_up": ("rounding", r"\bhalf[- ]up\b|\bhalf away from zero\b"),
    "duplicates:reject": ("duplicates", r"\bexactly once\b|\bat most once\b|\bimmutable\b|\bmust be unique\b|"
                                        r"\breject\w* (?:any )?duplicates?\b|\bduplicates? (?:are|is) (?:an )?error"),
    "duplicates:last_write": ("duplicates", r"\bamend\w*|\bcorrections?\b|\bsupersed\w*|\bre-?sent\b|"
                                            r"\blast[- ]write\b|\blater entr\w* (?:replace|win)\w*"),
    "duplicates:first_write": ("duplicates", r"\bfirst[- ]write\b|\bfirst entr\w* wins?\b|\bearliest entr\w* wins?\b"),
    "ordering:ascending": ("ordering", r"\bcanonical\b|\bascending\b|\balphabetical\w*|\blexicographic\w*"),
    "ordering:newest_first": ("ordering", r"\bmost recent\b|\bnewest\b|\blatest (?:activity )?first\b|"
                                          r"\breverse[- ]chronolog\w*|\bdescending\b"),
    "domain:money": ("domain", r"\bamounts?\b|\bcents?\b|\bsettlements?\b|\bpayouts?\b|\bfees?\b|\btax\w*"),
    "domain:bytes": ("domain", r"\bhex\b|\bbytes?\b|\bframes?\b|\bchecksums?\b|\bpayloads?\b|\bdelimiters?\b"),
    "domain:intervals": ("domain", r"\bintervals?\b|\bwindows?\b|\bslots?\b|\bbookings?\b|\boverlap\w*|"
                                   r"\bcapacity\b|\bresources?\b"),
}
_COMPILED: Final = {cid: (cat, re.compile(rx, re.IGNORECASE)) for cid, (cat, rx) in CUE_LEXICON.items()}

# Phase 5 external stream (SQL ledger reporting + stateful API workflows). Generic behavioural axes (accounting basis,
# period calendar) and two surface domains; ids are "category:value" like the Phase 4B lexicon.
PHASE5_CUE_LEXICON: Final[Mapping[str, tuple[str, str]]] = {
    "basis:net": ("basis", r"\bnet\b|\bclosed[- ]books?\b|\baudited\b|\bstatutory\b"),
    "basis:gross": ("basis", r"\bgross\b|\bbooked\b|\bpipeline\b|\bforecast\w*"),
    "period:fiscal": ("period", r"\bfiscal\b|\bfinancial[- ]year\b"),
    "period:civil": ("period", r"\bcalendar[- ](?:year|quarter)s?\b|\bcivil year\b"),
    "domain:ledger": ("domain", r"\bsqlite\b|\bselect\b|\bquery\b|\btransactions?\b|\bregions?\b|"
                                r"\badjustments?\b"),
    "domain:api": ("domain", r"\bapi\b|\bendpoints?\b|\btokens?\b|\bcursors?\b|\bidempoten\w*|"
                             r"\btool[- ]calls?\b|\bbatch(?:es)?\b"),
}
CONSOLIDATION_FILE: Final = "blind-consolidation.json"
DEFAULT_CONSOLIDATION_MIN_CONFIDENCE: Final = 0.6

ROUTER_SCHEMA: Final[Mapping[str, Any]] = {
    "type": "object", "additionalProperties": False, "required": ["choice", "confidence", "rationale"],
    "properties": {"choice": {"type": "string"}, "confidence": {"type": "number", "minimum": 0, "maximum": 1},
                   "rationale": {"type": "string"}},
}
ROUTER_SYSTEM_PROMPT: Final = (
    "You are a stateless routing classifier with no tools, no files and no prior conversation. You decide which "
    "existing skill memory (if any) a new coding task belongs to, judging only by behavioural contract compatibility. "
    "Reply with the JSON object only.")


class BlindRouteError(RouteError):
    """A blind routing input was refused."""


# ============================================================================================== cue predicates
def extract_cues(text: str) -> dict[str, int]:
    """Cue id -> number of matches in ``text`` (only cues that matched)."""
    out: dict[str, int] = {}
    for cid, (_, rx) in _COMPILED.items():
        n = len(rx.findall(text))
        if n:
            out[cid] = n
    return out


def dominant_domains(cues: Mapping[str, int]) -> frozenset[str]:
    """The domain(s) with the most domain-cue matches (ties keep all); ``{"unknown"}`` when there is none."""
    dom = {cid.split(":", 1)[1]: n for cid, n in cues.items() if _COMPILED[cid][0] == "domain"}
    if not dom:
        return frozenset({"unknown"})
    top = max(dom.values())
    return frozenset(d for d, n in dom.items() if n == top)


def behavioural(cues: Mapping[str, int] | frozenset[str] | set[str]) -> frozenset[str]:
    return frozenset(c for c in cues if _COMPILED[c][0] != "domain")


def signature_line(domains: frozenset[str], cues: frozenset[str]) -> str:
    return (f"blind-signature v1; domain={'+'.join(sorted(domains))}; "
            f"cues={','.join(sorted(cues)) if cues else 'none'}")


def parse_signature_line(line: str) -> tuple[frozenset[str], frozenset[str]]:
    m = _SIG_RE.fullmatch(line)
    if m is None:
        raise BlindRouteError(f"not a blind signature line: {line[:120]!r}")
    cues = frozenset() if m.group(2) == "none" else frozenset(m.group(2).split(","))
    unknown = [c for c in cues if c not in CUE_LEXICON]
    if unknown:
        raise BlindRouteError(f"signature names unknown cue(s) {unknown}")
    return frozenset(m.group(1).split("+")), cues


@dataclass(frozen=True)
class ContractSignature:
    """What the router may know about one cartridge (all of it from verified cartridge bytes)."""
    cartridge_id: str
    key: SkillKey
    core_checksum: str
    domains: frozenset[str]
    creation_cues: frozenset[str]
    rule_cues: frozenset[str]
    rules: tuple[str, ...]

    @property
    def cues(self) -> frozenset[str]:
        return self.creation_cues | self.rule_cues

    def values_by_category(self) -> dict[str, set[str]]:
        out: dict[str, set[str]] = {}
        for c in behavioural(self.cues):
            out.setdefault(_COMPILED[c][0], set()).add(c)
        return out

    def as_json(self) -> dict[str, Any]:
        return {"cartridge_id": self.cartridge_id, "core_checksum": self.core_checksum,
                "domains": sorted(self.domains), "cues": sorted(self.cues), "rules": list(self.rules)}


@dataclass(frozen=True)
class RoutingDecision:
    predicted_cartridge: str                     # a cartridge id, or NEW_CARTRIDGE
    key: SkillKey | None
    method: str                                  # "structural" | "blind_llm" | "new"
    confidence: float
    reason: str
    task_cues: tuple[str, ...]
    task_domains: tuple[str, ...]
    candidates: tuple[str, ...] = ()
    contradicted: tuple[str, ...] = ()
    support: Mapping[str, int] = field(default_factory=dict)
    classifier: Mapping[str, Any] | None = None

    @property
    def is_new(self) -> bool:
        return self.predicted_cartridge == NEW_CARTRIDGE

    def as_json(self) -> dict[str, Any]:
        return {"predicted_cartridge": self.predicted_cartridge, "method": self.method,
                "confidence": round(self.confidence, 4), "reason": self.reason, "task_cues": list(self.task_cues),
                "task_domains": list(self.task_domains), "candidates": list(self.candidates),
                "contradicted": list(self.contradicted), "support": dict(self.support),
                "classifier": dict(self.classifier) if self.classifier else None}


# ============================================================================================== the classifier
def classifier_prompt(task_text: str, candidates: Sequence[ContractSignature]) -> str:
    body = {"new_task": task_text,
            "existing_skill_memories": [{"id": s.cartridge_id, "behavioural_cues": sorted(behavioural(s.cues)),
                                         "learned_rules": list(s.rules[:MAX_RULES_SHOWN])} for s in candidates]}
    options = [s.cartridge_id for s in candidates] + [NEW_CARTRIDGE]
    return ("Decide which existing skill memory the new task belongs to. Several memories can share surface vocabulary "
            "(the same words, function names and data fields) while following different behavioural contracts "
            "(rounding, duplicate handling, ordering, boundaries). Choose a memory only if the task's stated behaviour "
            "is compatible with that memory's cues and rules; if it is unclear or contradicts every memory, choose "
            f"{NEW_CARTRIDGE}. Wrongly merging two contracts corrupts the memory, so be conservative.\n\n"
            + json.dumps(body, indent=1, sort_keys=True, ensure_ascii=False)
            + f"\n\nReply with JSON {{\"choice\": one of {options}, \"confidence\": number in [0, 1], "
              "\"rationale\": short text}.")


def parse_classifier_reply(obj: object, options: Sequence[str]) -> tuple[str, float, str]:
    """Strict reply: ``(choice, confidence, rationale)``; raises ``BlindRouteError`` on any defect."""
    if not isinstance(obj, Mapping) or set(obj) != {"choice", "confidence", "rationale"}:
        raise BlindRouteError(f"classifier reply must have exactly choice/confidence/rationale, got {obj!r}"[:300])
    choice, conf, why = obj["choice"], obj["confidence"], obj["rationale"]
    if not isinstance(choice, str) or choice not in options:
        raise BlindRouteError(f"classifier chose {choice!r}, not one of {list(options)}")
    if type(conf) is bool or not isinstance(conf, (int, float)) or not 0.0 <= float(conf) <= 1.0:
        raise BlindRouteError(f"classifier confidence {conf!r} is not a number in [0, 1]")
    if not isinstance(why, str):
        raise BlindRouteError("classifier rationale is not text")
    return choice, float(conf), why.strip()[:600]


Classifier = Callable[[str], Mapping[str, Any]]


class ClaudeClassifier:
    """One stateless ``claude -p`` call per ambiguous route (tools disabled, empty cwd, strict JSON)."""

    def __init__(self, adapter: ClaudeCliAdapter | None = None, *, model: str = "sonnet", effort: str = "low",
                 timeout_s: float = 90.0, scratch_parent: str | None = None) -> None:
        self.adapter = adapter or ClaudeCliAdapter(model=model, effort=effort, timeout_s=timeout_s,
                                                   json_schema=ROUTER_SCHEMA, system_prompt=ROUTER_SYSTEM_PROMPT,
                                                   scratch_parent=scratch_parent)

    def __call__(self, prompt: str) -> Mapping[str, Any]:
        reply = self.adapter.ask(prompt, json_schema=ROUTER_SCHEMA)
        if reply.structured is None:
            raise MercuryError("classifier returned no structured output")
        return reply.structured


def consolidation_prompt(task_text: str, candidates: Sequence[ContractSignature], tasks_seen: Mapping[str, int]
                         ) -> str:
    """Phase 5 classifier prompt: prefer an existing compatible contract; NEW only on a direct contradiction."""
    body = {"new_task": task_text,
            "existing_skill_memories": [{"id": s.cartridge_id,
                                         "contract_cues_so_far": sorted(c for c in s.cues if not c.startswith("domain:")),
                                         "learned_rules": list(s.rules[:MAX_RULES_SHOWN]),
                                         "tasks_already_routed_here": int(tasks_seen.get(s.cartridge_id, 0))}
                                        for s in candidates]}
    options = [s.cartridge_id for s in candidates] + [NEW_CARTRIDGE]
    return ("Decide which existing skill memory the new task belongs to. Each memory holds the behavioural contract "
            "(the house conventions discovered so far) of ONE family of related tasks. Families grow: a new task "
            "usually EXTENDS an existing memory with a new query or operation shape while keeping its conventions. "
            "PREFER routing to an existing memory whenever the task's stated requirements are compatible with that "
            "memory's contract or extend it. Choose "
            f"{NEW_CARTRIDGE} ONLY if the task's explicit requirements directly contradict every existing memory's "
            "contract (for example it states a different accounting basis, period calendar, rounding, inclusion or "
            "ordering rule than the memory's cues and learned rules). Shared vocabulary alone is neither evidence for "
            "nor against a memory.\n\n"
            + json.dumps(body, indent=1, sort_keys=True, ensure_ascii=False)
            + f"\n\nReply with JSON {{\"choice\": one of {options}, \"confidence\": number in [0, 1], "
              "\"rationale\": short text}.")


# ================================================================================================ the router
class BlindContractRouter:
    def __init__(self, ws: SkillWorkspace, *, classifier: Classifier | None = None,
                 min_confidence: float | None = None, consolidation_mode: bool = False,
                 lexicon: Mapping[str, tuple[str, str]] | None = None) -> None:
        if min_confidence is None:
            min_confidence = DEFAULT_CONSOLIDATION_MIN_CONFIDENCE if consolidation_mode else DEFAULT_MIN_CONFIDENCE
        if not 0.0 < min_confidence <= 1.0:
            raise BlindRouteError("min_confidence must be in (0, 1]")
        self.ws, self.classifier, self.min_confidence = ws, classifier, min_confidence
        self.consolidation_mode = bool(consolidation_mode)
        if lexicon is not None and not consolidation_mode:
            raise BlindRouteError("a custom lexicon is only supported in consolidation mode")
        lex = CUE_LEXICON if lexicon is None else lexicon
        for cid, (cat, _) in lex.items():
            if ":" not in cid or cid.split(":", 1)[0] != cat:
                raise BlindRouteError(f"lexicon cue id {cid!r} must be '<category>:<value>' with category {cat!r}")
        self.lexicon = lex
        self._lex = {cid: (cat, re.compile(rx, re.IGNORECASE)) for cid, (cat, rx) in lex.items()}

    # ------------------------------------------------------------------------- Phase 5 consolidation helpers
    def cues_of(self, text: str) -> dict[str, int]:
        return {cid: n for cid, (_, rx) in self._lex.items() if (n := len(rx.findall(text)))}

    def _domains(self, cues: Mapping[str, int]) -> frozenset[str]:
        dom = {c.split(":", 1)[1]: n for c, n in cues.items() if c.startswith("domain:")}
        if not dom:
            return frozenset({"unknown"})
        top = max(dom.values())
        return frozenset(d for d, n in dom.items() if n == top)

    @staticmethod
    def _beh(cues: Mapping[str, int] | frozenset[str] | set[str]) -> frozenset[str]:
        return frozenset(c for c in cues if not c.startswith("domain:"))

    @property
    def sidecar_path(self) -> str:
        return os.path.join(self.ws.root, CONSOLIDATION_FILE)

    def _load_sidecar(self) -> dict[str, dict[str, Any]]:
        if not os.path.isfile(self.sidecar_path):
            return {}
        with open(self.sidecar_path, encoding="utf-8") as fh:
            obj = json.load(fh)
        if not isinstance(obj, dict):
            raise BlindRouteError(f"{CONSOLIDATION_FILE} is not a JSON object")
        return obj

    def _save_sidecar(self, data: Mapping[str, Any]) -> None:
        tmp = self.sidecar_path + ".tmp"
        with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(data, fh, indent=1, sort_keys=True)
            fh.write("\n")
        os.replace(tmp, self.sidecar_path)

    def note_routed(self, cartridge_id: str, task_text: str) -> None:
        """Extend a cartridge's behavioural signature with a task the caller routed onto it (consolidation mode)."""
        if not self.consolidation_mode:
            raise BlindRouteError("note_routed is only used in consolidation mode")
        data = self._load_sidecar()
        entry = data.setdefault(cartridge_id, {"cues": [], "tasks": 0})
        entry["cues"] = sorted(set(entry["cues"]) | self._beh(self.cues_of(task_text)))
        entry["tasks"] = int(entry["tasks"]) + 1
        self._save_sidecar(data)

    def _consolidated_signature(self, mounted: MountedSkill, side: Mapping[str, Any]) -> ContractSignature:
        header = parse_route_header(mounted.cartridge["core_invariants"])
        m = _SIG_RE.fullmatch(header["preconditions"])
        if m is None:
            raise BlindRouteError(f"not a blind signature line: {header['preconditions'][:120]!r}")
        creation = frozenset() if m.group(2) == "none" else frozenset(m.group(2).split(","))
        unknown = [c for c in creation if c not in self.lexicon]
        if unknown:
            raise BlindRouteError(f"signature names unknown cue(s) {unknown}")
        noted = frozenset(c for c in side.get(mounted.key.cartridge_id, {}).get("cues", []) if c in self.lexicon)
        rule_cues = self._beh(self.cues_of(" ".join(mounted.rules)))
        return ContractSignature(mounted.key.cartridge_id, mounted.key, mounted.cartridge["core_checksum"],
                                 frozenset(m.group(1).split("+")), creation | noted, rule_cues, mounted.rules)

    def _by_cat(self, cues: frozenset[str]) -> dict[str, set[str]]:
        out: dict[str, set[str]] = {}
        for c in self._beh(cues):
            out.setdefault(c.split(":", 1)[0], set()).add(c)
        return out

    def _route_consolidating(self, task_text: str, restrict_to: Sequence[SkillKey] | None = None) -> RoutingDecision:
        side = self._load_sidecar()
        sigs = []
        # Phase 6: ``restrict_to`` (Stage 2 of ``HierarchicalMetaRouter``) limits the candidates to one mounted branch;
        # ``None`` keeps the Phase 5 behaviour byte-for-byte.
        for key in (self.registered_keys() if restrict_to is None else tuple(restrict_to)):
            try:
                sigs.append(self._consolidated_signature(route_skill_cartridge(self.ws, key), side))
            except BlindRouteError:
                continue
        return self.decide_consolidating(task_text, sigs, side)

    def decide_consolidating(self, task_text: str, sigs: Sequence[ContractSignature], side: Mapping[str, Any],
                             order: Mapping[str, int] | None = None) -> RoutingDecision:
        """The consolidating decision over already-verified signatures (pure apart from the optional classifier).

        ``order`` ranks equal-support candidates (default: the registered-key order, i.e. sorted cartridge ids)."""
        cues = self.cues_of(task_text)
        t_beh, t_dom = self._beh(cues), self._domains(cues)
        t_by_cat = self._by_cat(t_beh)
        base: dict[str, Any] = dict(task_cues=tuple(sorted(cues)), task_domains=tuple(sorted(t_dom)))
        same = [s for s in sigs if s.domains & t_dom]
        if not same:
            return RoutingDecision(NEW_CARTRIDGE, None, "new", 1.0, "no registered cartridge shares the task's domain "
                                   f"{sorted(t_dom)}", **base)
        candidates, contradicted, support = [], [], {}
        for s in same:
            s_by_cat = self._by_cat(s.cues)
            if any(cat in s_by_cat and not (vals & s_by_cat[cat]) for cat, vals in t_by_cat.items()):
                contradicted.append(s.cartridge_id)
            else:
                candidates.append(s)
                support[s.cartridge_id] = len(t_beh & s.cues)
        base.update(contradicted=tuple(contradicted), support=support,
                    candidates=tuple(s.cartridge_id for s in candidates))
        if not candidates:
            return RoutingDecision(NEW_CARTRIDGE, None, "new", 1.0, "the task's explicit cues contradict every "
                                   "same-domain cartridge's contract: new cartridge", **base)
        if order is None:
            order = {k.cartridge_id: i for i, k in enumerate(self.registered_keys())}
        ranked = sorted(candidates, key=lambda s: (-support[s.cartridge_id], order.get(s.cartridge_id, 0)))
        top = support[ranked[0].cartridge_id]
        if top >= 1 and (len(ranked) == 1 or support[ranked[1].cartridge_id] < top):
            return RoutingDecision(ranked[0].cartridge_id, ranked[0].key, "structural", 1.0,
                                   f"unique structural match: {top} shared contract cue(s), no contradiction", **base)
        info: dict[str, Any] | None = None
        fallback_reason = "no blind classifier"
        if self.classifier is not None:
            options = [s.cartridge_id for s in ranked] + [NEW_CARTRIDGE]
            tasks_seen = {cid: int(v.get("tasks", 0)) for cid, v in side.items()}
            try:
                raw = self.classifier(consolidation_prompt(task_text, ranked, tasks_seen))
                choice, conf, why = parse_classifier_reply(raw, options)
            except (ClaudeRateLimited, ClaudeAuthError):
                raise
            except (MercuryError, BlindRouteError) as e:
                fallback_reason = f"blind classifier failed ({e})"[:300]
            else:
                info = {"choice": choice, "confidence": conf, "rationale": why}
                if conf >= self.min_confidence:
                    if choice == NEW_CARTRIDGE:
                        return RoutingDecision(NEW_CARTRIDGE, None, "new", conf, "blind classifier found a direct "
                                               f"contract contradiction: {why}"[:400], classifier=info, **base)
                    chosen = next(s for s in ranked if s.cartridge_id == choice)
                    return RoutingDecision(chosen.cartridge_id, chosen.key, "blind_llm", conf,
                                           f"blind classifier (consolidating): {why}"[:400], classifier=info, **base)
                fallback_reason = f"blind classifier confidence {conf:.2f} < {self.min_confidence}"
        if len(ranked) == 1:
            only = ranked[0]
            return RoutingDecision(only.cartridge_id, only.key, "consolidate_single", 0.5,
                                   f"{fallback_reason}; the only same-domain cartridge is compatible (no cue "
                                   "contradiction): consolidate", classifier=info, **base)
        return RoutingDecision(NEW_CARTRIDGE, None, "new", 0.0, f"{fallback_reason}; {len(ranked)} compatible "
                               "cartridges tie: isolate (fail closed)", classifier=info, **base)

    # ------------------------------------------------------------------------------------------ signatures
    def registered_keys(self) -> tuple[SkillKey, ...]:
        if not os.path.lexists(self.ws.index_path):
            return ()
        index, _ = mount_verified(self.ws.index_path, self.ws.ledger_path, lock_timeout=self.ws.lock_timeout)
        keys = []
        for p in index["pointers"]:
            rel = p["relation"]
            if not rel.startswith("skill:") or "/" not in rel:
                continue
            fam, wf = rel[len("skill:"):].split("/", 1)
            keys.append(SkillKey(fam, wf))
        return tuple(sorted(keys, key=lambda k: k.cartridge_id))

    @staticmethod
    def signature_of(mounted: MountedSkill) -> ContractSignature:
        header = parse_route_header(mounted.cartridge["core_invariants"])
        domains, creation = parse_signature_line(header["preconditions"])
        rule_cues = behavioural(extract_cues(" ".join(mounted.rules)))
        return ContractSignature(mounted.key.cartridge_id, mounted.key, mounted.cartridge["core_checksum"], domains,
                                 creation, rule_cues, mounted.rules)

    def signatures(self) -> tuple[ContractSignature, ...]:
        out = []
        for key in self.registered_keys():
            try:
                out.append(self.signature_of(route_skill_cartridge(self.ws, key)))
            except BlindRouteError:
                continue                         # a cartridge without a blind signature is never a route target
        return tuple(out)

    # ------------------------------------------------------------------------------------------ the decision
    def route(self, task_text: str) -> RoutingDecision:
        if not isinstance(task_text, str) or not task_text.strip():
            raise BlindRouteError("task text must be non-empty")
        if self.consolidation_mode:
            return self._route_consolidating(task_text)
        cues = extract_cues(task_text)
        t_beh = behavioural(cues)
        t_dom = dominant_domains(cues)
        t_by_cat: dict[str, set[str]] = {}
        for c in t_beh:
            t_by_cat.setdefault(_COMPILED[c][0], set()).add(c)
        sigs = self.signatures()
        base = dict(task_cues=tuple(sorted(cues)), task_domains=tuple(sorted(t_dom)))
        same = [s for s in sigs if s.domains & t_dom]
        if not same:
            return RoutingDecision(NEW_CARTRIDGE, None, "new", 1.0, "no registered cartridge shares the task's domain "
                                   f"{sorted(t_dom)}", **base)
        candidates, contradicted, support = [], [], {}
        for s in same:
            s_by_cat = s.values_by_category()
            clash = [cat for cat, vals in t_by_cat.items() if cat in s_by_cat and not (vals & s_by_cat[cat])]
            if clash:
                contradicted.append(s.cartridge_id)
            else:
                candidates.append(s)
                support[s.cartridge_id] = len(t_beh & s.cues)
        base.update(contradicted=tuple(contradicted), support=support,
                    candidates=tuple(s.cartridge_id for s in candidates))
        if not candidates:
            return RoutingDecision(NEW_CARTRIDGE, None, "new", 1.0, "every same-domain cartridge contradicts a "
                                   "behavioural cue of the task (fail closed: isolate)", **base)
        ranked = sorted(candidates, key=lambda s: (-support[s.cartridge_id], s.cartridge_id))
        top = support[ranked[0].cartridge_id]
        if top >= 1 and (len(ranked) == 1 or support[ranked[1].cartridge_id] < top):
            best = ranked[0]
            return RoutingDecision(best.cartridge_id, best.key, "structural", 1.0,
                                   f"unique structural match: {top} shared behavioural cue(s), no contradiction",
                                   **base)
        if self.classifier is None:
            return RoutingDecision(NEW_CARTRIDGE, None, "new", 0.0, "ambiguous and no blind classifier: isolate",
                                   **base)
        options = [s.cartridge_id for s in ranked] + [NEW_CARTRIDGE]
        prompt = classifier_prompt(task_text, ranked)
        try:
            raw = self.classifier(prompt)
            choice, conf, why = parse_classifier_reply(raw, options)
        except (ClaudeRateLimited, ClaudeAuthError):
            raise
        except (MercuryError, BlindRouteError) as e:
            return RoutingDecision(NEW_CARTRIDGE, None, "new", 0.0, f"blind classifier failed, isolate: {e}"[:400],
                                   **base)
        info = {"choice": choice, "confidence": conf, "rationale": why}
        if choice == NEW_CARTRIDGE:
            return RoutingDecision(NEW_CARTRIDGE, None, "new", conf, f"blind classifier chose a new cartridge: {why}"
                                   [:400], classifier=info, **base)
        if conf < self.min_confidence:
            return RoutingDecision(NEW_CARTRIDGE, None, "new", conf, f"blind classifier confidence {conf:.2f} < "
                                   f"{self.min_confidence} for {choice}: isolate instead of overwriting", classifier=info,
                                   **base)
        chosen = next(s for s in ranked if s.cartridge_id == choice)
        return RoutingDecision(chosen.cartridge_id, chosen.key, "blind_llm", conf, f"blind classifier: {why}"[:400],
                               classifier=info, **base)

    # ------------------------------------------------------------------------------------------ creation
    def next_key(self) -> SkillKey:
        if self.consolidation_mode:
            fams = {k.contract_family for k in self.registered_keys()}
            n = 1
            while f"k{n:02d}" in fams:
                n += 1
            return SkillKey(f"k{n:02d}", "main")
        taken = {k.workflow_id for k in self.registered_keys() if k.contract_family == AUTO_FAMILY}
        n = 1
        while f"c{n:02d}" in taken:
            n += 1
        return SkillKey(AUTO_FAMILY, f"c{n:02d}")

    def create_cartridge(self, task_text: str) -> tuple[SkillKey, str]:
        """Bind a brand-new opaque cartridge whose signature is the task's own cue predicates."""
        if self.consolidation_mode:
            cues = self.cues_of(task_text)
            preconditions = signature_line(self._domains(cues), self._beh(cues))
            key = self.next_key()
            ensure_skill(self.ws, key, preconditions)
            self.note_routed(key.cartridge_id, task_text)
            return key, preconditions
        cues = extract_cues(task_text)
        preconditions = signature_line(dominant_domains(cues), behavioural(cues))
        key = self.next_key()
        ensure_skill(self.ws, key, preconditions)
        return key, preconditions


# ================================================================================ Phase 6: hierarchical router
@dataclass(frozen=True)
class RoutingSnapshot:
    """One verified read of the whole hierarchy (every Meta-Cartridge lock-verified, every skill index-bound), bound to
    the exact bytes of both index cartridges AND of the consolidation sidecar (whose noted cues are part of every
    signature). ``HierarchicalMetaRouter.route(..., snapshot=)`` refuses a snapshot when any of the three changed (a
    promotion re-binds an index; ``note_routed`` rewrites the sidecar). A cartridge file edited outside Pluto with no
    index change is caught by the next full verification (``snapshot()`` / a route without a snapshot)."""
    skill_index_sha256: str
    meta_index_sha256: str
    metas: Mapping[str, Any]                     # meta cartridge id -> sol.meta_cartridge.MetaView
    views: Mapping[str, Any]                     # skill cartridge id -> sol.meta_cartridge.SkillView
    signatures: Mapping[str, ContractSignature]  # skill cartridge id -> consolidated contract signature
    sidecar_sha256: str = ""                     # "" when no consolidation sidecar exists


@dataclass(frozen=True)
class HierarchicalDecision:
    """Stage 1 (Meta-Cartridge cluster) + Stage 2 (skill) routing, with the mount priced against Ma headroom."""
    decision: RoutingDecision
    selected_metas: tuple[str, ...]
    meta_scores: Mapping[str, int]
    ambiguous: bool
    mount: Any                                   # sol.meta_cartridge.MountPlan
    stage1_path: tuple[tuple[str, ...], ...] = ()
    stage1_dropped_ties: tuple[str, ...] = ()    # clusters tied with the selected two but cut by the top-2 rule

    @property
    def predicted_cartridge(self) -> str:
        return self.decision.predicted_cartridge

    def as_json(self) -> dict[str, Any]:
        return {"decision": self.decision.as_json(), "selected_metas": list(self.selected_metas),
                "meta_scores": dict(self.meta_scores), "ambiguous": self.ambiguous, "mount": self.mount.as_json(),
                "stage1_path": [list(p) for p in self.stage1_path],
                "stage1_dropped_ties": list(self.stage1_dropped_ties)}


class HierarchicalMetaRouter:
    """Opt-in two-stage blind router over verified Meta-Cartridges (Sol Phase 6).

    It sees only the raw task text (ZERO oracle tags) and verified cartridge bytes.

    * **Stage 1 (meta level).** Each top-level Meta-Cartridge (one no other Meta-Cartridge lists as a child) is scored
      by the task's cue matches that fall inside its compact structural summary (``meta:cues``). The top-1 cluster is
      selected, or the top-2 when the runner-up is within ``ambiguity_margin`` of the best (a tie by default). A chosen
      cluster that itself holds Meta-Cartridges is descended the same way, level by level (depth-capped). No cue match
      at all -> ``NEW_CARTRIDGE`` (fail closed).
    * **Mount.** The selected clusters' Skill Cartridges are ranked by cue support and priced with
      ``sol.meta_cartridge.plan_mount`` (task + Stage-1 meta index + branch) against the Ma >= 30% headroom guard;
      with ``auto_prune`` the lowest-ranked skills are dropped until it fits, otherwise (or when even one skill does
      not fit) the route is refused: ``predicted_cartridge == MA_REFUSED`` (``is_new`` is False and ``key`` is None,
      so a caller following the ``is_new -> create_cartridge`` protocol never creates a cartridge on a budget refusal).
      When more than two clusters tie at the top, the two first by id are kept and the cut ones are recorded in
      ``stage1_dropped_ties``.
    * **Stage 2 (skill level).** The consolidating ``BlindContractRouter`` logic runs restricted to the mounted branch
      (contradiction exclusion, unique structural match, optional blind classifier, fail-closed isolation).
    """

    def __init__(self, ws: SkillWorkspace, *, lexicon: Mapping[str, tuple[str, str]] | None = None,
                 classifier: Classifier | None = None, min_confidence: float | None = None,
                 ambiguity_margin: int = 0, window_tokens: int | None = None, output_tokens: int | None = None,
                 auto_prune: bool = True, max_depth: int | None = None) -> None:
        from sol import meta_cartridge as mc
        if type(ambiguity_margin) is not int or ambiguity_margin < 0:
            raise BlindRouteError("ambiguity_margin must be a non-negative int")
        self.ws, self.mc = ws, mc
        self.skill_router = BlindContractRouter(ws, classifier=classifier, min_confidence=min_confidence,
                                                consolidation_mode=True, lexicon=lexicon)
        self.ambiguity_margin = ambiguity_margin
        self.window_tokens = mc.DEFAULT_ROUTING_WINDOW_TOKENS if window_tokens is None else window_tokens
        self.output_tokens = mc.DEFAULT_ROUTING_OUTPUT_TOKENS if output_tokens is None else output_tokens
        self.auto_prune = bool(auto_prune)
        self.max_depth = mc.DEFAULT_MAX_DEPTH if max_depth is None else max_depth

    def metas(self) -> dict[str, Any]:
        """Every registered Meta-Cartridge, loaded (and so Present-State-Lock verified)."""
        return {m.key.cartridge_id: m for m in (self.mc.load_meta(self.ws, k, max_depth=self.max_depth)
                                                for k in self.mc.registered_metas(self.ws))}

    def _index_hashes(self) -> tuple[str, str, str]:
        from schemas.primitives import read_regular_bytes, sha256_hex
        out = []
        for path in (self.ws.index_path, self.ws.path_for(self.mc.META_INDEX_ID), self.skill_router.sidecar_path):
            out.append(sha256_hex(read_regular_bytes(path, max_bytes=1 << 22)) if os.path.lexists(path) else "")
        return out[0], out[1], out[2]

    def snapshot(self) -> RoutingSnapshot:
        """Verify the hierarchy once (Present-State Lock on every meta, verify_live on every skill)."""
        before = self._index_hashes()
        metas = self.metas()
        side = self.skill_router._load_sidecar()
        views, sigs = {}, {}
        index = self.mc.skill_index(self.ws)
        for cid in sorted({c for m in metas.values() for c in m.skill_children()}):
            view, mounted = self.mc.skill_view(self.ws, cid, index)
            views[cid] = view
            sigs[cid] = self.skill_router._consolidated_signature(mounted, side)
        if self._index_hashes() != before:
            raise BlindRouteError("an index or the sidecar changed while the routing snapshot was being verified; retry")
        return RoutingSnapshot(before[0], before[1], metas, views, sigs, before[2])

    def _select(self, cues: Mapping[str, int], level: Sequence[Any]
                ) -> tuple[list[Any], dict[str, int], bool, list[str]]:
        scores = {m.key.cartridge_id: sum(n for c, n in cues.items() if c in m.cues) for m in level}
        ranked = sorted(level, key=lambda m: (-scores[m.key.cartridge_id], m.key.cartridge_id))
        if not ranked or scores[ranked[0].key.cartridge_id] <= 0:
            return [], scores, False, []
        top = scores[ranked[0].key.cartridge_id]
        ambiguous = len(ranked) > 1 and scores[ranked[1].key.cartridge_id] >= top - self.ambiguity_margin
        if not ambiguous:
            return ranked[:1], scores, False, []
        floor = top - self.ambiguity_margin
        dropped = [m.key.cartridge_id for m in ranked[2:] if scores[m.key.cartridge_id] >= floor]
        return ranked[:2], scores, True, dropped

    def route(self, task_text: str, *, snapshot: RoutingSnapshot | None = None) -> HierarchicalDecision:
        if not isinstance(task_text, str) or not task_text.strip():
            raise BlindRouteError("task text must be non-empty")
        r = self.skill_router
        cues = r.cues_of(task_text)
        if snapshot is not None and self._index_hashes() != (snapshot.skill_index_sha256, snapshot.meta_index_sha256,
                                                             snapshot.sidecar_sha256):
            raise BlindRouteError("stale routing snapshot: a skill or meta index or the consolidation sidecar changed "
                                  "since it was verified")
        metas = dict(snapshot.metas) if snapshot is not None else self.metas()
        child_ids = {c.cartridge_id for m in metas.values() for c in m.children}
        level = [m for cid, m in sorted(metas.items()) if cid not in child_ids]
        index_text = self.mc.meta_index_text(level)
        all_scores: dict[str, int] = {}
        path: list[tuple[str, ...]] = []
        chosen_leaves: list[Any] = []
        ambiguous_any = False
        dropped_ties: list[str] = []
        for _ in range(self.max_depth):
            picked, scores, ambiguous, dropped = self._select(cues, level)
            all_scores.update(scores)
            ambiguous_any = ambiguous_any or ambiguous
            dropped_ties.extend(dropped)
            path.append(tuple(m.key.cartridge_id for m in picked))
            if not picked:
                break
            chosen_leaves.extend(m for m in picked if m.skill_children())
            deeper = [metas[c] for m in picked for c in m.meta_children() if c in metas]
            if not deeper:
                break
            index_text += "\n" + self.mc.meta_index_text(deeper)
            level = deeper
        base: dict[str, Any] = dict(task_cues=tuple(sorted(cues)), task_domains=tuple(sorted(r._domains(cues))))
        selected = tuple(m.key.cartridge_id for m in chosen_leaves)
        if not chosen_leaves:
            empty = self.mc.plan_mount(task_text, (), meta_index=index_text, window_tokens=self.window_tokens,
                                       output_tokens=self.output_tokens)
            return HierarchicalDecision(RoutingDecision(NEW_CARTRIDGE, None, "new", 1.0, "stage 1: no Meta-Cartridge "
                                                        "shares a cue with the task", **base),
                                        (), all_scores, ambiguous_any, empty, tuple(path), tuple(dropped_ties))
        views = []
        seen: set[str] = set()
        index = self.mc.skill_index(self.ws) if snapshot is None else None
        for m in chosen_leaves:
            for cid in m.skill_children():
                if cid not in seen:
                    seen.add(cid)
                    views.append(snapshot.views[cid] if snapshot is not None else
                                 self.mc.skill_view(self.ws, cid, index)[0])
        t_beh = r._beh(cues)
        views.sort(key=lambda v: (-len(t_beh & v.cues), v.cartridge_id))
        plan = self.mc.plan_mount(task_text, views, meta_index=index_text, window_tokens=self.window_tokens,
                                  output_tokens=self.output_tokens, auto_prune=self.auto_prune)
        if not plan.ok:
            return HierarchicalDecision(RoutingDecision(MA_REFUSED, None, "ma_refused", 0.0, "mount refused by the "
                                                        "Ma headroom guard: " + "; ".join(plan.failures)[:300], **base),
                                        selected, all_scores, ambiguous_any, plan, tuple(path), tuple(dropped_ties))
        mounted = set(plan.mounted_skills)
        keys = [v.key for v in views if v.cartridge_id in mounted]
        if snapshot is not None:
            decision = r.decide_consolidating(task_text, [snapshot.signatures[k.cartridge_id] for k in keys],
                                              r._load_sidecar(), order={k.cartridge_id: i for i, k in
                                                                        enumerate(sorted(keys, key=lambda k:
                                                                                         k.cartridge_id))})
        else:
            decision = r._route_consolidating(task_text, restrict_to=keys)
        return HierarchicalDecision(decision, selected, all_scores, ambiguous_any, plan, tuple(path),
                                    tuple(dropped_ties))
