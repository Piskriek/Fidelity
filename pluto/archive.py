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
guarded against symlinks.
"""
from __future__ import annotations

import os
import stat
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Final, Literal, NoReturn

from neptune.ledger import DEFAULT_LOCK_TIMEOUT_S, LedgerRow, LedgerWriter, open_ledger
from schemas.primitives import (
    IntegrityError, create_exclusive, ensure_json_value, fsync_dir, read_regular_bytes, replace_retry,
    require_int, require_real_dir, sha256_hex, write_temp_sibling,
)

__all__ = [
    "DEFAULT_ARCHIVE_DIR", "MAX_LIVE_BYTES", "TRANSITION_EVENTS", "ArchiveError", "ArchiveReceipt",
    "archive_file_name", "archive_and_replace", "create_live",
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


def _archive_stamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")


def archive_file_name(stamp: str, sha256: str, live_name: str) -> str:
    """``<utc stamp>_<sha256 of the archived bytes>_<live file name>``."""
    return f"{stamp}_{sha256}_{live_name}"


def _check_inputs(new_bytes: object, long_count: object, meta: object) -> bytes:
    if not isinstance(new_bytes, (bytes, bytearray, memoryview)):
        raise ArchiveError(f"new_bytes must be bytes, got {type(new_bytes).__name__}")
    try:
        require_int(long_count, "long_count", minimum=0)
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
                        lock_timeout: float = DEFAULT_LOCK_TIMEOUT_S) -> ArchiveReceipt:
    """Archive the current bytes of ``live_path`` in Pluto, then atomically replace them with ``new_bytes``.

    ``validate_new`` (for example ``schemas.saturn_cartridge.parse_cartridge_bytes``) runs before anything is
    touched. A missing live file raises ``FileNotFoundError``: use ``create_live`` for the first version.
    """
    data = _check_inputs(new_bytes, long_count, isnad_or_meta)
    if not isinstance(transition_event, str) or transition_event not in TRANSITION_EVENTS:
        raise ArchiveError(f"transition_event must be one of {sorted(TRANSITION_EVENTS)}")
    folder = require_real_dir(archive_dir, "archive_dir")
    if validate_new is not None:
        validate_new(data)
    live = os.fspath(live_path)
    meta = dict(isnad_or_meta)
    new_sha = sha256_hex(data)

    with open_ledger(ledger, lock_timeout=lock_timeout) as writer:
        context: dict[str, Any] = {"live_path": live, "new_sha256": new_sha}
        try:
            if long_count < writer.head.long_count:
                raise ArchiveError(f"long_count {long_count} regresses below the ledger head's "
                                   f"{writer.head.long_count}")
            prior = read_regular_bytes(live, max_bytes=MAX_LIVE_BYTES)
            prior_sha = sha256_hex(prior)
            context["prior_sha256"] = prior_sha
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
            tmp = write_temp_sibling(live, data)
            if sha256_hex(read_regular_bytes(tmp, max_bytes=MAX_LIVE_BYTES)) != new_sha:
                raise ArchiveError("temp file does not hold the new bytes after writing")
            if sha256_hex(read_regular_bytes(live, max_bytes=MAX_LIVE_BYTES)) != prior_sha:
                raise ArchiveError("live file changed after it was archived; refusing to replace it")
            replace_retry(tmp, live)
            tmp = None
            fsync_dir(os.path.dirname(os.path.abspath(live)))
            if sha256_hex(read_regular_bytes(live, max_bytes=MAX_LIVE_BYTES)) != new_sha:
                raise ArchiveError("live file does not hold the new bytes after the replace")
        except Exception as e:
            if tmp is not None:
                _unlink_quietly(tmp)             # our own unpublished temp copy; the live file is untouched
            _fail(writer, long_count, "replace", e, context)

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
    replace an existing path), so an existing file is never overwritten here.
    """
    data = _check_inputs(new_bytes, long_count, isnad_or_meta)
    if validate_new is not None:
        validate_new(data)
    live = os.fspath(live_path)
    new_sha = sha256_hex(data)
    with open_ledger(ledger, lock_timeout=lock_timeout) as writer:
        context: dict[str, Any] = {"live_path": live, "new_sha256": new_sha}
        tmp: str | None = None
        try:
            if long_count < writer.head.long_count:
                raise ArchiveError(f"long_count {long_count} regresses below the ledger head's "
                                   f"{writer.head.long_count}")
            if os.path.lexists(live):
                raise ArchiveError(f"refusing to create {live}: it already exists (use archive_and_replace)")
            tmp = write_temp_sibling(live, data)
            try:
                os.link(tmp, live)
            except FileExistsError as e:
                raise ArchiveError(f"refusing to create {live}: it appeared concurrently") from e
            _unlink_quietly(tmp)
            tmp = None
            fsync_dir(os.path.dirname(os.path.abspath(live)))
            if sha256_hex(read_regular_bytes(live, max_bytes=MAX_LIVE_BYTES)) != new_sha:
                raise ArchiveError("live file does not hold the new bytes after creation")
        except Exception as e:
            if tmp is not None:
                _unlink_quietly(tmp)
            _fail(writer, long_count, "create", e, context)
        return writer.append("cartridge_created", {
            "live_path": live, "new_sha256": new_sha, "new_size": len(data), "meta": dict(isnad_or_meta),
        }, long_count=long_count)
