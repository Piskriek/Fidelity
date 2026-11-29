"""Bob telemetry: a lightweight, non-interfering observer and the Jubilee maintenance cadence (Blueprint Sec 6.6).

why= observe, halt spinning, keep ledger honest.

**Guna telemetry** has three axes:

* ``clarity`` — float in ``[0, 1]``: the fraction of pre-registered checks that passed. No checks means no
  evidence, so clarity is ``0.0`` (never a guess).
* ``churn`` — int ``>= 0``: how many earlier telemetry rows the ledger already holds for the same subject (retries
  and audit passes).
* ``drag`` — float ``>= 0``: Ka token cost per verified delta. With **zero** verified deltas the denominator is
  taken as 1 (the whole cost is charged as unproductive) and ``zero_delta`` is flagged, so there is never a
  ``ZeroDivisionError``, ``inf`` or ``NaN``.

``bool``, NaN and infinity are rejected on every axis.

**Circuit breaker** (anti "Pass-12" spinning): trips when ``churn > max_churn``, ``drag > max_drag``, or the last
``max_consecutive_null`` runs of a subject (the current one included) were all HONEST_NULL and the current clarity is
no higher than at the start of that streak. A trip appends ``circuit_breaker_tripped`` with the reasons and an
actionable recommendation; Bob never edits a cartridge, calls Venus/Earth or changes their state. ``observe`` reads
the history and appends its rows under one ledger lock, so two observers cannot interleave.

**Jubilee** (``run_jubilee``) verifies the ledger chain and every live path the ledger tracks (``verify_live`` +
``read_verified_cartridge``), checks each cartridge's ``pointers`` against the tracked cartridges on disk (Ark
cold-start pairs; a ``cartridge_id`` claimed by more than one tracked path is ``ambiguous`` and makes the run
``DEGRADED``; a pointer to a tracked cartridge that failed verification is ``invalid_target`` and is never resolved
through the raw ``pointer_dir`` fallback; a ``pointer_dir`` file whose own ``ren.cartridge_id`` is not the
pointer's target is ``id_mismatch``, whatever its SHA-256), prunes ``commentary_log`` entries beyond a retention cap through
``archive_and_replace`` with a compare-and-swap on the verified bytes (the full prior bytes go to the Pluto vault;
the archive is re-read to prove the pruned entries are in it; ``core_checksum`` is asserted byte-identical), and logs
one ``jubilee_completed`` summary.

Bob's rows (``telemetry_recorded``, ``circuit_breaker_tripped``, ``jubilee_completed``) are not tracked by Pluto's
live-path replay, so recording them can never alter a committed cartridge version.
"""
from __future__ import annotations

import math
import os
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, Final, Literal

from neptune.ledger import DEFAULT_LOCK_TIMEOUT_S, LedgerRow, open_ledger, verify_chain
from pluto.archive import archive_and_replace, canonical_live_path, verify_live
from schemas.primitives import IntegrityError, read_regular_bytes, require_text, sha256_hex
from schemas.saturn_cartridge import (
    Cartridge, CommentaryEntry, MAX_CARTRIDGE_BYTES, parse_cartridge_bytes, read_verified_cartridge,
    serialize_cartridge, validate_cartridge,
)

__all__ = [
    "DEFAULT_MAX_CHURN", "DEFAULT_MAX_DRAG", "DEFAULT_MAX_CONSECUTIVE_NULL", "DEFAULT_RETENTION_CAP",
    "BobError", "GunaReading", "BreakerConfig", "HistoryEntry", "BreakerDecision", "Observation",
    "PointerCheck", "CartridgeCheck", "JubileeReport", "compute_clarity", "compute_drag", "evaluate_breaker",
    "observe", "observe_expand", "run_jubilee",
]

DEFAULT_MAX_CHURN: Final = 3
DEFAULT_MAX_DRAG: Final = 200_000.0              # Ka tokens per verified delta
DEFAULT_MAX_CONSECUTIVE_NULL: Final = 3
DEFAULT_RETENTION_CAP: Final = 64
RunStatus = Literal["PASS", "HONEST_NULL"]
_STATUSES: Final = frozenset({"PASS", "HONEST_NULL"})


class BobError(IntegrityError):
    """A telemetry value or Jubilee parameter was refused."""


def _finite(value: object, where: str, *, lo: float, hi: float | None = None) -> float:
    if type(value) is bool or not isinstance(value, (int, float)):
        raise BobError(f"{where}: expected a finite number (bool is not accepted), got {value!r}")
    number = float(value)
    if not math.isfinite(number):
        raise BobError(f"{where}: {value!r} is not finite")
    if number < lo or (hi is not None and number > hi):
        raise BobError(f"{where}: {value!r} is outside [{lo}, {'inf' if hi is None else hi}]")
    return number


def _count(value: object, where: str) -> int:
    if type(value) is not int or value < 0:
        raise BobError(f"{where}: expected a non-negative int (bool is not accepted), got {value!r}")
    return value


# ============================================================================================ Guna telemetry
@dataclass(frozen=True)
class GunaReading:
    clarity: float
    churn: int
    drag: float
    zero_delta: bool = False

    def __post_init__(self) -> None:
        object.__setattr__(self, "clarity", _finite(self.clarity, "clarity", lo=0.0, hi=1.0))
        _count(self.churn, "churn")
        object.__setattr__(self, "drag", _finite(self.drag, "drag", lo=0.0))
        if type(self.zero_delta) is not bool:
            raise BobError("zero_delta must be a bool")

    def as_json(self) -> dict[str, Any]:
        return {"clarity": self.clarity, "churn": self.churn, "drag": self.drag, "zero_delta": self.zero_delta}


def compute_clarity(passed: int, total: int) -> float:
    """Pass rate of pre-registered checks; ``0.0`` when nothing was checked (no evidence, no clarity)."""
    _count(passed, "passed")
    _count(total, "total")
    if passed > total:
        raise BobError(f"passed {passed} exceeds total {total}")
    return 0.0 if total == 0 else passed / total


def compute_drag(cost: float, verified_deltas: int) -> tuple[float, bool]:
    """``(drag, zero_delta)``: cost per verified delta; 0 deltas charge the whole cost (denominator 1)."""
    spent = _finite(cost, "cost", lo=0.0)
    deltas = _count(verified_deltas, "verified_deltas")
    drag = spent / max(deltas, 1)
    if not math.isfinite(drag):                  # e.g. a cost near float max: never emit inf
        raise BobError(f"drag {drag!r} is not finite")
    return drag, deltas == 0


# =========================================================================================== circuit breaker
@dataclass(frozen=True)
class BreakerConfig:
    max_churn: int = DEFAULT_MAX_CHURN
    max_drag: float = DEFAULT_MAX_DRAG
    max_consecutive_null: int = DEFAULT_MAX_CONSECUTIVE_NULL

    def __post_init__(self) -> None:
        _count(self.max_churn, "max_churn")
        object.__setattr__(self, "max_drag", _finite(self.max_drag, "max_drag", lo=0.0))
        if type(self.max_consecutive_null) is not int or self.max_consecutive_null < 1:
            raise BobError("max_consecutive_null must be a positive int")


@dataclass(frozen=True)
class HistoryEntry:
    status: str
    clarity: float


@dataclass(frozen=True)
class BreakerDecision:
    tripped: bool
    reasons: tuple[str, ...]
    recommendation: str
    null_streak: int


def evaluate_breaker(reading: GunaReading, status: RunStatus, history: Sequence[HistoryEntry],
                     config: BreakerConfig = BreakerConfig()) -> BreakerDecision:
    """Pure decision from the current reading, its status and the subject's earlier history (oldest first)."""
    if status not in _STATUSES:
        raise BobError(f"status must be one of {sorted(_STATUSES)}, got {status!r}")
    runs = [*history, HistoryEntry(status, reading.clarity)]
    streak = 0
    for entry in reversed(runs):
        if entry.status != "HONEST_NULL":
            break
        streak += 1
    reasons: list[str] = []
    if reading.churn > config.max_churn:
        reasons.append(f"churn {reading.churn} > max_churn {config.max_churn}")
    if reading.drag > config.max_drag:
        reasons.append(f"drag {reading.drag} > max_drag {config.max_drag}")
    if streak >= config.max_consecutive_null:
        start = runs[-streak].clarity
        if not reading.clarity > start:
            reasons.append(f"{streak} consecutive HONEST_NULL runs without clarity gain "
                           f"(clarity {start} -> {reading.clarity})")
    if not reasons:
        return BreakerDecision(False, (), "continue", streak)
    recommendation = ("HALT this subject: stop retrying Earth. Re-run Venus reduce on a narrower Spectrum or "
                      "revise the Field contract, then resume under a new subject key; review the ledger rows "
                      "for this subject first.")
    return BreakerDecision(True, tuple(reasons), recommendation, streak)


@dataclass(frozen=True)
class Observation:
    reading: GunaReading
    decision: BreakerDecision
    telemetry_event: LedgerRow
    breaker_event: LedgerRow | None


def observe(ledger_path: str | os.PathLike[str], *, subject: str, run_id: str, status: RunStatus,
            clarity: float, cost: float, verified_deltas: int, config: BreakerConfig = BreakerConfig(),
            long_count_floor: int = 0, extra: Mapping[str, Any] | None = None,
            lock_timeout: float = DEFAULT_LOCK_TIMEOUT_S) -> Observation:
    """Record one Guna reading for ``subject`` and evaluate the breaker, all under a single ledger lock."""
    try:
        require_text(subject, "subject")
        require_text(run_id, "run_id")
    except IntegrityError as e:
        raise BobError(str(e)) from e
    if status not in _STATUSES:
        raise BobError(f"status must be one of {sorted(_STATUSES)}, got {status!r}")
    _finite(clarity, "clarity", lo=0.0, hi=1.0)
    drag, zero_delta = compute_drag(cost, verified_deltas)
    _count(long_count_floor, "long_count_floor")
    if not isinstance(config, BreakerConfig):
        raise BobError("config must be a BreakerConfig")
    history: list[HistoryEntry] = []

    def visit(row: LedgerRow) -> None:
        if row["event_type"] == "telemetry_recorded" and row["payload"].get("subject") == subject:
            past_status, past_reading = row["payload"].get("status"), row["payload"].get("reading")
            past_clarity = past_reading.get("clarity") if isinstance(past_reading, dict) else None
            if past_status not in _STATUSES or type(past_clarity) is not float:
                raise BobError(f"ledger seq {row['seq']}: malformed telemetry_recorded row for {subject!r}")
            history.append(HistoryEntry(past_status, past_clarity))

    with open_ledger(ledger_path, visit=visit, lock_timeout=lock_timeout) as writer:
        reading = GunaReading(float(clarity), len(history), drag, zero_delta)
        decision = evaluate_breaker(reading, status, history, config)
        long_count = max(long_count_floor, writer.head.long_count)
        telemetry = writer.append("telemetry_recorded", {
            "stage": "bob.observe", "subject": subject, "run_id": run_id, "status": status,
            "reading": reading.as_json(), "cost": float(cost), "verified_deltas": verified_deltas,
            "extra": dict(extra or {}),
        }, long_count=long_count)
        breaker: LedgerRow | None = None
        if decision.tripped:
            breaker = writer.append("circuit_breaker_tripped", {
                "stage": "bob.breaker", "subject": subject, "run_id": run_id, "reasons": list(decision.reasons),
                "recommendation": decision.recommendation, "null_streak": decision.null_streak,
                "reading": reading.as_json(), "telemetry_event_hash": telemetry["event_hash"],
                "config": {"max_churn": config.max_churn, "max_drag": config.max_drag,
                           "max_consecutive_null": config.max_consecutive_null},
            }, long_count=long_count)
    return Observation(reading, decision, telemetry, breaker)


def observe_expand(ledger_path: str | os.PathLike[str], result: Any, *, subject: str | None = None,
                   config: BreakerConfig = BreakerConfig(), lock_timeout: float = DEFAULT_LOCK_TIMEOUT_S,
                   ) -> Observation:
    """Observe an ``earth.expand.ExpandResult`` (read-only use of its fields).

    Cost is the Ka token cost actually committed: 0 when the run stopped before ``Ba`` (field contract or Ma
    guard), otherwise prompt tokens plus the reported output tokens (prompt only if ``Ba`` reported none).
    The default subject is ``<cartridge_id>:<texture>:<core_checksum[:16]>``.
    """
    checks = result.checks
    clarity = compute_clarity(sum(1 for c in checks if c.passed), len(checks))
    if result.stage in ("field_contract", "ma_guard"):
        cost = 0
    else:
        cost = result.prompt_tokens + (result.output_tokens or 0)
    key = subject if subject is not None else (
        f"{result.ren.cartridge_id}:{result.texture}:{(result.core_checksum or 'unmounted')[:16]}")
    return observe(ledger_path, subject=key, run_id=result.ren.run_id, status=result.status, clarity=clarity,
                   cost=cost, verified_deltas=result.verified_deltas, config=config,
                   extra={"end_stage": result.stage, "expand_event_hash": result.ledger_event["event_hash"]},
                   lock_timeout=lock_timeout)


# ==================================================================================================== Jubilee
@dataclass(frozen=True)
class PointerCheck:
    target_cartridge: str
    relation: str
    status: Literal["ok", "missing", "drifted", "invalid_target", "ambiguous", "id_mismatch"]
    match: Literal["file_sha256", "core_checksum", "none"]
    detail: str

    def as_json(self) -> dict[str, Any]:
        return {"target_cartridge": self.target_cartridge, "relation": self.relation, "status": self.status,
                "match": self.match, "detail": self.detail}


@dataclass(frozen=True)
class CartridgeCheck:
    live_path: str
    status: Literal["verified", "missing", "failed"]
    detail: str
    sha256: str | None
    pointers: tuple[PointerCheck, ...]
    pruned: int
    archive_path: str | None

    def as_json(self) -> dict[str, Any]:
        return {"live_path": self.live_path, "status": self.status, "detail": self.detail, "sha256": self.sha256,
                "pointers": [p.as_json() for p in self.pointers], "pruned": self.pruned,
                "archive_file": os.path.basename(self.archive_path) if self.archive_path else None}


@dataclass(frozen=True)
class JubileeReport:
    status: Literal["OK", "DEGRADED"]
    ledger_head_seq_before: int
    cartridges: tuple[CartridgeCheck, ...]
    event: LedgerRow
    duplicate_cartridge_ids: Mapping[str, tuple[str, ...]] = field(default_factory=dict)


def _claimed_cartridge_id(path: str) -> str | None:
    """The ``cartridge_id`` an unverified tracked file claims: used only to refuse pointers to it, never to trust."""
    try:
        return parse_cartridge_bytes(read_regular_bytes(path, max_bytes=MAX_CARTRIDGE_BYTES))["ren"]["cartridge_id"]
    except (IntegrityError, OSError, ValueError, KeyError, TypeError):
        return None


def _check_pointers(cartridge: Cartridge, by_id: Mapping[str, tuple[str, str, str]],
                    pointer_dir: str | None, *, ambiguous: Mapping[str, tuple[str, ...]] | None = None,
                    failed_ids: frozenset[str] = frozenset(),
                    untrusted_keys: frozenset[str] = frozenset()) -> list[PointerCheck]:
    """``ambiguous``: ids claimed by several tracked paths; ``failed_ids`` / ``untrusted_keys``: ids and
    normcased paths of tracked cartridges that failed ``verify_live`` (never resolved through ``pointer_dir``)."""
    out: list[PointerCheck] = []
    for p in cartridge["pointers"]:
        target, relation, expected = p["target_cartridge"], p["relation"], p["sha256"]
        if ambiguous and target in ambiguous:
            out.append(PointerCheck(target, relation, "ambiguous", "none",
                                    f"cartridge_id is claimed by {len(ambiguous[target])} tracked paths: "
                                    + ", ".join(ambiguous[target])[:300]))
            continue
        if target in failed_ids:
            out.append(PointerCheck(target, relation, "invalid_target", "none",
                                    "the tracked cartridge with this id failed verify_live; the pointer_dir fallback "
                                    "is not used"))
            continue
        found = by_id.get(target)
        if found is None and pointer_dir is not None:
            if any(sep in target for sep in ("/", "\\")) or target.startswith(".") or os.path.splitdrive(target)[0]:
                out.append(PointerCheck(target, relation, "invalid_target", "none",
                                        "target id is not a plain file stem"))
                continue
            candidate = os.path.join(pointer_dir, f"{target}.saturn.json")
            if os.path.normcase(canonical_live_path(candidate)) in untrusted_keys:
                out.append(PointerCheck(target, relation, "invalid_target", "none",
                                        f"{candidate} is a tracked live path that failed verify_live; the raw "
                                        "pointer_dir fallback is not used"))
                continue
            try:
                data = read_regular_bytes(candidate, max_bytes=MAX_CARTRIDGE_BYTES)
                parsed = parse_cartridge_bytes(data)
            except FileNotFoundError:
                parsed = None
            except (IntegrityError, OSError) as e:
                out.append(PointerCheck(target, relation, "invalid_target", "none",
                                        f"{type(e).__name__}: {e}"[:300]))
                continue
            if parsed is not None:
                # The file name is only a lookup hint: the bytes must name the target themselves, or a renamed
                # (or swapped-in) cartridge would satisfy the pointer just by matching its SHA-256.
                claimed = parsed["ren"]["cartridge_id"]
                if claimed != target:
                    out.append(PointerCheck(target, relation, "id_mismatch", "none",
                                            f"{candidate} claims cartridge_id {claimed!r}, not {target!r}"[:300]))
                    continue
                found = (candidate, sha256_hex(data), parsed["core_checksum"])
        if found is None:
            out.append(PointerCheck(target, relation, "missing", "none", "no tracked or on-disk cartridge has this id"))
            continue
        path, file_sha, core = found
        if expected == file_sha:
            out.append(PointerCheck(target, relation, "ok", "file_sha256", path))
        elif expected == core:
            out.append(PointerCheck(target, relation, "ok", "core_checksum", path))
        else:
            out.append(PointerCheck(target, relation, "drifted", "none",
                                    f"{path}: pointer {expected[:16]}.. matches neither file {file_sha[:16]}.. nor "
                                    f"core {core[:16]}.."))
    return out


def _prune(cartridge: Cartridge, cap: int, prior_sha: str) -> tuple[Cartridge, list[CommentaryEntry]]:
    log = cartridge["commentary_log"]
    keep = cap - 1                               # one slot is the Jubilee's own audit note
    pruned, kept = log[:len(log) - keep], log[len(log) - keep:]
    note: CommentaryEntry = {
        "long_count": cartridge["ren"]["long_count"], "type": "audit",
        "note": (f"jubilee: pruned {len(pruned)} commentary entries (long_count {pruned[0]['long_count']}.."
                 f"{pruned[-1]['long_count']}); the full prior bytes (sha256 {prior_sha}) are archived in the Pluto "
                 "vault"),
    }
    updated: Cartridge = {**cartridge, "commentary_log": [*map(dict, kept), note]}  # type: ignore[misc]
    validate_cartridge(updated)
    if updated["core_checksum"] != cartridge["core_checksum"] or \
            updated["core_invariants"] != cartridge["core_invariants"]:
        raise BobError("pruning changed the sealed core")
    return updated, list(pruned)


def run_jubilee(ledger_path: str | os.PathLike[str], *, archive_dir: str | os.PathLike[str],
                retention_cap: int = DEFAULT_RETENTION_CAP, pointer_dir: str | os.PathLike[str] | None = None,
                lock_timeout: float = DEFAULT_LOCK_TIMEOUT_S) -> JubileeReport:
    """Verify chain + tracked cartridges + Ark pointers, prune commentary beyond ``retention_cap``, log a summary.

    A broken chain raises (nothing can be recorded on it). Per-cartridge failures are reported, never pruned,
    and make the summary ``DEGRADED``.
    """
    if type(retention_cap) is not int or retention_cap < 2:
        raise BobError("retention_cap must be an int >= 2 (one slot holds the Jubilee's audit note)")
    live_paths: dict[str, str] = {}

    def visit(row: LedgerRow) -> None:
        if row["event_type"] == "cartridge_created":
            live = row["payload"].get("live_path")
            if isinstance(live, str) and live:
                live_paths.setdefault(os.path.normcase(canonical_live_path(live)), canonical_live_path(live))

    head = verify_chain(ledger_path, visit=visit, lock_timeout=lock_timeout)
    verified: dict[str, tuple[Cartridge, str]] = {}
    checks: dict[str, CartridgeCheck] = {}
    failed_paths_by_id: dict[str, list[str]] = {}
    untrusted_keys: set[str] = set()             # tracked paths that are missing or failed verification
    for key in sorted(live_paths):
        live = live_paths[key]
        try:
            lv = verify_live(live, ledger_path, lock_timeout=lock_timeout)
            vc = read_verified_cartridge(live)
            if vc.file_sha256 != lv.sha256:
                raise BobError("file changed between verification and read")
            verified[live] = (vc.cartridge, vc.file_sha256)
        except FileNotFoundError:
            untrusted_keys.add(key)
            checks[live] = CartridgeCheck(live, "missing", "tracked live file is missing", None, (), 0, None)
        except (IntegrityError, OSError) as e:
            untrusted_keys.add(key)
            checks[live] = CartridgeCheck(live, "failed", f"{type(e).__name__}: {e}"[:500], None, (), 0, None)
            claimed = _claimed_cartridge_id(live)
            if claimed is not None:
                failed_paths_by_id.setdefault(claimed, []).append(live)

    paths_by_id: dict[str, list[str]] = {}
    for path, (c, _) in verified.items():
        paths_by_id.setdefault(c["ren"]["cartridge_id"], []).append(path)
    for cid, paths in failed_paths_by_id.items():
        paths_by_id.setdefault(cid, []).extend(paths)
    duplicates = {cid: tuple(sorted(paths, key=os.path.normcase))
                  for cid, paths in sorted(paths_by_id.items()) if len(paths) > 1}
    by_id = {c["ren"]["cartridge_id"]: (path, sha, c["core_checksum"]) for path, (c, sha) in verified.items()
             if c["ren"]["cartridge_id"] not in duplicates}   # never silently last-wins
    failed_ids = frozenset(failed_paths_by_id)
    untrusted = frozenset(untrusted_keys)
    folder = None if pointer_dir is None else os.fspath(pointer_dir)
    for live, (cartridge, sha) in verified.items():
        pointers = tuple(_check_pointers(cartridge, by_id, folder, ambiguous=duplicates, failed_ids=failed_ids,
                                         untrusted_keys=untrusted))
        pruned_n, archive_path, status, detail = 0, None, "verified", "ok"
        if len(cartridge["commentary_log"]) > retention_cap:
            try:
                updated, pruned = _prune(cartridge, retention_cap, sha)
                long_count = max(cartridge["ren"]["long_count"],
                                 verify_chain(ledger_path, lock_timeout=lock_timeout).long_count)
                receipt = archive_and_replace(
                    live, serialize_cartridge(updated), ledger_path, long_count,
                    {"stage": "bob.jubilee", "pruned_count": len(pruned), "retention_cap": retention_cap,
                     "prior_sha256": sha}, archive_dir=archive_dir, transition_event="commentary_appended",
                    validate_new=parse_cartridge_bytes, lock_timeout=lock_timeout, expected_prior_sha256=sha)
                archived = parse_cartridge_bytes(read_regular_bytes(receipt.archive_path,
                                                                    max_bytes=MAX_CARTRIDGE_BYTES))
                if archived["commentary_log"][:len(pruned)] != pruned:
                    raise BobError("archive does not hold the pruned commentary entries")
                after = read_verified_cartridge(live).cartridge
                if after["core_checksum"] != cartridge["core_checksum"]:
                    raise BobError("core_checksum changed across the Jubilee prune")
                pruned_n, archive_path = len(pruned), receipt.archive_path
                detail = f"pruned {pruned_n} commentary entries"
            except (IntegrityError, OSError) as e:
                status, detail = "failed", f"prune refused: {type(e).__name__}: {e}"[:500]
        checks[live] = CartridgeCheck(live, status, detail, sha, pointers, pruned_n, archive_path)

    ordered = tuple(checks[p] for p in sorted(checks, key=os.path.normcase))
    degraded = bool(duplicates) or any(c.status != "verified" for c in ordered) or any(
        p.status != "ok" for c in ordered for p in c.pointers)
    summary = {
        "stage": "bob.jubilee", "status": "DEGRADED" if degraded else "OK", "ledger_head_seq_before": head.seq,
        "ledger_head_hash_before": head.event_hash, "retention_cap": retention_cap,
        "cartridges": [c.as_json() for c in ordered],
        "duplicate_cartridge_ids": {cid: list(paths) for cid, paths in duplicates.items()},
        "counts": {
            "duplicate_cartridge_ids": len(duplicates),
            "tracked": len(ordered), "verified": sum(c.status == "verified" for c in ordered),
            "missing": sum(c.status == "missing" for c in ordered),
            "failed": sum(c.status == "failed" for c in ordered),
            "pointers_ok": sum(p.status == "ok" for c in ordered for p in c.pointers),
            "pointers_flagged": sum(p.status != "ok" for c in ordered for p in c.pointers),
            "commentary_pruned": sum(c.pruned for c in ordered),
        },
    }
    with open_ledger(ledger_path, lock_timeout=lock_timeout) as writer:
        floor = max((c["ren"]["long_count"] for c, _ in verified.values()), default=0)
        row = writer.append("jubilee_completed", summary, long_count=max(floor, writer.head.long_count))
    return JubileeReport("DEGRADED" if degraded else "OK", head.seq, ordered, row, duplicates)
