"""Mercury Claude adapter: a truly blind, stateless ``claude -p`` worker (Sol Phase 4, Pillar 3a).

why= zero-history worker that cannot see the repo.

``ClaudeCliAdapter`` runs exactly one headless ``claude -p`` subprocess per call:

* **Blind by construction.** All built-in tools are disabled (``--tools ""``), MCP is limited to an empty explicit
  set (``--strict-mcp-config``), skills and slash commands are off (``--disable-slash-commands``), no setting source
  is loaded (``--setting-sources ""``), the default Claude Code system prompt (which embeds the working directory,
  platform and git status) is replaced by a short stateless one (``--system-prompt``), and the process runs inside a
  fresh, **empty** temporary ``cwd`` that is removed afterwards. The prompt goes in on stdin, never on the command
  line. After the call the scratch ``cwd`` must still be empty, or the call is refused.
* **Zero history.** ``--no-session-persistence`` and never ``--continue`` / ``--resume``: every call is a new
  conversation. ``build_command`` refuses any of ``FORBIDDEN_FLAGS``.
* **Subscription auth only.** ``--bare`` is never passed (it would skip the signed-in OAuth login), and
  ``ANTHROPIC_API_KEY`` is removed from the child environment so an API key can never silently take over.
* **Strict envelope.** ``--output-format json``: stdout must be one strict JSON object (no NaN, no duplicate keys)
  with ``type == "result"``. A non-zero exit, ``is_error: true``, a non-``success`` subtype, a timeout, a reply
  larger than ``max_response_bytes``, a missing ``structured_output`` when a ``json_schema`` was requested, or a
  written file in the scratch ``cwd`` raises ``MercuryError`` (``ClaudeRateLimited`` / ``ClaudeAuthError`` for a
  subscription limit or a lapsed login, so a harness can stop cleanly). A fake or partial reply is never returned.

Token usage is the CLI's own ``usage`` block (``input_tokens`` + cache reads/creations, ``output_tokens``), so it is
reported as measured. Verified CLI facts (``claude`` 2.1.330, Phase 4 Step 0): ``--max-turns`` is accepted although
``--help`` does not list it; ``--json-schema``, ``--effort {low,medium,high,xhigh,max}``, ``--tools ""`` and
``--no-session-persistence`` are listed.

Stated limits: the worker's model and effort are what the CLI reports, not independently metered; the scratch
``cwd`` is a scratch directory, not an OS sandbox (with every tool disabled the model has no way to act on it).

**Phase 5 structured-output fix (root cause verified live, ``claude`` 2.1.330).** The CLI delivers ``--json-schema``
output through an internal ``StructuredOutput`` tool and validates it against the schema. A schema with an upper size
bound (``maxLength`` / ``maxItems``) rejects an over-long answer; the model retries the tool until
``--max-turns`` is exhausted and the CLI exits 1 with ``subtype: error_max_turns`` (``stop_reason: tool_use``). That is
exactly the Phase 4B ``global_prompt_evolver`` failure (``GLOBAL_SCHEMA`` caps ``strategy`` at 1800 characters; the
model wrote ~2,500 output tokens). The same prompt without the bound succeeds even at ``--max-turns 1``;
``stop_reason: tool_use`` on its own is normal for every successful structured call. The fix:

* ``wire_schema`` strips the ``maxLength`` / ``maxItems`` keywords (keyword positions only: a property NAMED
  ``maxLength`` is kept) from the schema sent to the CLI (``relax_schema_bounds=True``, default); an unbounded schema
  is sent byte-identically to Phase 4B. ``enforce_bounds`` re-applies exactly those two bounds to the parsed object
  (strings truncated, arrays cut) and the clamp count is reported in ``meta["bounds_clamped"]``.
* A structured call that still ends in ``error_max_turns`` raises ``ClaudeStructuredOutputError`` and is retried
  ``structured_retries`` times (default 1); ``meta["structured_retries"]`` / ``meta["first_error"]`` log it, and the
  error's ``attempts`` attribute counts every CLI invocation, so a caller can charge retries to its call budget.
* Every CLI failure message now leads with ``subtype`` / ``terminal_reason`` / ``stop_reason`` (Phase 4B clipped the
  subtype away, which hid the root cause).
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field, replace
from typing import Any, Final

from mercury.router import AdapterReply, MercuryError, MercuryRequest
from schemas.primitives import IntegrityError, read_regular_bytes, require_sha256_hex, sha256_hex, strict_json_loads

__all__ = [
    "FORBIDDEN_FLAGS", "SCRUBBED_ENV", "DEFAULT_SYSTEM_PROMPT", "DEFAULT_MAX_RESPONSE_BYTES", "EFFORTS",
    "ClaudeRateLimited", "ClaudeAuthError", "ClaudeReply", "ClaudeCliAdapter", "resolve_claude_cli",
    "source_blob_sha256", "verify_source_sha256", "ClaudeStructuredOutputError", "UPPER_BOUND_KEYS", "wire_schema",
    "enforce_bounds",
]

FORBIDDEN_FLAGS: Final = frozenset({"--bare", "--continue", "-c", "--resume", "-r", "--fork-session",
                                    "--dangerously-skip-permissions", "--add-dir"})
# Removed from the child environment: an API key (subscription login only) and the parent session's coupling
# variables (the child must be a brand-new, unrelated conversation).
SCRUBBED_ENV: Final = frozenset({"ANTHROPIC_API_KEY", "CLAUDECODE", "CLAUDE_CODE_SESSION_ID",
                                 "CLAUDE_CODE_CHILD_NOTES_DIR", "CLAUDE_EFFORT"})
EFFORTS: Final = frozenset({"low", "medium", "high", "xhigh", "max"})
DEFAULT_MAX_RESPONSE_BYTES: Final = 4 << 20
MAX_PROMPT_BYTES: Final = 1 << 20
DEFAULT_SYSTEM_PROMPT: Final = (
    "You are a stateless worker. You have no tools, no files, no repository and no prior conversation. Everything "
    "you may use is in the user message. Answer exactly in the output format the user message asks for.")
_RATE_RE: Final = re.compile(r"(?i)(usage limit|rate[ _-]?limit|too many requests|\b429\b|quota|limit reached|"
                             r"overloaded_error|\b529\b)")
_AUTH_RE: Final = re.compile(r"(?i)(failed to authenticate|not logged in|invalid api key|oauth token|"
                             r"auth(entication)? (error|failed)|claude auth login|\b401\b)")
_MODEL_RE: Final = re.compile(r"[A-Za-z0-9][A-Za-z0-9._\[\]-]{0,80}")
_CLIP: Final = 400


class ClaudeRateLimited(MercuryError):
    """The subscription (or API) reported a usage / rate limit: stop the run cleanly, keep partial results."""


class ClaudeAuthError(MercuryError):
    """The CLI is not signed in (or the login lapsed): no call can succeed until a human signs in again."""


class ClaudeStructuredOutputError(MercuryError):
    """The CLI exhausted ``--max-turns`` inside its ``StructuredOutput`` tool (``subtype: error_max_turns``)."""
    attempts: int = 1


# ======================================================================================= schema bounds (Phase 5)
UPPER_BOUND_KEYS: Final = frozenset({"maxLength", "maxItems"})
_NAME_MAPS: Final = frozenset({"properties", "patternProperties", "$defs", "definitions"})


def wire_schema(schema: Any, _names: bool = False) -> Any:
    """A deep copy of ``schema`` without the ``maxLength`` / ``maxItems`` keywords (the CLI's StructuredOutput validator
    retries on them). Only keyword positions are stripped: inside ``properties`` (and similar name maps) the keys are
    property names and are kept."""
    if isinstance(schema, Mapping):
        out = {}
        for k, v in schema.items():
            if not _names and k in UPPER_BOUND_KEYS:
                continue
            out[k] = wire_schema(v, not _names and k in _NAME_MAPS)
        return out
    if isinstance(schema, list):
        return [wire_schema(v) for v in schema]
    return schema


def enforce_bounds(value: Any, schema: Any) -> tuple[Any, int]:
    """``(value clamped to the schema's maxLength / maxItems, number of clamps)``. Pure: ``value`` is not mutated."""
    if not isinstance(schema, Mapping):
        return value, 0
    if isinstance(value, str):
        cap = schema.get("maxLength")
        if type(cap) is int and cap >= 0 and len(value) > cap:
            return value[:cap], 1
        return value, 0
    clamps = 0
    if isinstance(value, list):
        out = []
        for v in value:
            nv, n = enforce_bounds(v, schema.get("items"))
            out.append(nv)
            clamps += n
        cap = schema.get("maxItems")
        if type(cap) is int and cap >= 0 and len(out) > cap:
            out, clamps = out[:cap], clamps + 1
        return out, clamps
    if isinstance(value, Mapping):
        props = schema.get("properties")
        props = props if isinstance(props, Mapping) else {}
        result = {}
        for k, v in value.items():
            nv, n = enforce_bounds(v, props.get(k))
            result[k] = nv
            clamps += n
        return result, clamps
    return value, 0


def _clip(text: str, limit: int = _CLIP) -> str:
    text = text.replace("\r", "")
    return text if len(text) <= limit else text[:limit - 1] + "…"


@dataclass(frozen=True)
class ClaudeReply:
    """One verified ``claude -p`` result. ``input_tokens`` includes cache reads and cache creations."""
    text: str
    structured: Mapping[str, Any] | None
    input_tokens: int
    output_tokens: int
    total_cost_usd: float
    duration_ms: int
    wall_s: float
    num_turns: int
    models: tuple[str, ...]
    session_id: str
    meta: Mapping[str, Any] = field(default_factory=dict)

    def as_json(self) -> dict[str, Any]:
        return {"text": self.text, "structured": None if self.structured is None else dict(self.structured),
                "input_tokens": self.input_tokens, "output_tokens": self.output_tokens,
                "total_cost_usd": self.total_cost_usd, "duration_ms": self.duration_ms, "wall_s": self.wall_s,
                "num_turns": self.num_turns, "models": list(self.models), "session_id": self.session_id,
                "meta": dict(self.meta)}


# ============================================================================================ CLI resolution
def _version_key(name: str) -> tuple[int, ...]:
    parts = re.findall(r"\d+", name)
    return tuple(int(p) for p in parts) if parts else (-1,)


def resolve_claude_cli(explicit: str | None = None) -> str:
    """The ``claude`` executable: ``explicit`` > ``$SOL_CLAUDE_CLI`` > ``PATH`` > the newest desktop-app bundle."""
    for candidate in (explicit, os.environ.get("SOL_CLAUDE_CLI")):
        if candidate:
            if not os.path.isfile(candidate):
                raise MercuryError(f"claude CLI {candidate!r} is not a file")
            return os.path.abspath(candidate)
    found = shutil.which("claude")
    if found:
        return found
    appdata = os.environ.get("APPDATA")
    if appdata:
        root = os.path.join(appdata, "Claude", "claude-code")
        best: tuple[tuple[int, ...], str] | None = None
        if os.path.isdir(root):
            for version in os.listdir(root):
                vdir = os.path.join(root, version)
                if not os.path.isdir(vdir):
                    continue
                for build in os.listdir(vdir):
                    exe = os.path.join(vdir, build, "claude.exe")
                    if os.path.isfile(exe) and (best is None or _version_key(version) > best[0]):
                        best = (_version_key(version), exe)
        if best is not None:
            return best[1]
    raise MercuryError("claude CLI not found (set SOL_CLAUDE_CLI, put `claude` on PATH, or install Claude Code)")


# =================================================================================================== adapter
Runner = Callable[..., "subprocess.CompletedProcess[bytes]"]


def _require_count(obj: Mapping[str, Any], key: str, where: str) -> int:
    value = obj.get(key, 0)
    if value is None:
        return 0
    if type(value) is not int or value < 0:
        raise MercuryError(f"{where}.{key} is not a non-negative int: {value!r}")
    return value


class ClaudeCliAdapter:
    """Stateless ``claude -p`` adapter. ``respond`` implements Mercury's ``Adapter`` protocol; ``ask`` is the raw call.

    ``runner`` (default ``subprocess.run``) is injectable so unit tests never start a process.
    """
    live = True

    def __init__(self, *, model: str = "sonnet", effort: str = "low", timeout_s: float = 90.0,
                 max_response_bytes: int = DEFAULT_MAX_RESPONSE_BYTES, json_schema: Mapping[str, Any] | None = None,
                 system_prompt: str = DEFAULT_SYSTEM_PROMPT, max_turns: int | None = 3, cli_path: str | None = None,
                 scratch_parent: str | None = None, runner: Runner | None = None,
                 extra_env: Mapping[str, str] | None = None, relax_schema_bounds: bool = True,
                 structured_retries: int = 1) -> None:
        if not isinstance(model, str) or _MODEL_RE.fullmatch(model) is None:
            raise MercuryError(f"model must be a CLI model alias or name, got {model!r}")
        if effort not in EFFORTS:
            raise MercuryError(f"effort must be one of {sorted(EFFORTS)}, got {effort!r}")
        if type(timeout_s) is bool or not isinstance(timeout_s, (int, float)) or not 0 < timeout_s <= 3600:
            raise MercuryError("timeout_s must be a number in (0, 3600]")
        if type(max_response_bytes) is not int or max_response_bytes <= 0:
            raise MercuryError("max_response_bytes must be a positive int")
        if max_turns is not None and (type(max_turns) is not int or not 1 <= max_turns <= 32):
            raise MercuryError("max_turns must be None or an int in [1, 32]")
        if not isinstance(system_prompt, str) or not system_prompt.strip():
            raise MercuryError("system_prompt must be non-empty text")
        if json_schema is not None:
            self._check_schema(json_schema)
        if type(structured_retries) is not int or not 0 <= structured_retries <= 3:
            raise MercuryError("structured_retries must be an int in [0, 3]")
        self.relax_schema_bounds, self.structured_retries = bool(relax_schema_bounds), structured_retries
        self.model, self.effort, self.timeout_s = model, effort, float(timeout_s)
        self.max_response_bytes, self.json_schema = max_response_bytes, json_schema
        self.system_prompt, self.max_turns = system_prompt, max_turns
        self._cli_path, self.scratch_parent = cli_path, scratch_parent
        self.runner: Runner = runner or subprocess.run
        self.extra_env = dict(extra_env or {})
        self.label = f"claude -p (model {model}, effort {effort}, tools none, empty cwd, stateless)"
        self.calls = 0

    @staticmethod
    def _check_schema(schema: Mapping[str, Any]) -> None:
        if not isinstance(schema, Mapping) or schema.get("type") != "object":
            raise MercuryError("json_schema must be a JSON Schema object with type 'object'")
        try:
            json.dumps(schema, allow_nan=False)
        except (TypeError, ValueError) as e:
            raise MercuryError(f"json_schema is not strict JSON: {e}") from e

    # ------------------------------------------------------------------------------------------ command line
    def cli_path(self) -> str:
        return resolve_claude_cli(self._cli_path)

    def build_command(self, *, json_schema: Mapping[str, Any] | None = None, cli: str | None = None) -> list[str]:
        """The exact argv. Never ``--bare`` / ``--continue`` / ``--resume``; the prompt is sent on stdin."""
        schema = self.json_schema if json_schema is None else json_schema
        cmd = [cli or self.cli_path(), "-p", "--output-format", "json", "--tools", "", "--model", self.model,
               "--effort", self.effort, "--no-session-persistence", "--setting-sources", "", "--strict-mcp-config",
               "--disable-slash-commands", "--system-prompt", self.system_prompt]
        if self.max_turns is not None:
            cmd += ["--max-turns", str(self.max_turns)]
        if schema is not None:
            self._check_schema(schema)
            sent = wire_schema(schema) if self.relax_schema_bounds else schema
            cmd += ["--json-schema", json.dumps(sent, sort_keys=True, separators=(",", ":"))]
        bad = FORBIDDEN_FLAGS.intersection(cmd)
        if bad:                                  # unreachable by construction; never trust it silently
            raise MercuryError(f"internal: forbidden flag(s) {sorted(bad)} in the worker command")
        return cmd

    def child_env(self) -> dict[str, str]:
        env = {k: v for k, v in os.environ.items() if k not in SCRUBBED_ENV}
        env.update(self.extra_env)
        for k in SCRUBBED_ENV:
            env.pop(k, None)
        return env

    # ---------------------------------------------------------------------------------------------- the call
    def ask(self, prompt: str, *, json_schema: Mapping[str, Any] | None = None) -> ClaudeReply:
        """One blind call. Raises ``MercuryError`` (or a subclass) on any defect; never returns a partial reply."""
        if not isinstance(prompt, str) or not prompt.strip():
            raise MercuryError("prompt must be non-empty text")
        data = prompt.encode("utf-8")
        if len(data) > MAX_PROMPT_BYTES:
            raise MercuryError(f"prompt is larger than the {MAX_PROMPT_BYTES}-byte cap")
        schema = self.json_schema if json_schema is None else json_schema
        retries = 0
        first_error = ""
        while True:
            try:
                reply = self._ask_once(data, schema)
            except ClaudeStructuredOutputError as e:
                e.attempts = retries + 1
                if schema is None or retries >= self.structured_retries:
                    raise
                retries += 1
                first_error = first_error or str(e)[:300]
                continue
            if retries:
                reply = replace(reply, meta={**reply.meta, "structured_retries": retries, "first_error": first_error})
            return reply

    def _ask_once(self, data: bytes, schema: Mapping[str, Any] | None) -> ClaudeReply:
        cmd = self.build_command(json_schema=schema)
        parent = self.scratch_parent
        if parent is not None:
            os.makedirs(parent, exist_ok=True)
        cwd = tempfile.mkdtemp(prefix="sol-blind-", dir=parent)
        self.calls += 1
        started = time.monotonic()
        try:
            try:
                proc = self.runner(cmd, input=data, capture_output=True, cwd=cwd, env=self.child_env(),
                                   timeout=self.timeout_s, check=False)
            except subprocess.TimeoutExpired as e:
                raise MercuryError(f"claude -p timed out after {self.timeout_s} s (the child was killed)") from e
            except OSError as e:
                raise MercuryError(f"claude -p could not start: {type(e).__name__}: {e}") from e
            wall = time.monotonic() - started
            leftovers = sorted(os.listdir(cwd))
            if leftovers:
                raise MercuryError(f"the blind worker's scratch cwd is not empty after the call: {leftovers[:5]}")
        finally:
            shutil.rmtree(cwd, ignore_errors=True)
        return self._parse(proc, wall, schema)

    def _parse(self, proc: "subprocess.CompletedProcess[bytes]", wall: float,
               schema: Mapping[str, Any] | None) -> ClaudeReply:
        want_structured = schema is not None
        stdout = proc.stdout or b""
        stderr = (proc.stderr or b"").decode("utf-8", "replace")
        if len(stdout) > self.max_response_bytes:
            raise MercuryError(f"claude -p reply is {len(stdout)} bytes, above the {self.max_response_bytes}-byte cap "
                               "(refused as truncated/oversized)")
        envelope: Any = None
        if stdout.strip():
            try:
                envelope = strict_json_loads(stdout.strip(), "claude -p envelope")
            except IntegrityError as e:
                envelope = e
        text_hint = ""
        if isinstance(envelope, dict) and isinstance(envelope.get("result"), str):
            text_hint = envelope["result"]
        problem_text = f"{text_hint}\n{stderr}"
        if proc.returncode != 0 or not isinstance(envelope, dict) or envelope.get("is_error") is not False:
            detail = _clip(text_hint or stderr or (str(envelope) if envelope is not None else "no output"))
            status = ""
            if isinstance(envelope, dict):
                status = (f" [subtype={envelope.get('subtype')!r} terminal_reason={envelope.get('terminal_reason')!r} "
                          f"stop_reason={envelope.get('stop_reason')!r} num_turns={envelope.get('num_turns')!r} "
                          f"errors={_clip(str(envelope.get('errors')), 160)}]")
            where = f"claude -p failed (exit {proc.returncode}){status}: {detail}"
            if _AUTH_RE.search(problem_text):
                raise ClaudeAuthError(where)
            if _RATE_RE.search(problem_text):
                raise ClaudeRateLimited(where)
            if isinstance(envelope, IntegrityError):
                raise MercuryError(f"claude -p stdout is not one strict JSON object: {envelope}")
            if isinstance(envelope, dict) and envelope.get("subtype") == "error_max_turns":
                raise ClaudeStructuredOutputError(where)
            raise MercuryError(where)
        if envelope.get("type") != "result":
            raise MercuryError(f"claude -p envelope type is {envelope.get('type')!r}, not 'result'")
        if envelope.get("subtype") != "success":
            if envelope.get("subtype") == "error_max_turns":
                raise ClaudeStructuredOutputError(f"claude -p ended with subtype 'error_max_turns' (terminal_reason "
                                                  f"{envelope.get('terminal_reason')!r})")
            raise MercuryError(f"claude -p ended with subtype {envelope.get('subtype')!r} (e.g. max turns)")
        result = envelope.get("result")
        if not isinstance(result, str):
            raise MercuryError("claude -p envelope has no text result")
        usage = envelope.get("usage")
        if not isinstance(usage, dict):
            raise MercuryError("claude -p envelope has no usage block (token usage would be unmeasured)")
        input_tokens = sum(_require_count(usage, k, "usage") for k in
                           ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens"))
        output_tokens = _require_count(usage, "output_tokens", "usage")
        cost = envelope.get("total_cost_usd", 0.0)
        if type(cost) is bool or not isinstance(cost, (int, float)) or not cost >= 0:
            raise MercuryError(f"claude -p total_cost_usd is invalid: {cost!r}")
        duration = _require_count(envelope, "duration_ms", "envelope")
        turns = _require_count(envelope, "num_turns", "envelope")
        denials = envelope.get("permission_denials", [])
        if denials:                              # with no tools there is nothing to deny: a tool was attempted
            raise MercuryError(f"claude -p attempted {len(denials)} tool call(s) although tools are disabled")
        models_raw = envelope.get("modelUsage", {})
        models = tuple(sorted(models_raw)) if isinstance(models_raw, dict) else ()
        structured: Mapping[str, Any] | None = None
        clamped = 0
        if want_structured:
            raw = envelope.get("structured_output")
            if raw is None:                      # fall back to a strict JSON object as the whole text result
                try:
                    raw = strict_json_loads(result.strip().encode("utf-8"), "claude -p structured result")
                except IntegrityError as e:
                    raise MercuryError(f"a json_schema was requested but no structured output came back: {e}") from e
            if not isinstance(raw, dict):
                raise MercuryError("claude -p structured output is not a JSON object")
            if self.relax_schema_bounds:
                raw, clamped = enforce_bounds(raw, schema)
            structured = raw
        session = envelope.get("session_id")
        meta_extra: dict[str, Any] = {}
        if want_structured and self.relax_schema_bounds:
            meta_extra["bounds_clamped"] = clamped
        return ClaudeReply(result, structured, input_tokens, output_tokens, float(cost), duration, round(wall, 3),
                           turns, models, session if isinstance(session, str) else "",
                           {"adapter": "claude_cli", "live": True, "model_alias": self.model, "effort": self.effort,
                            "terminal_reason": envelope.get("terminal_reason"), "stop_reason": envelope.get("stop_reason"),
                            **meta_extra})

    def respond(self, request: MercuryRequest) -> AdapterReply:
        """Mercury ``Adapter``: send the protocol prompt blind and return the measured reply (parsed by ``route``)."""
        reply = self.ask(request.worker_prompt())
        if reply.output_tokens > request.max_output_tokens:
            raise MercuryError(f"output_tokens {reply.output_tokens} exceeds max_output_tokens "
                               f"{request.max_output_tokens}")
        return AdapterReply(reply.text, reply.output_tokens, True,
                            {**reply.meta, "input_tokens": reply.input_tokens, "duration_ms": reply.duration_ms,
                             "models": list(reply.models), "total_cost_usd": reply.total_cost_usd})


# ============================================================================================ source pinning
def source_blob_sha256(path: str | os.PathLike[str], *, max_bytes: int = 64 << 20) -> str:
    """SHA-256 of a target source file's exact bytes (regular-file guard: no symlink, no device, size-capped)."""
    try:
        return sha256_hex(read_regular_bytes(path, max_bytes=max_bytes))
    except IntegrityError as e:
        raise MercuryError(str(e)) from e


def verify_source_sha256(path: str | os.PathLike[str], expected: str) -> str:
    """Raise ``MercuryError`` unless ``path`` hashes to ``expected`` (pins source bytes next to a cartridge)."""
    try:
        want = require_sha256_hex(expected, "expected source sha256")
    except IntegrityError as e:
        raise MercuryError(str(e)) from e
    got = source_blob_sha256(path)
    if got != want:
        raise MercuryError(f"{os.fspath(path)}: source sha256 {got} is not the pinned {want}")
    return got
