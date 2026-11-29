"""Neptune ledger: append-only, hash-chained JSONL event log (zero silent erasures).

why= tamper-evident record of every transition.

Format (``neptune/ledger.jsonl``): UTF-8, LF-only, one canonical JSON object per line (sorted keys, compact
separators, ``ensure_ascii=False``, ``allow_nan=False``), and a final LF after every row. Each row has exactly:

``seq`` (1-based, gap-free), ``long_count`` (non-decreasing), ``timestamp_utc``, ``event_type``, ``payload``
(a JSON object), ``prev_hash`` (``"GENESIS"`` on seq 1, else the previous ``event_hash``) and ``event_hash``
(SHA-256 of the canonical row without ``event_hash``).

``verify_chain`` fails closed on any byte edit, re-formatting, CR/CRLF, a torn or blank line, a sequence gap or
reorder, a ``long_count`` regression and a hash break. Removing **whole trailing rows** (or the whole file) leaves a
shorter chain that is internally valid; it is detected only against an anchor recorded outside the file
(``ChainAnchor``). Like every hash chain without signatures, a writer that can rewrite the file can also recompute
every hash, so the chain is tamper-evident against accidents and naive edits, not against a deliberate forger.

Appends run under an exclusive OS lock (``fcntl.flock`` on POSIX; an ``msvcrt.locking`` byte lock placed beyond
the data on Windows so that readers are never blocked) and re-verify the whole chain through the locked fd before
writing, so two writers cannot fork the chain and nothing is ever appended to a broken ledger.
"""
from __future__ import annotations

import contextlib
import copy
import errno
import os
import time
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final, Literal, TypedDict, cast

from schemas.primitives import (
    MAX_LONG_COUNT, IntegrityError, canonical_json_bytes, ensure_json_value, open_regular_fd, read_fd_all, require_int,
    require_sha256_hex, require_utc_timestamp, sha256_hex, strict_json_loads, utc_now, write_all,
)

if os.name == "nt":
    import msvcrt
else:
    import fcntl

__all__ = [
    "EVENT_TYPES", "GENESIS", "DEFAULT_LEDGER_PATH", "MAX_LEDGER_BYTES", "MAX_ROW_BYTES",
    "LedgerError", "LedgerLockTimeout", "LedgerRow", "ChainHead", "ChainAnchor", "LedgerWriter", "RowVisitor",
    "compute_event_hash", "encode_row", "verify_chain_bytes", "verify_chain", "open_ledger", "append_event",
]

# Phase 2A added the last four (Earth/Bob observations). They are additive and never tracked by Pluto's live-path
# replay (``pluto.archive._TRACKED_EVENTS`` is unchanged), so they cannot alter a committed cartridge version.
EventType = Literal["honest_null", "cartridge_created", "cartridge_evolved", "commentary_appended",
                    "archive_created", "verification_failed", "expand_passed", "telemetry_recorded",
                    "circuit_breaker_tripped", "jubilee_completed"]
EVENT_TYPES: Final[frozenset[str]] = frozenset({"honest_null", "cartridge_created", "cartridge_evolved",
                                                "commentary_appended", "archive_created",
                                                "verification_failed", "expand_passed", "telemetry_recorded",
                                                "circuit_breaker_tripped", "jubilee_completed"})
GENESIS: Final = "GENESIS"
DEFAULT_LEDGER_PATH: Final = Path(__file__).resolve().parent / "ledger.jsonl"
MAX_LEDGER_BYTES: Final = 1 << 30                # 1 GiB; also keeps the Windows lock byte beyond any data
MAX_ROW_BYTES: Final = 1 << 20
DEFAULT_LOCK_TIMEOUT_S: Final = 10.0
_LOCK_OFFSET: Final = 0x7FFFFFF0                 # > MAX_LEDGER_BYTES and inside msvcrt's 32-bit offset range
_LOCK_BUSY: Final = frozenset(e for e in (errno.EACCES, errno.EAGAIN, getattr(errno, "EDEADLK", None),
                                          getattr(errno, "EDEADLOCK", None)) if e is not None)
_ROW_KEYS: Final = frozenset({"seq", "long_count", "timestamp_utc", "event_type", "payload", "prev_hash",
                              "event_hash"})


class LedgerError(IntegrityError):
    """The ledger chain is broken, or an append would break it."""


class LedgerLockTimeout(TimeoutError):
    """Another writer held the ledger lock for longer than the timeout."""


class LedgerRow(TypedDict):
    seq: int
    long_count: int
    timestamp_utc: str
    event_type: EventType
    payload: dict[str, Any]
    prev_hash: str
    event_hash: str


@dataclass(frozen=True)
class ChainHead:
    """The verified tip of a chain. An empty chain has ``seq == 0`` and ``event_hash == GENESIS``."""
    seq: int
    event_hash: str
    long_count: int


@dataclass(frozen=True)
class ChainAnchor:
    """An externally recorded (seq, event_hash) pair; a chain that no longer contains it was truncated or forked."""
    seq: int
    event_hash: str


_EMPTY: Final = ChainHead(seq=0, event_hash=GENESIS, long_count=0)


# ------------------------------------------------------------------------------------------------ row helpers
def compute_event_hash(row: Mapping[str, Any]) -> str:
    """SHA-256 of the canonical JSON of ``row`` with any ``event_hash`` key removed."""
    return sha256_hex(canonical_json_bytes({k: v for k, v in row.items() if k != "event_hash"}))


def encode_row(row: Mapping[str, Any]) -> bytes:
    """The exact on-disk bytes of a row: canonical JSON plus one LF."""
    return canonical_json_bytes(dict(row)) + b"\n"


def _check_row(row: object, line_no: int, prev: ChainHead) -> LedgerRow:
    where = f"ledger line {line_no}"
    if not isinstance(row, dict):
        raise LedgerError(f"{where}: expected a JSON object")
    missing, unknown = _ROW_KEYS - row.keys(), row.keys() - _ROW_KEYS
    if missing or unknown:
        raise LedgerError(f"{where}: missing keys {sorted(missing)}, unknown keys {sorted(unknown)}")
    try:
        seq = require_int(row["seq"], f"{where}.seq")
        long_count = require_int(row["long_count"], f"{where}.long_count", minimum=0, maximum=MAX_LONG_COUNT)
        require_utc_timestamp(row["timestamp_utc"], f"{where}.timestamp_utc")
        claimed = require_sha256_hex(row["event_hash"], f"{where}.event_hash")
    except LedgerError:
        raise
    except IntegrityError as e:
        raise LedgerError(str(e)) from e
    if seq != prev.seq + 1:
        raise LedgerError(f"{where}: seq {seq} where {prev.seq + 1} was expected (gap, reorder or deletion)")
    if long_count < prev.long_count:
        raise LedgerError(f"{where}: long_count {long_count} regresses below {prev.long_count}")
    if not isinstance(row["event_type"], str) or row["event_type"] not in EVENT_TYPES:
        raise LedgerError(f"{where}: unknown event_type {row['event_type']!r}")
    if not isinstance(row["payload"], dict):
        raise LedgerError(f"{where}: payload must be a JSON object")
    if row["prev_hash"] != prev.event_hash:
        raise LedgerError(f"{where}: prev_hash does not match the previous row's event_hash (chain break)")
    if compute_event_hash(row) != claimed:
        raise LedgerError(f"{where}: event_hash does not match the row content (row edited)")
    return cast(LedgerRow, row)


RowVisitor = Callable[[LedgerRow], None]


def verify_chain_bytes(data: bytes, *, anchor: ChainAnchor | None = None,
                       visit: RowVisitor | None = None) -> ChainHead:
    """Verify complete ledger bytes and return the head; raise ``LedgerError`` on the first defect.

    ``visit`` (if given) is called with each row once that row has fully verified, in chain order; a caller
    must discard whatever it gathered if this function then raises. It must not mutate the row.
    """
    if len(data) > MAX_LEDGER_BYTES:
        raise LedgerError(f"ledger is larger than the {MAX_LEDGER_BYTES}-byte cap")
    head = _EMPTY
    anchored_hash: str | None = None
    if data:
        if not data.endswith(b"\n"):
            raise LedgerError("ledger does not end with LF: the final line is torn (interrupted append)")
        for line_no, raw in enumerate(data[:-1].split(b"\n"), start=1):
            if b"\r" in raw:
                raise LedgerError(f"ledger line {line_no}: CR byte found (CRLF line ending or an edit)")
            if not raw:
                raise LedgerError(f"ledger line {line_no}: blank line")
            try:
                parsed = strict_json_loads(raw, f"ledger line {line_no}")
            except IntegrityError as e:
                raise LedgerError(f"{e} (torn or edited line)") from e
            row = _check_row(parsed, line_no, head)
            try:
                canonical = encode_row(row)
            except IntegrityError as e:
                raise LedgerError(f"ledger line {line_no}: {e}") from e
            if canonical != raw + b"\n":
                raise LedgerError(f"ledger line {line_no}: bytes are not the canonical encoding (re-formatted "
                                  "or edited)")
            if anchor is not None and row["seq"] == anchor.seq:
                anchored_hash = row["event_hash"]
            head = ChainHead(seq=row["seq"], event_hash=row["event_hash"], long_count=row["long_count"])
            if visit is not None:
                visit(row)
    if anchor is not None and (anchored_hash is None or anchored_hash != anchor.event_hash):
        raise LedgerError(f"ledger no longer contains anchor seq {anchor.seq} ({anchor.event_hash}): "
                          f"truncated, replaced or forked (chain has {head.seq} rows)")
    return head


# ---------------------------------------------------------------------------------------------- OS file lock
def _lock(fd: int, timeout: float) -> None:
    deadline = time.monotonic() + timeout
    while True:
        try:
            if os.name == "nt":
                os.lseek(fd, _LOCK_OFFSET, os.SEEK_SET)
                msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
            else:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return
        except OSError as e:
            if e.errno not in _LOCK_BUSY:
                raise
            if time.monotonic() >= deadline:
                raise LedgerLockTimeout(f"ledger lock still held by another writer after {timeout} s") from e
            time.sleep(0.05)


def _unlock(fd: int) -> None:
    if os.name == "nt":
        os.lseek(fd, _LOCK_OFFSET, os.SEEK_SET)
        msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
    else:
        fcntl.flock(fd, fcntl.LOCK_UN)


# ------------------------------------------------------------------------------------------------- read/write
def verify_chain(path: str | os.PathLike[str] = DEFAULT_LEDGER_PATH, *, anchor: ChainAnchor | None = None,
                 lock_timeout: float = DEFAULT_LOCK_TIMEOUT_S, visit: RowVisitor | None = None) -> ChainHead:
    """Verify the ledger at ``path`` (under the lock, so a concurrent append is never seen half-written).

    A missing ledger is an empty chain, unless an ``anchor`` says rows existed. Nothing is ever written.
    """
    try:
        fd = open_regular_fd(path)
    except FileNotFoundError:
        return verify_chain_bytes(b"", anchor=anchor, visit=visit)
    try:
        _lock(fd, lock_timeout)
        try:
            data = read_fd_all(fd, max_bytes=MAX_LEDGER_BYTES, where=os.fspath(path))
        finally:
            _unlock(fd)
    except IntegrityError as e:
        raise LedgerError(str(e)) from e
    finally:
        os.close(fd)
    return verify_chain_bytes(data, anchor=anchor, visit=visit)


class LedgerWriter:
    """Appends to a verified, locked ledger. Obtain one only through ``open_ledger``.

    A write or fsync that fails (or is interrupted) may have left a partial or unsynced row on disk, so the
    in-memory head no longer describes the file: the writer is then *poisoned* and refuses every later append.
    The fd and lock are still released normally by ``open_ledger``; re-open the ledger to re-verify the chain.
    """

    def __init__(self, fd: int, head: ChainHead, size: int) -> None:
        self._fd: int | None = fd
        self._head = head
        self._size = size
        self._poisoned = False

    @property
    def head(self) -> ChainHead:
        return self._head

    def append(self, event_type: EventType, payload: Mapping[str, Any], *, long_count: int,
               timestamp_utc: str | None = None) -> LedgerRow:
        """Append one row, fsync it, and return a copy of the row written."""
        if self._fd is None:
            raise LedgerError("ledger writer is closed")
        if self._poisoned:
            raise LedgerError("ledger writer is poisoned: an earlier write or fsync failed, so the file may hold a "
                              "partial or unsynced row; close it and re-open the ledger to re-verify the chain")
        if not isinstance(event_type, str) or event_type not in EVENT_TYPES:
            raise LedgerError(f"unknown event_type {event_type!r}; expected one of {sorted(EVENT_TYPES)}")
        if not isinstance(payload, dict):
            raise LedgerError("payload must be a JSON object (dict)")
        stamp = utc_now() if timestamp_utc is None else timestamp_utc
        try:
            ensure_json_value(payload, "payload")
            require_int(long_count, "long_count", minimum=0, maximum=MAX_LONG_COUNT)
            require_utc_timestamp(stamp, "timestamp_utc")
            if long_count < self._head.long_count:
                raise LedgerError(f"long_count {long_count} would regress below the ledger head's "
                                  f"{self._head.long_count}")
            body: dict[str, Any] = {
                "seq": self._head.seq + 1, "long_count": long_count, "timestamp_utc": stamp,
                "event_type": event_type, "payload": copy.deepcopy(payload), "prev_hash": self._head.event_hash,
            }
            # The row adds one nesting level above the payload, so these can still fail (e.g. depth): keep them
            # inside the try so every refusal surfaces as LedgerError.
            body["event_hash"] = compute_event_hash(body)
            line = encode_row(body)
        except LedgerError:
            raise
        except IntegrityError as e:
            raise LedgerError(str(e)) from e
        if len(line) > MAX_ROW_BYTES:
            raise LedgerError(f"row is {len(line)} bytes, above the {MAX_ROW_BYTES}-byte cap")
        if self._size + len(line) > MAX_LEDGER_BYTES:
            raise LedgerError(f"append would grow the ledger past the {MAX_LEDGER_BYTES}-byte cap")
        try:
            write_all(self._fd, line)            # O_APPEND | O_BINARY: exactly these bytes land at the end
            os.fsync(self._fd)
        except BaseException:
            self._poisoned = True                # keep self._fd: open_ledger still unlocks and closes it
            raise
        row = cast(LedgerRow, body)
        self._size += len(line)
        self._head = ChainHead(seq=row["seq"], event_hash=row["event_hash"], long_count=long_count)
        return copy.deepcopy(row)

    def _close(self) -> None:
        self._fd = None


@contextlib.contextmanager
def open_ledger(path: str | os.PathLike[str] = DEFAULT_LEDGER_PATH, *, anchor: ChainAnchor | None = None,
                lock_timeout: float = DEFAULT_LOCK_TIMEOUT_S,
                visit: RowVisitor | None = None) -> Iterator[LedgerWriter]:
    """Lock the ledger (creating an empty one if absent), verify the full chain, and yield a writer.

    The parent directory must already exist. Nothing is written unless the existing chain verifies. ``visit``
    sees every verified row (see ``verify_chain_bytes``) before the writer is yielded, under the same lock.
    """
    fd = open_regular_fd(path, append=True)
    try:
        _lock(fd, lock_timeout)
        try:
            try:
                data = read_fd_all(fd, max_bytes=MAX_LEDGER_BYTES, where=os.fspath(path))
            except IntegrityError as e:
                raise LedgerError(str(e)) from e
            writer = LedgerWriter(fd, verify_chain_bytes(data, anchor=anchor, visit=visit), len(data))
            try:
                yield writer
            finally:
                writer._close()
        finally:
            _unlock(fd)
    finally:
        os.close(fd)


def append_event(path: str | os.PathLike[str], event_type: EventType, payload: Mapping[str, Any], *,
                 long_count: int, timestamp_utc: str | None = None, anchor: ChainAnchor | None = None,
                 lock_timeout: float = DEFAULT_LOCK_TIMEOUT_S) -> LedgerRow:
    """Verify the chain, append one event, fsync, and return the row written."""
    try:                                         # refuse an out-of-range long_count before the ledger is created
        require_int(long_count, "long_count", minimum=0, maximum=MAX_LONG_COUNT)
    except IntegrityError as e:
        raise LedgerError(str(e)) from e
    with open_ledger(path, anchor=anchor, lock_timeout=lock_timeout) as writer:
        return writer.append(event_type, payload, long_count=long_count, timestamp_utc=timestamp_utc)
