"""Venus reduce: the 4-stage subtractive context crystallizer (Blueprint Sec 6.4).

why= sources reduced to a sealed cartridge.

Stages (each is a pure function except Stage 4, which persists through Pluto/Neptune):

1. **Nigredo** (``nigredo_intake``) — deterministic intake. Python files are read with the stdlib ``ast`` and
   ``tokenize`` modules (public module/class/function signatures, UPPER_CASE constants, ``assert`` statements,
   docstring lines, and comments that carry an explicit ``invariant``/``why=`` marker). TypeScript/JavaScript files
   (``.ts .tsx .js .mjs``) are read with a small comment/string-blanking scanner plus regexes (exported functions,
   including an anonymous ``export default function``, classes, interfaces, types, enums, ``export { ... }``
   re-exports, exported or UPPER_CASE top-level constants, and ``invariant``/``why=`` comments).
   An optional unified diff yields changed paths; an optional test log yields pass/fail/skip counts.
2. **Albedo** (``albedo_strip``) — the subtractive *neti-neti* pass. It removes blank, duplicate and redundant
   anchors, docstring/comment prose with no falsifiable marker (``decorative_prose``), prose that asserts proof or
   perfection without evidence (``unverified_claim``) and over-long anchors, and caps the total. Every removal is
   counted and kept in the report; every missing input becomes an explicit ``unknown_slots`` entry (honest null).
3. **Citrinitas** (``citrinitas_synthesize``) — builds the first Saturn cartridge or evolves the prior one with
   ``schemas.saturn_cartridge.evolve_core`` (``ren.long_count + 1``, new ``isnad``, new ``core_checksum``; the
   ``commentary_log`` is carried over unchanged). If invariants, ``state_vector`` and ``pointers`` are all unchanged,
   the prior cartridge is returned as-is, so a re-reduce of the same inputs is byte-idempotent.
4. **Barzakh + Pluto + Neptune** (``reduce_to_cartridge``) — validates with ``validate_cartridge`` and persists
   fail-closed: an absent path goes through ``create_live``; an existing path must first pass ``verify_live``
   (tampered or untracked bytes are refused) and is then either left alone (``status="unchanged"``; Pluto refuses
   a no-op replace, so none is attempted) or replaced with ``archive_and_replace``.

Limits (stated, not hidden): extraction is lexical, not semantic. Candidate invariants are review obligations, not
proven truths. The JS/TS scanner does not understand regex literals or ``${}`` nesting inside template strings;
a file it cannot balance is still extracted, and ``earth.expand`` uses the same scanner only as a coarse check.
Line numbers are kept in the report but deliberately left out of the invariant text, so moving code without
changing it does not churn the sealed core.
"""
from __future__ import annotations

import ast
import io
import os
import re
import tokenize
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Final, Literal

from pluto.archive import (
    DEFAULT_LOCK_TIMEOUT_S, ArchiveReceipt, LiveVerification, archive_and_replace, canonical_live_path,
    create_live, verify_live,
)
from neptune.ledger import LedgerRow, verify_chain
from schemas.primitives import IntegrityError, read_regular_bytes, require_text, sha256_hex
from schemas.saturn_cartridge import (
    Cartridge, Isnad, Pointer, StateVector, create_cartridge, evolve_core, parse_cartridge_bytes,
    read_verified_cartridge, serialize_cartridge, validate_cartridge,
)

__all__ = [
    "PY_SUFFIXES", "JS_SUFFIXES", "SKIP_DIRS", "MAX_DOC_LINES_PER_FILE", "MAX_VALUE_CHARS", "MAX_SOURCE_BYTES", "MAX_SOURCE_FILES", "MAX_INVARIANT_CHARS",
    "MAX_INVARIANTS", "FLAG_BITS", "VenusError", "Anchor", "TestSummary", "IntakeReport", "AlbedoReport",
    "ReduceResult", "blank_js_comments_and_strings", "extract_python", "extract_js", "parse_diff_paths",
    "parse_test_summary", "nigredo_intake", "albedo_strip", "compute_flags", "citrinitas_synthesize",
    "make_isnad", "reduce_to_cartridge",
]

PY_SUFFIXES: Final = frozenset({".py"})
JS_SUFFIXES: Final = frozenset({".ts", ".tsx", ".js", ".mjs"})
MAX_SOURCE_BYTES: Final = 1 << 20                # per file
MAX_SOURCE_FILES: Final = 256
MAX_DOC_LINES_PER_FILE: Final = 400
MAX_INVARIANT_CHARS: Final = 400
MAX_INVARIANTS: Final = 512
MAX_VALUE_CHARS: Final = 160
SKIP_DIRS: Final = frozenset({".git", "node_modules", "__pycache__", "dist", "build", ".venv", "venv", ".mypy_cache",
                              ".pytest_cache", "vault"})

# state_vector.flags_8bit layout (bit -> meaning). Deterministic, derived only from the intake/albedo reports.
FLAG_BITS: Final[Mapping[int, str]] = {
    0: "python_sources_present",
    1: "js_ts_sources_present",
    2: "git_diff_provided",
    3: "test_log_provided",
    4: "test_log_parsed_zero_failures",
    5: "unknown_slots_present",
    6: "unverified_claims_stripped",
    7: "invariant_cap_truncated",
}

AnchorKind = Literal["module", "class", "function", "constant", "assert", "doc", "comment", "export"]


class VenusError(IntegrityError):
    """A reduce input or persistence step was refused (fail-closed)."""


@dataclass(frozen=True, order=True)
class Anchor:
    """One extracted candidate. ``text`` is what can become an invariant; ``line`` is report-only provenance."""
    source: str                                  # root-relative path with "/" separators
    line: int
    kind: str
    text: str

    def invariant_text(self) -> str:
        return f"{self.source} :: {self.text}"


@dataclass(frozen=True)
class TestSummary:
    """Counts parsed from a test log. ``None`` means the log did not say (never guessed)."""
    format: str
    total: int | None
    passed: int | None
    failed: int | None
    errors: int | None
    skipped: int | None
    lines: tuple[str, ...]

    def zero_failures(self) -> bool:
        return self.failed == 0 and (self.errors in (0, None)) and self.total is not None and self.total > 0

    def as_json(self) -> dict[str, Any]:
        return {"format": self.format, "total": self.total, "passed": self.passed, "failed": self.failed,
                "errors": self.errors, "skipped": self.skipped, "lines": list(self.lines)}


@dataclass(frozen=True)
class IntakeReport:
    anchors: tuple[Anchor, ...]
    files: tuple[str, ...]                       # root-relative paths actually read
    py_files: int
    js_files: int
    changed_paths: tuple[str, ...] | None        # None: no diff was provided
    test_summary: TestSummary | None             # None: no log provided, or no summary recognised
    test_log_provided: bool
    unknown_slots: tuple[str, ...]


@dataclass(frozen=True)
class AlbedoReport:
    invariants: tuple[str, ...]                  # the prime candidates, in deterministic order
    kept: tuple[Anchor, ...]
    stripped: tuple[tuple[str, Anchor], ...]     # (reason, anchor)
    stripped_counts: Mapping[str, int]
    unknown_slots: tuple[str, ...]
    truncated: bool


@dataclass(frozen=True)
class ReduceResult:
    status: Literal["created", "evolved", "unchanged"]
    cartridge: Cartridge
    cartridge_path: str
    file_sha256: str
    live: LiveVerification
    ledger_long_count: int
    intake: IntakeReport
    albedo: AlbedoReport
    created_event: LedgerRow | None = None
    receipt: ArchiveReceipt | None = None


# ============================================================================================ Stage 1: Nigredo
def _rel(path: str, root: str) -> str:
    absolute = os.path.normpath(os.path.abspath(path))
    try:
        rel = os.path.relpath(absolute, root)
    except ValueError as e:                      # Windows: a different drive has no relative path
        raise VenusError(f"{path} is outside the reduce root {root} (different drive)") from e
    if os.path.isabs(rel) or rel == os.pardir or rel.startswith(os.pardir + os.sep):
        raise VenusError(f"{path} is outside the reduce root {root} (the scope must be relative-frame)")
    return rel.replace(os.sep, "/")


def _norm_space(text: str) -> str:
    return " ".join(text.split())


def _value_text(node: ast.AST) -> str:
    text = _norm_space(ast.unparse(node))
    if len(text) <= MAX_VALUE_CHARS:
        return text
    return f"<value sha256:{sha256_hex(text.encode('utf-8'))[:16]}, {len(text)} chars>"


def _signature(node: ast.FunctionDef | ast.AsyncFunctionDef, prefix: str) -> str:
    head = "async def" if isinstance(node, ast.AsyncFunctionDef) else "def"
    ret = f" -> {_norm_space(ast.unparse(node.returns))}" if node.returns is not None else ""
    return f"{head} {prefix}{node.name}({_norm_space(ast.unparse(node.args))}){ret}"


def _public(name: str) -> bool:
    return not name.startswith("_") or name == "__init__"


_CONST_NAME_RE: Final = re.compile(r"[A-Z][A-Z0-9_]*", re.ASCII)
_COMMENT_MARK_RE: Final = re.compile(r"(?i)\binvariant\b|why=")


def _doc_lines(source: str, node: ast.AST, out: list[Anchor]) -> None:
    doc = ast.get_docstring(node, clean=True) if isinstance(
        node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) else None
    if not doc:
        return
    base = node.body[0].lineno if getattr(node, "body", None) else 1  # type: ignore[attr-defined]
    for offset, raw in enumerate(doc.splitlines()):
        text = _norm_space(raw)
        out.append(Anchor(source, base + offset, "doc", f"doc: {text}" if text else ""))


def extract_python(source: str, text: str) -> tuple[list[Anchor], list[str]]:
    """Anchors from one Python file, plus unknown-slot notes (a syntax error is recorded, never guessed past)."""
    try:
        tree = ast.parse(text, filename=source)
    except SyntaxError as e:
        return [], [f"parse_error: {source} (SyntaxError line {e.lineno})"]
    anchors: list[Anchor] = [Anchor(source, 1, "module", f"module {source}")]
    docs: list[Anchor] = []
    _doc_lines(source, tree, docs)
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and _public(node.name):
            anchors.append(Anchor(source, node.lineno, "function", _signature(node, "")))
            _doc_lines(source, node, docs)
        elif isinstance(node, ast.ClassDef) and _public(node.name):
            bases = ", ".join(_norm_space(ast.unparse(b)) for b in [*node.bases, *node.keywords])
            anchors.append(Anchor(source, node.lineno, "class", f"class {node.name}({bases})" if bases
                                  else f"class {node.name}"))
            _doc_lines(source, node, docs)
            for item in node.body:
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)) and _public(item.name):
                    anchors.append(Anchor(source, item.lineno, "function", _signature(item, f"{node.name}.")))
                    _doc_lines(source, item, docs)
        elif isinstance(node, (ast.Assign, ast.AnnAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            value = node.value
            for target in targets:
                if isinstance(target, ast.Name) and _CONST_NAME_RE.fullmatch(target.id) and value is not None:
                    anchors.append(Anchor(source, node.lineno, "constant", f"{target.id} = {_value_text(value)}"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Assert):
            anchors.append(Anchor(source, node.lineno, "assert", f"assert {_norm_space(ast.unparse(node.test))}"))
    if len(docs) > MAX_DOC_LINES_PER_FILE:
        docs = docs[:MAX_DOC_LINES_PER_FILE]
    anchors.extend(docs)
    try:
        for tok in tokenize.generate_tokens(io.StringIO(text).readline):
            if tok.type == tokenize.COMMENT and _COMMENT_MARK_RE.search(tok.string):
                body = _norm_space(tok.string.lstrip("#"))
                anchors.append(Anchor(source, tok.start[0], "comment", f"comment: {body}"))
    except (tokenize.TokenError, SyntaxError):    # unreachable after a clean ast.parse; never swallow silently
        return anchors, [f"tokenize_error: {source}"]
    return anchors, []


def blank_js_comments_and_strings(text: str) -> tuple[str, list[tuple[int, str]], bool]:
    """Blank JS/TS comments and string/template contents with spaces (newlines and offsets are preserved).

    Returns ``(blanked, comments, balanced)`` where ``comments`` is ``[(line, text)]`` and ``balanced`` is False
    when the file ends inside a comment or string. Regex literals and ``${}`` nesting are not modelled.
    """
    out = list(text)
    comments: list[tuple[int, str]] = []
    i, n, line = 0, len(text), 1
    while i < n:
        ch = text[i]
        if ch == "\n":
            line += 1
            i += 1
            continue
        nxt = text[i + 1] if i + 1 < n else ""
        if ch == "/" and nxt == "/":
            j = text.find("\n", i)
            j = n if j < 0 else j
            comments.append((line, text[i + 2:j]))
            for k in range(i, j):
                out[k] = " "
            i = j
            continue
        if ch == "/" and nxt == "*":
            j = text.find("*/", i + 2)
            if j < 0:
                return "".join(out), comments, False
            body = text[i + 2:j]
            comments.append((line, body))
            for k in range(i, j + 2):
                if text[k] != "\n":
                    out[k] = " "
            line += body.count("\n")
            i = j + 2
            continue
        if ch in "'\"`":
            j = i + 1
            while j < n and text[j] != ch:
                if text[j] == "\\":
                    j += 1
                elif text[j] == "\n" and ch != "`":
                    break                        # an unterminated ordinary string ends at the line
                j += 1
            if j >= n:
                return "".join(out), comments, False
            for k in range(i + 1, j):
                if text[k] != "\n":
                    out[k] = " "
            line += text.count("\n", i + 1, j)
            # A string closed by its quote resumes after the quote; one broken by a newline (e.g. a regex literal
            # holding a quote) resumes *at* the newline, so the main loop still counts that line.
            i = j if text[j] == "\n" else j + 1
            continue
        i += 1
    return "".join(out), comments, True


_JS_PATTERNS: Final = (
    ("function", re.compile(r"^[ \t]*export[ \t]+(?:default[ \t]+)?(?:async[ \t]+)?function\b[ \t]*\*?[ \t]*"
                            r"[A-Za-z_$][\w$]*", re.M)),
    ("function", re.compile(r"^[ \t]*export[ \t]+default[ \t]+(?:async[ \t]+)?function\b[ \t]*\*?[ \t]*(?=\()",
                            re.M)),     # anonymous default export
    ("class", re.compile(r"^[ \t]*export[ \t]+(?:default[ \t]+)?(?:abstract[ \t]+)?class[ \t]+[A-Za-z_$][\w$]*",
                         re.M)),
    ("interface", re.compile(r"^[ \t]*export[ \t]+(?:declare[ \t]+)?interface[ \t]+[A-Za-z_$][\w$]*", re.M)),
    ("type", re.compile(r"^[ \t]*export[ \t]+(?:declare[ \t]+)?type[ \t]+[A-Za-z_$][\w$]*", re.M)),
    ("enum", re.compile(r"^[ \t]*export[ \t]+(?:declare[ \t]+)?(?:const[ \t]+)?enum[ \t]+[A-Za-z_$][\w$]*", re.M)),
    # ``export { a, b as c }`` / ``export type { T } from "./m"``: matched on the blanked text (quotes survive,
    # their contents are blanked). The braces are taken from the blanked text (comments dropped), the module
    # specifier from the original.
    ("reexport", re.compile(r"(?P<head>^[ \t]*export[ \t]+(?:type[ \t]+)?\{[^}]*\})"
                            r"(?:[ \t]*from[ \t]*(['\"])[^'\"\n]*\2)?", re.M)),
    ("const", re.compile(r"^export[ \t]+(?:declare[ \t]+)?(?:const|let)[ \t]+(?!enum\b)[A-Za-z_$][\w$]*", re.M)),
    ("const", re.compile(r"^(?:const|let)[ \t]+[A-Z][A-Z0-9_]*\b", re.M)),
)


def _span(blanked: str, original: str, start: int, stops: str) -> str:
    """Original text from ``start`` up to (not including) the first depth-0 stop character, whitespace-collapsed."""
    depth = 0
    j = start
    limit = min(len(blanked), start + 2000)
    while j < limit:
        c = blanked[j]
        if c in "([":
            depth += 1
        elif c in ")]":
            depth = max(0, depth - 1)
        elif depth == 0 and (c in stops or (c == "\n" and "\n" in stops)):
            break
        elif c == "{" and depth > 0:
            depth += 1
        elif c == "}" and depth > 0:
            depth -= 1
        j += 1
    return _norm_space(original[start:j])


def extract_js(source: str, text: str) -> tuple[list[Anchor], list[str]]:
    """Anchors from one TypeScript/JavaScript file (lexical; zero Node or model dependency)."""
    blanked, comments, balanced = blank_js_comments_and_strings(text)
    notes = [] if balanced else [f"scan_unbalanced: {source} (ends inside a comment or string)"]
    anchors: list[Anchor] = [Anchor(source, 1, "module", f"module {source}")]
    for kind, pattern in _JS_PATTERNS:
        for m in pattern.finditer(blanked):
            start = m.start() + (len(m.group(0)) - len(m.group(0).lstrip()))
            if kind == "function":
                sig = _span(blanked, text, start, "{;")
            elif kind in ("class", "interface", "enum"):
                sig = _span(blanked, text, start, "{")
            elif kind == "reexport":
                sig = _norm_space(blanked[start:m.end("head")] + text[m.end("head"):m.end()])
            elif kind == "type":
                sig = _span(blanked, text, start, ";\n")
            else:                                # constant: name and annotation only, never the initializer
                sig = _span(blanked, text, start, "=;\n")
            line = text.count("\n", 0, start) + 1
            anchors.append(Anchor(source, line, "export" if kind != "const" else "constant", sig))
    for line, body in comments:
        for offset, raw in enumerate(body.splitlines() or [body]):
            cleaned = _norm_space(raw.strip().lstrip("*").strip())
            if cleaned and _COMMENT_MARK_RE.search(cleaned):
                anchors.append(Anchor(source, line + offset, "comment", f"comment: {cleaned}"))
    return anchors, notes


_DIFF_GIT_RE: Final = re.compile(r'^diff --git (?:"?a/(.+?)"?) (?:"?b/(.+?)"?)$')
_DIFF_FILE_RE: Final = re.compile(r'^(?:\+\+\+|---) (?:"?[ab]/(.+?)"?)(?:\t.*)?$')


def parse_diff_paths(diff_text: str) -> tuple[str, ...]:
    """Sorted, de-duplicated changed paths named by a unified/git diff (``/dev/null`` excluded)."""
    paths: set[str] = set()
    for raw in diff_text.splitlines():
        m = _DIFF_GIT_RE.match(raw)
        if m:
            paths.update(m.groups())
            continue
        m = _DIFF_FILE_RE.match(raw)
        if m:
            paths.add(m.group(1))
            continue
        if raw.startswith(("rename from ", "rename to ")):
            paths.add(raw.split(" ", 2)[2])
    return tuple(sorted(p for p in paths if p and p != "/dev/null"))


_UNITTEST_RAN_RE: Final = re.compile(r"^Ran (\d+) tests? in [0-9.]+s$")
_UNITTEST_END_RE: Final = re.compile(r"^(OK|FAILED)(?: \((.*)\))?$")
_PYTEST_RE: Final = re.compile(r"^=+ (.+?) in [0-9.]+s(?: \([^)]*\))? =+$")
_NODE_RE: Final = re.compile(r"^# (tests|pass|fail|skipped|cancelled|todo) (\d+)$")
_JEST_RE: Final = re.compile(r"^Tests:\s+(.+)$")
_VITEST_RE: Final = re.compile(r"^Tests\s+(.+?)\s*\((\d+)\)$")
_COUNT_RE: Final = re.compile(r"(\d+) (passed|failed|skipped|errors?|xfailed|xpassed|total|todo)")


def _counts(text: str) -> dict[str, int]:
    found: dict[str, int] = {}
    for number, word in _COUNT_RE.findall(text):
        key = "errors" if word.startswith("error") else word
        found[key] = found.get(key, 0) + int(number)
    return found


def parse_test_summary(log_text: str) -> TestSummary | None:
    """Recognise the final summary of unittest, pytest, node --test (TAP), Jest or Vitest output, else ``None``."""
    lines = [raw.strip() for raw in log_text.splitlines()]
    ran: tuple[int, str] | None = None
    unittest_hit: TestSummary | None = None
    pytest_hit = jest_hit = None
    node: dict[str, int] = {}
    node_lines: list[str] = []
    for raw in lines:
        m = _UNITTEST_RAN_RE.match(raw)
        if m:
            ran = (int(m.group(1)), raw)
            continue
        m = _UNITTEST_END_RE.match(raw)
        if m and ran is not None:
            kv = dict(part.strip().split("=", 1) for part in (m.group(2) or "").split(",") if "=" in part)
            failed, errors = int(kv.get("failures", 0)), int(kv.get("errors", 0))
            skipped = int(kv.get("skipped", 0))
            other = int(kv.get("expected failures", 0)) + int(kv.get("unexpected successes", 0))
            unittest_hit = TestSummary("unittest", ran[0], ran[0] - failed - errors - skipped - other, failed,
                                       errors, skipped, (ran[1], raw))
            ran = None
            continue
        m = _PYTEST_RE.match(raw)
        if m and _counts(m.group(1)):
            c = _counts(m.group(1))
            total = sum(v for k, v in c.items() if k in ("passed", "failed", "skipped", "errors", "xfailed",
                                                          "xpassed"))
            pytest_hit = TestSummary("pytest", total, c.get("passed", 0), c.get("failed", 0), c.get("errors", 0),
                                     c.get("skipped", 0), (raw,))
            continue
        m = _NODE_RE.match(raw)
        if m:
            node[m.group(1)] = int(m.group(2))
            node_lines.append(raw)
            continue
        m = _JEST_RE.match(raw) or _VITEST_RE.match(raw)
        if m and _counts(m.group(1)):
            c = _counts(m.group(1))
            total = c.get("total", int(m.group(2)) if m.re is _VITEST_RE else None)
            jest_hit = TestSummary("jest" if m.re is _JEST_RE else "vitest", total, c.get("passed", 0),
                                   c.get("failed", 0), None, c.get("skipped", 0), (raw,))
    if unittest_hit is not None:
        return unittest_hit
    if pytest_hit is not None:
        return pytest_hit
    if "tests" in node and "pass" in node:
        return TestSummary("node-tap", node["tests"], node["pass"], node.get("fail"), None,
                           node.get("skipped"), tuple(node_lines))
    return jest_hit


def _iter_files(paths: Iterable[str | os.PathLike[str]], notes: list[str], root: str) -> list[str]:
    found: list[str] = []
    for item in paths:
        p = os.path.normpath(os.path.abspath(os.fspath(item)))
        _rel(p, root)
        if os.path.islink(p):
            raise VenusError(f"{p}: refusing a symlinked input")
        if os.path.isdir(p):
            for folder, dirs, files in os.walk(p):
                dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS and not os.path.islink(os.path.join(folder, d)))
                for name in sorted(files):
                    found.append(os.path.join(folder, name))
        elif os.path.isfile(p):
            found.append(p)
        else:
            raise VenusError(f"{p}: input does not exist")
    supported: list[str] = []
    for f in sorted(set(found)):
        suffix = os.path.splitext(f)[1].lower()
        if suffix in PY_SUFFIXES or suffix in JS_SUFFIXES:
            supported.append(f)
        elif suffix not in {".pyc", ".pyo"}:
            notes.append(f"unsupported_file: {_rel(f, root)}")
    if len(supported) > MAX_SOURCE_FILES:
        notes.append(f"files_truncated: {len(supported) - MAX_SOURCE_FILES} files beyond the {MAX_SOURCE_FILES} cap")
        supported = supported[:MAX_SOURCE_FILES]
    return supported


def nigredo_intake(paths: Sequence[str | os.PathLike[str]], *, root: str | os.PathLike[str] | None = None,
                   diff_text: str | None = None, test_log: str | None = None) -> IntakeReport:
    """Stage 1: deterministic intake of source files/directories, an optional diff and an optional test log."""
    if isinstance(paths, (str, bytes, os.PathLike)):
        raise VenusError("paths must be a sequence of paths, not a single path")
    if not paths:
        raise VenusError("at least one input path is required")
    base = os.path.normpath(os.path.abspath(os.fspath(root) if root is not None else os.getcwd()))
    if not os.path.isdir(base):
        raise VenusError(f"reduce root {base} is not a directory")
    notes: list[str] = []
    anchors: list[Anchor] = []
    files: list[str] = []
    py = js = 0
    for f in _iter_files(paths, notes, base):
        rel = _rel(f, base)
        try:
            data = read_regular_bytes(f, max_bytes=MAX_SOURCE_BYTES)
        except IntegrityError:
            notes.append(f"oversize: {rel} (> {MAX_SOURCE_BYTES} bytes)")
            continue
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError:
            notes.append(f"not_utf8: {rel}")
            continue
        text = text.removeprefix("﻿")
        suffix = os.path.splitext(f)[1].lower()
        if suffix in PY_SUFFIXES:
            found, more = extract_python(rel, text)
            py += 1
        else:
            found, more = extract_js(rel, text)
            js += 1
        anchors.extend(found)
        notes.extend(more)
        files.append(rel)
    if not files:
        notes.append("sources: no readable .py/.ts/.tsx/.js/.mjs file in scope")
    changed: tuple[str, ...] | None = None
    if diff_text is None:
        notes.append("git_diff: not provided")
    else:
        if not isinstance(diff_text, str):
            raise VenusError("diff_text must be a string")
        changed = parse_diff_paths(diff_text)
        if not changed:
            notes.append("git_diff: provided but names no changed path")
    summary: TestSummary | None = None
    if test_log is None:
        notes.append("test_output: not provided")
    else:
        if not isinstance(test_log, str):
            raise VenusError("test_log must be a string")
        summary = parse_test_summary(test_log)
        if summary is None:
            notes.append("test_output: provided but no recognised summary line")
    return IntakeReport(anchors=tuple(sorted(anchors)), files=tuple(files), py_files=py, js_files=js,
                        changed_paths=changed, test_summary=summary, test_log_provided=test_log is not None,
                        unknown_slots=tuple(sorted(set(notes))))


# ============================================================================================= Stage 2: Albedo
_FALSIFIABLE_RE: Final = re.compile(
    r"(>=|<=|==|!=|(?<![-=])>(?!=)|<(?![=<])|\bmust\b|\bnever\b|\balways\b|\bonly\b|\bat (?:most|least)\b|"
    r"\bexactly\b|why=|\binvariant\b|\bnon-?negative\b|\bwithin\b|\bunique\b|\brejects?\b|\brefuses?\b|"
    r"\braises?\b|\bfails? closed\b)", re.I)
_CLAIM_RE: Final = re.compile(
    r"(?i)\b(guarantee[sd]?|proven|provably|proof|perfect(?:ly)?|bulletproof|flawless|foolproof|"
    r"fully verified|zero bugs|always works|cannot fail|never fails|100 ?%)")
_PROSE_KINDS: Final = frozenset({"doc", "comment"})


def _redundancy_key(text: str) -> str:
    return re.sub(r"[\s.;:,]+", " ", text.casefold()).strip()


def albedo_strip(intake: IntakeReport, *, max_invariants: int = MAX_INVARIANTS) -> AlbedoReport:
    """Stage 2: subtract everything that is not a prime, falsifiable candidate; keep every removal on record."""
    if type(max_invariants) is not int or max_invariants < 1:
        raise VenusError("max_invariants must be a positive int")
    kept: list[Anchor] = []
    stripped: list[tuple[str, Anchor]] = []
    exact: set[str] = set()
    keys: set[str] = set()
    for anchor in intake.anchors:                # already sorted: (source, line, kind, text)
        text = _norm_space(anchor.text)
        prose = anchor.kind in _PROSE_KINDS
        body = text.split(":", 1)[1].strip() if prose and ":" in text else text
        if not body:
            reason = "blank"
        elif prose and _CLAIM_RE.search(body):
            reason = "unverified_claim"
        elif prose and not _FALSIFIABLE_RE.search(body):
            reason = "decorative_prose"
        elif len(Anchor(anchor.source, 0, anchor.kind, text).invariant_text()) > MAX_INVARIANT_CHARS:
            reason = "over_length"
        elif Anchor(anchor.source, 0, anchor.kind, text).invariant_text() in exact:
            reason = "duplicate"
        elif _redundancy_key(f"{anchor.source} {text}") in keys:
            reason = "redundant"
        else:
            reason = ""
        clean = Anchor(anchor.source, anchor.line, anchor.kind, text)
        if reason:
            stripped.append((reason, clean))
            continue
        exact.add(clean.invariant_text())
        keys.add(_redundancy_key(f"{anchor.source} {text}"))
        kept.append(clean)
    truncated = len(kept) > max_invariants
    notes = list(intake.unknown_slots)
    if truncated:
        for extra in kept[max_invariants:]:
            stripped.append(("over_cap", extra))
        notes.append(f"invariants_truncated: {len(kept) - max_invariants} candidates beyond the {max_invariants} cap")
        kept = kept[:max_invariants]
    if not kept:
        notes.append("core_invariants: no candidate survived the strip")
    counts: dict[str, int] = {}
    for reason, _ in stripped:
        counts[reason] = counts.get(reason, 0) + 1
    return AlbedoReport(invariants=tuple(a.invariant_text() for a in kept), kept=tuple(kept),
                        stripped=tuple(stripped), stripped_counts=dict(sorted(counts.items())),
                        unknown_slots=tuple(sorted(set(notes))), truncated=truncated)


def compute_flags(intake: IntakeReport, albedo: AlbedoReport) -> int:
    """``state_vector.flags_8bit`` per ``FLAG_BITS``."""
    bits = {
        0: intake.py_files > 0,
        1: intake.js_files > 0,
        2: intake.changed_paths is not None,
        3: intake.test_log_provided,
        4: intake.test_summary is not None and intake.test_summary.zero_failures(),
        5: bool(albedo.unknown_slots),
        6: albedo.stripped_counts.get("unverified_claim", 0) > 0,
        7: albedo.truncated,
    }
    return sum(1 << bit for bit, on in bits.items() if on)


# ========================================================================================= Stage 3: Citrinitas
def make_isnad(*, git_commit: str, test_run_id: str, timestamp_utc: str,
               origin_model: str = "venus.reduce (deterministic stdlib extractor; no model)",
               verified_by: str = "venus.reduce Barzakh validate_cartridge (shape/checksum only, not semantics)",
               ) -> Isnad:
    """A provenance block for a Venus reduction. Every field is required text; nothing is filled from a clock."""
    isnad: Isnad = {"origin_model": origin_model, "git_commit": git_commit, "timestamp_utc": timestamp_utc,
                    "test_run_id": test_run_id, "verified_by": verified_by}
    return isnad


def citrinitas_synthesize(albedo: AlbedoReport, intake: IntakeReport, *, cartridge_id: str, domain: str,
                          isnad: Isnad, prior: Cartridge | None = None,
                          pointers: Iterable[Pointer] | None = None) -> Cartridge:
    """Stage 3: a new cartridge (``long_count`` 0), an evolved one (``+1``), or ``prior`` itself if nothing changed.

    ``pointers=None`` keeps the prior pointers (or none for a new cartridge). The comparison that decides
    "unchanged" ignores ``isnad``, so a fresh timestamp alone never creates a new version.
    """
    if not albedo.invariants:
        raise VenusError("no candidate invariant survived Albedo; refusing to seal an empty core "
                         f"(unknown_slots: {list(albedo.unknown_slots)})")
    require_text(cartridge_id, "cartridge_id")
    require_text(domain, "domain")
    state: StateVector = {"flags_8bit": compute_flags(intake, albedo), "unknown_slots": list(albedo.unknown_slots)}
    invariants = list(albedo.invariants)
    if prior is None:
        return create_cartridge(
            ren={"cartridge_id": cartridge_id, "domain": domain, "schema_version": "1.0", "long_count": 0},
            isnad=isnad, core_invariants=invariants, state_vector=state,
            pointers=list(pointers) if pointers is not None else [])
    validate_cartridge(prior)
    if prior["ren"]["cartridge_id"] != cartridge_id or prior["ren"]["domain"] != domain:
        raise VenusError(f"prior cartridge is {prior['ren']['cartridge_id']!r}/{prior['ren']['domain']!r}, not "
                         f"{cartridge_id!r}/{domain!r}; refusing to evolve a different identity")
    new_pointers = list(pointers) if pointers is not None else list(prior["pointers"])
    if (prior["core_invariants"] == invariants and prior["state_vector"] == state
            and prior["pointers"] == new_pointers):
        return prior
    evolved = evolve_core(prior, invariants, isnad)
    evolved["state_vector"] = state
    evolved["pointers"] = [dict(p) for p in new_pointers]  # type: ignore[misc]
    validate_cartridge(evolved)
    if evolved["commentary_log"] != prior["commentary_log"]:   # defensive: history is carried over untouched
        raise VenusError("evolution altered commentary_log")
    return evolved


# ============================================================================== Stage 4: Barzakh/Pluto/Neptune
def _ledger_long_count(ledger_path: str | os.PathLike[str], cartridge: Cartridge, lock_timeout: float) -> int:
    return max(cartridge["ren"]["long_count"], verify_chain(ledger_path, lock_timeout=lock_timeout).long_count)


def reduce_to_cartridge(paths: Sequence[str | os.PathLike[str]], *, cartridge_path: str | os.PathLike[str],
                        ledger_path: str | os.PathLike[str], archive_dir: str | os.PathLike[str],
                        cartridge_id: str, domain: str, isnad: Isnad,
                        root: str | os.PathLike[str] | None = None, diff_text: str | None = None,
                        test_log: str | None = None, pointers: Iterable[Pointer] | None = None,
                        lock_timeout: float = DEFAULT_LOCK_TIMEOUT_S) -> ReduceResult:
    """Run all four stages and persist fail-closed. ``ledger_path`` and ``archive_dir`` are always explicit."""
    intake = nigredo_intake(paths, root=root, diff_text=diff_text, test_log=test_log)
    albedo = albedo_strip(intake)
    live_path = canonical_live_path(cartridge_path)
    meta: dict[str, Any] = {
        "isnad": dict(isnad), "stage": "venus.reduce",
        "files": list(intake.files), "stripped_counts": dict(albedo.stripped_counts),
        "changed_paths": list(intake.changed_paths) if intake.changed_paths is not None else None,
        "test_summary": intake.test_summary.as_json() if intake.test_summary is not None else None,
        "unknown_slots": list(albedo.unknown_slots),
    }

    if not os.path.lexists(live_path):
        cartridge = citrinitas_synthesize(albedo, intake, cartridge_id=cartridge_id, domain=domain, isnad=isnad,
                                          pointers=pointers)
        data = serialize_cartridge(cartridge)    # validates (Barzakh)
        long_count = _ledger_long_count(ledger_path, cartridge, lock_timeout)
        row = create_live(live_path, data, ledger_path, long_count, meta, validate_new=parse_cartridge_bytes,
                          lock_timeout=lock_timeout)
        live = verify_live(live_path, ledger_path, lock_timeout=lock_timeout)
        return ReduceResult("created", cartridge, live_path, live.sha256, live, long_count, intake, albedo,
                            created_event=row)

    before = verify_live(live_path, ledger_path, lock_timeout=lock_timeout)   # tampered/untracked: refused here
    mounted = read_verified_cartridge(live_path)
    if mounted.file_sha256 != before.sha256:
        raise VenusError(f"{live_path} changed between verification and read; refusing to evolve it")
    prior = mounted.cartridge
    cartridge = citrinitas_synthesize(albedo, intake, cartridge_id=cartridge_id, domain=domain, isnad=isnad,
                                      prior=prior, pointers=pointers)
    data = serialize_cartridge(cartridge)
    if sha256_hex(data) == before.sha256:
        return ReduceResult("unchanged", cartridge, live_path, before.sha256, before,
                            _ledger_long_count(ledger_path, cartridge, lock_timeout), intake, albedo)
    long_count = _ledger_long_count(ledger_path, cartridge, lock_timeout)
    receipt = archive_and_replace(live_path, data, ledger_path, long_count, meta, archive_dir=archive_dir,
                                  transition_event="cartridge_evolved", validate_new=parse_cartridge_bytes,
                                  lock_timeout=lock_timeout, expected_prior_sha256=before.sha256)
    live = verify_live(live_path, ledger_path, lock_timeout=lock_timeout)
    return ReduceResult("evolved", cartridge, live_path, live.sha256, live, long_count, intake, albedo,
                        receipt=receipt)

