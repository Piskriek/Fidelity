"""Sol Mana: earned capability tiers, derived read-only from the verified Neptune chain (Sol Phase 4, Pillar 3b).

why= trust earned from evidence, lost instantly.

``evaluate_mana`` is a pure function of the ledger bytes: it verifies the full hash chain (``verify_chain``) and replays
the rows the Phase 4 evolution loop and Bob write. There is no other state, so nothing outside the chain can be
spoofed into a higher tier; a broken chain (tamper, CR byte, torn line, a missing ``anchor``) fails closed to Tier 0.

Rows read (every other row is ignored):

* ``telemetry_recorded`` with ``payload.extra.sol_phase4 == "task_outcome"`` (written by ``bob.telemetry.observe``
  from ``sol.evolve``): the subject's status, Guna reading (``clarity``, ``churn``), ``contract_family`` and the
  outcome's ``sentinel_regressions``.
* ``circuit_breaker_tripped`` for a ``sol.task:`` subject: a Bob breaker trip.
* ``honest_null`` with ``payload.stage == "sol.evolve"`` and ``kind`` in ``DEMOTING_KINDS`` (a sentinel regression
  caught by the anti-regression gate, or a Chorus dissent).
* ``jubilee_completed``: the latest Jubilee status (``OK`` / ``DEGRADED``).

Tiers:

* **0 ``SANDBOX_ONLY``** — the starting tier: Mars trials and single-cartridge candidate evolutions (always through
  the full gate); no multi-cartridge promotion; one candidate per failure.
* **1 ``LOCAL_EVOLVE``** — the current run of consecutive *qualifying* passes is ``>= 3``. A qualifying pass is a
  ``PASS`` outcome with ``clarity >= 0.85``, ``churn == 0``, no breaker trip on that telemetry row and
  ``sentinel_regressions == 0``. Any non-qualifying outcome resets the run. Earns a second candidate per failure.
* **2 ``CHORUS_EVOLVE``** — Tier 1 holds, ``>= 6`` qualifying passes across ``>= 2`` distinct contract families since
  the last demotion, and the latest Jubilee is ``OK``. Earns multi-cartridge (Chorus-gated) promotion scope.

Fail-closed demotion: a sentinel regression, a breaker trip, a Chorus dissent or a ledger defect drops the effective
tier to 0 at once and clears both counters; ``Mana.demotions`` lists every reason with its ledger ``seq``.
``record_demotion`` (the only writer here) appends a transparent ``honest_null`` row of kind ``mana_demotion`` when a
caller observes a tier drop; those rows are themselves ignored by the evaluator.

``[reading]``: "any sentinel regression" is read literally: a candidate that the gate *blocks* because it broke a
sentinel still demotes (the regression happened in a trial even though it never reached live memory).

**Phase 6 (both opt-in keyword arguments of ``evaluate_mana``; the defaults replay exactly as Phase 4/5).**

* ``count_verified_generalizations=True``: a task outcome row with ``extra.verified_generalization is True`` (the task
  healed through the full gate AND the healed memory then passed the task's unseen held-out verification), zero
  sentinel regressions and ``extra.friction_warnings == 0`` counts as a qualifying pass even though its churn is 1.
  The same task's preceding *live* ``HONEST_NULL`` outcome no longer resets the streak at once: the reset is deferred
  and cancelled ONLY by that verified heal; any other next outcome (or the end of the chain) applies it (fail closed).
  A qualifying pass in this mode also needs ``friction_warnings == 0``. A PASS that carries friction is *neutral* for
  the run (it neither extends nor resets it by itself) but it is not verified, so it does NOT cancel its own task's
  deferred live failure: a friction-tainted heal of a failed task therefore still resets the run when the next outcome
  arrives. A heal whose held-out verification failed is non-qualifying and resets the run. A negative or non-int
  ``friction_warnings`` is malformed (fail-closed demotion). This makes Tier 0 -> 1 -> 2 reachable within 4-task blocks
  of fail-then-heal tasks.
* ``friction_brake_mode=True``: the friction kinds (``FRICTION_KINDS``: ``chorus_friction_warning``,
  ``adapter_clamp_warning``, ``mars_near_miss``, ``distiller_retry``) are first-class pain signals. Each one engages the
  **Friction Velocity Brake**: Mana enters ``SLOWDOWN`` and the effective tier is clamped one step below the tier held
  when the signal fired (``FrictionBrake`` rows in ``Mana.friction_brake_events``). The streak is kept (friction is
  not a fail-closed demotion), but the clamp holds until a *clean* qualifying pass (``friction_warnings == 0``; a clean
  first-pass PASS or a verified heal) lifts it. A fail-closed demotion still drops to Tier 0 and supersedes the clamp. ``record_friction_event`` writes a
  signal row; ``record_friction_brake`` writes the ``friction_brake_engaged`` audit row (ignored by the evaluator).
"""
from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any, Final

from neptune.ledger import ChainAnchor, DEFAULT_LOCK_TIMEOUT_S, LedgerError, LedgerRow, open_ledger, verify_chain
from schemas.primitives import IntegrityError

__all__ = [
    "SANDBOX_ONLY", "LOCAL_EVOLVE", "CHORUS_EVOLVE", "TIER_NAMES", "TIER1_STREAK", "TIER2_PASSES", "TIER2_FAMILIES",
    "MIN_CLARITY", "DEMOTING_KINDS", "TASK_SUBJECT_PREFIX", "ManaError", "Demotion", "Mana", "evaluate_mana",
    "capabilities", "record_demotion", "FRICTION_KINDS", "SLOWDOWN", "FrictionBrake", "record_friction_event",
    "record_friction_brake",
]

SANDBOX_ONLY: Final = 0
LOCAL_EVOLVE: Final = 1
CHORUS_EVOLVE: Final = 2
TIER_NAMES: Final[Mapping[int, str]] = {0: "SANDBOX_ONLY", 1: "LOCAL_EVOLVE", 2: "CHORUS_EVOLVE"}
TIER1_STREAK: Final = 3
TIER2_PASSES: Final = 6
TIER2_FAMILIES: Final = 2
MIN_CLARITY: Final = 0.85
DEMOTING_KINDS: Final = frozenset({"sentinel_regression", "chorus_dissent"})
TASK_SUBJECT_PREFIX: Final = "sol.task:"
EVOLVE_STAGE: Final = "sol.evolve"
FRICTION_KINDS: Final = frozenset({"chorus_friction_warning", "adapter_clamp_warning", "mars_near_miss",
                                   "distiller_retry"})
SLOWDOWN: Final = "SLOWDOWN"


class ManaError(IntegrityError):
    """A Mana record was refused."""


@dataclass(frozen=True)
class Demotion:
    seq: int
    reason: str

    def as_json(self) -> dict[str, Any]:
        return {"seq": self.seq, "reason": self.reason}


@dataclass(frozen=True)
class FrictionBrake:
    """One engagement of the Friction Velocity Brake (Phase 6)."""
    seq: int
    kind: str
    tier_before: int
    tier_cap: int
    summary: str = ""

    def as_json(self) -> dict[str, Any]:
        return {"seq": self.seq, "kind": self.kind, "tier_before": self.tier_before, "tier_cap": self.tier_cap,
                "summary": self.summary}


@dataclass(frozen=True)
class Mana:
    tier: int
    streak: int                                  # current run of consecutive qualifying passes
    passes_since_demotion: int
    families_since_demotion: tuple[str, ...]
    jubilee_ok: bool
    ledger_ok: bool
    head_seq: int
    demotions: tuple[Demotion, ...] = field(default_factory=tuple)
    rationale: str = ""
    # Phase 6 (only populated, and only serialised, when an opt-in mode is on)
    modes: tuple[str, ...] = ()
    earned_tier: int | None = None               # the tier before any SLOWDOWN clamp
    slowdown: bool = False
    friction_brake_events: tuple[FrictionBrake, ...] = ()
    verified_generalizations: int = 0

    @property
    def name(self) -> str:
        return TIER_NAMES[self.tier]

    @property
    def state(self) -> str:
        return SLOWDOWN if self.slowdown else self.name

    def as_json(self) -> dict[str, Any]:
        out = {"tier": self.tier, "name": self.name, "streak": self.streak,
               "passes_since_demotion": self.passes_since_demotion,
               "families_since_demotion": list(self.families_since_demotion), "jubilee_ok": self.jubilee_ok,
               "ledger_ok": self.ledger_ok, "head_seq": self.head_seq,
               "demotions": [d.as_json() for d in self.demotions], "rationale": self.rationale}
        if self.modes:
            out.update(modes=list(self.modes), earned_tier=self.earned_tier, slowdown=self.slowdown,
                       state=self.state, friction_brake_events=[f.as_json() for f in self.friction_brake_events],
                       verified_generalizations=self.verified_generalizations)
        return out


def capabilities(tier: int) -> dict[str, Any]:
    """What a tier may do. Every promotion still needs Mars PASS + zero sentinel regressions + Referee approval."""
    if tier not in TIER_NAMES:
        raise ManaError(f"unknown tier {tier!r}")
    return {"tier": tier, "name": TIER_NAMES[tier], "candidates_per_failure": 1 if tier == SANDBOX_ONLY else 2,
            "max_cartridges_per_promotion": 3 if tier == CHORUS_EVOLVE else 1, "chorus_required": True}


class _Replay:
    def __init__(self, *, count_verified: bool = False, friction_brake: bool = False) -> None:
        self.streak = 0
        self.passes = 0
        self.families: set[str] = set()
        self.jubilee: str | None = None
        self.demotions: list[Demotion] = []
        self.count_verified, self.friction_brake = count_verified, friction_brake
        self.pending: tuple[str, int] | None = None      # (subject, seq) of a deferred live-failure reset
        self.slowdown = False
        self.cap = CHORUS_EVOLVE
        self.brakes: list[FrictionBrake] = []
        self.verified = 0

    def demote(self, seq: int, reason: str) -> None:
        self.streak = 0
        self.passes = 0
        self.families = set()
        self.demotions.append(Demotion(seq, reason))
        self.pending = None
        self.slowdown, self.cap = False, CHORUS_EVOLVE   # a fail-closed demotion supersedes the clamp

    def earned_tier(self) -> int:
        tier = SANDBOX_ONLY
        if self.streak >= TIER1_STREAK:
            tier = LOCAL_EVOLVE
            if self.passes >= TIER2_PASSES and len(self.families) >= TIER2_FAMILIES and self.jubilee == "OK":
                tier = CHORUS_EVOLVE
        return tier

    def effective_tier(self) -> int:
        earned = self.earned_tier()
        return min(earned, self.cap) if self.slowdown else earned

    def resolve_pending(self) -> None:
        if self.pending is not None:
            self.streak = 0
            self.pending = None

    def __call__(self, row: LedgerRow) -> None:
        event, payload, seq = row["event_type"], row["payload"], row["seq"]
        if event == "telemetry_recorded":
            extra = payload.get("extra")
            subject = payload.get("subject")
            if isinstance(extra, dict) and extra.get("sol_phase4") == "task_outcome" and isinstance(subject, str) \
                    and subject.startswith(TASK_SUBJECT_PREFIX):
                self._outcome(seq, payload, extra)
        elif event == "circuit_breaker_tripped":
            subject = payload.get("subject")
            if isinstance(subject, str) and subject.startswith(TASK_SUBJECT_PREFIX):
                self.demote(seq, f"circuit_breaker_tripped for {subject}: {payload.get('reasons')}")
        elif event == "honest_null":
            if payload.get("stage") == EVOLVE_STAGE and payload.get("kind") in DEMOTING_KINDS:
                self.demote(seq, f"{payload.get('kind')}: {str(payload.get('summary', ''))[:200]}")
            elif self.friction_brake and payload.get("stage") == EVOLVE_STAGE and payload.get("kind") in FRICTION_KINDS:
                before = self.effective_tier()
                self.cap = max(SANDBOX_ONLY, before - 1)
                self.slowdown = True
                self.brakes.append(FrictionBrake(seq, str(payload.get("kind")), before, self.cap,
                                                 str(payload.get("summary", ""))[:200]))
        elif event == "jubilee_completed":
            status = payload.get("status")
            self.jubilee = status if isinstance(status, str) else "DEGRADED"

    def _outcome(self, seq: int, payload: Mapping[str, Any], extra: Mapping[str, Any]) -> None:
        reading = payload.get("reading")
        status = payload.get("status")
        clarity = reading.get("clarity") if isinstance(reading, dict) else None
        churn = reading.get("churn") if isinstance(reading, dict) else None
        regressions = extra.get("sentinel_regressions")
        family = extra.get("contract_family")
        if (type(clarity) is not float or type(churn) is not int or type(regressions) is not int
                or not isinstance(family, str) or status not in ("PASS", "HONEST_NULL")):
            self.demote(seq, "malformed task_outcome telemetry row (fail closed)")
            return
        subject = str(payload.get("subject"))
        if self.count_verified and self.pending is not None and self.pending[0] != subject:
            self.resolve_pending()               # the deferred live failure was never healed+verified
        if regressions > 0:
            self.demote(seq, f"task outcome reports {regressions} sentinel regression(s)")
            return
        modes = self.count_verified or self.friction_brake
        friction = extra.get("friction_warnings", 0)
        if modes and (type(friction) is not int or friction < 0):
            self.demote(seq, "malformed friction_warnings on a task_outcome row (fail closed)")
            return
        qualifying = status == "PASS" and clarity >= MIN_CLARITY and churn == 0
        if self.count_verified:
            if status == "PASS" and friction > 0:
                # A gate-approved pass that raised friction is neutral for the run, but it is NOT a verified heal:
                # its own task's deferred live failure (if any) stays pending and is applied by the next outcome.
                return
            if not qualifying and status == "PASS" and extra.get("verified_generalization") is True:
                qualifying = True
                self.verified += 1
        if qualifying:
            if self.pending is not None and self.pending[0] == subject:
                self.pending = None              # healed and verified: the live failure is forgiven
            self.streak += 1
            self.passes += 1
            self.families.add(family)
            if self.friction_brake and self.slowdown and friction == 0:
                self.slowdown, self.cap = False, CHORUS_EVOLVE   # a clean verified pass lifts the brake
        elif self.count_verified and status == "HONEST_NULL" and extra.get("phase") == "live":
            self.pending = (subject, seq)        # deferred: a verified heal of this task cancels the reset
        else:
            self.pending = None
            self.streak = 0


def evaluate_mana(ledger_path: str | os.PathLike[str], *, anchor: ChainAnchor | None = None,
                  lock_timeout: float = DEFAULT_LOCK_TIMEOUT_S, count_verified_generalizations: bool = False,
                  friction_brake_mode: bool = False) -> Mana:
    """Read-only: verify the chain and derive the effective tier. Never raises on a broken chain (Tier 0 instead)."""
    modes = tuple(m for m, on in (("count_verified_generalizations", count_verified_generalizations),
                                  ("friction_brake_mode", friction_brake_mode)) if on)
    replay = _Replay(count_verified=bool(count_verified_generalizations), friction_brake=bool(friction_brake_mode))
    try:
        head = verify_chain(ledger_path, anchor=anchor, lock_timeout=lock_timeout, visit=replay)
    except (LedgerError, IntegrityError, OSError) as e:
        return Mana(SANDBOX_ONLY, 0, 0, (), False, False, -1, (Demotion(-1, f"ledger_tamper: {type(e).__name__}: "
                                                                    f"{str(e)[:300]}"),),
                    "ledger chain failed verification: fail closed to SANDBOX_ONLY", modes, SANDBOX_ONLY if modes
                    else None)
    if modes:
        replay.resolve_pending()                 # an unhealed live failure at the head resets the run (fail closed)
        return _phase6_mana(replay, head.seq, modes)
    jubilee_ok = replay.jubilee == "OK"
    tier = SANDBOX_ONLY
    if replay.streak >= TIER1_STREAK:
        tier = LOCAL_EVOLVE
        if replay.passes >= TIER2_PASSES and len(replay.families) >= TIER2_FAMILIES and jubilee_ok:
            tier = CHORUS_EVOLVE
    if tier == CHORUS_EVOLVE:
        why = (f"{replay.passes} qualifying passes across {len(replay.families)} families since the last demotion, "
               f"streak {replay.streak}, Jubilee OK")
    elif tier == LOCAL_EVOLVE:
        why = (f"streak {replay.streak} >= {TIER1_STREAK}; Tier 2 needs >= {TIER2_PASSES} passes over >= "
               f"{TIER2_FAMILIES} families (have {replay.passes} / {len(replay.families)}) and Jubilee OK "
               f"(latest: {replay.jubilee})")
    else:
        why = f"streak {replay.streak} < {TIER1_STREAK}"
        if replay.demotions and replay.streak == 0:
            why += f"; last demotion at seq {replay.demotions[-1].seq}: {replay.demotions[-1].reason[:160]}"
    return Mana(tier, replay.streak, replay.passes, tuple(sorted(replay.families)), jubilee_ok, True, head.seq,
                tuple(replay.demotions), why)


def _phase6_mana(replay: _Replay, head_seq: int, modes: tuple[str, ...]) -> Mana:
    earned, tier = replay.earned_tier(), replay.effective_tier()
    why = (f"earned {TIER_NAMES[earned]} (streak {replay.streak}, {replay.passes} qualifying passes over "
           f"{len(replay.families)} families, {replay.verified} verified generalizations, Jubilee "
           f"{replay.jubilee})")
    if replay.slowdown:
        last = replay.brakes[-1]
        why = (f"{SLOWDOWN}: clamped to {TIER_NAMES[tier]} by {last.kind} at seq {last.seq} until a clean qualifying "
               f"pass; " + why)
    elif replay.demotions and replay.streak == 0:
        why += f"; last demotion at seq {replay.demotions[-1].seq}: {replay.demotions[-1].reason[:160]}"
    return Mana(tier, replay.streak, replay.passes, tuple(sorted(replay.families)), replay.jubilee == "OK", True,
                head_seq, tuple(replay.demotions), why, modes, earned, replay.slowdown, tuple(replay.brakes),
                replay.verified)


def record_friction_event(ledger_path: str | os.PathLike[str], kind: str, *, task_id: str, summary: str,
                          detail: Mapping[str, Any] | None = None,
                          lock_timeout: float = DEFAULT_LOCK_TIMEOUT_S) -> LedgerRow:
    """Append one first-class friction signal (``honest_null`` kind in ``FRICTION_KINDS``); never muted."""
    if kind not in FRICTION_KINDS:
        raise ManaError(f"unknown friction kind {kind!r}")
    payload = {"stage": EVOLVE_STAGE, "kind": kind, "status": "HONEST_NULL", "task_id": str(task_id),
               "summary": str(summary)[:500], **({"detail": dict(detail)} if detail else {})}
    with open_ledger(ledger_path, lock_timeout=lock_timeout) as writer:
        return writer.append("honest_null", payload, long_count=writer.head.long_count)


def record_friction_brake(ledger_path: str | os.PathLike[str], before: Mana, after: Mana, *, context: str,
                          signals: tuple[str, ...] = (), lock_timeout: float = DEFAULT_LOCK_TIMEOUT_S
                          ) -> LedgerRow | None:
    """Append a ``friction_brake_engaged`` audit row when ``after`` holds brake engagements ``before`` did not."""
    if not isinstance(before, Mana) or not isinstance(after, Mana):
        raise ManaError("record_friction_brake needs two Mana readings")
    new = [b for b in after.friction_brake_events if b.seq not in {x.seq for x in before.friction_brake_events}]
    if not new:
        return None
    payload = {"stage": EVOLVE_STAGE, "kind": "friction_brake_engaged", "status": "HONEST_NULL",
               "summary": f"Friction Velocity Brake: {before.name} -> {after.state} ({after.name}) after "
                          f"{', '.join(b.kind for b in new)}"[:500],
               "context": context[:300], "signals": list(signals), "brakes": [b.as_json() for b in new],
               "tier_before": before.tier, "tier_after": after.tier, "slowdown": after.slowdown}
    with open_ledger(ledger_path, lock_timeout=lock_timeout) as writer:
        return writer.append("honest_null", payload, long_count=writer.head.long_count)


def record_demotion(ledger_path: str | os.PathLike[str], before: Mana, after: Mana, *, context: str,
                    lock_timeout: float = DEFAULT_LOCK_TIMEOUT_S) -> LedgerRow | None:
    """Append a ``mana_demotion`` audit row when ``after.tier < before.tier``; return ``None`` otherwise."""
    if not isinstance(before, Mana) or not isinstance(after, Mana):
        raise ManaError("record_demotion needs two Mana readings")
    if after.tier >= before.tier:
        return None
    payload = {"stage": EVOLVE_STAGE, "kind": "mana_demotion", "status": "HONEST_NULL",
               "summary": f"Mana {before.name} -> {after.name}: {after.rationale}"[:500],
               "context": context[:300], "before": before.as_json(),
               "after": {k: v for k, v in after.as_json().items() if k != "demotions"},
               "last_demotion": after.demotions[-1].as_json() if after.demotions else None}
    with open_ledger(ledger_path, lock_timeout=lock_timeout) as writer:
        return writer.append("honest_null", payload, long_count=writer.head.long_count)
