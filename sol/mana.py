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
    "capabilities", "record_demotion",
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


class ManaError(IntegrityError):
    """A Mana record was refused."""


@dataclass(frozen=True)
class Demotion:
    seq: int
    reason: str

    def as_json(self) -> dict[str, Any]:
        return {"seq": self.seq, "reason": self.reason}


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

    @property
    def name(self) -> str:
        return TIER_NAMES[self.tier]

    def as_json(self) -> dict[str, Any]:
        return {"tier": self.tier, "name": self.name, "streak": self.streak,
                "passes_since_demotion": self.passes_since_demotion,
                "families_since_demotion": list(self.families_since_demotion), "jubilee_ok": self.jubilee_ok,
                "ledger_ok": self.ledger_ok, "head_seq": self.head_seq,
                "demotions": [d.as_json() for d in self.demotions], "rationale": self.rationale}


def capabilities(tier: int) -> dict[str, Any]:
    """What a tier may do. Every promotion still needs Mars PASS + zero sentinel regressions + Referee approval."""
    if tier not in TIER_NAMES:
        raise ManaError(f"unknown tier {tier!r}")
    return {"tier": tier, "name": TIER_NAMES[tier], "candidates_per_failure": 1 if tier == SANDBOX_ONLY else 2,
            "max_cartridges_per_promotion": 3 if tier == CHORUS_EVOLVE else 1, "chorus_required": True}


class _Replay:
    def __init__(self) -> None:
        self.streak = 0
        self.passes = 0
        self.families: set[str] = set()
        self.jubilee: str | None = None
        self.demotions: list[Demotion] = []

    def demote(self, seq: int, reason: str) -> None:
        self.streak = 0
        self.passes = 0
        self.families = set()
        self.demotions.append(Demotion(seq, reason))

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
        if regressions > 0:
            self.demote(seq, f"task outcome reports {regressions} sentinel regression(s)")
            return
        qualifying = status == "PASS" and clarity >= MIN_CLARITY and churn == 0
        if qualifying:
            self.streak += 1
            self.passes += 1
            self.families.add(family)
        else:
            self.streak = 0


def evaluate_mana(ledger_path: str | os.PathLike[str], *, anchor: ChainAnchor | None = None,
                  lock_timeout: float = DEFAULT_LOCK_TIMEOUT_S) -> Mana:
    """Read-only: verify the chain and derive the effective tier. Never raises on a broken chain (Tier 0 instead)."""
    replay = _Replay()
    try:
        head = verify_chain(ledger_path, anchor=anchor, lock_timeout=lock_timeout, visit=replay)
    except (LedgerError, IntegrityError, OSError) as e:
        return Mana(SANDBOX_ONLY, 0, 0, (), False, False, -1, (Demotion(-1, f"ledger_tamper: {type(e).__name__}: "
                                                                    f"{str(e)[:300]}"),),
                    "ledger chain failed verification: fail closed to SANDBOX_ONLY")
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
