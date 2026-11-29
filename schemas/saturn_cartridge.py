"""Saturn cartridge: Tier 2 model-agnostic memory cartridge and the deterministic Barzakh validator.

why= checksummed core, append-only commentary.

Source: "Sol Fractal AI — Cross-Cultural Architecture Blueprint" Sec 6.3 and 6.8 step 1, as tightened by the
Phase 1 build brief. A cartridge strictly separates:

* the **immutable checksummed core** — ``core_invariants``, sealed by ``core_checksum`` (SHA-256 of the canonical
  JSON of ``core_invariants`` only), and
* the **append-only commentary layer** — ``commentary_log``, which is outside the checksum.

``ren``, ``isnad``, ``state_vector`` and ``pointers`` are validated for shape but are **not** covered by
``core_checksum`` (the spec seals only ``core_invariants``). The checksum detects accidental or naive edits; like
the reduce/regrow seals it is not a signature, because anyone able to edit a cartridge can recompute it. The
validator cannot judge whether an invariant is truly prime, non-overlapping or falsifiable: those are review
obligations, not machine-checked facts.

Every helper is pure: inputs are never mutated and results share no mutable objects with them.
"""
from __future__ import annotations

import copy
import json
import os
from collections.abc import Iterable, Mapping
from typing import Final, Literal, NamedTuple, TypedDict, cast

from schemas.primitives import (
    MAX_LONG_COUNT, IntegrityError, canonical_json_bytes, ensure_json_value, read_regular_bytes, require_int,
    require_sha256_hex, require_text, require_utc_timestamp, sha256_hex, strict_json_loads,
)

__all__ = [
    "SCHEMA_VERSION", "COMMENTARY_TYPES", "MAX_CARTRIDGE_BYTES", "BarzakhError",
    "Ren", "Isnad", "StateVector", "Pointer", "CommentaryEntry", "Cartridge", "VerifiedCartridge",
    "compute_core_checksum", "validate_cartridge", "create_cartridge", "serialize_cartridge",
    "parse_cartridge_bytes", "read_verified_cartridge", "append_commentary", "evolve_core",
]

SCHEMA_VERSION: Final = "1.0"
CommentaryType = Literal["audit", "kintsugi_regression", "empirical_override"]
COMMENTARY_TYPES: Final[frozenset[str]] = frozenset({"audit", "kintsugi_regression", "empirical_override"})
MAX_CARTRIDGE_BYTES: Final = 1 << 20             # 1 MiB: a cartridge holds invariants, never transcripts

_TOP_KEYS: Final = frozenset({"ren", "isnad", "core_invariants", "core_checksum", "state_vector", "pointers",
                              "commentary_log"})
_REN_KEYS: Final = frozenset({"cartridge_id", "domain", "schema_version", "long_count"})
_ISNAD_KEYS: Final = frozenset({"origin_model", "git_commit", "timestamp_utc", "test_run_id", "verified_by"})
_STATE_KEYS: Final = frozenset({"flags_8bit", "unknown_slots"})
_POINTER_KEYS: Final = frozenset({"target_cartridge", "sha256", "relation"})
_COMMENTARY_KEYS: Final = frozenset({"long_count", "type", "note"})


class BarzakhError(IntegrityError):
    """A cartridge failed the Barzakh membrane: wrong shape, wrong type, non-finite value or checksum mismatch."""


class Ren(TypedDict):
    cartridge_id: str
    domain: str
    schema_version: Literal["1.0"]
    long_count: int


class Isnad(TypedDict):
    origin_model: str
    git_commit: str
    timestamp_utc: str
    test_run_id: str
    verified_by: str


class StateVector(TypedDict):
    flags_8bit: int
    unknown_slots: list[str]


class Pointer(TypedDict):
    target_cartridge: str
    sha256: str
    relation: str


class CommentaryEntry(TypedDict):
    long_count: int
    type: CommentaryType
    note: str


class Cartridge(TypedDict):
    ren: Ren
    isnad: Isnad
    core_invariants: list[str]
    core_checksum: str
    state_vector: StateVector
    pointers: list[Pointer]
    commentary_log: list[CommentaryEntry]


class VerifiedCartridge(NamedTuple):
    cartridge: Cartridge
    file_sha256: str                             # SHA-256 of the exact bytes that were parsed
    size: int


# --------------------------------------------------------------------------------------------- section checks
def _require_exact_object(value: object, where: str, keys: frozenset[str]) -> Mapping[str, object]:
    if not isinstance(value, dict):
        raise BarzakhError(f"{where}: expected an object, got {type(value).__name__}")
    missing = keys - value.keys()
    unknown = value.keys() - keys
    if missing or unknown:
        raise BarzakhError(f"{where}: missing keys {sorted(missing)}, unknown keys "
                           f"{sorted(repr(k) for k in unknown)}")
    return cast(Mapping[str, object], value)


def _require_list(value: object, where: str) -> list[object]:
    if not isinstance(value, list):
        raise BarzakhError(f"{where}: expected a list, got {type(value).__name__}")
    return value


def _check_ren(value: object) -> int:
    ren = _require_exact_object(value, "ren", _REN_KEYS)
    require_text(ren["cartridge_id"], "ren.cartridge_id")
    require_text(ren["domain"], "ren.domain")
    if not isinstance(ren["schema_version"], str) or ren["schema_version"] != SCHEMA_VERSION:
        raise BarzakhError(f"ren.schema_version: expected {SCHEMA_VERSION!r}, got {ren['schema_version']!r}")
    return require_int(ren["long_count"], "ren.long_count", minimum=0, maximum=MAX_LONG_COUNT)


def _check_isnad(value: object) -> None:
    isnad = _require_exact_object(value, "isnad", _ISNAD_KEYS)
    for key in ("origin_model", "git_commit", "test_run_id", "verified_by"):
        require_text(isnad[key], f"isnad.{key}")
    require_utc_timestamp(isnad["timestamp_utc"], "isnad.timestamp_utc")


def _check_invariants(value: object) -> list[str]:
    items = _require_list(value, "core_invariants")
    if not items:
        raise BarzakhError("core_invariants: at least one invariant is required")
    seen: set[str] = set()
    for i, item in enumerate(items):
        text = require_text(item, f"core_invariants[{i}]")
        if text in seen:
            raise BarzakhError(f"core_invariants[{i}]: exact duplicate of an earlier invariant")
        seen.add(text)
    return cast(list[str], items)


def _check_state_vector(value: object) -> None:
    state = _require_exact_object(value, "state_vector", _STATE_KEYS)
    require_int(state["flags_8bit"], "state_vector.flags_8bit", minimum=0, maximum=255)
    for i, slot in enumerate(_require_list(state["unknown_slots"], "state_vector.unknown_slots")):
        require_text(slot, f"state_vector.unknown_slots[{i}]")


def _check_pointers(value: object) -> None:
    for i, item in enumerate(_require_list(value, "pointers")):
        pointer = _require_exact_object(item, f"pointers[{i}]", _POINTER_KEYS)
        require_text(pointer["target_cartridge"], f"pointers[{i}].target_cartridge")
        require_sha256_hex(pointer["sha256"], f"pointers[{i}].sha256")
        require_text(pointer["relation"], f"pointers[{i}].relation")


def _check_commentary_entry(value: object, where: str, *, floor: int, ceiling: int) -> int:
    entry = _require_exact_object(value, where, _COMMENTARY_KEYS)
    long_count = require_int(entry["long_count"], f"{where}.long_count", minimum=0, maximum=MAX_LONG_COUNT)
    if long_count < floor:
        raise BarzakhError(f"{where}.long_count: {long_count} regresses below the previous entry's {floor} "
                           "(commentary is append-only and non-decreasing)")
    if long_count > ceiling:
        raise BarzakhError(f"{where}.long_count: {long_count} is ahead of ren.long_count {ceiling} "
                           "(commentary cannot annotate a future epoch)")
    if not isinstance(entry["type"], str) or entry["type"] not in COMMENTARY_TYPES:
        raise BarzakhError(f"{where}.type: {entry['type']!r} is not one of {sorted(COMMENTARY_TYPES)}")
    require_text(entry["note"], f"{where}.note", trimmed=False)
    return long_count


def _check_commentary_log(value: object, ren_long_count: int) -> int:
    floor = 0
    for i, item in enumerate(_require_list(value, "commentary_log")):
        floor = _check_commentary_entry(item, f"commentary_log[{i}]", floor=floor, ceiling=ren_long_count)
    return floor


# ------------------------------------------------------------------------------------------------ public API
def compute_core_checksum(core_invariants: Iterable[str]) -> str:
    """SHA-256 hex of the canonical UTF-8 JSON of the invariant list (order is part of the sealed core)."""
    items = list(core_invariants)
    try:
        _check_invariants(items)
        return sha256_hex(canonical_json_bytes(items))
    except BarzakhError:
        raise
    except IntegrityError as e:
        raise BarzakhError(str(e)) from e


def validate_cartridge(cartridge: object) -> None:
    """The Barzakh membrane: raise ``BarzakhError`` unless ``cartridge`` is an exact, valid Saturn cartridge.

    Rejects unknown or missing keys at every level, ``bool`` where an ``int`` is required, NaN/Infinity anywhere,
    out-of-range ``flags_8bit``, malformed digests and timestamps, and any ``core_checksum`` mismatch.
    """
    try:
        top = _require_exact_object(cartridge, "cartridge", _TOP_KEYS)
        ensure_json_value(top, "cartridge")
        ren_long_count = _check_ren(top["ren"])
        _check_isnad(top["isnad"])
        invariants = _check_invariants(top["core_invariants"])
        claimed = require_sha256_hex(top["core_checksum"], "core_checksum")
        _check_state_vector(top["state_vector"])
        _check_pointers(top["pointers"])
        _check_commentary_log(top["commentary_log"], ren_long_count)
        actual = sha256_hex(canonical_json_bytes(invariants))
    except BarzakhError:
        raise
    except IntegrityError as e:
        raise BarzakhError(str(e)) from e
    if claimed != actual:
        raise BarzakhError(f"core_checksum mismatch: stored {claimed}, computed {actual} (core edited or tampered)")


def create_cartridge(*, ren: Ren, isnad: Isnad, core_invariants: Iterable[str], state_vector: StateVector,
                     pointers: Iterable[Pointer] = (), commentary_log: Iterable[CommentaryEntry] = ()) -> Cartridge:
    """Build a new cartridge (the ``core_checksum`` is computed here) and pass it through the Barzakh membrane."""
    invariants = copy.deepcopy(list(core_invariants))
    cartridge = cast(Cartridge, {
        "ren": copy.deepcopy(ren),
        "isnad": copy.deepcopy(isnad),
        "core_invariants": invariants,
        "core_checksum": compute_core_checksum(invariants),
        "state_vector": copy.deepcopy(state_vector),
        "pointers": copy.deepcopy(list(pointers)),
        "commentary_log": copy.deepcopy(list(commentary_log)),
    })
    validate_cartridge(cartridge)
    return cartridge


def serialize_cartridge(cartridge: Cartridge) -> bytes:
    """Validated, deterministic file bytes: sorted keys, two-space indent, UTF-8, a single trailing LF."""
    validate_cartridge(cartridge)
    text = json.dumps(cartridge, indent=2, sort_keys=True, ensure_ascii=False, allow_nan=False)
    return (text + "\n").encode("utf-8")


def parse_cartridge_bytes(data: bytes) -> Cartridge:
    """Parse strict JSON bytes (no BOM, NaN, Infinity or duplicate keys) and validate them as a cartridge."""
    try:
        obj = strict_json_loads(data, "cartridge")
    except IntegrityError as e:
        raise BarzakhError(str(e)) from e
    validate_cartridge(obj)
    return cast(Cartridge, obj)


def read_verified_cartridge(path: str | os.PathLike[str], *,
                            max_bytes: int = MAX_CARTRIDGE_BYTES) -> VerifiedCartridge:
    """Read a cartridge once through the regular-file guard: bytes -> SHA-256 -> strict JSON -> Barzakh.

    Symlinks, directories, devices and identity swaps raise ``UnsafeFileError`` (an ``OSError``); a missing
    file raises ``FileNotFoundError``; any content defect raises ``BarzakhError``.
    """
    try:
        data = read_regular_bytes(path, max_bytes=max_bytes)
    except IntegrityError as e:                  # the size cap
        raise BarzakhError(str(e)) from e
    return VerifiedCartridge(parse_cartridge_bytes(data), sha256_hex(data), len(data))


def append_commentary(cartridge: Cartridge, entry: CommentaryEntry) -> Cartridge:
    """Return a new cartridge with ``entry`` appended; the core and ``core_checksum`` are left byte-identical."""
    validate_cartridge(cartridge)
    result = copy.deepcopy(cartridge)
    result["commentary_log"].append(copy.deepcopy(entry))
    validate_cartridge(result)
    if result["core_checksum"] != cartridge["core_checksum"]:      # defensive: the core is never touched here
        raise BarzakhError("append_commentary changed core_checksum")
    return result


def evolve_core(cartridge: Cartridge, new_invariants: Iterable[str], new_isnad: Isnad) -> Cartridge:
    """Return a new cartridge at ``ren.long_count + 1`` with new invariants, new provenance and a new checksum.

    The commentary history is carried over unchanged. Superseded cartridges are preserved by persisting the
    result through ``pluto.archive.archive_and_replace``, never by overwriting the live file directly.
    """
    validate_cartridge(cartridge)
    result = copy.deepcopy(cartridge)
    invariants = copy.deepcopy(list(new_invariants))
    result["ren"]["long_count"] = cartridge["ren"]["long_count"] + 1
    result["isnad"] = copy.deepcopy(new_isnad)
    result["core_invariants"] = invariants
    result["core_checksum"] = compute_core_checksum(invariants)
    validate_cartridge(result)
    return result
