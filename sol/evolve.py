"""Sol evolve: localized Skill Cartridges, the structural router and the Kintsugi anti-regression loop (Phase 4).

why= learn locally, prove no regression, promote.

**Skill Cartridges** are ordinary Saturn cartridges (``schemas.saturn_cartridge``) created and replaced only through
Pluto (``create_live`` / ``archive_and_replace`` with a compare-and-swap) on the workspace's Neptune ledger. One
cartridge per explicit ``SkillKey(contract_family, workflow_id)``: its ``core_invariants`` start with three routing
lines (``route:contract_family=``, ``route:workflow_id=``, ``route:preconditions=``) followed by distilled, falsifiable
procedural rules (``rule: ...``). There is no global prompt blob: a rule lives in exactly one cartridge.

**Structural router** (``route_skill_cartridge``): a single index cartridge (``sol.skill-index``) holds one pointer per
skill, ``relation == "skill:<family>/<workflow>"``, whose ``sha256`` is the skill's ``core_checksum``.
``sol.planet.resolve_pointer_graph`` verifies the whole net (``verify_live`` on every node, pointer == verified core
checksum, id match, no cycle); the router then requires exactly one pointer with the exact relation, the exact
target id, a re-mount on the same file bytes and routing lines that name the same key. Anything else raises
``RouteError``: routing is never by surface similarity, so two contracts with overlapping vocabulary cannot collide.
Only that cartridge's rules and its last ``MAX_SCARS_MOUNTED`` Kintsugi scars are mounted (``MountedSkill.memory``).

**Closed loop** (``train_step`` / ``evolve_from_failure``): the caller supplies three callables (so the loop never runs
model output itself): ``trial(task, memory) -> Attempt`` (Mars: a blind worker + an executable verifier, Ma guard
included), ``distill(task, rules, failed_attempt, refused) -> [rule, ...]`` (bounded: sees only the task's own contract, the
current rules, the failing verifier output and, for a later candidate, the candidates already refused for this
failure) and ``referee(ReviewContext) -> VoiceVerdict`` (Chorus Voice B).

1. PASS with the mounted memory: a ``task_outcome`` is recorded (Bob ``observe``); the cartridge is untouched.
2. HONEST_NULL: the failure is recorded (``honest_null`` kind ``task_failed``); the distiller proposes 1-3 minimal
   rules (one per convention category at most) for THIS cartridge only.
3. Mars re-verifies the candidate on the failed task, then on every registered sentinel of the same cartridge
   (sentinels are derived from verified ``task_outcome`` PASS rows; a sentinel mounted from another cartridge sees
   byte-identical memory and is reported as structurally isolated, not re-run).
4. Promotion only if the target flips FAIL -> PASS, sentinel regressions == 0 and the Chorus approves: ``evolve_core``
   plus one Kintsugi scar, ``archive_and_replace`` with ``expected_prior_sha256`` of the mounted bytes, then the index
   pointer is re-bound. Otherwise ``HONEST_NULL``: the live cartridge keeps its core, gains one permanent
   ``kintsugi_regression`` scar, and every refusal (``sentinel_regression`` / ``chorus_dissent`` /
   ``candidate_failed_target``) is on the ledger.

Earned Mana (``sol.mana``) sets the number of candidates per failure; a tier drop is recorded as ``mana_demotion``.

Phase 5 addition (opt-in): ``require_voice_c=True`` runs the 3-voice Chorus (``sol.council``): Voice C must
execute and approve, and a dissent row tags every dissenting voice with its ``voice_id`` and ``model``.

Phase 4B additions (opt-in keyword arguments; the defaults keep Phase 4 behaviour byte-for-byte):
``leakage_guard`` runs the deterministic Mars anti-leakage check (``sol.council.check_invariant_leakage``) on every
candidate before any trial or Referee call (refusal: ``mars_leakage_refused``, fed back to the distiller, text redacted
from the scar); ``mount_scars=False`` mounts only gated rules into worker memory (scars stay on the cartridge).

Phase 6 additions (opt-in keyword arguments; the defaults keep Phase 4 / 4B / 5 behaviour byte-for-byte):

* ``voice_c_mode="blind_advisory"`` + ``task_spec``: Voice C is called on ``council.advisory_context_from(context,
  task_spec(task))`` (task specification, existing invariants, candidate rules; never a failing case) and cannot veto.
  ``require_voice_c`` must stay ``False`` in this mode.
* ``friction_brake_mode=True``: friction signals are first-class and recorded on Neptune (``sol.mana.FRICTION_KINDS``):
  a blind-advisory ``chorus_friction_warning``, a ``mars_near_miss`` (a candidate fails its target by exactly one
  hidden check), a ``distiller_retry`` (two or more unusable distiller outputs for one failure) and whatever
  ``friction_poll()`` reports from the caller's adapters (``adapter_clamp_warning``, adapter-level retries). Mana is
  then read with ``friction_brake_mode`` and a newly engaged brake is audited (``friction_brake_engaged``).
* ``count_verified_generalizations=True`` + ``heldout_verify``: after a promotion with zero friction, the healed memory
  is re-run once on the task's unseen held-out verification; the healed outcome row records
  ``verified_generalization`` and ``friction_warnings`` so ``sol.mana`` can count it toward the earned streak. Held-out
  results are a pass/fail bit for Mana only: they never enter a distiller, Referee or Voice C prompt.
"""
from __future__ import annotations

import copy
import os
import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, Final, Protocol

from bob.telemetry import observe
from neptune.ledger import DEFAULT_LOCK_TIMEOUT_S, LedgerRow, open_ledger, verify_chain
from pluto.archive import archive_and_replace, create_live
from schemas.primitives import IntegrityError, require_text, utc_now
from schemas.saturn_cartridge import (
    Cartridge, CommentaryEntry, Isnad, Pointer, create_cartridge, evolve_core, parse_cartridge_bytes,
    serialize_cartridge, validate_cartridge,
)
from sol.council import LeakageVerdict, ReviewContext, VoiceVerdict, advisory_context_from, run_chorus_review
from sol.mana import (
    Mana, capabilities, evaluate_mana, record_demotion, record_friction_brake, record_friction_event,
)
from sol.planet import IndraError, cartridge_file_name, mount_verified, resolve_pointer_graph

__all__ = [
    "SKILL_DOMAIN", "INDEX_ID", "MAX_RULES", "MAX_RULE_CHARS", "MAX_NEW_RULES", "MAX_SCARS_MOUNTED",
    "EvolveError", "RouteError", "SkillKey", "TaskLike", "Attempt", "MountedSkill", "SkillWorkspace", "StepResult",
    "route_header", "parse_route_header", "validate_rules", "route_skill_cartridge", "ensure_skill",
    "registered_sentinels", "record_outcome", "evolve_from_failure", "train_step", "LeakageGuard", "LEAKAGE_SCAR",
    "Phase6Options",
]

SKILL_DOMAIN: Final = "sol.skill"
INDEX_ID: Final = "sol.skill-index"
MAX_RULES: Final = 12
MAX_RULE_CHARS: Final = 400
MAX_NEW_RULES: Final = 3
MAX_SCARS_MOUNTED: Final = 2
MAX_SCAR_CHARS: Final = 360
_KEY_RE: Final = re.compile(r"[a-z][a-z0-9_]{0,47}", re.ASCII)
_ROUTE_KEYS: Final = ("contract_family", "workflow_id", "preconditions")
STAGE: Final = "sol.evolve"


class EvolveError(IntegrityError):
    """An evolution input or step was refused."""


class RouteError(EvolveError):
    """The structural router could not resolve exactly one verified Skill Cartridge (fail-closed)."""


# ================================================================================================ the key
@dataclass(frozen=True)
class SkillKey:
    contract_family: str
    workflow_id: str

    def __post_init__(self) -> None:
        for name in ("contract_family", "workflow_id"):
            value = getattr(self, name)
            if not isinstance(value, str) or _KEY_RE.fullmatch(value) is None:
                raise EvolveError(f"{name} must match [a-z][a-z0-9_]{{0,47}}, got {value!r}")

    @property
    def cartridge_id(self) -> str:
        return f"skill.{self.contract_family}.{self.workflow_id}"

    @property
    def relation(self) -> str:
        return f"skill:{self.contract_family}/{self.workflow_id}"

    def label(self) -> str:
        return f"{self.contract_family}/{self.workflow_id}"


class TaskLike(Protocol):
    task_id: str
    contract_family: str
    workflow_id: str


def task_key(task: TaskLike) -> SkillKey:
    return SkillKey(task.contract_family, task.workflow_id)


@dataclass(frozen=True)
class Attempt:
    """One Mars trial: a blind worker reply judged by an executable verifier."""
    passed: bool
    checks_passed: int
    checks_total: int
    failures: tuple[Mapping[str, Any], ...] = ()
    solution: str = ""
    tokens: int = 0
    stage: str = "verifier"                      # "verifier", "ma_guard", "worker", "protocol"
    detail: str = ""
    cached: bool = False

    @property
    def clarity(self) -> float:
        return 0.0 if self.checks_total == 0 else self.checks_passed / self.checks_total

    def summary(self) -> str:
        return f"{self.checks_passed}/{self.checks_total} hidden checks passed ({self.stage})"


Trial = Callable[[TaskLike, tuple[str, ...]], Attempt]
Distill = Callable[[TaskLike, tuple[str, ...], Attempt, tuple[str, ...]], Sequence[str]]
Referee = Callable[[ReviewContext], VoiceVerdict]
# Phase 4B: ``guard(task, candidate_rules, failed_attempt) -> [LeakageVerdict, ...]`` (deterministic Mars check that
# runs before any trial or Referee call; ``None`` keeps the exact Phase 4 behaviour).
LeakageGuard = Callable[[TaskLike, tuple[str, ...], Attempt], Sequence[LeakageVerdict]]
LEAKAGE_SCAR: Final = "[redacted: rule text refused by the Mars leakage check]"


# ======================================================================================== routing lines
def route_header(key: SkillKey, preconditions: str) -> list[str]:
    try:
        pre = require_text(preconditions, "preconditions")
    except IntegrityError as e:
        raise EvolveError(str(e)) from e
    if "\n" in pre:
        raise EvolveError("preconditions must be one line")
    return [f"route:contract_family={key.contract_family}", f"route:workflow_id={key.workflow_id}",
            f"route:preconditions={pre}"]


def parse_route_header(invariants: Sequence[str]) -> dict[str, str]:
    """The three routing lines, which must be the first three invariants, exactly once each."""
    if len(invariants) < 3:
        raise RouteError("skill cartridge has no complete routing header")
    out: dict[str, str] = {}
    for i, name in enumerate(_ROUTE_KEYS):
        prefix = f"route:{name}="
        if not invariants[i].startswith(prefix):
            raise RouteError(f"core_invariants[{i}] must start with {prefix!r}")
        out[name] = invariants[i][len(prefix):]
    if any(inv.startswith("route:") for inv in invariants[3:]):
        raise RouteError("a routing line appears after the header (ambiguous routing metadata)")
    return out


def validate_rules(rules: object, existing: Sequence[str] = ()) -> list[str]:
    """1..MAX_NEW_RULES (3) new one-line rules, each <= MAX_RULE_CHARS, no duplicate of an existing rule."""
    if isinstance(rules, str) or not isinstance(rules, (list, tuple)):
        raise EvolveError("distilled rules must be a list of strings")
    out: list[str] = []
    seen = {r.strip().casefold() for r in existing}
    for i, rule in enumerate(rules):
        if not isinstance(rule, str):
            raise EvolveError(f"rule {i} is not text")
        text = " ".join(rule.split())
        if not text:
            continue
        if len(text) > MAX_RULE_CHARS:
            raise EvolveError(f"rule {i} has {len(text)} chars, above the {MAX_RULE_CHARS} cap (bloat)")
        if text.casefold() in seen or text.lower().startswith("route:"):
            continue
        seen.add(text.casefold())
        out.append(text)
    if not out:
        raise EvolveError("the distiller proposed no new rule")
    if len(out) > MAX_NEW_RULES:
        raise EvolveError(f"{len(out)} new rules proposed, above the {MAX_NEW_RULES} cap (not minimal)")
    if len(existing) + len(out) > MAX_RULES:
        raise EvolveError(f"the cartridge would hold {len(existing) + len(out)} rules, above the {MAX_RULES} cap")
    return out


# ============================================================================================= workspace
@dataclass(frozen=True)
class SkillWorkspace:
    root: str
    git_commit: str = "0" * 40
    origin_model: str = "claude-cli:sonnet"
    run_id: str = "sol-phase4"
    lock_timeout: float = DEFAULT_LOCK_TIMEOUT_S

    @property
    def cartridges_dir(self) -> str:
        return os.path.join(self.root, "cartridges")

    @property
    def ledger_path(self) -> str:
        return os.path.join(self.root, "neptune", "ledger.jsonl")

    @property
    def vault_dir(self) -> str:
        return os.path.join(self.root, "pluto", "vault")

    def path_for(self, cartridge_id: str) -> str:
        return os.path.join(self.cartridges_dir, cartridge_file_name(cartridge_id))

    @property
    def index_path(self) -> str:
        return self.path_for(INDEX_ID)

    def isnad(self, verified_by: str) -> Isnad:
        return {"origin_model": self.origin_model, "git_commit": self.git_commit, "timestamp_utc": utc_now(),
                "test_run_id": self.run_id, "verified_by": verified_by}

    def long_count(self, floor: int = 0) -> int:
        return max(floor, verify_chain(self.ledger_path, lock_timeout=self.lock_timeout).long_count)

    def init(self) -> None:
        """Create the directories and the empty skill index (idempotent: an existing index is left alone)."""
        for d in (self.cartridges_dir, os.path.dirname(self.ledger_path), self.vault_dir):
            os.makedirs(d, exist_ok=True)
        if os.path.lexists(self.index_path):
            mount_verified(self.index_path, self.ledger_path, lock_timeout=self.lock_timeout)
            return
        index = create_cartridge(
            ren={"cartridge_id": INDEX_ID, "domain": SKILL_DOMAIN, "schema_version": "1.0", "long_count": 0},
            isnad=self.isnad("sol.evolve.init"),
            core_invariants=["route:index=sol.skill-index",
                             "a skill is mounted only by its exact (contract_family, workflow_id) pointer relation"],
            state_vector={"flags_8bit": 0, "unknown_slots": []})
        create_live(self.index_path, serialize_cartridge(index), self.ledger_path, self.long_count(),
                    {"stage": "sol.evolve.init", "cartridge_id": INDEX_ID}, validate_new=parse_cartridge_bytes,
                    lock_timeout=self.lock_timeout)

    def append_event(self, kind: str, payload: Mapping[str, Any]) -> LedgerRow:
        with open_ledger(self.ledger_path, lock_timeout=self.lock_timeout) as writer:
            return writer.append("honest_null", {"stage": STAGE, "kind": kind, "status": "HONEST_NULL", **payload},
                                 long_count=writer.head.long_count)


# =============================================================================================== router
@dataclass(frozen=True)
class MountedSkill:
    key: SkillKey
    cartridge: Cartridge
    file_sha256: str
    path: str
    index_sha256: str

    @property
    def rules(self) -> tuple[str, ...]:
        return tuple(inv[len("rule:"):].strip() for inv in self.cartridge["core_invariants"] if inv.startswith("rule:"))

    @property
    def scars(self) -> tuple[str, ...]:
        notes = [e["note"] for e in self.cartridge["commentary_log"] if e["type"] == "kintsugi_regression"]
        return tuple(n[:MAX_SCAR_CHARS] for n in notes[-MAX_SCARS_MOUNTED:])

    def memory(self, rules: Sequence[str] | None = None, *, scars: bool = True) -> tuple[str, ...]:
        """The only memory a worker sees for this key: the cartridge's rules and (Phase 4 default) its bounded scars.

        ``scars=False`` (Phase 4B) mounts only gated rules: a scar quotes refused candidate rules, so mounting it is an
        ungated channel by which a misrouted task's refused rules could reach a cartridge's future prompts."""
        use = self.rules if rules is None else tuple(rules)
        return tuple([f"RULE: {r}" for r in use] + ([f"SCAR: {s}" for s in self.scars] if scars else []))


def _rebind_index(ws: SkillWorkspace, key: SkillKey, core_checksum: str) -> None:
    index, sha = mount_verified(ws.index_path, ws.ledger_path, lock_timeout=ws.lock_timeout)
    pointers: list[Pointer] = [dict(p) for p in index["pointers"] if p["relation"] != key.relation]  # type: ignore[misc]
    pointers.append({"target_cartridge": key.cartridge_id, "sha256": core_checksum, "relation": key.relation})
    pointers.sort(key=lambda p: p["relation"])
    updated = copy.deepcopy(index)
    updated["pointers"] = pointers
    updated["ren"]["long_count"] = index["ren"]["long_count"] + 1
    updated["commentary_log"].append({"long_count": updated["ren"]["long_count"], "type": "audit",
                                      "note": f"index: {key.relation} -> {key.cartridge_id} core {core_checksum}"})
    validate_cartridge(updated)
    archive_and_replace(ws.index_path, serialize_cartridge(updated), ws.ledger_path, ws.long_count(),
                        {"stage": "sol.evolve.index", "relation": key.relation, "core_checksum": core_checksum},
                        archive_dir=ws.vault_dir, transition_event="cartridge_evolved",
                        validate_new=parse_cartridge_bytes, lock_timeout=ws.lock_timeout, expected_prior_sha256=sha)


def ensure_skill(ws: SkillWorkspace, key: SkillKey, preconditions: str) -> None:
    """Create the seed Skill Cartridge for ``key`` (routing header only) and bind it in the index, if absent."""
    path = ws.path_for(key.cartridge_id)
    if os.path.lexists(path):
        return
    seed = create_cartridge(
        ren={"cartridge_id": key.cartridge_id, "domain": SKILL_DOMAIN, "schema_version": "1.0", "long_count": 0},
        isnad=ws.isnad("sol.evolve.seed"), core_invariants=route_header(key, preconditions),
        state_vector={"flags_8bit": 0, "unknown_slots": ["rules: none distilled yet"]})
    create_live(path, serialize_cartridge(seed), ws.ledger_path, ws.long_count(),
                {"stage": "sol.evolve.seed", "cartridge_id": key.cartridge_id, "relation": key.relation},
                validate_new=parse_cartridge_bytes, lock_timeout=ws.lock_timeout)
    _rebind_index(ws, key, seed["core_checksum"])


def route_skill_cartridge(ws: SkillWorkspace, key: SkillKey) -> MountedSkill:
    """Resolve exactly one verified Skill Cartridge for ``key`` through core_checksum-bound Indra pointers."""
    try:
        net = resolve_pointer_graph(ws.index_path, ledger_path=ws.ledger_path, cartridges_dir=ws.cartridges_dir,
                                    max_depth=1, lock_timeout=ws.lock_timeout)
    except (IndraError, IntegrityError, OSError) as e:
        raise RouteError(f"skill index failed verification: {type(e).__name__}: {e}") from e
    if net.primary.cartridge_id != INDEX_ID:
        raise RouteError(f"the index cartridge claims id {net.primary.cartridge_id!r}")
    links = [link for link in net.links if link.source == INDEX_ID and link.relation == key.relation]
    if len(links) != 1:
        raise RouteError(f"{len(links)} index pointers carry relation {key.relation!r} (need exactly one)")
    link = links[0]
    if link.target != key.cartridge_id:
        raise RouteError(f"relation {key.relation!r} points at {link.target!r}, not {key.cartridge_id!r} (collision)")
    try:
        cart, sha = mount_verified(ws.path_for(key.cartridge_id), ws.ledger_path, lock_timeout=ws.lock_timeout)
    except IndraError as e:
        raise RouteError(str(e)) from e
    if sha != link.live_sha256 or cart["core_checksum"] != link.pointer_sha256:
        raise RouteError(f"{key.cartridge_id} changed between the index walk and the mount")
    header = parse_route_header(cart["core_invariants"])
    if header["contract_family"] != key.contract_family or header["workflow_id"] != key.workflow_id:
        raise RouteError(f"{key.cartridge_id} routing header names {header['contract_family']}/"
                         f"{header['workflow_id']}, not {key.label()}")
    return MountedSkill(key, cart, sha, ws.path_for(key.cartridge_id), net.primary.file_sha256)


# ===================================================================================== ledger + sentinels
def record_outcome(ws: SkillWorkspace, task: TaskLike, attempt: Attempt, *, phase: str,
                   sentinel_regressions: int = 0, extra: Mapping[str, Any] | None = None) -> None:
    """Bob ``observe`` one live-memory outcome (subject ``sol.task:<id>``: churn counts earlier attempts)."""
    observe(ws.ledger_path, subject=f"sol.task:{task.task_id}", run_id=f"{ws.run_id}.{task.task_id}.{phase}",
            status="PASS" if attempt.passed else "HONEST_NULL", clarity=float(attempt.clarity),
            cost=float(attempt.tokens), verified_deltas=1 if attempt.passed else 0, lock_timeout=ws.lock_timeout,
            extra={"sol_phase4": "task_outcome", "task_id": task.task_id, "contract_family": task.contract_family,
                   "workflow_id": task.workflow_id, "phase": phase, "sentinel_regressions": sentinel_regressions,
                   "summary": attempt.summary(), **dict(extra or {})})


def registered_sentinels(ws: SkillWorkspace) -> tuple[tuple[str, str, str], ...]:
    """``(task_id, contract_family, workflow_id)`` of every task with a verified PASS outcome, in first-pass order."""
    seen: dict[str, tuple[str, str, str]] = {}

    def visit(row: LedgerRow) -> None:
        payload = row["payload"]
        extra = payload.get("extra")
        if (row["event_type"] == "telemetry_recorded" and payload.get("status") == "PASS"
                and isinstance(extra, dict) and extra.get("sol_phase4") == "task_outcome"):
            tid, fam, wf = extra.get("task_id"), extra.get("contract_family"), extra.get("workflow_id")
            if isinstance(tid, str) and isinstance(fam, str) and isinstance(wf, str):
                seen.setdefault(tid, (tid, fam, wf))

    verify_chain(ws.ledger_path, lock_timeout=ws.lock_timeout, visit=visit)
    return tuple(seen.values())


def _scar_note(task: TaskLike, attempt: Attempt, candidate: Sequence[str], outcome: str) -> str:
    rules = "; ".join(candidate) if candidate else "(none)"
    return (f"kintsugi: {task.task_id} failed {attempt.checks_total - attempt.checks_passed}/{attempt.checks_total} "
            f"hidden checks; candidate rule(s) [{rules}] -> {outcome}")[:MAX_SCAR_CHARS * 2]


def _append_scar(ws: SkillWorkspace, mounted: MountedSkill, note: str) -> None:
    cart = copy.deepcopy(mounted.cartridge)
    entry: CommentaryEntry = {"long_count": cart["ren"]["long_count"], "type": "kintsugi_regression", "note": note}
    cart["commentary_log"].append(entry)
    validate_cartridge(cart)
    archive_and_replace(mounted.path, serialize_cartridge(cart), ws.ledger_path, ws.long_count(),
                        {"stage": "sol.evolve.kintsugi", "cartridge_id": mounted.key.cartridge_id},
                        archive_dir=ws.vault_dir, transition_event="commentary_appended",
                        validate_new=parse_cartridge_bytes, lock_timeout=ws.lock_timeout,
                        expected_prior_sha256=mounted.file_sha256)


# ======================================================================================== the loop
@dataclass
class StepResult:
    task_id: str
    status: str                                  # "PASS", "PROMOTED", "HONEST_NULL"
    first: Attempt
    final_passed: bool
    candidates: list[dict[str, Any]] = field(default_factory=list)
    mana_before: Mana | None = None
    mana_after: Mana | None = None
    promoted_rules: tuple[str, ...] = ()
    phase6: dict[str, Any] | None = None         # friction / verified-generalization record (Phase 6 modes only)

    def as_json(self) -> dict[str, Any]:
        out = {"task_id": self.task_id, "status": self.status, "first_passed": self.first.passed,
               "first_summary": self.first.summary(), "final_passed": self.final_passed,
               "candidates": self.candidates, "promoted_rules": list(self.promoted_rules),
               "mana_before": self.mana_before.as_json() if self.mana_before else None,
               "mana_after": self.mana_after.as_json() if self.mana_after else None}
        if self.phase6 is not None:
            out["phase6"] = dict(self.phase6)
        return out


HeldoutVerify = Callable[[TaskLike, tuple[str, ...]], Attempt]
FrictionPoll = Callable[[], Sequence[tuple[str, str]]]


@dataclass(frozen=True)
class Phase6Options:
    """The opt-in Phase 6 knobs, threaded through one step.

    The knobs are independent: a blind-advisory ``chorus_friction_warning`` is always written to Neptune, but it engages
    the Friction Velocity Brake only when ``friction_brake_mode`` is also on."""
    voice_c_mode: str = "veto"
    task_spec: Callable[[TaskLike], str] | None = None
    friction_brake_mode: bool = False
    count_verified_generalizations: bool = False
    heldout_verify: HeldoutVerify | None = None
    friction_poll: FrictionPoll | None = None

    def __post_init__(self) -> None:
        if self.voice_c_mode not in ("veto", "blind_advisory"):
            raise EvolveError(f"voice_c_mode must be 'veto' or 'blind_advisory', got {self.voice_c_mode!r}")
        for name in ("friction_brake_mode", "count_verified_generalizations"):
            if type(getattr(self, name)) is not bool:
                raise EvolveError(f"{name} must be a bool")

    @property
    def active(self) -> bool:
        return (self.voice_c_mode != "veto" or self.friction_brake_mode or self.count_verified_generalizations)

    def mana(self, ws: SkillWorkspace) -> Mana:
        return evaluate_mana(ws.ledger_path, lock_timeout=ws.lock_timeout,
                             count_verified_generalizations=self.count_verified_generalizations,
                             friction_brake_mode=self.friction_brake_mode)


def _poll_friction(ws: SkillWorkspace, opts: Phase6Options, task: TaskLike, signals: list[str]) -> None:
    """Record every adapter-level friction signal the caller observed since its last poll (brake mode only)."""
    if not opts.friction_brake_mode or opts.friction_poll is None:
        return
    for kind, summary in opts.friction_poll():
        record_friction_event(ws.ledger_path, kind, task_id=task.task_id, summary=summary,
                              lock_timeout=ws.lock_timeout)
        signals.append(kind)


def evolve_from_failure(ws: SkillWorkspace, task: TaskLike, failed: Attempt, *, trial: Trial, distill: Distill,
                        referee: Referee, task_lookup: Callable[[str], TaskLike], mana: Mana,
                        voice_c: Callable[[Any], VoiceVerdict] | None = None, sibling_keys: Sequence[str] = (),
                        leakage_guard: LeakageGuard | None = None, mount_scars: bool = True,
                        require_voice_c: bool = False, phase6: Phase6Options | None = None,
                        friction_seen: Sequence[str] = ()) -> StepResult:
    """Steps 3-5 of the loop for one HONEST_NULL. Never edits another cartridge's core (localized by key).

    With ``leakage_guard`` (Phase 4B), a candidate whose rules quote diagnostic literals is refused before any trial:
    ``mars_leakage_refused`` on the ledger, fed back to the distiller, and its text is redacted from the scar so a
    leaked literal never reaches mounted memory.
    """
    key = task_key(task)
    mounted = route_skill_cartridge(ws, key)
    caps = capabilities(mana.tier)
    result = StepResult(task.task_id, "HONEST_NULL", failed, False, mana_before=mana)
    opts = phase6 if phase6 is not None else Phase6Options()
    signals: list[str] = list(friction_seen)     # friction signals of THIS step (Phase 6)
    distill_failures = 0
    if opts.active:
        result.phase6 = {"friction_signals": signals, "verified_generalization": None, "heldout": None,
                         "voice_c_mode": opts.voice_c_mode}
    rejected: list[str] = []
    refused: list[str] = []                      # earlier candidates for THIS failure, with why
    last_candidate: list[str] = []
    for n in range(caps["candidates_per_failure"]):
        record: dict[str, Any] = {"n": n + 1}
        result.candidates.append(record)
        proposed: object = None
        try:
            proposed = distill(task, mounted.rules, failed, tuple(refused))
            candidate = validate_rules(proposed, mounted.rules)
        except EvolveError as e:
            record.update(outcome="distill_refused", detail=str(e)[:300])
            ws.append_event("promotion_refused", {"task_id": task.task_id, "cartridge_id": key.cartridge_id,
                                                  "summary": f"distiller output refused: {e}"[:500]})
            distill_failures += 1
            if opts.friction_brake_mode and distill_failures == 2:
                record_friction_event(ws.ledger_path, "distiller_retry", task_id=task.task_id,
                                      summary=f"{distill_failures} unusable distiller outputs for one failure",
                                      lock_timeout=ws.lock_timeout)
                signals.append("distiller_retry")
            # Fed back like every other refusal, so the next candidate's distiller prompt is never a byte-identical
            # (cache-replayable) copy of this one.
            shown = (" | ".join(proposed) if isinstance(proposed, (list, tuple))
                     and all(isinstance(p, str) for p in proposed) else "(no usable distiller output)")
            refused.append(f"{shown[:400]} -> refused: distiller output not usable ({str(e)[:200]})")
            continue
        record["rules"] = candidate
        if leakage_guard is not None:
            leaks = [v for v in leakage_guard(task, tuple(candidate), failed) if v.leaked]
            if leaks:
                why = "; ".join(r for v in leaks for r in v.reasons)
                record.update(outcome="mars_leakage_refused", leakage=[v.as_json() for v in leaks])
                rejected.append("mars leakage")
                refused.append(f"{' | '.join(candidate)[:400]} -> refused by the Mars leakage check: {why[:300]}")
                ws.append_event("mars_leakage_refused", {"task_id": task.task_id, "cartridge_id": key.cartridge_id,
                                                         "rules": candidate, "leakage": [v.as_json() for v in leaks],
                                                         "summary": f"Mars leakage check: {why}"[:500]})
                last_candidate = [LEAKAGE_SCAR]
                continue
        last_candidate = candidate
        memory = mounted.memory([*mounted.rules, *candidate], scars=mount_scars)
        target = trial(task, memory)
        record["target"] = target.summary()
        if not target.passed:
            if (opts.friction_brake_mode and target.checks_total >= 2
                    and target.checks_total - target.checks_passed == 1):
                record_friction_event(ws.ledger_path, "mars_near_miss", task_id=task.task_id,
                                      summary=f"candidate missed its target by one hidden check "
                                              f"({target.summary()})", lock_timeout=ws.lock_timeout)
                signals.append("mars_near_miss")
            record["outcome"] = "candidate_failed_target"
            rejected.append("target did not flip")
            refused.append(f"{' | '.join(candidate)} -> refused: the failed task still fails ({target.summary()})")
            ws.append_event("candidate_failed_target", {"task_id": task.task_id, "cartridge_id": key.cartridge_id,
                                                        "rules": candidate, "summary": target.summary()})
            continue
        regressions: list[str] = []
        rerun: list[str] = []
        isolated: list[str] = []
        for sid, fam, wf in registered_sentinels(ws):
            if sid == task.task_id:
                continue
            if (fam, wf) != (key.contract_family, key.workflow_id):
                isolated.append(sid)             # its mounted memory is byte-identical: structurally unaffected
                continue
            sentinel = task_lookup(sid)
            if task_key(sentinel) != key:
                raise EvolveError(f"sentinel {sid} is registered under {fam}/{wf} but the task names "
                                  f"{task_key(sentinel).label()}")
            rerun.append(sid)
            check = trial(sentinel, memory)
            if not check.passed:
                regressions.append(f"{sid}: {check.summary()}")
        record.update(sentinels_rerun=rerun, sentinel_regressions=regressions, sentinels_isolated=isolated)
        if regressions:
            record["outcome"] = "sentinel_regression"
            rejected.append("sentinel regression")
            refused.append(f"{' | '.join(candidate)} -> refused: broke {len(regressions)} earlier sentinel(s)")
            ws.append_event("sentinel_regression", {"task_id": task.task_id, "cartridge_id": key.cartridge_id,
                                                    "rules": candidate, "regressions": regressions,
                                                    "summary": f"candidate broke {len(regressions)} sentinel(s): "
                                                               + "; ".join(regressions)[:400]})
            continue
        context = ReviewContext(task_id=task.task_id, contract_family=key.contract_family,
                                workflow_id=key.workflow_id, current_rules=mounted.rules, candidate_rules=tuple(candidate),
                                failure_summary=tuple(failed.failures), sibling_workflows=tuple(sibling_keys))
        advisory = None
        if opts.voice_c_mode == "blind_advisory" and voice_c is not None:
            advisory = advisory_context_from(context, opts.task_spec(task) if opts.task_spec is not None else "")
        chorus = run_chorus_review(context, mars_passed=True, sentinel_regressions=0, referee=referee,
                                   voice_c=voice_c, ledger_path=ws.ledger_path, lock_timeout=ws.lock_timeout,
                                   require_voice_c=require_voice_c, voice_c_mode=opts.voice_c_mode,
                                   advisory_context=advisory)
        record["chorus"] = chorus.as_json()
        if chorus.friction_warning:
            signals.append("chorus_friction_warning")    # the council already wrote the Neptune row
        if not chorus.approved:
            record["outcome"] = "chorus_dissent"
            rejected.append("chorus dissent")
            refused.append(f"{' | '.join(candidate)} -> refused by the Chorus: {'; '.join(chorus.dissent)[:300]}")
            continue
        note = _scar_note(task, failed, candidate, f"healed and promoted (target flipped, 0 sentinel regressions, "
                                                   f"Chorus approved)")
        evolved = evolve_core(mounted.cartridge, [*mounted.cartridge["core_invariants"],
                                                  *[f"rule: {r}" for r in candidate]],
                              ws.isnad("mars+sentinels+chorus"))
        evolved["commentary_log"].append({"long_count": evolved["ren"]["long_count"], "type": "kintsugi_regression",
                                          "note": note})
        validate_cartridge(evolved)
        archive_and_replace(mounted.path, serialize_cartridge(evolved), ws.ledger_path, ws.long_count(),
                            {"stage": "sol.evolve.promote", "cartridge_id": key.cartridge_id, "rules": candidate,
                             "task_id": task.task_id, "chorus": chorus.as_json()},
                            archive_dir=ws.vault_dir, transition_event="cartridge_evolved",
                            validate_new=parse_cartridge_bytes, lock_timeout=ws.lock_timeout,
                            expected_prior_sha256=mounted.file_sha256)
        _rebind_index(ws, key, evolved["core_checksum"])
        record["outcome"] = "promoted"
        if not opts.active:
            record_outcome(ws, task, target, phase="healed")
        else:
            _poll_friction(ws, opts, task, signals)
            extra: dict[str, Any] = {"friction_warnings": len(signals)}
            if opts.count_verified_generalizations:
                verified = False
                if signals:
                    held_info: dict[str, Any] = {"skipped": "friction signal(s) this step: not a clean pass"}
                elif opts.heldout_verify is None:
                    held_info = {"skipped": "no held-out verifier configured"}
                else:
                    held = opts.heldout_verify(task, memory)
                    verified = bool(held.passed)
                    held_info = {"passed": verified, "summary": held.summary()}
                    _poll_friction(ws, opts, task, signals)
                    if signals:                  # friction during the held-out draw itself: not clean
                        verified = False
                        extra["friction_warnings"] = len(signals)
                extra.update(verified_generalization=verified, heldout=held_info)
                assert result.phase6 is not None
                result.phase6.update(verified_generalization=verified, heldout=held_info)
            record_outcome(ws, task, target, phase="healed", extra=extra)
        result.status, result.final_passed, result.promoted_rules = "PROMOTED", True, tuple(candidate)
        result.mana_after = opts.mana(ws)
        _audit_brake(ws, opts, mana, result.mana_after, task, signals)
        return result
    _append_scar(ws, mounted, _scar_note(task, failed, last_candidate,
                                         "HONEST_NULL (" + (", ".join(rejected) or "no valid candidate") + ")"))
    _poll_friction(ws, opts, task, signals)
    result.mana_after = opts.mana(ws)
    _audit_brake(ws, opts, mana, result.mana_after, task, signals)
    return result


def _audit_brake(ws: SkillWorkspace, opts: Phase6Options, before: Mana, after: Mana, task: TaskLike,
                 signals: Sequence[str]) -> None:
    if opts.friction_brake_mode and signals:
        record_friction_brake(ws.ledger_path, before, after, context=f"{task.task_id}", signals=tuple(signals),
                              lock_timeout=ws.lock_timeout)


def train_step(ws: SkillWorkspace, task: TaskLike, *, preconditions: str, trial: Trial, distill: Distill,
               referee: Referee, task_lookup: Callable[[str], TaskLike], voice_c: Callable[[Any], VoiceVerdict] | None = None,
               sibling_keys: Sequence[str] = (), leakage_guard: LeakageGuard | None = None,
               mount_scars: bool = True, require_voice_c: bool = False,
               phase6: Phase6Options | None = None) -> StepResult:
    """Mount by key, run Mars with the live memory, record the outcome, and evolve on HONEST_NULL."""
    opts = phase6 if phase6 is not None else Phase6Options()
    if opts.voice_c_mode == "blind_advisory" and require_voice_c:
        raise EvolveError("require_voice_c (veto) and voice_c_mode='blind_advisory' are mutually exclusive")
    key = task_key(task)
    ensure_skill(ws, key, preconditions)
    mana = opts.mana(ws)
    mounted = route_skill_cartridge(ws, key)
    first = trial(task, mounted.memory(scars=mount_scars))
    signals: list[str] = []
    if not opts.active:
        record_outcome(ws, task, first, phase="live")
    else:
        _poll_friction(ws, opts, task, signals)
        record_outcome(ws, task, first, phase="live", extra={"friction_warnings": len(signals)})
    if first.passed:
        after = opts.mana(ws)
        record_demotion(ws.ledger_path, mana, after, context=f"{task.task_id} live PASS")
        _audit_brake(ws, opts, mana, after, task, signals)
        step = StepResult(task.task_id, "PASS", first, True, mana_before=mana, mana_after=after)
        if opts.active:
            step.phase6 = {"friction_signals": signals, "verified_generalization": None, "heldout": None,
                           "voice_c_mode": opts.voice_c_mode}
        return step
    ws.append_event("task_failed", {"task_id": task.task_id, "cartridge_id": key.cartridge_id,
                                    "summary": first.summary(), "failures": [dict(f) for f in first.failures[:3]]})
    result = evolve_from_failure(ws, task, first, trial=trial, distill=distill, referee=referee,
                                 task_lookup=task_lookup, mana=mana, voice_c=voice_c, sibling_keys=sibling_keys,
                                 leakage_guard=leakage_guard, mount_scars=mount_scars,
                                 require_voice_c=require_voice_c, phase6=phase6 if opts.active else None,
                                 friction_seen=tuple(signals))
    if result.mana_after is not None:
        record_demotion(ws.ledger_path, mana, result.mana_after, context=f"{task.task_id} {result.status}")
    return result
