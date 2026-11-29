"""Shared fail-closed primitives for the Janus Tier 2 memory layer (Saturn, Neptune, Pluto).

why= one canonical byte boundary, shared.

The regular-file guard, single-read pattern, atomic write and Windows replace retry are ported from the sealed
Jupiter harness (``experiments/chaos-horizon/harness/run.py`` on ``claude/jupiter-v3-sol-run`` @ ``a4bb9b0``:
``_open_regular_binary``, ``read_verified_json``, ``write_bytes``, ``replace_retry``). Two hardenings were added
here: a post-open ``lstat`` identity check, which also covers a file that did not exist before an append-create, and
exclusive-create helpers that never overwrite an existing path.

Standard library only (the 20-Watt Principle): no third-party dependencies.
"""
from __future__ import annotations

import errno
import hashlib
import json
import math
import os
import re
import secrets
import stat
import time
from datetime import datetime, timezone
from typing import Any, Final

__all__ = [
    "IntegrityError", "UnsafeFileError", "CANONICAL_JSON_KWARGS", "MAX_JSON_DEPTH", "MAX_LONG_COUNT",
    "require_int", "require_text", "require_sha256_hex", "require_utc_timestamp", "utc_now",
    "ensure_json_value", "canonical_json_bytes", "sha256_hex", "strict_json_loads",
    "open_regular_fd", "read_fd_all", "read_regular_bytes", "write_all", "create_exclusive",
    "write_temp_sibling", "replace_retry", "fsync_dir", "require_real_dir",
]


class IntegrityError(ValueError):
    """Fail-closed rejection of invalid, non-canonical or tampered data."""


class UnsafeFileError(OSError):
    """Refusal to touch a symlink, a special file, or a file that changed identity while it was being opened."""


CANONICAL_JSON_KWARGS: Final[dict[str, Any]] = {
    "sort_keys": True, "separators": (",", ":"), "ensure_ascii": False, "allow_nan": False,
}
MAX_JSON_DEPTH: Final = 64
MAX_LONG_COUNT: Final = (1 << 63) - 1            # every long_count fits a signed 64-bit integer

# re.ASCII plus explicit [0-9] so that non-ASCII Unicode digits are never accepted as digits.
_SHA256_HEX_RE: Final = re.compile(r"[0-9a-f]{64}", re.ASCII)
_UTC_RE: Final = re.compile(
    r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]{1,6})?(?:Z|\+00:00)", re.ASCII)

# O_BINARY stops Windows CRT newline/Ctrl-Z translation; O_NOFOLLOW refuses a final-component symlink on POSIX;
# O_NONBLOCK keeps a FIFO swapped in between lstat and open from blocking the open (the fstat check rejects it).
_GUARD_FLAGS: Final = getattr(os, "O_BINARY", 0) | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_NOFOLLOW", 0)
_CREATE_FLAGS: Final = (os.O_WRONLY | os.O_CREAT | os.O_EXCL
                        | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0))


# ----------------------------------------------------------------------------------------------- scalar checks
def _int_text(value: int) -> str:
    """A safe rendering: ``str()`` of a huge int raises ValueError (Python's 4300-digit conversion limit)."""
    return str(value) if value.bit_length() <= 128 else f"<{value.bit_length()}-bit int>"


def require_int(value: object, where: str, *, minimum: int | None = None, maximum: int | None = None) -> int:
    """Return ``value`` if it is a genuine ``int`` (``bool`` is rejected) within the optional inclusive bounds."""
    if type(value) is not int:
        raise IntegrityError(f"{where}: expected an int (bool is not accepted), got {type(value).__name__}")
    if minimum is not None and value < minimum:
        raise IntegrityError(f"{where}: {_int_text(value)} is below the minimum {minimum}")
    if maximum is not None and value > maximum:
        raise IntegrityError(f"{where}: {_int_text(value)} is above the maximum {maximum}")
    return value


def _require_utf8(value: str, where: str) -> None:
    try:
        value.encode("utf-8")
    except UnicodeEncodeError as e:              # a lone surrogate cannot be written as UTF-8
        raise IntegrityError(f"{where}: string is not encodable as UTF-8 ({e.reason})") from e


def require_text(value: object, where: str, *, trimmed: bool = True) -> str:
    """Return a non-empty, non-whitespace string; with ``trimmed`` it must also carry no leading/trailing space."""
    if not isinstance(value, str):
        raise IntegrityError(f"{where}: expected a string, got {type(value).__name__}")
    if not value.strip():
        raise IntegrityError(f"{where}: string is empty or whitespace-only")
    if trimmed and value != value.strip():
        raise IntegrityError(f"{where}: string has leading or trailing whitespace (it is never trimmed silently)")
    _require_utf8(value, where)
    return value


def require_sha256_hex(value: object, where: str) -> str:
    """Return ``value`` if it is exactly 64 lowercase hexadecimal characters."""
    if not isinstance(value, str) or _SHA256_HEX_RE.fullmatch(value) is None:
        raise IntegrityError(f"{where}: expected a 64-character lowercase SHA-256 hex digest")
    return value


def require_utc_timestamp(value: object, where: str) -> str:
    """Return ``value`` if it is an ISO-8601 UTC timestamp ``YYYY-MM-DDTHH:MM:SS[.ffffff](Z|+00:00)``."""
    if not isinstance(value, str) or _UTC_RE.fullmatch(value) is None:
        raise IntegrityError(f"{where}: expected an ISO-8601 UTC timestamp such as 2026-11-29T16:55:22Z")
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError as e:                      # e.g. month 13 or 30 February
        raise IntegrityError(f"{where}: not a real calendar time ({e})") from e
    if parsed.utcoffset() != timezone.utc.utcoffset(None):
        raise IntegrityError(f"{where}: timestamp is not UTC")
    return value


def utc_now() -> str:
    """The current time as a UTC ISO-8601 string with microseconds, e.g. ``2026-11-29T16:55:22.403989Z``."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


# ------------------------------------------------------------------------------------------------ JSON boundary
def ensure_json_value(value: object, where: str, _depth: int = 0) -> None:
    """Reject anything that would not round-trip exactly through strict JSON.

    Rejected: NaN/Infinity, non-string object keys (``json.dumps`` would silently stringify them), tuples, sets,
    bytes, other objects, strings that are not UTF-8 encodable, and nesting deeper than ``MAX_JSON_DEPTH``.
    """
    if _depth > MAX_JSON_DEPTH:
        raise IntegrityError(f"{where}: nesting is deeper than {MAX_JSON_DEPTH}")
    if value is None or type(value) is bool or type(value) is int:
        return
    if type(value) is float:
        if not math.isfinite(value):
            raise IntegrityError(f"{where}: non-finite number {value!r} (NaN/Infinity are not JSON)")
        return
    if isinstance(value, str):
        _require_utf8(value, where)
        return
    if isinstance(value, list):
        for i, item in enumerate(value):
            ensure_json_value(item, f"{where}[{i}]", _depth + 1)
        return
    if isinstance(value, dict):
        for key, item in value.items():
            if not isinstance(key, str):
                raise IntegrityError(f"{where}: object key {key!r} is not a string")
            _require_utf8(key, f"{where} key")
            ensure_json_value(item, f"{where}.{key}", _depth + 1)
        return
    raise IntegrityError(f"{where}: {type(value).__name__} is not a JSON value")


def canonical_json_bytes(value: object) -> bytes:
    """Canonical UTF-8 JSON: sorted keys, ``(",", ":")`` separators, ``ensure_ascii=False``, ``allow_nan=False``."""
    ensure_json_value(value, "value")
    return json.dumps(value, **CANONICAL_JSON_KWARGS).encode("utf-8")


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _reject_constant(name: str) -> object:
    raise IntegrityError(f"non-finite JSON constant {name} is not accepted")


def _finite_float(text: str) -> float:
    number = float(text)
    if not math.isfinite(number):                # 1e400 parses to inf without this check
        raise IntegrityError(f"number {text} overflows to a non-finite float")
    return number


def _no_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key, item in pairs:
        if key in out:                           # json.loads would otherwise keep the last one silently
            raise IntegrityError(f"duplicate JSON object key {key!r}")
        out[key] = item
    return out


def strict_json_loads(data: bytes, where: str) -> Any:
    """Decode strict UTF-8 (a BOM is rejected) and parse JSON with no NaN/Infinity and no duplicate keys."""
    try:
        text = data.decode("utf-8")
        return json.loads(text, parse_constant=_reject_constant, parse_float=_finite_float,
                          object_pairs_hook=_no_duplicate_keys)
    except IntegrityError as e:
        raise IntegrityError(f"{where}: {e}") from e
    except (ValueError, RecursionError) as e:    # UnicodeDecodeError and JSONDecodeError are ValueErrors
        raise IntegrityError(f"{where}: unreadable JSON ({type(e).__name__}: {e})") from e


# ------------------------------------------------------------------------------------------- regular-file guard
def _same_file(a: os.stat_result, b: os.stat_result) -> bool:
    return (a.st_dev, a.st_ino) == (b.st_dev, b.st_ino)


def open_regular_fd(path: str | os.PathLike[str], *, append: bool = False) -> int:
    """Open a regular file as a raw binary fd, refusing symlinks, special files and identity swaps.

    Read mode requires the file to exist. Append mode opens ``O_RDWR | O_APPEND | O_CREAT``. Checks: ``lstat``
    before the open, ``fstat`` after it, and an ``lstat`` after the open that must name the same file as the fd.
    """
    p = os.fspath(path)
    try:
        before: os.stat_result | None = os.lstat(p)
    except FileNotFoundError:
        if not append:
            raise
        before = None
    if before is not None and not stat.S_ISREG(before.st_mode):
        raise UnsafeFileError(errno.EINVAL, "refusing a symlink or non-regular file", p)
    flags = (os.O_RDWR | os.O_APPEND | os.O_CREAT) if append else os.O_RDONLY
    fd = os.open(p, flags | _GUARD_FLAGS, 0o666)
    try:
        opened = os.fstat(fd)
        if not stat.S_ISREG(opened.st_mode):
            raise UnsafeFileError(errno.EINVAL, "refusing a symlink or non-regular file", p)
        if before is not None and not _same_file(before, opened):
            raise UnsafeFileError(getattr(errno, "ESTALE", errno.EIO), "file changed while it was being opened", p)
        after = os.lstat(p)
        if not stat.S_ISREG(after.st_mode) or not _same_file(after, opened):
            raise UnsafeFileError(getattr(errno, "ESTALE", errno.EIO),
                                  "path no longer names the opened regular file", p)
        return fd
    except BaseException:
        os.close(fd)
        raise


def read_fd_all(fd: int, *, max_bytes: int, where: str) -> bytes:
    """Read the whole file behind ``fd`` from offset 0 in one pass, refusing more than ``max_bytes``."""
    if os.fstat(fd).st_size > max_bytes:
        raise IntegrityError(f"{where}: file is larger than the {max_bytes}-byte cap")
    os.lseek(fd, 0, os.SEEK_SET)
    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = os.read(fd, min(1 << 20, max_bytes + 1 - total))
        if not chunk:
            return b"".join(chunks)
        chunks.append(chunk)
        total += len(chunk)
        if total > max_bytes:
            raise IntegrityError(f"{where}: file grew past the {max_bytes}-byte cap while it was being read")


def read_regular_bytes(path: str | os.PathLike[str], *, max_bytes: int) -> bytes:
    """Single guarded read: the bytes returned are the exact bytes a caller hashes and parses."""
    fd = open_regular_fd(path)
    try:
        return read_fd_all(fd, max_bytes=max_bytes, where=os.fspath(path))
    finally:
        os.close(fd)


def write_all(fd: int, data: bytes) -> None:
    view = memoryview(data)
    while view:
        written = os.write(fd, view)
        if written <= 0:
            raise OSError(errno.EIO, "write made no progress")
        view = view[written:]


def create_exclusive(path: str | os.PathLike[str], data: bytes) -> None:
    """Create ``path`` with exactly ``data`` and fsync it; raises ``FileExistsError`` rather than overwrite.

    A partial file this call created (for example on a full disk) is removed before the error propagates; an
    existing file is never opened, so it can never be truncated or replaced here.
    """
    p = os.fspath(path)
    fd = os.open(p, _CREATE_FLAGS, 0o666)
    try:
        write_all(fd, data)
        os.fsync(fd)
    except BaseException:
        os.close(fd)
        try:
            os.unlink(p)
        except OSError:
            pass
        raise
    os.close(fd)


def write_temp_sibling(path: str | os.PathLike[str], data: bytes) -> str:
    """Write ``data`` to a fresh, uniquely named, fsynced temp file next to ``path``; returns the temp path."""
    p = os.fspath(path)
    folder, base = os.path.split(os.path.abspath(p))
    tmp = os.path.join(folder, f".{base}.{os.getpid()}.{secrets.token_hex(8)}.tmp")
    create_exclusive(tmp, data)
    return tmp


def replace_retry(src: str, dst: str) -> None:
    """``os.replace`` with retries for the brief Windows sharing violations caused by scanners and indexers."""
    for attempt in range(20):
        try:
            os.replace(src, dst)
            return
        except PermissionError:
            time.sleep(0.25 * (attempt + 1))
    os.replace(src, dst)


def fsync_dir(path: str | os.PathLike[str]) -> None:
    """Make a rename/create durable on POSIX. Windows cannot open a directory with ``os.open``; NTFS journals it."""
    if os.name == "nt":
        return
    fd = os.open(os.fspath(path), os.O_RDONLY)
    try:
        os.fsync(fd)
    except OSError as e:
        if e.errno not in (errno.EINVAL, getattr(errno, "ENOTSUP", errno.EINVAL)):
            raise                                # only a filesystem that cannot fsync directories is tolerated
    finally:
        os.close(fd)


def require_real_dir(path: str | os.PathLike[str], where: str) -> str:
    """Return the path if it is an existing directory that is not itself a symlink."""
    p = os.fspath(path)
    try:
        st = os.lstat(p)
    except FileNotFoundError as e:
        raise IntegrityError(f"{where}: directory {p} does not exist") from e
    if not stat.S_ISDIR(st.st_mode):
        raise UnsafeFileError(errno.ENOTDIR, f"{where}: refusing a symlink or non-directory", p)
    return p
