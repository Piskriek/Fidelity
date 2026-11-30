"""Mercury Ollama adapter: one stateless local open-weight call per request (Sol Phase 5, Chorus Voice C).

why= a second, independent model family in the Chorus.

``OllamaAdapter`` talks to a local Ollama server over plain ``urllib.request`` (standard library only, no proxy) at
``POST /api/chat`` with:

* an explicit ``model`` (default ``qwen3.5:9b``), ``"stream": false`` and ``options.temperature = 0.0`` (plus a fixed
  ``seed``), so one request is one deterministic-as-possible JSON reply;
* ``"think": false`` (verified on Ollama 0.40.7: the reply carries no ``thinking`` field). Older servers that ignore
  the flag may still emit ``<think>...</think>`` blocks inside ``message.content``; ``strip_think`` removes every such
  block (and an unterminated leading one) before the text is used;
* ``"format"``: ``"json"`` or a JSON-Schema object, so ``ask(..., json_format=...)`` parses the content as one strict
  JSON object (no NaN, no duplicate keys);
* a strict timeout, a response-size cap (the body is read with a hard byte limit; a longer body is refused as
  truncated) and **no** conversation state (every call sends only its own system + user message).

Every defect (HTTP error, connection refused, timeout, oversized body, non-JSON envelope, ``error`` field, missing
``message.content``, non-object structured reply) raises ``MercuryError``; a fake or partial reply is never returned.
Token counts are Ollama's own ``prompt_eval_count`` / ``eval_count``; durations are its nanosecond counters.

``warm()`` sends one tiny request so the first real call does not pay the model load (37 s cold on the RTX 3080 in the
Phase 5 Step 0 probe, 0.27 s warm). ``probe()`` is a non-destructive ``GET /api/tags`` that returns the installed
model's digest for provenance. Nothing here starts, pulls or deletes a model.
"""
from __future__ import annotations

import json
import re
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Any, Final

from mercury.router import DEFAULT_OLLAMA_HOST, MercuryError
from schemas.primitives import IntegrityError, strict_json_loads

__all__ = [
    "DEFAULT_OLLAMA_MODEL", "DEFAULT_MAX_RESPONSE_BYTES", "OllamaReply", "OllamaAdapter", "strip_think",
]

DEFAULT_OLLAMA_MODEL: Final = "qwen3.5:9b"
DEFAULT_MAX_RESPONSE_BYTES: Final = 1 << 20
MAX_PROMPT_BYTES: Final = 1 << 20
_THINK_RE: Final = re.compile(r"<think>.*?</think>", re.DOTALL | re.IGNORECASE)
_OPEN_THINK_RE: Final = re.compile(r"^\s*<think>.*", re.DOTALL | re.IGNORECASE)
_MODEL_RE: Final = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:/-]{0,80}")

HttpOpen = Callable[..., Any]


def strip_think(text: str) -> str:
    """Remove every ``<think>...</think>`` block (and an unterminated leading ``<think>``) and trim the rest."""
    out = _THINK_RE.sub("", text)
    if "</think>" not in out.lower() and _OPEN_THINK_RE.match(out):
        out = ""                                 # an unterminated reasoning block: nothing usable follows it
    return out.strip()


@dataclass(frozen=True)
class OllamaReply:
    text: str
    structured: Mapping[str, Any] | None
    prompt_tokens: int
    output_tokens: int
    total_duration_ns: int
    wall_s: float
    model: str
    think_stripped: bool
    meta: Mapping[str, Any] = field(default_factory=dict)

    def as_json(self) -> dict[str, Any]:
        return {"text": self.text, "structured": None if self.structured is None else dict(self.structured),
                "prompt_tokens": self.prompt_tokens, "output_tokens": self.output_tokens,
                "total_duration_ns": self.total_duration_ns, "wall_s": self.wall_s, "model": self.model,
                "think_stripped": self.think_stripped, "meta": dict(self.meta)}


def _opener() -> HttpOpen:
    return urllib.request.build_opener(urllib.request.ProxyHandler({})).open


def _count(obj: Mapping[str, Any], key: str) -> int:
    v = obj.get(key, 0)
    return v if type(v) is int and v >= 0 else 0


class OllamaAdapter:
    """Stateless local ``/api/chat`` adapter. ``opener`` is injectable so unit tests never open a socket."""
    live = True

    def __init__(self, model: str = DEFAULT_OLLAMA_MODEL, *, host: str = DEFAULT_OLLAMA_HOST,
                 timeout_s: float = 180.0, max_response_bytes: int = DEFAULT_MAX_RESPONSE_BYTES,
                 temperature: float = 0.0, seed: int = 0, num_ctx: int | None = 8192, think: bool = False,
                 opener: HttpOpen | None = None) -> None:
        if not isinstance(model, str) or _MODEL_RE.fullmatch(model) is None:
            raise MercuryError(f"model must be an Ollama model name, got {model!r}")
        if not isinstance(host, str) or not host.startswith(("http://", "https://")):
            raise MercuryError("host must be an http(s) URL")
        if type(timeout_s) is bool or not isinstance(timeout_s, (int, float)) or not 0 < timeout_s <= 3600:
            raise MercuryError("timeout_s must be a number in (0, 3600]")
        if type(max_response_bytes) is not int or max_response_bytes <= 0:
            raise MercuryError("max_response_bytes must be a positive int")
        if type(temperature) is bool or not isinstance(temperature, (int, float)) or not 0.0 <= temperature <= 2.0:
            raise MercuryError("temperature must be a number in [0, 2]")
        self.model, self.host = model, host.rstrip("/")
        self.timeout_s, self.max_response_bytes = float(timeout_s), max_response_bytes
        self.temperature, self.seed, self.num_ctx, self.think = float(temperature), seed, num_ctx, bool(think)
        self.opener = opener
        self.calls = 0
        self.label = f"ollama /api/chat (model {model}, temperature {temperature}, think {think}, stateless)"

    # ------------------------------------------------------------------------------------------------ http
    def _open(self, req: Any, timeout: float) -> bytes:
        try:
            with (self.opener or _opener())(req, timeout=timeout) as resp:
                body = resp.read(self.max_response_bytes + 1)
        except urllib.error.HTTPError as e:
            detail = ""
            try:
                detail = e.read(400).decode("utf-8", "replace")
            except (OSError, AttributeError):
                pass
            raise MercuryError(f"ollama HTTP {e.code}: {detail[:300]}") from e
        except (urllib.error.URLError, ConnectionError, TimeoutError, OSError) as e:
            raise MercuryError(f"ollama unreachable or timed out: {type(e).__name__}: {e}"[:400]) from e
        if len(body) > self.max_response_bytes:
            raise MercuryError(f"ollama reply is above the {self.max_response_bytes}-byte cap (refused as truncated)")
        return body

    def build_body(self, prompt: str, *, system: str | None = None,
                   json_format: str | Mapping[str, Any] | None = None) -> dict[str, Any]:
        messages = ([{"role": "system", "content": system}] if system else []) + [{"role": "user", "content": prompt}]
        options: dict[str, Any] = {"temperature": self.temperature, "seed": self.seed}
        if self.num_ctx:
            options["num_ctx"] = self.num_ctx
        body: dict[str, Any] = {"model": self.model, "messages": messages, "stream": False, "think": self.think,
                                "options": options}
        if json_format is not None:
            if json_format != "json" and not isinstance(json_format, Mapping):
                raise MercuryError("json_format must be 'json' or a JSON-Schema object")
            body["format"] = json_format if json_format == "json" else dict(json_format)
        return body

    # ------------------------------------------------------------------------------------------------ calls
    def ask(self, prompt: str, *, system: str | None = None,
            json_format: str | Mapping[str, Any] | None = None) -> OllamaReply:
        """One stateless chat call. ``json_format`` set -> ``structured`` is the strict JSON object of the reply."""
        if not isinstance(prompt, str) or not prompt.strip():
            raise MercuryError("prompt must be non-empty text")
        body = self.build_body(prompt, system=system, json_format=json_format)
        data = json.dumps(body, ensure_ascii=False, allow_nan=False).encode("utf-8")
        if len(data) > MAX_PROMPT_BYTES:
            raise MercuryError(f"request is larger than the {MAX_PROMPT_BYTES}-byte cap")
        req = urllib.request.Request(f"{self.host}/api/chat", data=data, headers={"Content-Type": "application/json"},
                                     method="POST")
        self.calls += 1
        started = time.monotonic()
        raw = self._open(req, self.timeout_s)
        wall = time.monotonic() - started
        try:
            env = strict_json_loads(raw, "ollama /api/chat")
        except IntegrityError as e:
            raise MercuryError(f"ollama reply is not one strict JSON object: {e}") from e
        if not isinstance(env, dict):
            raise MercuryError("ollama reply is not a JSON object")
        if env.get("error"):
            raise MercuryError(f"ollama error: {str(env['error'])[:300]}")
        msg = env.get("message")
        content = msg.get("content") if isinstance(msg, dict) else None
        if not isinstance(content, str):
            raise MercuryError("ollama reply has no message.content")
        if env.get("done") is False:
            raise MercuryError("ollama reply is not done (partial)")
        text = strip_think(content)
        stripped = text != content.strip()
        structured: Mapping[str, Any] | None = None
        if json_format is not None:
            try:
                obj = strict_json_loads(text.encode("utf-8"), "ollama structured content")
            except IntegrityError as e:
                raise MercuryError(f"ollama content is not strict JSON: {e}") from e
            if not isinstance(obj, dict):
                raise MercuryError("ollama structured content is not a JSON object")
            structured = obj
        model = env.get("model") if isinstance(env.get("model"), str) else self.model
        return OllamaReply(text, structured, _count(env, "prompt_eval_count"), _count(env, "eval_count"),
                           _count(env, "total_duration"), round(wall, 3), model, stripped,
                           {"adapter": "ollama_chat", "live": True, "done_reason": env.get("done_reason"),
                            "load_duration_ns": _count(env, "load_duration"),
                            "thinking_field_present": isinstance(msg, dict) and bool(msg.get("thinking"))})

    def warm(self) -> OllamaReply:
        """Load the model with one tiny JSON call (not part of any measurement)."""
        return self.ask('Reply with the JSON object {"ok": true}.', json_format="json")

    def probe(self, *, timeout: float = 5.0) -> dict[str, Any] | None:
        """``GET /api/tags``: this model's ``{name, digest, size, details}``, or ``None`` if absent/unreachable."""
        req = urllib.request.Request(f"{self.host}/api/tags", method="GET")
        try:
            obj = strict_json_loads(self._open(req, timeout), "ollama /api/tags")
        except (MercuryError, IntegrityError):
            return None
        models = obj.get("models") if isinstance(obj, dict) else None
        if not isinstance(models, list):
            return None
        for m in models:
            if isinstance(m, dict) and m.get("name") == self.model:
                return {"name": m.get("name"), "digest": m.get("digest"), "size": m.get("size"),
                        "details": m.get("details")}
        return None
