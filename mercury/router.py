"""Mercury router: the Esu crossroads gateway between Earth's ``Ba`` slot and any stateless worker.

why= every worker reply crosses one strict gate.

Mercury owns three things and nothing else:

1. **Typed envelopes.** ``MercuryRequest`` carries Earth's canonical task JSON (``BaTask.prompt``), the run id and
   the pre-registered output paths; ``worker_prompt()`` wraps it in the one output protocol every adapter sends.
   ``MercuryResponse`` is what came back: the raw text, the parsed files, the token count and whether it was
   measured or estimated.
2. **The multi-file reply parser** (``parse_file_blocks``) for ``=== FILE: <relpath> === ... === END FILE ===``
   blocks. It fails closed on absolute paths, ``..`` traversal, Windows drive / UNC / device / alternate-data-stream
   paths, malformed headers, duplicate blocks, paths outside ``allowed_paths``, unclosed blocks and missing outputs.
3. **Stateless Ba adapters.** ``HandoffAdapter`` (export a bounded bundle for a fresh external session; on consume
   verify ``run_id``, ``Ka`` and the re-rendered prompt SHA-256 *before* ``earth.expand.expand`` is called),
   ``OllamaAdapter`` (one stdlib ``urllib`` POST to a local Ollama, proxies disabled, no history, bounded timeout and
   read cap, real ``prompt_eval_count``/``eval_count``, truncated replies refused) and ``FixtureAdapter``
   (deterministic, **non-live**, unit tests only).

Reused, not re-implemented (Phase 2B proven guards): ``check_run_id``, ``ka_for_handoff``, ``ka_for_ollama``,
``handoff_ka_from_json``, ``OllamaWorker.build_payload``/``OllamaWorker.extract`` (count and truncation refusal) from
``benchmarks.golf_manager_roundtrip``; ``check_ma_headroom``, ``estimate_tokens`` and the ``Ba``/``BaTask`` contract
from ``earth.expand``; ``create_exclusive`` and ``read_regular_bytes`` from ``schemas.primitives``. Mercury never
mounts a cartridge, never writes outside Mars staging (``make_ba``) or a bundle directory (``export_bundle``), and
never runs model output.
"""
from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request
from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from types import MappingProxyType
from typing import Any, Final, Protocol

from benchmarks.golf_manager_roundtrip import (
    BenchError, OllamaWorker, check_run_id as _bench_check_run_id, handoff_ka_from_json as _bench_handoff_ka,
    ka_for_handoff, ka_for_ollama,
)
from earth.expand import Ba, BaTask, BaUsage, Ka, check_ma_headroom, estimate_tokens
from schemas.primitives import (
    IntegrityError, canonical_json_bytes, create_exclusive, read_regular_bytes, require_sha256_hex, sha256_hex,
    strict_json_loads,
)

__all__ = [
    "MANIFEST_SCHEMA", "MAX_REPLY_BYTES", "MAX_HTTP_BYTES", "MAX_ALLOWED_PATHS", "DEFAULT_OLLAMA_HOST",
    "MercuryError", "MercuryParseError", "HandoffDrift", "AdapterUnavailable",
    "check_relpath", "check_run_id", "ka_json", "ka_for_handoff", "ka_for_ollama", "handoff_ka_from_json",
    "MercuryRequest", "AdapterReply", "MercuryResponse", "Adapter", "compose_worker_prompt", "parse_file_blocks",
    "route", "make_ba", "token_counter", "read_reply_file", "FixtureAdapter", "OllamaAdapter",
    "HandoffBinding", "HandoffManifest", "HandoffAdapter", "utc_sast_stamps",
]

MANIFEST_SCHEMA: Final = "sol-mercury-handoff-v1"
MAX_REPLY_BYTES: Final = 4 << 20
MAX_HTTP_BYTES: Final = 8 << 20
MAX_ALLOWED_PATHS: Final = 64
MAX_MANIFEST_BYTES: Final = 1 << 20
DEFAULT_OLLAMA_HOST: Final = "http://127.0.0.1:11434"
SAST: Final = timezone(timedelta(hours=2), "SAST")
_END_MARK: Final = "=== END FILE ==="
_HEADER_PREFIX: Final = "=== FILE:"
_HEADER_RE: Final = re.compile(r"^=== FILE: (?P<path>.*?) ===$")
_FENCE_RE: Final = re.compile(r"^```[\w+.-]*$")
_DRIVE_RE: Final = re.compile(r"^[A-Za-z]:")
_WIN_DEVICE_RE: Final = re.compile(r"(?i)^(con|prn|aux|nul|com[0-9¹²³]|lpt[0-9¹²³]|conin\$|conout\$)(\..*)?$")


class MercuryError(IntegrityError):
    """A Mercury envelope, manifest or adapter step was refused (fail-closed)."""


class MercuryParseError(MercuryError):
    """A worker reply breached the multi-file output protocol."""


class HandoffDrift(MercuryError):
    """A handoff consume no longer matches its exported bundle (run id, Ka, bindings or prompt SHA-256)."""


class AdapterUnavailable(MercuryError):
    """The worker endpoint could not be reached (connection refused, DNS, timeout)."""


# ============================================================================================ path + id guards
def check_relpath(path: object, where: str = "path") -> str:
    """Return ``path`` if it is a clean relative POSIX path that names the same file on POSIX and Windows.

    Refused: non-strings, empty, NUL/control characters, backslashes, absolute (``/x``), drive (``C:x``), UNC
    (``//host``), ``:`` anywhere (NTFS alternate data streams), empty/``.``/``..`` segments, segments ending in a dot
    or space (Windows strips them, so two spellings would alias one file) and Windows device names (``NUL.ts``).
    """
    if not isinstance(path, str) or not path:
        raise MercuryError(f"{where}: expected a non-empty relative path string, got {path!r}")
    if any(ord(ch) < 0x20 or ord(ch) == 0x7F for ch in path):
        raise MercuryError(f"{where}: {path!r} contains a control character")
    if path.startswith(("//", "\\\\")):
        raise MercuryError(f"{where}: {path!r} is a UNC path")
    if _DRIVE_RE.match(path):
        raise MercuryError(f"{where}: {path!r} carries a Windows drive prefix")
    if path.startswith(("/", "\\")):
        raise MercuryError(f"{where}: {path!r} is absolute")
    if "\\" in path:
        raise MercuryError(f"{where}: {path!r} uses a backslash (relative POSIX paths only)")
    if ":" in path:
        raise MercuryError(f"{where}: {path!r} contains ':' (drive or NTFS alternate data stream)")
    for part in path.split("/"):
        if part == "..":
            raise MercuryError(f"{where}: {path!r} contains '..' traversal")
        if part in ("", "."):
            raise MercuryError(f"{where}: {path!r} has an empty or '.' segment")
        if part != part.rstrip(". "):
            raise MercuryError(f"{where}: {path!r} has a segment ending in a dot or space (Windows aliasing)")
        if _WIN_DEVICE_RE.match(part):
            raise MercuryError(f"{where}: {path!r} uses a Windows device name ({part!r})")
    return path


def check_run_id(run_id: object) -> str:
    """The Phase 2B run-id guard (``[A-Za-z0-9_.-]{1,128}``, never ``.``/``..``), raised as ``MercuryError``."""
    try:
        return _bench_check_run_id(run_id)
    except BenchError as e:
        raise MercuryError(str(e)) from e


def handoff_ka_from_json(obj: object) -> Ka:
    """The Phase 2B type-exact handoff ``Ka`` validator, raised as ``MercuryError``."""
    try:
        return _bench_handoff_ka(obj)
    except BenchError as e:
        raise MercuryError(str(e)) from e


def ka_json(ka: Ka) -> dict[str, Any]:
    return {"max_tokens": ka.max_tokens, "context_window_tokens": ka.context_window_tokens,
            "max_output_tokens": ka.max_output_tokens, "max_cost": ka.max_cost, "timeout_s": ka.timeout_s}


def _check_allowed(allowed: object) -> tuple[str, ...]:
    """Validate the pre-registered output paths. Callers pass ``allowed`` as given (never ``tuple(allowed)`` first:
    that would split a bare ``str`` such as ``"ab"`` into ``('a', 'b')`` and slip past this guard)."""
    if isinstance(allowed, str) or not isinstance(allowed, (tuple, list)):
        raise MercuryError("allowed_paths must be a tuple of relative paths, not a single string")
    paths = tuple(allowed)
    if not paths:
        raise MercuryError("allowed_paths must name at least one output file")
    if len(paths) > MAX_ALLOWED_PATHS:
        raise MercuryError(f"allowed_paths names {len(paths)} files, above the {MAX_ALLOWED_PATHS} cap")
    folded: set[str] = set()
    for i, p in enumerate(paths):
        check_relpath(p, f"allowed_paths[{i}]")
        key = p.casefold()                       # NTFS is case-insensitive: two spellings would be one file
        if key in folded:
            raise MercuryError(f"allowed_paths[{i}]: {p!r} duplicates an earlier path (case-insensitively)")
        folded.add(key)
    return paths


# ================================================================================================= envelopes
def compose_worker_prompt(task_prompt: str, allowed: Sequence[str]) -> str:
    """The one prompt every adapter sends: the output protocol + Earth's canonical task JSON. Stateless."""
    paths = _check_allowed(allowed)
    listing = "\n".join(f"  - {p}" for p in paths)
    return (
        "You are a stateless worker routed by Sol Mercury. You have no tools, no files and no prior conversation: "
        "everything you may use is in the TASK JSON below (task statement: spectrum.description; the mounted "
        "cartridge: element; pinned files and the read-only Indra's Net sibling context: spectrum.files; "
        "pre-registered checks and kill criteria: field).\n\n"
        "OUTPUT PROTOCOL (strict; any deviation fails the run closed):\n"
        f"- Reply with exactly one file block for EVERY path below, and for no other path ({len(paths)} file(s)):\n"
        f"{listing}\n"
        "- A block is a header line, the complete file text, and an end line, each marker on its own line:\n"
        f"=== FILE: {paths[0]} ===\n<the complete file text>\n{_END_MARK}\n"
        "- Use each path exactly as listed (relative, forward slashes). Text outside blocks is ignored. Do not "
        "output diffs, shell commands or any other path.\n\n"
        "TASK (canonical JSON):\n" + task_prompt + "\n")


@dataclass(frozen=True)
class MercuryRequest:
    """What a worker is asked: Earth's task JSON for ``run_id`` and the exact set of files it must return."""
    run_id: str
    task_prompt: str
    allowed_paths: tuple[str, ...]
    max_output_tokens: int

    def __post_init__(self) -> None:
        check_run_id(self.run_id)
        if not isinstance(self.task_prompt, str) or not self.task_prompt.strip():
            raise MercuryError("task_prompt must be non-empty text (Earth's canonical task JSON)")
        object.__setattr__(self, "allowed_paths", _check_allowed(self.allowed_paths))
        if type(self.max_output_tokens) is not int or self.max_output_tokens <= 0:
            raise MercuryError(f"max_output_tokens must be a positive int, got {self.max_output_tokens!r}")

    def worker_prompt(self) -> str:
        return compose_worker_prompt(self.task_prompt, self.allowed_paths)

    @property
    def prompt_sha256(self) -> str:
        return sha256_hex(self.worker_prompt().encode("utf-8"))


@dataclass(frozen=True)
class AdapterReply:
    """An adapter's raw answer. ``tokens_measured`` is False when ``output_tokens`` is a bytes/3 estimate."""
    text: str
    output_tokens: int
    tokens_measured: bool
    meta: Mapping[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class MercuryResponse:
    request: MercuryRequest
    text: str
    files: Mapping[str, bytes]
    output_tokens: int
    tokens_measured: bool
    adapter: str
    live: bool
    meta: Mapping[str, Any]


class Adapter(Protocol):
    label: str
    live: bool

    def respond(self, request: MercuryRequest) -> AdapterReply: ...


# ====================================================================================================== parser
def _classify_header_path(path: str, allowed: Collection[str], no: int) -> None:
    try:
        check_relpath(path, f"line {no}: FILE header")
    except MercuryError as e:
        raise MercuryParseError(str(e)) from e
    if path not in allowed:
        raise MercuryParseError(f"line {no}: path {path!r} is not one of the pre-registered allowed_paths")


def _block_bytes(path: str, body: list[str]) -> bytes:
    """Stated normalisations: leading/trailing blank lines dropped, one wrapping code fence removed, one final LF."""
    while body and not body[0].strip():
        body = body[1:]
    while body and not body[-1].strip():
        body = body[:-1]
    if len(body) >= 2 and _FENCE_RE.match(body[0].strip()) and body[-1].strip() == "```":
        body = body[1:-1]
    text = "\n".join(body).strip("\n")
    if not text.strip():
        raise MercuryParseError(f"the block for {path!r} is empty")
    return (text + "\n").encode("utf-8")


def parse_file_blocks(text: str, allowed: Sequence[str]) -> dict[str, bytes]:
    """Parse a worker reply into ``{relpath: bytes}`` holding exactly ``allowed``; raise ``MercuryParseError``.

    CRLF/CR become LF before parsing. Any line that starts with ``=== FILE:`` must be a well-formed header for a
    clean, allowed path; it is checked even inside an open block (a nested header is itself a breach).
    """
    paths = _check_allowed(allowed)
    if not isinstance(text, str):
        raise MercuryParseError("worker reply is not text")
    if len(text.encode("utf-8", "surrogatepass")) > MAX_REPLY_BYTES:
        raise MercuryParseError(f"worker reply is larger than the {MAX_REPLY_BYTES}-byte cap")
    allowed_set = frozenset(paths)
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    files: dict[str, bytes] = {}
    current: str | None = None
    body: list[str] = []
    for no, raw in enumerate(lines, 1):
        line = raw.rstrip()
        if line.startswith(_HEADER_PREFIX):
            header = _HEADER_RE.match(line)
            if header is None:
                raise MercuryParseError(f"line {no}: malformed FILE header {line[:120]!r}")
            path = header.group("path")
            _classify_header_path(path, allowed_set, no)
            if current is not None:
                raise MercuryParseError(f"line {no}: a FILE header inside the open block for {current!r}")
            if path in files:
                raise MercuryParseError(f"line {no}: duplicate block for {path!r}")
            current, body = path, []
        elif line == _END_MARK:
            if current is None:
                raise MercuryParseError(f"line {no}: END FILE without an open block")
            files[current] = _block_bytes(current, body)
            current = None
        elif current is not None:
            body.append(raw)
    if current is not None:
        raise MercuryParseError(f"the block for {current!r} is never closed (truncated reply?)")
    if not files:
        raise MercuryParseError("no '=== FILE: <path> ===' block in the reply")
    missing = [p for p in paths if p not in files]
    if missing:
        raise MercuryParseError(f"missing required output block(s): {missing}")
    return files


# ======================================================================================================= route
def route(adapter: Adapter, request: MercuryRequest) -> MercuryResponse:
    """Send ``request`` through ``adapter`` and parse the reply strictly; nothing touches the disk here."""
    if not isinstance(request, MercuryRequest):
        raise MercuryError("route needs a MercuryRequest")
    reply = adapter.respond(request)
    if not isinstance(reply, AdapterReply) or not isinstance(reply.text, str):
        raise MercuryError(f"adapter {getattr(adapter, 'label', adapter)!r} returned {type(reply).__name__}, "
                           "not an AdapterReply")
    if type(reply.output_tokens) is not int or reply.output_tokens < 0 or type(reply.tokens_measured) is not bool:
        raise MercuryError("adapter reply has an invalid output_tokens/tokens_measured")
    files = parse_file_blocks(reply.text, request.allowed_paths)
    return MercuryResponse(request, reply.text, MappingProxyType(files), reply.output_tokens, reply.tokens_measured,
                           str(getattr(adapter, "label", type(adapter).__name__)), bool(getattr(adapter, "live", False)),
                           MappingProxyType(dict(reply.meta)))


def make_ba(adapter: Adapter, allowed: Sequence[str], record: dict[str, Any]) -> Ba:
    """Earth's ``Ba``: BaTask -> MercuryRequest -> adapter -> strict parse -> exclusive writes into Mars only.

    ``record`` receives the prompt and reply hashes (and the reply text under ``reply_text``) for the run report.
    A parse failure raises inside ``Ba``, which Earth records as a ``worker_error`` HONEST_NULL.
    """
    paths = _check_allowed(allowed)

    def ba(task: BaTask) -> BaUsage:
        request = MercuryRequest(task.run_id, task.prompt, paths, task.max_output_tokens)
        record["prompt_sha256"] = request.prompt_sha256
        reply = adapter.respond(request)
        if isinstance(reply, AdapterReply) and isinstance(reply.text, str):
            record["reply"] = {"sha256": sha256_hex(reply.text.encode("utf-8", "surrogatepass")),
                               "chars": len(reply.text), "output_tokens": reply.output_tokens,
                               "tokens_measured": reply.tokens_measured, "meta": dict(reply.meta)}
            record["reply_text"] = reply.text
        response = route(_Replay(adapter, reply), request)
        staging = os.path.normpath(os.path.abspath(task.staging_dir))
        for rel, data in sorted(response.files.items()):
            dest = os.path.normpath(os.path.join(staging, *rel.split("/")))
            if os.path.commonpath([staging, dest]) != staging:      # unreachable after check_relpath; never trust
                raise MercuryError(f"{rel!r} escapes the Mars staging directory")
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            create_exclusive(dest, data)
        return BaUsage(response.output_tokens, 0.0)
    return ba


class _Replay:
    """Hands ``route`` the reply ``make_ba`` already obtained (the adapter is called exactly once per run)."""

    def __init__(self, adapter: Adapter, reply: AdapterReply) -> None:
        self.label = getattr(adapter, "label", type(adapter).__name__)
        self.live = getattr(adapter, "live", False)
        self._reply = reply

    def respond(self, request: MercuryRequest) -> AdapterReply:
        return self._reply


def token_counter(allowed: Sequence[str]) -> Callable[[str], int]:
    """Earth's ``token_counter``: the Ma guard counts the full worker prompt, protocol preamble included."""
    paths = _check_allowed(allowed)
    return lambda task_prompt: estimate_tokens(compose_worker_prompt(task_prompt, paths))


def read_reply_file(path: str | os.PathLike[str]) -> str:
    """A saved external reply: one guarded read (no symlink), size-capped, strict UTF-8, a leading BOM dropped."""
    try:
        data = read_regular_bytes(path, max_bytes=MAX_REPLY_BYTES)
    except IntegrityError as e:
        raise MercuryError(str(e)) from e
    try:
        return data.decode("utf-8").removeprefix("﻿")
    except UnicodeDecodeError as e:
        raise MercuryError(f"{os.fspath(path)} is not UTF-8") from e


def utc_sast_stamps() -> dict[str, str]:
    now = datetime.now(timezone.utc).replace(microsecond=0)
    return {"utc": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "sast": now.astimezone(SAST).strftime("%Y-%m-%d %H:%M:%S SAST (UTC+2)")}


# ==================================================================================================== adapters
class FixtureAdapter:
    """Deterministic in-memory worker for offline unit tests. NON-LIVE (P14): proves plumbing, never a model."""
    live = False
    label = "fixture (deterministic, NON-LIVE: unit tests only)"

    def __init__(self, reply_text: str, output_tokens: int | None = None) -> None:
        self.reply_text, self.output_tokens = reply_text, output_tokens
        self.requests: list[MercuryRequest] = []

    def respond(self, request: MercuryRequest) -> AdapterReply:
        self.requests.append(request)
        measured = self.output_tokens is not None
        tokens = self.output_tokens if self.output_tokens is not None else estimate_tokens(self.reply_text)
        return AdapterReply(self.reply_text, tokens, measured, {"adapter": "fixture", "live": False})


HttpOpen = Callable[..., Any]


class OllamaAdapter:
    """Stateless local-model worker: one ``/api/generate`` POST, ``stream: false``, no ``context``/history.

    Proxies are disabled (``ProxyHandler({})``), the HTTP read is capped at ``max_response_bytes``, the timeout is
    bounded, token counts are the server's own ``prompt_eval_count``/``eval_count`` (never guessed), and a reply that
    stopped at the output limit (``done_reason == "length"``) or overflowed ``num_ctx`` is refused as truncated.
    """
    live = True

    def __init__(self, model: str, *, host: str = DEFAULT_OLLAMA_HOST, num_ctx: int = 16384,
                 timeout_s: float = 900.0, opener: HttpOpen | None = None,
                 max_response_bytes: int = MAX_HTTP_BYTES) -> None:
        if not isinstance(host, str) or not re.match(r"^https?://[^/\s]+$", host.rstrip("/")):
            raise MercuryError(f"ollama host must be an http(s)://host[:port] origin, got {host!r}")
        if type(num_ctx) is not int or num_ctx <= 0:
            raise MercuryError("num_ctx must be a positive int")
        if type(timeout_s) is bool or not isinstance(timeout_s, (int, float)) or not 0 < timeout_s <= 3600:
            raise MercuryError("timeout_s must be a number in (0, 3600]")
        if type(max_response_bytes) is not int or max_response_bytes <= 0:
            raise MercuryError("max_response_bytes must be a positive int")
        try:
            self._worker = OllamaWorker(model, host=host, num_ctx=num_ctx, timeout_s=float(timeout_s))
        except BenchError as e:
            raise MercuryError(str(e)) from e
        self.model, self.host, self.num_ctx, self.timeout_s = model, host.rstrip("/"), num_ctx, float(timeout_s)
        self.opener, self.max_response_bytes = opener, max_response_bytes
        self.label = f"ollama {model} @ {self.host} (num_ctx {num_ctx}, temperature 0, seed 0, stateless)"

    def _open(self) -> HttpOpen:
        return self.opener or urllib.request.build_opener(urllib.request.ProxyHandler({})).open

    def build_payload(self, request: MercuryRequest) -> dict[str, Any]:
        payload = self._worker.build_payload(request.worker_prompt(), request.max_output_tokens)
        if "context" in payload or payload.get("stream") is not False:    # stateless by construction
            raise MercuryError("internal: ollama payload must be non-streamed and carry no context")
        return payload

    def respond(self, request: MercuryRequest) -> AdapterReply:
        body = json.dumps(self.build_payload(request)).encode("utf-8")
        req = urllib.request.Request(f"{self.host}/api/generate", data=body,
                                     headers={"Content-Type": "application/json"}, method="POST")
        try:
            with self._open()(req, timeout=self.timeout_s) as resp:
                raw = resp.read(self.max_response_bytes + 1)
        except urllib.error.HTTPError as e:
            e.close()
            raise MercuryError(f"ollama /api/generate: HTTP {e.code} {e.reason}") from e
        except (urllib.error.URLError, ConnectionError, TimeoutError, OSError) as e:
            raise AdapterUnavailable(f"ollama /api/generate unreachable: {type(e).__name__}: {e}") from e
        if len(raw) > self.max_response_bytes:
            raise MercuryError(f"ollama reply is larger than the {self.max_response_bytes}-byte read cap")
        try:
            obj = strict_json_loads(raw, "ollama /api/generate")
            text, prompt_count, eval_count, meta = OllamaWorker.extract(obj)
        except BenchError as e:
            raise MercuryError(str(e)) from e
        if prompt_count + eval_count > self.num_ctx:
            raise MercuryError(f"prompt {prompt_count} + output {eval_count} tokens exceed num_ctx {self.num_ctx}: "
                               "the context was truncated")
        if eval_count > request.max_output_tokens:
            raise MercuryError(f"eval_count {eval_count} exceeds max_output_tokens {request.max_output_tokens}")
        return AdapterReply(text, eval_count, True, {"adapter": "ollama", "live": True, **meta})


# ===================================================================================================== handoff
_MANIFEST_KEYS: Final = frozenset({
    "schema", "run_id", "cartridge_id", "cartridge_sha256", "core_checksum", "prompt_sha256", "prompt_bytes",
    "prompt_tokens_estimate", "free_headroom_ratio", "ka", "allowed_paths", "pointer_hashes", "field_fingerprint",
    "texture", "spectrum_sha256", "context", "exported",
})
_POINTER_HASH_KEYS: Final = frozenset({"source", "target", "sha256"})
# Hash-bound (preflight refuses any drift): run_id, ka, allowed_paths, prompt_sha256 and the HandoffBinding keys
# (cartridge_id, cartridge_sha256, core_checksum, pointer_hashes, field_fingerprint, texture, spectrum_sha256).
# Informational (never compared on consume, but strictly typed so a malformed manifest is refused, not trusted):
_INFORMATIONAL_KEYS: Final = frozenset({"prompt_bytes", "prompt_tokens_estimate", "free_headroom_ratio", "context",
                                        "exported"})
_EXPORTED_KEYS: Final = frozenset({"utc", "sast"})
_MAX_CONTEXT_KEYS: Final = 64


@dataclass(frozen=True)
class HandoffBinding:
    """Everything a bundle is bound to besides the prompt bytes; a consume must reproduce it exactly."""
    cartridge_id: str
    cartridge_sha256: str
    core_checksum: str
    pointer_hashes: tuple[tuple[str, str, str], ...]      # (source cartridge_id, target cartridge_id, file sha256)
    field_fingerprint: str
    texture: str
    spectrum_sha256: Mapping[str, str]

    def as_json(self) -> dict[str, Any]:
        return {"cartridge_id": self.cartridge_id, "cartridge_sha256": self.cartridge_sha256,
                "core_checksum": self.core_checksum,
                "pointer_hashes": [{"source": s, "target": t, "sha256": h} for s, t, h in self.pointer_hashes],
                "field_fingerprint": self.field_fingerprint, "texture": self.texture,
                "spectrum_sha256": dict(sorted(self.spectrum_sha256.items()))}


@dataclass(frozen=True)
class HandoffManifest:
    run_id: str
    prompt_sha256: str
    ka: Ka
    allowed_paths: tuple[str, ...]
    binding: HandoffBinding
    raw: Mapping[str, Any]
    path: str


def _fence(text: str) -> str:
    longest = max((len(m.group(0)) for m in re.finditer(r"`+", text)), default=0)
    return "`" * max(4, longest + 1)


def _check_context(context: object, where: str = "manifest context") -> dict[str, str | list[str]]:
    """Informational context: an object of at most 64 keys whose values are strings or lists of strings."""
    if not isinstance(context, Mapping):
        raise MercuryError(f"{where} must be an object")
    if len(context) > _MAX_CONTEXT_KEYS:
        raise MercuryError(f"{where} has {len(context)} keys, above the {_MAX_CONTEXT_KEYS} cap")
    out: dict[str, str | list[str]] = {}
    for key, value in context.items():
        if not isinstance(key, str) or not key:
            raise MercuryError(f"{where} keys must be non-empty strings, got {key!r}")
        if isinstance(value, str):
            out[key] = value
        elif isinstance(value, (list, tuple)) and all(isinstance(v, str) for v in value):
            out[key] = list(value)
        else:
            raise MercuryError(f"{where}[{key!r}] must be a string or a list of strings, got {type(value).__name__}")
    return out


def _check_informational(obj: Mapping[str, Any]) -> None:
    """Type-exact checks for the keys a consume never compares (see ``_INFORMATIONAL_KEYS``)."""
    for key in ("prompt_bytes", "prompt_tokens_estimate"):
        value = obj[key]
        if type(value) is not int or value < 1:
            raise MercuryError(f"manifest {key} must be a positive int (bool is not accepted), got {value!r}")
    ratio = obj["free_headroom_ratio"]
    if type(ratio) not in (int, float) or not 0.0 <= ratio <= 1.0:      # NaN fails the range test
        raise MercuryError(f"manifest free_headroom_ratio must be a number in [0, 1], got {ratio!r}")
    _check_context(obj["context"])
    exported = obj["exported"]
    if not isinstance(exported, dict) or set(exported) != _EXPORTED_KEYS:
        raise MercuryError(f"manifest exported must be an object with exactly {sorted(_EXPORTED_KEYS)}")
    for key in sorted(_EXPORTED_KEYS):
        if not isinstance(exported[key], str) or not exported[key]:
            raise MercuryError(f"manifest exported.{key} must be a non-empty string")


def _manifest_binding(obj: Mapping[str, Any]) -> HandoffBinding:
    hashes = obj["pointer_hashes"]
    if not isinstance(hashes, list):
        raise MercuryError("manifest pointer_hashes must be a list")
    triples: list[tuple[str, str, str]] = []
    for i, item in enumerate(hashes):
        if not isinstance(item, dict) or set(item) != _POINTER_HASH_KEYS:
            raise MercuryError(f"manifest pointer_hashes[{i}] must have exactly {sorted(_POINTER_HASH_KEYS)}")
        if not isinstance(item["source"], str) or not isinstance(item["target"], str):
            raise MercuryError(f"manifest pointer_hashes[{i}] source/target must be strings")
        triples.append((item["source"], item["target"],
                        require_sha256_hex(item["sha256"], f"manifest pointer_hashes[{i}].sha256")))
    spectrum = obj["spectrum_sha256"]
    if not isinstance(spectrum, dict):
        raise MercuryError("manifest spectrum_sha256 must be an object")
    for rel, digest in spectrum.items():
        check_relpath(rel, "manifest spectrum_sha256 key")
        require_sha256_hex(digest, f"manifest spectrum_sha256[{rel!r}]")
    for key in ("cartridge_id", "field_fingerprint", "texture"):
        if not isinstance(obj[key], str) or not obj[key]:
            raise MercuryError(f"manifest {key} must be a non-empty string")
    return HandoffBinding(obj["cartridge_id"], require_sha256_hex(obj["cartridge_sha256"], "cartridge_sha256"),
                          require_sha256_hex(obj["core_checksum"], "core_checksum"), tuple(triples),
                          require_sha256_hex(obj["field_fingerprint"], "field_fingerprint"), obj["texture"],
                          MappingProxyType(dict(spectrum)))


class HandoffAdapter:
    """Consumes a reply saved from a fresh external session; the prompt must be byte-identical to the bundle's.

    ``export_bundle`` writes ``<run_id>.handoff.md`` (for a human paste) and ``<run_id>.handoff.json`` (the
    manifest); ``load_manifest`` re-validates the manifest; ``preflight`` must pass **before** ``earth.expand`` is
    called (drift is a refused input, not a model run: nothing is logged and the run id is not consumed). The
    adapter itself re-checks the prompt Earth actually renders (defence in depth).
    """
    live = True

    def __init__(self, reply_text: str, expected_prompt_sha256: str, *, output_tokens: int | None = None,
                 source: str = "handoff") -> None:
        if not isinstance(reply_text, str):
            raise MercuryError("reply_text must be text")
        self.reply_text = reply_text
        try:
            self.expected = require_sha256_hex(expected_prompt_sha256, "expected_prompt_sha256")
        except IntegrityError as e:
            raise MercuryError(str(e)) from e
        if output_tokens is not None and (type(output_tokens) is not int or output_tokens < 0):
            raise MercuryError("output_tokens must be a non-negative int")
        self.output_tokens = output_tokens
        self.label = f"handoff reply ({source})"

    def respond(self, request: MercuryRequest) -> AdapterReply:
        got = request.prompt_sha256
        if got != self.expected:
            raise HandoffDrift(f"prompt drift: Earth rendered sha256 {got}, the exported bundle was {self.expected}")
        measured = self.output_tokens is not None
        tokens = self.output_tokens if self.output_tokens is not None else estimate_tokens(self.reply_text)
        return AdapterReply(self.reply_text, tokens, measured, {"adapter": "handoff", "live": True})

    # ------------------------------------------------------------------------------------------- export side
    @staticmethod
    def bundle_paths(bundle_dir: str | os.PathLike[str], run_id: str) -> tuple[str, str]:
        rid = check_run_id(run_id)
        folder = os.fspath(bundle_dir)
        return os.path.join(folder, f"{rid}.handoff.md"), os.path.join(folder, f"{rid}.handoff.json")

    @staticmethod
    def export_bundle(bundle_dir: str | os.PathLike[str], request: MercuryRequest, *, ka: Ka,
                      binding: HandoffBinding, context: Mapping[str, Any], kill_criteria: Sequence[str],
                      consume_hint: str) -> dict[str, Any]:
        """Ma pre-flight, then write the Markdown bundle and the manifest (exclusive create, never overwritten)."""
        handoff_ka_from_json(ka_json(ka))        # export only what consume will accept
        if request.max_output_tokens != ka.max_output_tokens:
            raise MercuryError("request.max_output_tokens differs from ka.max_output_tokens")
        md_path, json_path = HandoffAdapter.bundle_paths(bundle_dir, request.run_id)
        for p in (md_path, json_path):
            if os.path.lexists(p):
                raise MercuryError(f"{p} exists: run ids are single-use")
        prompt = request.worker_prompt()
        tokens = estimate_tokens(prompt)
        failures, ratio = check_ma_headroom(tokens, ka)
        if failures:
            raise MercuryError("Ma pre-flight refused the bundle: " + "; ".join(failures))
        stamps = utc_sast_stamps()
        manifest: dict[str, Any] = {
            "schema": MANIFEST_SCHEMA, "run_id": request.run_id, **binding.as_json(),
            "prompt_sha256": sha256_hex(prompt.encode("utf-8")), "prompt_bytes": len(prompt.encode("utf-8")),
            "prompt_tokens_estimate": tokens, "free_headroom_ratio": round(ratio, 6), "ka": ka_json(ka),
            "allowed_paths": list(request.allowed_paths), "context": _check_context(context, "context"),
            "exported": stamps,
        }
        canonical_json_bytes(manifest)           # strict JSON or refuse (NaN, non-str keys, ...)
        fence = _fence(prompt)
        md = "\n".join([
            f"# Sol Mercury handoff bundle: {request.run_id}", "",
            "A stateless prompt bundle for a **brand-new** external model session with no prior history, tools or "
            "files. Everything the worker may use is inside the prompt below.", "",
            "| Field | Value |", "| :--- | :--- |",
            f"| Cartridge | `{binding.cartridge_id}` sha256 `{binding.cartridge_sha256}` |",
            f"| core_checksum | `{binding.core_checksum}` |",
            f"| Indra's Net pointers | {len(binding.pointer_hashes)} verified link(s) |",
            f"| Outputs | {', '.join(f'`{p}`' for p in request.allowed_paths)} |",
            f"| Texture | `{binding.texture}` |",
            f"| Field fingerprint | `{binding.field_fingerprint}` |",
            f"| Prompt | sha256 `{manifest['prompt_sha256']}`, {manifest['prompt_bytes']} bytes, ~{tokens} tokens "
            "(conservative bytes/3 estimate) |",
            f"| Ma pre-flight | free headroom {ratio:.4f} (>= 0.30 required) of an assumed "
            f"{ka.context_window_tokens}-token window, max output {ka.max_output_tokens} |",
            f"| Exported | {stamps['utc']} ({stamps['sast']}) |", "",
            "## Steps", "",
            "1. Open a brand-new session with no history, tools or files.",
            "2. Paste the text inside the fence below (between the BEGIN and END markers) as the only message.",
            "3. Save the model's raw reply verbatim (no edits) to a UTF-8 text file.",
            "4. Run the consume step with the same arguments as the export, plus the reply file:", "",
            "```text", consume_hint, "```", "",
            "Consume re-renders the prompt from the live cartridges and refuses the reply, before anything runs or is "
            "logged, if the run id, Ka, cartridge/pointer bindings or prompt SHA-256 differ from this bundle.", "",
            "## Kill criteria (pre-registered)", "", *[f"- {k}" for k in kill_criteria], "",
            "## Prompt", "", "<!-- BEGIN PROMPT -->", fence + "text", prompt.rstrip("\n"), fence,
            "<!-- END PROMPT -->", "",
        ])
        os.makedirs(os.fspath(bundle_dir), exist_ok=True)
        create_exclusive(md_path, md.encode("utf-8"))
        try:                                     # the manifest is the authority: written last, after the .md
            create_exclusive(json_path, (json.dumps(manifest, indent=2, sort_keys=True, ensure_ascii=False)
                                         + "\n").encode("utf-8"))
        except BaseException:
            try:
                os.unlink(md_path)
            except OSError:
                pass
            raise
        return {**manifest, "bundle_md": md_path, "bundle_json": json_path}

    # ------------------------------------------------------------------------------------------ consume side
    @staticmethod
    def load_manifest(path: str | os.PathLike[str]) -> HandoffManifest:
        """Strict manifest read: exact keys, the run-id guard, the type-exact handoff ``Ka``, digests and paths.

        Hash-bound keys are what ``preflight`` compares (run_id, ka, allowed_paths, prompt_sha256 and the binding);
        ``prompt_bytes``, ``prompt_tokens_estimate``, ``free_headroom_ratio``, ``context`` and ``exported`` are
        informational only, never compared, but still type-checked so a wrong type or shape is refused.
        """
        p = os.fspath(path)
        try:
            return HandoffAdapter._load_manifest(p)
        except MercuryError:
            raise
        except IntegrityError as e:              # e.g. a malformed digest: always surfaced as MercuryError
            raise MercuryError(f"handoff manifest {p} refused: {e}") from e

    @staticmethod
    def _load_manifest(p: str) -> HandoffManifest:
        try:
            obj = strict_json_loads(read_regular_bytes(p, max_bytes=MAX_MANIFEST_BYTES), p)
        except FileNotFoundError as e:
            raise MercuryError(f"handoff manifest {p} does not exist (run --adapter handoff-export with this "
                               "--run-id first)") from e
        except IntegrityError as e:
            raise MercuryError(f"handoff manifest unreadable: {e}") from e
        if not isinstance(obj, dict) or obj.get("schema") != MANIFEST_SCHEMA:
            raise MercuryError(f"{p} is not a {MANIFEST_SCHEMA} manifest")
        if set(obj) != _MANIFEST_KEYS:
            raise MercuryError(f"{p}: manifest keys differ (missing {sorted(_MANIFEST_KEYS - set(obj))}, unknown "
                               f"{sorted(set(obj) - _MANIFEST_KEYS)})")
        run_id = check_run_id(obj["run_id"])     # before any path is built from it
        ka = handoff_ka_from_json(obj["ka"])
        _check_informational(obj)
        allowed = obj["allowed_paths"]
        if not isinstance(allowed, list):
            raise MercuryError("manifest allowed_paths must be a list")
        return HandoffManifest(run_id, require_sha256_hex(obj["prompt_sha256"], "manifest prompt_sha256"), ka,
                               _check_allowed(allowed), _manifest_binding(obj), MappingProxyType(obj), p)

    @staticmethod
    def preflight(manifest: HandoffManifest, *, run_id: str, ka: Ka, request: MercuryRequest,
                  binding: HandoffBinding) -> None:
        """Raise ``HandoffDrift`` unless the re-rendered run matches the bundle exactly. Writes nothing."""
        if check_run_id(run_id) != manifest.run_id or request.run_id != manifest.run_id:
            raise HandoffDrift(f"run_id drift: consume asks for {run_id!r} / renders {request.run_id!r}, the bundle "
                               f"was exported for {manifest.run_id!r}")
        if json.dumps(ka_json(ka), sort_keys=True) != json.dumps(ka_json(manifest.ka), sort_keys=True):
            raise HandoffDrift(f"Ka drift: consume uses {ka_json(ka)}, the bundle was exported with "
                               f"{ka_json(manifest.ka)}")
        if tuple(request.allowed_paths) != manifest.allowed_paths:
            raise HandoffDrift(f"allowed_paths drift: {list(request.allowed_paths)} != {list(manifest.allowed_paths)}")
        live, frozen = binding.as_json(), manifest.binding.as_json()
        for key in sorted(frozen):
            if live[key] != frozen[key]:
                raise HandoffDrift(f"binding drift on {key}: the live workspace has {json.dumps(live[key])[:300]}, "
                                   f"the bundle has {json.dumps(frozen[key])[:300]}")
        rendered = request.prompt_sha256
        if rendered != manifest.prompt_sha256:
            raise HandoffDrift(f"prompt drift: this workspace renders sha256 {rendered}, the exported bundle was "
                               f"{manifest.prompt_sha256}; nothing was run or logged")
