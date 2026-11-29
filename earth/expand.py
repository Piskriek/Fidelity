"""Earth expand: stateless 4-factor artifact generator behind the Fravashi gate (Blueprint Sec 6.2 and 6.5).

why= verified seed grows checked artifacts.

Runtime objects are kept apart (Sec 6.2):

* ``Ren`` — run identity: a ``run_id`` and the ``cartridge_id`` the run expects to mount.
* ``Ib`` — the mounted cartridge, produced only by ``mount_ib`` after ``pluto.archive.verify_live`` *and*
  ``read_verified_cartridge`` agree on the same SHA-256 (tampered, untracked or swapped bytes are refused).
* ``Ka`` — the explicit budget: ``max_tokens``, ``context_window_tokens``, ``max_output_tokens``, ``max_cost`` and
  ``timeout_s``. ``bool``, NaN, infinity, zero and negative values are rejected at construction.
* ``Ba`` — any callable ``(BaTask) -> BaUsage``. It receives everything it may use in the task (prompt, element,
  staging directory) and must write its output files into ``task.staging_dir``. Earth keeps no global state.

The four factors: **Element** (the mounted core), **Spectrum** (a bounded, relative-frame list of files — never a
directory or a repository dump), **Texture** (the output format) and **Field** (the pre-registered Fravashi
contract: named checks, invariant checks and kill criteria, fixed before ``Ba`` runs; its fingerprint is computed
before the call and written to the ledger).

``expand`` runs the Ma guard (``free_headroom_ratio >= 0.30`` and the token ceilings) **before** ``Ba``; runs
``Ba`` against a fresh Mars staging directory; gathers the staged regular files; runs the built-in texture check
and every Field check; and grants Ase (``status="PASS"``, ``expand_passed`` logged) only if every check passed,
no invariant check failed and the reported usage stayed inside ``Ka``. Anything else is an HONEST_NULL: nothing
is promoted, ``honest_null`` is logged with the exact failures, and ``record_kintsugi_regression`` can append a
``kintsugi_regression`` commentary entry through Pluto without touching ``core_checksum``.

Stated limits: token counts use a conservative byte estimate unless a counter is supplied; ``Ba``'s reported
usage is trusted as reported (it cannot be metered from here); the timeout stops *waiting* for ``Ba`` (a Python
thread cannot be killed), and a late result is discarded. The Mars directory is a scratch directory, not an OS
security sandbox: ``Ba`` runs with this process's permissions. Staging, gathering and promotion never follow a
symlink or a Windows NTFS junction (a staged entry that is one is refused, never read, hashed or promoted). The
TypeScript texture check is lexical only.
"""
from __future__ import annotations

import ast
import math
import os
import shutil
import stat
import tempfile
import threading
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any, Final, Literal

from neptune.ledger import DEFAULT_LOCK_TIMEOUT_S, LedgerRow, open_ledger, verify_chain
from pluto.archive import (
    ArchiveReceipt, LiveVerification, archive_and_replace, canonical_live_path, verify_live,
)
from schemas.primitives import (
    IntegrityError, canonical_json_bytes, create_exclusive, read_regular_bytes, require_text, sha256_hex,
    strict_json_loads,
)
from schemas.saturn_cartridge import (
    Cartridge, append_commentary, parse_cartridge_bytes, read_verified_cartridge, serialize_cartridge,
)
from venus.reduce import blank_js_comments_and_strings

__all__ = [
    "TEXTURES", "MIN_FREE_HEADROOM_RATIO", "MAX_SPECTRUM_FILES", "MAX_SPECTRUM_BYTES", "MAX_STAGED_FILES",
    "MAX_STAGED_BYTES", "EarthError", "MountRefused", "Ren", "Ib", "Ka", "BaTask", "BaUsage", "Spectrum",
    "StagedOutput", "CheckResult", "FravashiCheck", "Field", "ExpandResult", "estimate_tokens", "mount_ib",
    "check_ma_headroom", "render_prompt", "expand", "record_kintsugi_regression",
]

Texture = Literal["python_code", "typescript_code", "unit_tests", "markdown_spec", "json_scene"]
TEXTURES: Final[frozenset[str]] = frozenset({"python_code", "typescript_code", "unit_tests", "markdown_spec",
                                             "json_scene"})
_TEXTURE_SUFFIXES: Final[Mapping[str, frozenset[str]]] = MappingProxyType({
    "python_code": frozenset({".py"}),
    "typescript_code": frozenset({".ts", ".tsx"}),
    "unit_tests": frozenset({".py"}),
    "markdown_spec": frozenset({".md"}),
    "json_scene": frozenset({".json"}),
})
MIN_FREE_HEADROOM_RATIO: Final = 0.30
MAX_SPECTRUM_FILES: Final = 32
MAX_SPECTRUM_BYTES: Final = 256 << 10
MAX_STAGED_FILES: Final = 256
MAX_STAGED_BYTES: Final = 8 << 20
MAX_DETAIL_CHARS: Final = 500
MAX_KINTSUGI_NOTE_CHARS: Final = 4000


class EarthError(IntegrityError):
    """An Earth input or contract was refused (programming/configuration error: raised, never logged as a run)."""


class MountRefused(EarthError):
    """The cartridge failed pre-mount verification; ``Ba`` was never invoked."""


def _clip(text: str, limit: int = MAX_DETAIL_CHARS) -> str:
    return text if len(text) <= limit else text[:limit - 1] + "…"


def _positive_int(value: object, where: str) -> int:
    if type(value) is not int or value <= 0:
        raise EarthError(f"{where}: expected a positive int (bool is not accepted), got {value!r}")
    return value


def _positive_float(value: object, where: str) -> float:
    if type(value) is bool or not isinstance(value, (int, float)):
        raise EarthError(f"{where}: expected a positive finite number (bool is not accepted), got {value!r}")
    number = float(value)
    if not math.isfinite(number) or number <= 0:
        raise EarthError(f"{where}: expected a positive finite number, got {value!r}")
    return number


# ===================================================================================== Ren / Ib / Ka / Ba
@dataclass(frozen=True)
class Ren:
    run_id: str
    cartridge_id: str

    def __post_init__(self) -> None:
        try:
            require_text(self.run_id, "ren.run_id")
            require_text(self.cartridge_id, "ren.cartridge_id")
        except EarthError:
            raise
        except IntegrityError as e:
            raise EarthError(str(e)) from e


@dataclass(frozen=True)
class Ib:
    """A cartridge mounted only after Pluto and Saturn verified the same bytes. Build it with ``mount_ib``."""
    cartridge_path: str
    cartridge: Cartridge
    file_sha256: str
    live: LiveVerification


@dataclass(frozen=True)
class Ka:
    max_tokens: int
    context_window_tokens: int
    max_output_tokens: int
    max_cost: float
    timeout_s: float

    def __post_init__(self) -> None:
        _positive_int(self.max_tokens, "ka.max_tokens")
        _positive_int(self.context_window_tokens, "ka.context_window_tokens")
        _positive_int(self.max_output_tokens, "ka.max_output_tokens")
        object.__setattr__(self, "max_cost", _positive_float(self.max_cost, "ka.max_cost"))
        object.__setattr__(self, "timeout_s", _positive_float(self.timeout_s, "ka.timeout_s"))


@dataclass(frozen=True)
class BaTask:
    """Everything a stateless worker may use. ``element`` is a private deep copy (``Ba`` cannot edit ``Ib``)."""
    run_id: str
    prompt: str
    element: Mapping[str, Any]
    spectrum_files: Mapping[str, str]
    texture: str
    staging_dir: str
    max_output_tokens: int


@dataclass(frozen=True)
class BaUsage:
    output_tokens: int
    cost: float


Ba = Callable[[BaTask], BaUsage]


@dataclass(frozen=True)
class Spectrum:
    """A scoped task band: up to ``MAX_SPECTRUM_FILES`` files relative to ``root`` (directories are refused)."""
    root: str
    paths: tuple[str, ...]
    description: str

    def __post_init__(self) -> None:
        if isinstance(self.paths, str) or not isinstance(self.paths, tuple):
            raise EarthError("spectrum.paths must be a tuple of relative file paths")
        if not self.paths:
            raise EarthError("spectrum.paths must name at least one file")
        if len(self.paths) > MAX_SPECTRUM_FILES:
            raise EarthError(f"spectrum.paths names {len(self.paths)} files, above the {MAX_SPECTRUM_FILES} cap "
                             "(a spectrum is a slice, never a repository dump)")
        try:
            require_text(self.description, "spectrum.description")
        except IntegrityError as e:
            raise EarthError(str(e)) from e
        seen: set[str] = set()
        for p in self.paths:
            if not isinstance(p, str) or not p or os.path.isabs(p) or os.path.splitdrive(p)[0]:
                raise EarthError(f"spectrum path {p!r} must be a non-empty relative path")
            parts = p.replace("\\", "/").split("/")
            if any(part in ("", ".", "..") for part in parts):
                raise EarthError(f"spectrum path {p!r} must not contain empty, '.' or '..' segments")
            if p in seen:
                raise EarthError(f"spectrum path {p!r} is listed twice")
            seen.add(p)

    def read(self) -> dict[str, str]:
        root = os.path.normpath(os.path.abspath(self.root))
        if not os.path.isdir(root):
            raise EarthError(f"spectrum root {root} is not a directory")
        files: dict[str, str] = {}
        total = 0
        for p in self.paths:
            full = os.path.normpath(os.path.join(root, p))
            if os.path.commonpath([root, full]) != root:
                raise EarthError(f"spectrum path {p!r} escapes its root")
            if os.path.isdir(full):
                raise EarthError(f"spectrum path {p!r} is a directory; list files explicitly")
            try:
                data = read_regular_bytes(full, max_bytes=MAX_SPECTRUM_BYTES)
                text = data.decode("utf-8")
            except FileNotFoundError as e:
                raise EarthError(f"spectrum file {p!r} does not exist") from e
            except (IntegrityError, OSError, UnicodeDecodeError) as e:
                raise EarthError(f"spectrum file {p!r} is unreadable as bounded UTF-8 ({type(e).__name__})") from e
            total += len(data)
            if total > MAX_SPECTRUM_BYTES:
                raise EarthError(f"spectrum is larger than the {MAX_SPECTRUM_BYTES}-byte cap")
            files[p.replace("\\", "/")] = text
        return files


# ========================================================================================== Field contract
@dataclass(frozen=True)
class StagedOutput:
    """The staged files ``Ba`` produced (read-only mapping of POSIX relative path -> bytes)."""
    texture: str
    files: Mapping[str, bytes]
    element: Mapping[str, Any]


@dataclass(frozen=True)
class CheckResult:
    name: str
    passed: bool
    detail: str
    kind: Literal["texture", "fravashi", "invariant"]

    def as_json(self) -> dict[str, Any]:
        return {"name": self.name, "passed": self.passed, "detail": self.detail, "kind": self.kind}


CheckFn = Callable[[StagedOutput], "bool | tuple[bool, str]"]


@dataclass(frozen=True)
class FravashiCheck:
    name: str
    fn: CheckFn

    def __post_init__(self) -> None:
        try:
            require_text(self.name, "fravashi check name")
        except IntegrityError as e:
            raise EarthError(str(e)) from e
        if not callable(self.fn):
            raise EarthError(f"fravashi check {self.name!r} is not callable")


@dataclass(frozen=True)
class Field:
    """The pre-registered contract. At least one check (Fravashi or invariant) and one kill criterion are required.

    ``invariant_checks`` maps an exact ``core_invariants`` string to a check; an entry naming no mounted invariant
    makes the run an HONEST_NULL before ``Ba`` starts. Invariants without a check are reported as unchecked,
    never as verified; ``require_all_invariants_checked=True`` turns any unchecked invariant into a refusal.
    """
    checks: tuple[FravashiCheck, ...]
    kill_criteria: tuple[str, ...]
    invariant_checks: tuple[tuple[str, CheckFn], ...] = ()
    require_all_invariants_checked: bool = False

    def __post_init__(self) -> None:
        if not isinstance(self.checks, tuple) or not all(isinstance(c, FravashiCheck) for c in self.checks):
            raise EarthError("field.checks must be a tuple of FravashiCheck")
        if not isinstance(self.kill_criteria, tuple) or not self.kill_criteria:
            raise EarthError("field.kill_criteria must be a non-empty tuple of declared criteria")
        try:
            for i, k in enumerate(self.kill_criteria):
                require_text(k, f"field.kill_criteria[{i}]")
        except IntegrityError as e:
            raise EarthError(str(e)) from e
        if not isinstance(self.invariant_checks, tuple):
            raise EarthError("field.invariant_checks must be a tuple of (invariant, check) pairs")
        for pair in self.invariant_checks:
            if (not isinstance(pair, tuple) or len(pair) != 2 or not isinstance(pair[0], str)
                    or not callable(pair[1])):
                raise EarthError("field.invariant_checks entries must be (invariant text, callable)")
        if not self.checks and not self.invariant_checks:
            raise EarthError("field must pre-register at least one check: an empty gate can never grant Ase")
        names = [c.name for c in self.checks]
        if len(set(names)) != len(names):
            raise EarthError("field check names must be unique")
        invariants = [inv for inv, _ in self.invariant_checks]
        if len(set(invariants)) != len(invariants):
            raise EarthError("field.invariant_checks names an invariant twice")
        if type(self.require_all_invariants_checked) is not bool:
            raise EarthError("field.require_all_invariants_checked must be a bool")

    def fingerprint(self) -> str:
        """SHA-256 of the declared contract (names, callables' qualified names, kill criteria, flags)."""
        def ident(fn: Callable[..., Any]) -> str:
            return f"{getattr(fn, '__module__', '?')}.{getattr(fn, '__qualname__', type(fn).__name__)}"
        body = {
            "checks": [[c.name, ident(c.fn)] for c in self.checks],
            "kill_criteria": list(self.kill_criteria),
            "invariant_checks": [[inv, ident(fn)] for inv, fn in self.invariant_checks],
            "require_all_invariants_checked": self.require_all_invariants_checked,
        }
        return sha256_hex(canonical_json_bytes(body))


@dataclass(frozen=True)
class ExpandResult:
    status: Literal["PASS", "HONEST_NULL"]
    ren: Ren
    texture: str
    stage: str                                   # where the run ended: "ma_guard", "worker", "gate", ...
    failures: tuple[str, ...]
    checks: tuple[CheckResult, ...]
    unchecked_invariants: tuple[str, ...]
    artifacts: Mapping[str, bytes]               # empty on HONEST_NULL: nothing is promoted
    promoted_paths: tuple[str, ...]
    field_fingerprint: str
    prompt_tokens: int
    output_tokens: int | None
    cost: float | None
    free_headroom_ratio: float | None
    ledger_event: LedgerRow
    cartridge_path: str | None
    core_checksum: str | None

    @property
    def checks_passed(self) -> int:
        return sum(1 for c in self.checks if c.passed)

    @property
    def verified_deltas(self) -> int:
        return len(self.artifacts) if self.status == "PASS" else 0


# ================================================================================================== helpers
def estimate_tokens(text: str) -> int:
    """Conservative token estimate: ceil(UTF-8 bytes / 3). Real tokenizers usually yield fewer tokens."""
    return -(-len(text.encode("utf-8")) // 3)


def _log(ledger_path: str | os.PathLike[str], event: Literal["expand_passed", "honest_null"],
         payload: dict[str, Any], floor: int, lock_timeout: float) -> LedgerRow:
    with open_ledger(ledger_path, lock_timeout=lock_timeout) as writer:
        return writer.append(event, payload, long_count=max(floor, writer.head.long_count))


def mount_ib(ren: Ren, cartridge_path: str | os.PathLike[str], ledger_path: str | os.PathLike[str], *,
             lock_timeout: float = DEFAULT_LOCK_TIMEOUT_S) -> Ib:
    """Fail-closed mount: ``verify_live`` then ``read_verified_cartridge``; both must see the same bytes."""
    live_path = canonical_live_path(cartridge_path)
    try:
        live = verify_live(live_path, ledger_path, lock_timeout=lock_timeout)
        verified = read_verified_cartridge(live_path)
    except (IntegrityError, OSError) as e:
        raise MountRefused(f"pre-mount verification refused {live_path}: {type(e).__name__}: {e}") from e
    if verified.file_sha256 != live.sha256:
        raise MountRefused(f"{live_path} changed between Pluto verification and the Saturn read")
    if verified.cartridge["ren"]["cartridge_id"] != ren.cartridge_id:
        raise MountRefused(f"mounted cartridge is {verified.cartridge['ren']['cartridge_id']!r}, the run expects "
                           f"{ren.cartridge_id!r}")
    return Ib(live_path, verified.cartridge, verified.file_sha256, live)


def check_ma_headroom(prompt_tokens: int, ka: Ka) -> tuple[list[str], float]:
    """The Ma guard. Returns ``(failures, free_headroom_ratio)``; an empty list means the call may proceed."""
    if type(prompt_tokens) is not int or prompt_tokens < 0:
        raise EarthError(f"prompt_tokens must be a non-negative int, got {prompt_tokens!r}")
    needed = prompt_tokens + ka.max_output_tokens
    ratio = (ka.context_window_tokens - needed) / ka.context_window_tokens
    failures: list[str] = []
    if needed > ka.context_window_tokens:
        failures.append(f"ka_budget_overflow: prompt {prompt_tokens} + max_output {ka.max_output_tokens} = {needed} "
                        f"> context_window_tokens {ka.context_window_tokens}")
    if needed > ka.max_tokens:
        failures.append(f"ka_budget_overflow: prompt {prompt_tokens} + max_output {ka.max_output_tokens} = {needed} "
                        f"> max_tokens {ka.max_tokens}")
    # Exact integer form of (window - needed) / window >= 0.30, so the boundary has no float rounding.
    if (ka.context_window_tokens - needed) * 10 < 3 * ka.context_window_tokens:
        failures.append(f"ma_headroom: free_headroom_ratio {ratio:.4f} < {MIN_FREE_HEADROOM_RATIO:.2f} "
                        f"({needed} of {ka.context_window_tokens} tokens committed)")
    return failures, ratio


def _render_prompt(ren: Ren, element: Mapping[str, Any], spectrum: Spectrum, files: Mapping[str, str],
                   texture: str, fld: Field, ka: Ka) -> str:
    body = {
        "schema": "janus-earth-task-v1", "run_id": ren.run_id, "element": element,
        "spectrum": {"description": spectrum.description, "files": dict(files)}, "texture": texture,
        "field": {"checks": [c.name for c in fld.checks], "kill_criteria": list(fld.kill_criteria),
                  "invariant_checks": [inv for inv, _ in fld.invariant_checks]},
        "max_output_tokens": ka.max_output_tokens,
        "instructions": "Write only the requested artifact files into the staging directory.",
    }
    return canonical_json_bytes(body).decode("utf-8")


def render_prompt(ren: Ren, element: Mapping[str, Any], spectrum: Spectrum, files: Mapping[str, str],
                  texture: str, fld: Field, ka: Ka) -> str:
    """The exact prompt ``expand`` hands to ``Ba`` (canonical JSON). Public so an out-of-process worker bundle can
    carry the same bytes; a consumer must still compare SHA-256 against the prompt ``expand`` renders itself."""
    return _render_prompt(ren, element, spectrum, files, texture, fld, ka)


def _call_ba(ba: Ba, task: BaTask, timeout_s: float) -> tuple[BaUsage | None, str | None]:
    box: dict[str, Any] = {}

    def run() -> None:
        try:
            box["result"] = ba(task)
        except BaseException as e:               # surfaced as a failure below, never swallowed
            box["error"] = e

    worker = threading.Thread(target=run, name=f"janus-ba-{task.run_id}", daemon=True)
    worker.start()
    worker.join(timeout_s)
    if worker.is_alive():
        return None, f"timeout: Ba did not return within {timeout_s} s (its late result is discarded)"
    if "error" in box:
        e = box["error"]
        return None, _clip(f"worker_error: {type(e).__name__}: {e}")
    result = box.get("result")
    if isinstance(result, Mapping) and set(result) == {"output_tokens", "cost"}:
        result = BaUsage(result["output_tokens"], result["cost"])
    if not isinstance(result, BaUsage):
        return None, f"worker_usage_invalid: Ba returned {type(result).__name__}, expected BaUsage"
    tokens, cost = result.output_tokens, result.cost
    if type(tokens) is not int or tokens < 0:
        return None, f"worker_usage_invalid: output_tokens {tokens!r} is not a non-negative int"
    if type(cost) is bool or not isinstance(cost, (int, float)) or not math.isfinite(cost) or cost < 0:
        return None, f"worker_usage_invalid: cost {cost!r} is not a non-negative finite number"
    return BaUsage(tokens, float(cost)), None


def _is_link_or_junction(path: str | os.PathLike[str]) -> bool:
    """True for a symlink or a Windows NTFS junction (``os.path.islink`` is False for junctions)."""
    return os.path.islink(path) or getattr(os.path, "isjunction", lambda _p: False)(path)


def _collect_staged(staging: str) -> tuple[dict[str, bytes], list[str]]:
    """Gather the regular files under ``staging``; never follows (or reads through) a symlink or junction."""
    files: dict[str, bytes] = {}
    failures: list[str] = []
    total = 0
    try:
        root_st = os.lstat(staging)
    except OSError as e:
        return files, [_clip(f"staging_unsafe: staging root is unreadable: {type(e).__name__}: {e}")]
    if _is_link_or_junction(staging) or not stat.S_ISDIR(root_st.st_mode):
        return files, ["staging_unsafe: the staging root was replaced by a symlink, junction or non-directory"]

    def walk_error(e: OSError) -> None:
        failures.append(_clip(f"staging_unsafe: cannot list {e.filename}: {type(e).__name__}"))

    for folder, dirs, names in os.walk(staging, onerror=walk_error, followlinks=False):
        for d in list(dirs):
            full_d = os.path.join(folder, d)
            if _is_link_or_junction(full_d):
                rel_d = os.path.relpath(full_d, staging).replace(os.sep, "/")
                failures.append(f"staging_unsafe: {rel_d} is a symlinked directory or junction (never followed)")
                dirs.remove(d)
        dirs.sort()
        for name in sorted(names):
            full = os.path.join(folder, name)
            rel = os.path.relpath(full, staging).replace(os.sep, "/")
            try:
                st = os.lstat(full)
            except OSError as e:
                failures.append(_clip(f"staging_unsafe: {rel}: {type(e).__name__}: {e}"))
                continue
            if not stat.S_ISREG(st.st_mode):
                failures.append(f"staging_unsafe: {rel} is not a regular file")
                continue
            if _is_link_or_junction(full):
                failures.append(f"staging_unsafe: {rel} is a symlink or junction")
                continue
            if len(files) >= MAX_STAGED_FILES:
                failures.append(f"staging_over_cap: more than {MAX_STAGED_FILES} files")
                return files, failures
            try:
                data = read_regular_bytes(full, max_bytes=MAX_STAGED_BYTES)
            except (IntegrityError, OSError) as e:
                failures.append(_clip(f"staging_unsafe: {rel}: {type(e).__name__}: {e}"))
                continue
            total += len(data)
            if total > MAX_STAGED_BYTES:
                failures.append(f"staging_over_cap: more than {MAX_STAGED_BYTES} bytes")
                return files, failures
            files[rel] = data
    return files, failures


def _texture_check(texture: str, files: Mapping[str, bytes]) -> CheckResult:
    name = f"texture:{texture}"
    allowed = _TEXTURE_SUFFIXES[texture]
    if not files:
        return CheckResult(name, False, "no staged file", "texture")
    for rel, data in files.items():
        suffix = os.path.splitext(rel)[1].lower()
        if suffix not in allowed:
            return CheckResult(name, False, f"{rel}: suffix {suffix or '(none)'} not in {sorted(allowed)}", "texture")
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError:
            return CheckResult(name, False, f"{rel}: not UTF-8", "texture")
        if not text.strip():
            return CheckResult(name, False, f"{rel}: empty", "texture")
        if texture in ("python_code", "unit_tests"):
            try:
                tree = ast.parse(text, filename=rel)       # parsed, never executed
            except SyntaxError as e:
                return CheckResult(name, False, f"{rel}: SyntaxError line {e.lineno}", "texture")
            if texture == "unit_tests" and not any(
                    isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name.startswith("test")
                    for n in ast.walk(tree)):
                return CheckResult(name, False, f"{rel}: no test function", "texture")
        elif texture == "typescript_code":
            blanked, _, balanced = blank_js_comments_and_strings(text)
            if not balanced or any(blanked.count(a) != blanked.count(b) for a, b in ("()", "[]", "{}")):
                return CheckResult(name, False, f"{rel}: unbalanced comments/strings/brackets (lexical check)",
                                   "texture")
        elif texture == "markdown_spec":
            if not any(line.startswith("#") for line in text.splitlines()):
                return CheckResult(name, False, f"{rel}: no Markdown heading", "texture")
        elif texture == "json_scene":
            try:
                obj = strict_json_loads(data, rel)
            except IntegrityError as e:
                return CheckResult(name, False, _clip(str(e)), "texture")
            if not isinstance(obj, dict):
                return CheckResult(name, False, f"{rel}: top level is not a JSON object", "texture")
    detail = "lexical bracket/string balance only" if texture == "typescript_code" else "ok"
    return CheckResult(name, True, f"{len(files)} file(s): {detail}", "texture")


def _run_check(name: str, fn: CheckFn, staged: StagedOutput, kind: Literal["fravashi", "invariant"]) -> CheckResult:
    try:
        outcome = fn(staged)
    except Exception as e:
        return CheckResult(name, False, _clip(f"raised {type(e).__name__}: {e}"), kind)
    if type(outcome) is bool:
        return CheckResult(name, outcome, "ok" if outcome else "returned False", kind)
    if (isinstance(outcome, tuple) and len(outcome) == 2 and type(outcome[0]) is bool
            and isinstance(outcome[1], str)):
        return CheckResult(name, outcome[0], _clip(outcome[1]) or ("ok" if outcome[0] else "failed"), kind)
    return CheckResult(name, False, f"returned {type(outcome).__name__}, not bool or (bool, str)", kind)


def _promote(files: Mapping[str, bytes], promote_dir: str) -> list[str]:
    root = os.path.normpath(os.path.abspath(promote_dir))
    if not os.path.isdir(root) or _is_link_or_junction(root):
        raise EarthError(f"promote_dir {root} is not a real directory (symlinks and junctions are refused)")
    created: list[str] = []
    try:
        for rel, data in sorted(files.items()):
            parts = rel.split("/")
            dest = os.path.normpath(os.path.join(root, *parts))
            if os.path.commonpath([root, dest]) != root:
                raise EarthError(f"artifact {rel!r} escapes promote_dir")
            for depth in range(1, len(parts)):       # never write through a linked subdirectory
                sub = os.path.join(root, *parts[:depth])
                if _is_link_or_junction(sub):
                    raise EarthError(f"artifact {rel!r}: {sub} is a symlink or junction inside promote_dir")
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            create_exclusive(dest, data)             # never overwrites an existing file
            created.append(dest)
    except BaseException:
        for p in created:
            try:
                os.unlink(p)
            except OSError:
                pass
        raise
    return created


# ==================================================================================================== expand
def expand(ren: Ren, cartridge_path: str | os.PathLike[str], ka: Ka, ba: Ba, spectrum: Spectrum,
           texture: Texture, fld: Field, *, ledger_path: str | os.PathLike[str],
           promote_dir: str | os.PathLike[str] | None = None, token_counter: Callable[[str], int] | None = None,
           staging_parent: str | os.PathLike[str] | None = None,
           lock_timeout: float = DEFAULT_LOCK_TIMEOUT_S) -> ExpandResult:
    """Mount, guard, run ``Ba`` in Mars, gate, and log. Returns PASS or HONEST_NULL; raises only on refusal.

    Raised (not logged as a run): invalid arguments (``EarthError``) and pre-mount refusal (``MountRefused``,
    which is also logged as ``honest_null`` with ``stage="pre_mount"`` when the ledger exists and is intact; a
    missing ledger is never created just to record the refusal).
    """
    if not isinstance(ren, Ren) or not isinstance(ka, Ka) or not isinstance(spectrum, Spectrum) \
            or not isinstance(fld, Field):
        raise EarthError("ren, ka, spectrum and fld must be Ren, Ka, Spectrum and Field instances")
    if not callable(ba):
        raise EarthError("ba must be callable")
    if not isinstance(texture, str) or texture not in TEXTURES:
        raise EarthError(f"texture must be one of {sorted(TEXTURES)}, got {texture!r}")
    fingerprint = fld.fingerprint()              # the contract is fixed before Ba can run
    base_payload: dict[str, Any] = {
        "stage": "earth.expand", "run_id": ren.run_id, "cartridge_id": ren.cartridge_id, "texture": texture,
        "spectrum_paths": list(spectrum.paths), "field_fingerprint": fingerprint,
        "kill_criteria": list(fld.kill_criteria), "ba_invoked": False,
    }

    try:
        ib = mount_ib(ren, cartridge_path, ledger_path, lock_timeout=lock_timeout)
    except MountRefused as refusal:
        if not os.path.lexists(ledger_path):     # never create an orphan ledger just to record a refusal
            refusal.add_note(f"honest_null not recorded: ledger {os.fspath(ledger_path)} does not exist")
            raise
        try:
            _log(ledger_path, "honest_null", {**base_payload, "status": "HONEST_NULL", "end_stage": "pre_mount",
                                              "cartridge_path": canonical_live_path(cartridge_path),
                                              "failures": [_clip(str(refusal))]}, 0, lock_timeout)
        except Exception as log_error:           # KeyboardInterrupt/SystemExit propagate, never masked
            refusal.add_note(f"honest_null could not be recorded: {type(log_error).__name__}: {log_error}")
        raise

    cartridge = ib.cartridge
    floor = cartridge["ren"]["long_count"]
    base_payload.update(cartridge_path=ib.cartridge_path, cartridge_sha256=ib.file_sha256,
                        core_checksum=cartridge["core_checksum"], committed_seq=ib.live.committed_seq)
    element: dict[str, Any] = {"core_invariants": list(cartridge["core_invariants"]),
                               "state_vector": dict(cartridge["state_vector"]),
                               "pointers": [dict(p) for p in cartridge["pointers"]]}
    counter = token_counter or estimate_tokens
    files = spectrum.read()
    prompt = _render_prompt(ren, element, spectrum, files, texture, fld, ka)
    prompt_tokens = counter(prompt)
    if type(prompt_tokens) is not int or prompt_tokens < 0:
        raise EarthError(f"token_counter returned {prompt_tokens!r}, not a non-negative int")

    def finish(status: Literal["PASS", "HONEST_NULL"], stage: str, failures: list[str],
               checks: Sequence[CheckResult] = (), unchecked: Sequence[str] = (),
               usage: BaUsage | None = None, ratio: float | None = None,
               artifacts: Mapping[str, bytes] | None = None, promoted: Sequence[str] = ()) -> ExpandResult:
        payload = {
            **base_payload, "status": status, "end_stage": stage, "failures": list(failures),
            "checks": [c.as_json() for c in checks], "unchecked_invariants": list(unchecked),
            "prompt_tokens": prompt_tokens, "max_output_tokens": ka.max_output_tokens,
            "context_window_tokens": ka.context_window_tokens,
            "free_headroom_ratio": None if ratio is None else round(ratio, 6),
            "output_tokens": usage.output_tokens if usage else None, "cost": usage.cost if usage else None,
            "artifacts": {rel: sha256_hex(data) for rel, data in sorted((artifacts or {}).items())},
        }
        row = _log(ledger_path, "expand_passed" if status == "PASS" else "honest_null", payload, floor,
                   lock_timeout)
        return ExpandResult(status, ren, texture, stage, tuple(failures), tuple(checks), tuple(unchecked),
                            MappingProxyType(dict(artifacts or {})), tuple(promoted), fingerprint, prompt_tokens,
                            usage.output_tokens if usage else None, usage.cost if usage else None, ratio, row,
                            ib.cartridge_path, cartridge["core_checksum"])

    core = set(cartridge["core_invariants"])
    unknown = [inv for inv, _ in fld.invariant_checks if inv not in core]
    if unknown:
        return finish("HONEST_NULL", "field_contract", [_clip(f"field_contract_invalid: invariant check names "
                                                              f"no mounted invariant: {inv!r}") for inv in unknown])
    checked = {inv for inv, _ in fld.invariant_checks}
    unchecked = [inv for inv in cartridge["core_invariants"] if inv not in checked]
    if fld.require_all_invariants_checked and unchecked:
        return finish("HONEST_NULL", "field_contract", [f"field_contract_invalid: {len(unchecked)} invariant(s) "
                                                        "have no check but the field requires all"],
                      unchecked=unchecked)

    failures, ratio = check_ma_headroom(prompt_tokens, ka)
    if failures:
        return finish("HONEST_NULL", "ma_guard", failures, unchecked=unchecked, ratio=ratio)

    staging = tempfile.mkdtemp(prefix="janus-mars-",
                               dir=None if staging_parent is None else os.fspath(staging_parent))
    try:
        task = BaTask(ren.run_id, prompt, MappingProxyType(_deep_copy_json(element)),
                      MappingProxyType(dict(files)), texture, staging, ka.max_output_tokens)
        base_payload["ba_invoked"] = True
        started = time.monotonic()
        usage, worker_failure = _call_ba(ba, task, ka.timeout_s)
        elapsed = time.monotonic() - started
        if worker_failure is not None:
            return finish("HONEST_NULL", "worker", [worker_failure], unchecked=unchecked, ratio=ratio)
        if usage is None:                        # _call_ba returns usage or a failure, never neither
            raise EarthError("internal: worker returned neither usage nor a failure")
        budget: list[str] = []
        if usage.output_tokens > ka.max_output_tokens:
            budget.append(f"budget_exceeded: output_tokens {usage.output_tokens} > max_output_tokens "
                          f"{ka.max_output_tokens}")
        if prompt_tokens + usage.output_tokens > ka.max_tokens:
            budget.append(f"budget_exceeded: prompt + output {prompt_tokens + usage.output_tokens} > max_tokens "
                          f"{ka.max_tokens}")
        if usage.cost > ka.max_cost:
            budget.append(f"budget_exceeded: cost {usage.cost} > max_cost {ka.max_cost}")
        if elapsed > ka.timeout_s:
            budget.append(f"budget_exceeded: elapsed {elapsed:.3f} s > timeout_s {ka.timeout_s}")
        staged, staging_failures = _collect_staged(staging)

        def fresh() -> StagedOutput:             # each check gets its own deep copy: no cross-check leakage
            return StagedOutput(texture, MappingProxyType(dict(staged)), MappingProxyType(_deep_copy_json(element)))
        checks: list[CheckResult] = [_texture_check(texture, staged)]
        checks += [_run_check(c.name, c.fn, fresh(), "fravashi") for c in fld.checks]
        checks += [_run_check(f"invariant:{inv}", fn, fresh(), "invariant") for inv, fn in fld.invariant_checks]
        gate = budget + staging_failures + [f"check_failed: {c.name}: {c.detail}" for c in checks if not c.passed]
        if gate:
            return finish("HONEST_NULL", "gate", gate, checks, unchecked, usage, ratio)
        promoted: list[str] = []
        if promote_dir is not None:
            try:
                promoted = _promote(staged, os.fspath(promote_dir))
            except (IntegrityError, OSError) as e:
                return finish("HONEST_NULL", "promotion", [_clip(f"promotion_refused: {type(e).__name__}: {e}")],
                              checks, unchecked, usage, ratio)
        try:
            return finish("PASS", "ase", [], checks, unchecked, usage, ratio, staged, promoted)
        except BaseException:                    # an unrecorded PASS must not leave promoted files behind
            for p in promoted:
                try:
                    os.unlink(p)
                except OSError:
                    pass
            raise
    finally:
        _discard_staging(staging)


def _discard_staging(staging: str) -> None:
    """Remove Mars. A root that ``Ba`` swapped for a link/junction is unlinked itself, never its target."""
    if _is_link_or_junction(staging):
        for remove in (os.unlink, os.rmdir):
            try:
                remove(staging)
                return
            except OSError:
                continue
        return
    shutil.rmtree(staging, ignore_errors=True)   # does not descend into inner symlinks or junctions


def _deep_copy_json(value: Mapping[str, Any]) -> dict[str, Any]:
    out = strict_json_loads(canonical_json_bytes(dict(value)), "element")
    if not isinstance(out, dict):
        raise EarthError("internal: element did not round-trip as a JSON object")
    return out


# ================================================================================================= Kintsugi
def record_kintsugi_regression(result: ExpandResult, ledger_path: str | os.PathLike[str], *,
                               archive_dir: str | os.PathLike[str], note: str | None = None,
                               lock_timeout: float = DEFAULT_LOCK_TIMEOUT_S) -> ArchiveReceipt:
    """Append a permanent ``kintsugi_regression`` entry for an HONEST_NULL run (``core_checksum`` unchanged).

    The live cartridge must still be the version the run mounted (same ``core_checksum``) and must pass
    ``verify_live``; the prior bytes are archived by ``archive_and_replace`` as ``commentary_appended``.
    """
    if not isinstance(result, ExpandResult) or result.status != "HONEST_NULL":
        raise EarthError("a kintsugi_regression is recorded only for an HONEST_NULL expand result")
    if result.cartridge_path is None or result.core_checksum is None:
        raise EarthError("this HONEST_NULL never mounted a cartridge (pre-mount refusal); nothing to annotate")
    live = verify_live(result.cartridge_path, ledger_path, lock_timeout=lock_timeout)
    verified = read_verified_cartridge(result.cartridge_path)
    if verified.file_sha256 != live.sha256:
        raise EarthError("cartridge changed between verification and read")
    cartridge = verified.cartridge
    if cartridge["core_checksum"] != result.core_checksum:
        raise EarthError("the live cartridge core changed since this run; annotate the run's own version")
    text = note if note is not None else (
        f"earth.expand run {result.ren.run_id} ({result.texture}) HONEST_NULL at {result.stage}; ledger seq "
        f"{result.ledger_event['seq']} {result.ledger_event['event_hash']}; failures: " + "; ".join(result.failures))
    entry = {"long_count": cartridge["ren"]["long_count"], "type": "kintsugi_regression",
             "note": _clip(text, MAX_KINTSUGI_NOTE_CHARS)}
    updated = append_commentary(cartridge, entry)  # type: ignore[arg-type]
    if updated["core_checksum"] != cartridge["core_checksum"]:
        raise EarthError("kintsugi append changed core_checksum")
    data = serialize_cartridge(updated)
    long_count = max(cartridge["ren"]["long_count"], verify_chain(ledger_path, lock_timeout=lock_timeout).long_count)
    return archive_and_replace(result.cartridge_path, data, ledger_path, long_count,
                               {"stage": "earth.kintsugi", "run_id": result.ren.run_id,
                                "honest_null_event_hash": result.ledger_event["event_hash"]},
                               archive_dir=archive_dir, transition_event="commentary_appended",
                               validate_new=parse_cartridge_bytes, lock_timeout=lock_timeout,
                               expected_prior_sha256=verified.file_sha256)
