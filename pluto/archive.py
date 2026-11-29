"""Pluto archive: immutable archive-before-replace store (zero silent erasures).

why= prior bytes preserved before replacement.

``archive_and_replace`` runs entirely under the Neptune ledger lock, after the chain has verified:

1. read the live file once through the regular-file guard and hash it;
2. create a content-addressed, timestamped archive copy in ``archive_dir`` with ``O_CREAT | O_EXCL`` (an existing
   archive path is **never** overwritten), fsync it, mark it read-only, and re-read it to verify its SHA-256;
3. append ``archive_created`` to the ledger;
4. write the new bytes to an fsynced sibling temp file and verify them, re-hash the live file to make sure it
   did not change since step 1, and only then atomically ``os.replace`` it;
5. re-read the live file to verify the new SHA-256, and append the transition event (``cartridge_evolved`` or
   ``commentary_appended``), which carries the ``archive_created`` row's ``event_hash`` as its pair link.

Any failure after the chain verified appends a ``verification_failed`` row before the error propagates, so a
refused or interrupted operation is itself on the record. A crash between steps leaves a state the ledger and
archive can diagnose (an archive without a transition, or a live hash that does not match the last transition);
in no step are the prior bytes lost. The live file's directory is trusted: only the final path component is
guarded against symlinks. Known limit: history is keyed by path, not by file identity (no inode / file-ID
check), so hard-link aliases inside the trusted directory are tracked as separate live paths, one per path key.

Cross-version enforcement: while the chain verifies, the ledger history of every live path is replayed, keyed by
``canonical_live_path`` after ``os.path.normcase``: case-insensitive on Windows, case-sensitive on POSIX
(including macOS, even on a case-insensitive APFS volume). A tracked path's live bytes must hash to its latest
committed ``new_sha256`` (from its one ``cartridge_created`` or a paired transition), or ``archive_and_replace``
refuses and records ``verification_failed`` with the expected and observed hashes. An ``archive_created`` with
neither its transition nor a linked ``verification_failed`` after it (a crash mid-replace) is *unfinalized*, and
fails closed until resolved by hand. A second ``cartridge_created`` for a path that already has a committed
version is an inconsistent history and fails closed (it never resets the committed hash); ``create_live`` refuses
any path with ledger history, so deleting a live file outside Pluto cannot reset it either. ``verify_live`` runs
the same check read-only. This catches any edit outside Pluto, including fields the Saturn ``core_checksum`` does
not cover (``pointers``, ``state_vector``).
"""
from __future__ import annotations

import os
import stat
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Final, Literal, NoReturn

from neptune.ledger import DEFAULT_LOCK_TIMEOUT_S, LedgerRow, LedgerWriter, open_ledger, verify_chain
from schemas.primitives import (
    MAX_LONG_COUNT, IntegrityError, create_exclusive, ensure_json_value, fsync_dir, read_regular_bytes,
    replace_retry, require_int, require_real_dir, require_sha256_hex, sha256_hex, write_temp_sibling,
)

__all__ = [
    "DEFAULT_ARCHIVE_DIR", "MAX_LIVE_BYTES", "TRANSITION_EVENTS", "ArchiveError", "ArchiveReceipt",
    "LiveVerification", "archive_file_name", "archive_and_replace", "canonical_live_path", "create_live",
    "verify_live",
]

DEFAULT_ARCHIVE_DIR: Final = Path(__file__).resolve().parent / "vault"
MAX_LIVE_BYTES: Final = 64 << 20
TransitionEvent = Literal["cartridge_evolved", "commentary_appended"]
TRANSITION_EVENTS: Final[frozenset[str]] = frozenset({"cartridge_evolved", "commentary_appended"})
_MAX_ERROR_TEXT: Final = 500


class ArchiveError(IntegrityError):
    """An archive-before-replace (or create) step was refused or failed verification."""


@dataclass(frozen=True)
class ArchiveReceipt:
    archive_path: str
    prior_sha256: str
    new_sha256: str
    archive_event: LedgerRow
    transition_event: LedgerRow


@dataclass(frozen=True)
class LiveVerification:
    """What ``verify_live`` proved: the live bytes are exactly the latest version the ledger committed."""
    live_path: str
    sha256: str
    size: int
    committed_seq: int
    committed_event_type: str
    committed_event_hash: str
    ledger_head_seq: int
    ledger_head_hash: str


# ------------------------------------------------------------------------------------- ledger history replay
_TRACKED_EVENTS: Final = frozenset({"cartridge_created", "archive_created", *TRANSITION_EVENTS})


def canonical_live_path(path: str | os.PathLike[str]) -> str:
    """The absolute, normalized form recorded in the ledger (case preserved; directories are not resolved)."""
    return os.path.normpath(os.path.abspath(os.fspath(path)))


def _live_key(path: str) -> str:
    return os.path.normcase(canonical_live_path(path))


@dataclass
class _LiveState:
    committed_sha256: str | None = None          # None: no committed version (untracked so far)
    committed_seq: int = 0
    committed_event_type: str = ""
    committed_event_hash: str = ""
    pending: LedgerRow | None = None             # an archive_created still waiting for its transition
    defect: str | None = None                    # an inconsistent history: fails closed for good


@dataclass
class _LiveTracker:
    """A ``RowVisitor`` that replays each live path's committed version from verified ledger rows."""
    states: dict[str, _LiveState] = field(default_factory=dict)
    defect: str | None = None                    # a tracked event that names no live path at all

    def __call__(self, row: LedgerRow) -> None:
        event, payload, seq = row["event_type"], row["payload"], row["seq"]
        if event not in _TRACKED_EVENTS and event != "verification_failed":
            return
        live = payload.get("live_path")
        if not isinstance(live, str) or not live:
            if event in _TRACKED_EVENTS and self.defect is None:
                self.defect = f"seq {seq} ({event}) has no live_path"
            return
        key = _live_key(live)
        if event == "verification_failed":       # an explicitly recorded abort of a pending replace
            state = self.states.get(key)
            if (state is not None and state.pending is not None
                    and payload.get("archive_event_hash") == state.pending["event_hash"]):
                state.pending = None
            return
        state = self.states.setdefault(key, _LiveState())
        if state.defect is None:
            try:
                self._apply(state, row)
            except IntegrityError as e:
                state.defect = f"seq {seq} ({event}): {e}"

    @staticmethod
    def _apply(state: _LiveState, row: LedgerRow) -> None:
        event, payload = row["event_type"], row["payload"]
        if state.pending is not None and event != "archive_created" and event not in TRANSITION_EVENTS:
            raise ArchiveError(f"{event} while archive_created seq {state.pending['seq']} is unfinalized")
        if event == "cartridge_created":
            new = require_sha256_hex(payload.get("new_sha256"), "new_sha256")
            if state.committed_sha256 is not None:   # a re-creation would silently reset the committed hash
                raise ArchiveError(f"second cartridge_created for a path already committed at seq "
                                   f"{state.committed_seq} ({state.committed_event_type})")
            _commit(state, row, new)
        elif event == "archive_created":
            prior = require_sha256_hex(payload.get("prior_sha256"), "prior_sha256")
            require_sha256_hex(payload.get("pending_new_sha256"), "pending_new_sha256")
            if state.pending is not None:
                raise ArchiveError(f"second archive_created while seq {state.pending['seq']} is unfinalized")
            if state.committed_sha256 is not None and prior != state.committed_sha256:
                raise ArchiveError(f"archived bytes {prior} are not the committed version {state.committed_sha256}")
            state.pending = row
        else:                                    # a transition must close the pending archive it names
            pending = state.pending
            if pending is None or payload.get("archive_event_hash") != pending["event_hash"]:
                raise ArchiveError("transition is not paired with the pending archive_created row")
            new = require_sha256_hex(payload.get("new_sha256"), "new_sha256")
            if (payload.get("prior_sha256") != pending["payload"]["prior_sha256"]
                    or new != pending["payload"]["pending_new_sha256"]):
                raise ArchiveError("transition hashes do not match its archive_created row")
            _commit(state, row, new)


def _commit(state: _LiveState, row: LedgerRow, new_sha: str) -> None:
    state.committed_sha256 = new_sha
    state.committed_seq = row["seq"]
    state.committed_event_type = row["event_type"]
    state.committed_event_hash = row["event_hash"]
    state.pending = None


def _check_live_state(tracker: _LiveTracker, live: str, observed: str, context: dict[str, Any], *,
                      allow_untracked: bool) -> _LiveState | None:
    """Fail closed unless ``observed`` is the latest committed hash of ``live`` (``None``: untracked, allowed)."""
    context["observed_sha256"] = observed
    if tracker.defect is not None:
        raise ArchiveError(f"ledger history is inconsistent: {tracker.defect}")
    state = tracker.states.get(_live_key(live))
    if state is not None and state.defect is not None:
        raise ArchiveError(f"ledger history of {live} is inconsistent: {state.defect}")
    if state is not None and state.pending is not None:
        pending = state.pending
        context["expected_sha256"] = pending["payload"]["prior_sha256"]
        context["unfinalized_archive_event_hash"] = pending["event_hash"]
        raise ArchiveError(f"archive_created seq {pending['seq']} for {live} was never finalized (interrupted "
                           "replace): refusing until the live file and vault are reconciled by hand")
    if state is None or state.committed_sha256 is None:
        if allow_untracked:
            return None
        raise ArchiveError(f"{live} has no committed version in the ledger (untracked)")
    context["expected_sha256"] = state.committed_sha256
    if observed != state.committed_sha256:
        raise ArchiveError(f"live file SHA-256 {observed} does not match the last committed {state.committed_sha256}"
                           f" (ledger seq {state.committed_seq}): it was changed outside Pluto")
    return state


def _check_untracked_for_create(tracker: _LiveTracker, live: str, context: dict[str, Any]) -> None:
    """Fail closed unless ``live`` has no ledger history at all: a delete-then-create must never reset it."""
    if tracker.defect is not None:
        raise ArchiveError(f"ledger history is inconsistent: {tracker.defect}")
    state = tracker.states.get(_live_key(live))
    if state is None:
        return
    if state.defect is not None:
        raise ArchiveError(f"ledger history of {live} is inconsistent: {state.defect}")
    if state.pending is not None:
        pending = state.pending
        context["expected_sha256"] = pending["payload"]["prior_sha256"]
        context["unfinalized_archive_event_hash"] = pending["event_hash"]
        raise ArchiveError(f"archive_created seq {pending['seq']} for {live} was never finalized (interrupted "
                           "replace): refusing to create until the live file and vault are reconciled by hand")
    if state.committed_sha256 is not None:
        context["expected_sha256"] = state.committed_sha256
        raise ArchiveError(f"refusing to create {live}: the ledger already committed a version of it (seq "
                           f"{state.committed_seq}, SHA-256 {state.committed_sha256}); restore those bytes "
                           "and use archive_and_replace")


def verify_live(live_path: str | os.PathLike[str], ledger_path: str | os.PathLike[str], *,
                lock_timeout: float = DEFAULT_LOCK_TIMEOUT_S) -> LiveVerification:
    """Read-only: verify the chain, read ``live_path`` once, and require its SHA-256 to be the latest commit.

    Fails closed (``ArchiveError``; ``LedgerError`` for a broken chain) when the path is untracked, its latest
    archive is unfinalized, its history is inconsistent, or the bytes differ. Writes nothing, creates nothing.
    The two reads are not one atomic step: a concurrent replace can only cause a false refusal, never a pass.
    """
    tracker = _LiveTracker()
    head = verify_chain(ledger_path, lock_timeout=lock_timeout, visit=tracker)
    live = canonical_live_path(live_path)
    data = read_regular_bytes(live, max_bytes=MAX_LIVE_BYTES)
    observed = sha256_hex(data)
    state = _check_live_state(tracker, live, observed, {}, allow_untracked=False)
    if state is None:                            # unreachable with allow_untracked=False; never pass silently
        raise ArchiveError(f"{live} has no committed version in the ledger (untracked)")
    return LiveVerification(live_path=live, sha256=observed, size=len(data), committed_seq=state.committed_seq,
                            committed_event_type=state.committed_event_type,
                            committed_event_hash=state.committed_event_hash, ledger_head_seq=head.seq,
                            ledger_head_hash=head.event_hash)


def _archive_stamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")


def archive_file_name(stamp: str, sha256: str, live_name: str) -> str:
    """``<utc stamp>_<sha256 of the archived bytes>_<live file name>``."""
    return f"{stamp}_{sha256}_{live_name}"


def _check_inputs(new_bytes: object, long_count: object, meta: object) -> bytes:
    if not isinstance(new_bytes, (bytes, bytearray, memoryview)):
        raise ArchiveError(f"new_bytes must be bytes, got {type(new_bytes).__name__}")
    try:
        require_int(long_count, "long_count", minimum=0, maximum=MAX_LONG_COUNT)
        if not isinstance(meta, dict) or not meta:
            raise ArchiveError("isnad_or_meta must be a non-empty JSON object")
        ensure_json_value(meta, "isnad_or_meta")
    except ArchiveError:
        raise
    except IntegrityError as e:
        raise ArchiveError(str(e)) from e
    return bytes(new_bytes)


def _fail(writer: LedgerWriter, long_count: int, stage: str, error: BaseException,
          extra: Mapping[str, Any]) -> NoReturn:
    """Record a ``verification_failed`` row, then re-raise ``error`` (the record never masks the failure)."""
    payload = {"stage": stage, "error": f"{type(error).__name__}: {error}"[:_MAX_ERROR_TEXT], **extra}
    try:
        writer.append("verification_failed", payload, long_count=max(long_count, writer.head.long_count))
    except BaseException as log_error:           # e.g. disk full: surface both, keep the original as primary
        error.add_note(f"verification_failed could not be recorded: {type(log_error).__name__}: {log_error}")
    raise error


def _unlink_quietly(path: str) -> None:
    try:
        os.unlink(path)
    except FileNotFoundError:
        pass


def archive_and_replace(live_path: str | os.PathLike[str], new_bytes: bytes, ledger: str | os.PathLike[str],
                        long_count: int, isnad_or_meta: Mapping[str, Any], *,
                        archive_dir: str | os.PathLike[str] = DEFAULT_ARCHIVE_DIR,
                        transition_event: TransitionEvent = "cartridge_evolved",
                        validate_new: Callable[[bytes], object] | None = None,
                        lock_timeout: float = DEFAULT_LOCK_TIMEOUT_S,
                        expected_prior_sha256: str | None = None) -> ArchiveReceipt:
    """Archive the current bytes of ``live_path`` in Pluto, then atomically replace them with ``new_bytes``.

    ``validate_new`` (for example ``schemas.saturn_cartridge.parse_cartridge_bytes``) runs before anything is
    touched. A missing live file raises ``FileNotFoundError``: use ``create_live`` for the first version. If the
    ledger already tracks ``live_path``, its current bytes must be the latest committed version (see the module
    docstring); a path with no committed version yet is archived as found.

    ``expected_prior_sha256`` is an optional compare-and-swap: the SHA-256 of the bytes the caller read and built
    ``new_bytes`` from. If the live bytes found under the ledger lock differ (a concurrent writer committed in
    between), the call is refused before the vault or the live file is touched, ``verification_failed`` records
    ``expected_prior_sha256`` and ``observed_prior_sha256``, and ``ArchiveError`` is raised.
    """
    data = _check_inputs(new_bytes, long_count, isnad_or_meta)
    if not isinstance(transition_event, str) or transition_event not in TRANSITION_EVENTS:
        raise ArchiveError(f"transition_event must be one of {sorted(TRANSITION_EVENTS)}")
    expected_prior: str | None = None
    if expected_prior_sha256 is not None:
        try:
            expected_prior = require_sha256_hex(expected_prior_sha256, "expected_prior_sha256")
        except IntegrityError as e:
            raise ArchiveError(str(e)) from e
    folder = require_real_dir(archive_dir, "archive_dir")
    if validate_new is not None:
        validate_new(data)
    live = canonical_live_path(live_path)
    meta = dict(isnad_or_meta)
    new_sha = sha256_hex(data)
    tracker = _LiveTracker()

    with open_ledger(ledger, lock_timeout=lock_timeout, visit=tracker) as writer:
        context: dict[str, Any] = {"live_path": live, "new_sha256": new_sha}
        if expected_prior is not None:
            context["expected_prior_sha256"] = expected_prior
        try:
            if long_count < writer.head.long_count:
                raise ArchiveError(f"long_count {long_count} regresses below the ledger head's "
                                   f"{writer.head.long_count}")
            prior = read_regular_bytes(live, max_bytes=MAX_LIVE_BYTES)
            prior_sha = sha256_hex(prior)
            context["prior_sha256"] = prior_sha
            _check_live_state(tracker, live, prior_sha, context, allow_untracked=True)
            if expected_prior is not None and prior_sha != expected_prior:
                context["observed_prior_sha256"] = prior_sha
                raise ArchiveError(f"compare-and-swap refused: {live} is now {prior_sha}, not the "
                                   f"{expected_prior} the caller read (a concurrent writer committed in between); "
                                   "nothing was archived or replaced")
            if prior_sha == new_sha:
                raise ArchiveError("new bytes are identical to the live file; nothing to archive or replace")
            name = archive_file_name(_archive_stamp(), prior_sha, os.path.basename(live))
            archive_path = os.path.join(folder, name)
            context["archive_file"] = name
            try:
                create_exclusive(archive_path, prior)
            except FileExistsError as e:
                raise ArchiveError(f"refusing to overwrite existing archive {archive_path}") from e
            os.chmod(archive_path, stat.S_IREAD)
            fsync_dir(folder)
            if sha256_hex(read_regular_bytes(archive_path, max_bytes=MAX_LIVE_BYTES)) != prior_sha:
                raise ArchiveError(f"archive {archive_path} does not hold the prior bytes after writing")
        except Exception as e:
            _fail(writer, long_count, "archive", e, context)

        archive_row = writer.append("archive_created", {
            "live_path": live, "archive_file": name, "prior_sha256": prior_sha, "prior_size": len(prior),
            "pending_new_sha256": new_sha, "meta": meta,
        }, long_count=long_count)
        context["archive_event_hash"] = archive_row["event_hash"]

        tmp: str | None = None
        try:
            try:
                tmp = write_temp_sibling(live, data)
                if sha256_hex(read_regular_bytes(tmp, max_bytes=MAX_LIVE_BYTES)) != new_sha:
                    raise ArchiveError("temp file does not hold the new bytes after writing")
                if sha256_hex(read_regular_bytes(live, max_bytes=MAX_LIVE_BYTES)) != prior_sha:
                    raise ArchiveError("live file changed after it was archived; refusing to replace it")
                replace_retry(tmp, live)
                tmp = None
                fsync_dir(os.path.dirname(live))
                if sha256_hex(read_regular_bytes(live, max_bytes=MAX_LIVE_BYTES)) != new_sha:
                    raise ArchiveError("live file does not hold the new bytes after the replace")
            except Exception as e:
                _fail(writer, long_count, "replace", e, context)
        finally:                                 # also on KeyboardInterrupt/SystemExit: never orphan a .tmp
            if tmp is not None:
                _unlink_quietly(tmp)             # our own unpublished temp copy; the live file is untouched

        transition_row = writer.append(transition_event, {
            "live_path": live, "prior_sha256": prior_sha, "new_sha256": new_sha, "new_size": len(data),
            "archive_file": name, "archive_event_hash": archive_row["event_hash"], "meta": meta,
        }, long_count=long_count)
    return ArchiveReceipt(archive_path=archive_path, prior_sha256=prior_sha, new_sha256=new_sha,
                          archive_event=archive_row, transition_event=transition_row)


def create_live(live_path: str | os.PathLike[str], new_bytes: bytes, ledger: str | os.PathLike[str],
                long_count: int, isnad_or_meta: Mapping[str, Any], *,
                validate_new: Callable[[bytes], object] | None = None,
                lock_timeout: float = DEFAULT_LOCK_TIMEOUT_S) -> LedgerRow:
    """Publish the first version of a live file and record ``cartridge_created``; refuse if the path exists.

    The new file appears atomically through a hard link from an fsynced temp file (``os.link`` fails rather than
    replace an existing path), so an existing file is never overwritten here. A path the ledger already has
    history for (a committed version, an unfinalized archive, or an inconsistent history) is refused even when
    the file is absent, so deleting a live file outside Pluto cannot reset its committed hash; the refusal is
    recorded as ``verification_failed`` before any temp or live file is written.
    """
    data = _check_inputs(new_bytes, long_count, isnad_or_meta)
    if validate_new is not None:
        validate_new(data)
    live = canonical_live_path(live_path)
    new_sha = sha256_hex(data)
    tracker = _LiveTracker()
    with open_ledger(ledger, lock_timeout=lock_timeout, visit=tracker) as writer:
        context: dict[str, Any] = {"live_path": live, "new_sha256": new_sha}
        tmp: str | None = None
        try:
            try:
                if long_count < writer.head.long_count:
                    raise ArchiveError(f"long_count {long_count} regresses below the ledger head's "
                                       f"{writer.head.long_count}")
                _check_untracked_for_create(tracker, live, context)
                if os.path.lexists(live):
                    raise ArchiveError(f"refusing to create {live}: it already exists (use archive_and_replace)")
                tmp = write_temp_sibling(live, data)
                try:
                    os.link(tmp, live)
                except FileExistsError as e:
                    raise ArchiveError(f"refusing to create {live}: it appeared concurrently") from e
                _unlink_quietly(tmp)
                tmp = None
                fsync_dir(os.path.dirname(live))
                if sha256_hex(read_regular_bytes(live, max_bytes=MAX_LIVE_BYTES)) != new_sha:
                    raise ArchiveError("live file does not hold the new bytes after creation")
            except Exception as e:
                _fail(writer, long_count, "create", e, context)
        finally:                                 # also on KeyboardInterrupt/SystemExit: never orphan a .tmp
            if tmp is not None:
                _unlink_quietly(tmp)
        return writer.append("cartridge_created", {
            "live_path": live, "new_sha256": new_sha, "new_size": len(data), "meta": dict(isnad_or_meta),
        }, long_count=long_count)
