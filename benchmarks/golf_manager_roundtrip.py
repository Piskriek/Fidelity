"""Golf Manager 2027 round-trip benchmark (Blueprint Sec 6.7): Venus -> Saturn -> Earth (Mars + Fravashi) -> Bob.

why= measure a stateless rebuild against pre-registered checks.

Pipeline (one isolated workspace per ``--out-dir``; the source repository is only ever read):

1. **Snapshot** — the target module, its test and the runner preload are read from the source repository's
   *committed* tree with ``git cat-file blob <commit>:<path>`` (read-only; a dirty working tree never leaks in), so
   the commit SHA in the ``isnad`` is the exact provenance of the reduced bytes.
2. **Gate calibration** — the real gate runs on the reference module first. If the reference itself fails, the
   harness refuses (a gate that cannot pass the original proves nothing about a rebuild).
3. **Reduce** — ``venus.reduce.reduce_to_cartridge`` crystallizes the module + test into
   ``golf_manager_2027.saturn.json`` (ledger ``neptune/ledger.jsonl``, archive ``pluto/``) with the control run's
   test log, and an ``isnad`` naming both the source commit and the fidelity commit.
4. **Field** — the pre-registered *Fravashi* contract (built from the sealed cartridge before any worker runs):
   ``output_set`` (exactly the one module path), ``purity`` (lexical: no import/require/process/eval/...),
   ``tsc_strict`` (TypeScript with the source repo's strict flags) and ``pinned_node_tests`` (the unchanged,
   SHA-256-pinned test file must pass exactly ``expected_tests`` tests), plus one check per ``core_invariants``
   entry (``require_all_invariants_checked=True``: an invariant with no mechanical check refuses the run).
5. **Expand** — ``earth.expand.expand`` (Ma guard ``>= 30%`` free headroom and the ``Ka`` ceilings before ``Ba``,
   Mars staging, gate, ledger). The worker adapters share one prompt and one fail-closed reply parser.
6. **Bob** — on HONEST_NULL a ``kintsugi_regression`` note is appended (``core_checksum`` asserted unchanged);
   then ``observe_expand`` records ``(clarity, churn, drag)`` + breaker state and ``run_jubilee`` runs.

Worker adapters (``Ba``): ``OllamaWorker`` (stdlib ``urllib`` to a local Ollama ``/api/generate``, no history, real
``prompt_eval_count``/``eval_count``), ``HandoffWorker`` (consumes a reply saved from a fresh external session; the
prompt's SHA-256 must equal the exported bundle's) and ``FixtureWorker`` (deterministic, **non-live**, unit tests).

Containment (stated, not overstated): model output is never run as a shell command. It is written only to the one
pre-registered path in Mars, type-checked (tsc does not execute code), bundled (esbuild does not execute code) and
then executed by ``node`` *only* if ``output_set`` and ``purity`` pass, in-process under Node's permission model
(no child processes, no worker threads, no file writes, file reads limited to the gate's scratch tree), with a
scrubbed environment (no inherited secrets or ``NODE_OPTIONS``) and a timeout. The lexical purity check is a
functional contract, not a security boundary. Node's permission model is not a hostile-code sandbox either: on
Node 22 (``--permission``/``--experimental-permission``) it does not restrict network access at all, and there is no
``--allow-net`` flag to pass, so none is.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass, field as dc_field
from datetime import datetime, timedelta, timezone
from typing import Any, Final, Protocol

if __package__ in (None, ""):                    # ``python benchmarks/golf_manager_roundtrip.py``: repo root on path
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from bob.telemetry import JubileeReport, Observation, observe_expand, run_jubilee  # noqa: E402
from earth.expand import (  # noqa: E402
    Ba, BaTask, BaUsage, ExpandResult, Field, FravashiCheck, Ka, Ren, Spectrum, StagedOutput, check_ma_headroom,
    estimate_tokens, expand, mount_ib, record_kintsugi_regression, render_prompt,
)
from schemas.primitives import (  # noqa: E402
    IntegrityError, create_exclusive, read_regular_bytes, sha256_hex, strict_json_loads, utc_now,
)
from schemas.saturn_cartridge import Cartridge, read_verified_cartridge  # noqa: E402
from venus.reduce import (  # noqa: E402
    ReduceResult, TestSummary, blank_js_comments_and_strings, extract_js, make_isnad, parse_test_summary,
    reduce_to_cartridge,
)

__all__ = [
    "DEFAULT_GM_REPO", "TEXTURE", "BenchError", "GateCalibrationError", "MalformedWorkerOutput", "WorkerUnavailable",
    "BenchTarget", "gm27_travel", "Workspace", "GateStep", "Gate", "NodeToolchain", "discover_toolchain", "NodeGate",
    "WorkerReply", "Worker", "FixtureWorker", "OllamaWorker", "HandoffWorker", "probe_ollama", "pick_model",
    "compose_worker_prompt", "parse_file_blocks", "purity_violations", "build_field", "ka_for_ollama",
    "ka_for_handoff", "handoff_ka_from_json", "check_run_id", "invariant_class", "invariant_breakdown", "Prepared", "RunOutcome", "prepare", "run_expand", "export_bundle", "consume_response", "main",
]

DEFAULT_GM_REPO: Final = r"F:\Repos\GolfManager2027"
DEFAULT_OLLAMA_HOST: Final = "http://127.0.0.1:11434"
TEXTURE: Final = "typescript_code"
CARTRIDGE_FILE: Final = "golf_manager_2027.saturn.json"
BUNDLE_MD: Final = "gemini_handoff_bundle.md"
BUNDLE_JSON: Final = "gemini_handoff_bundle.json"
MAX_REPLY_BYTES: Final = 4 << 20
MAX_HTTP_BYTES: Final = 8 << 20
MAX_LOG_CHARS: Final = 20_000
SAST: Final = timezone(timedelta(hours=2), "SAST")


class BenchError(IntegrityError):
    """A benchmark input, configuration or provenance step was refused (raised; never logged as a model run)."""


class GateCalibrationError(BenchError):
    """The gate failed on the reference module itself, so it cannot judge a rebuild."""


class MalformedWorkerOutput(BenchError):
    """A worker reply broke the file-block protocol; nothing from it is staged (fail-closed)."""


class WorkerUnavailable(BenchError):
    """The worker endpoint could not be reached (network/connection/timeout)."""


# ============================================================================================== target + git
@dataclass(frozen=True)
class BenchTarget:
    """What is rebuilt and how it is judged. Paths are POSIX, relative to the source repository root."""
    repo: str
    module: str
    test: str
    expected_tests: int
    preload: str | None = None                   # a ``node --require`` file the repo's own test script loads
    cartridge_id: str = "golf_manager_2027"
    domain: str = "golf_manager_2027"
    description: str = ""

    def __post_init__(self) -> None:
        for rel in (self.module, self.test, *((self.preload,) if self.preload else ())):
            parts = rel.split("/")
            if not rel or "\\" in rel or os.path.isabs(rel) or any(p in ("", ".", "..") for p in parts):
                raise BenchError(f"target path {rel!r} must be a clean relative POSIX path")
        if type(self.expected_tests) is not int or self.expected_tests < 1:
            raise BenchError("expected_tests must be a positive int")
        if not self.module.endswith(".ts") or not self.test.endswith(".ts"):
            raise BenchError("module and test must be .ts files (texture typescript_code)")


def gm27_travel(repo: str = DEFAULT_GM_REPO) -> BenchTarget:
    """The selected live target: GolfManager2027's career trip state machine (pure TS, zero imports, 7 tests)."""
    return BenchTarget(
        repo=repo, module="src/game/golf/career/travel.ts", test="tests/career-travel.test.ts", expected_tests=7,
        preload="tests/setup-en-us.cjs",
        description="the Golfer's career trip to a tournament as a pure state machine (TripState, advance, "
                    "waitsFor, tripLine, isAway)")


def _run(cmd: Sequence[str], *, cwd: str | None = None, timeout: float = 60.0,
         env: Mapping[str, str] | None = None) -> subprocess.CompletedProcess[bytes]:
    try:
        return subprocess.run(list(cmd), cwd=cwd, capture_output=True, stdin=subprocess.DEVNULL, timeout=timeout,
                              check=False, env=None if env is None else dict(env))
    except FileNotFoundError as e:
        raise BenchError(f"cannot run {cmd[0]!r}: {e}") from e


def _git(repo: str, *args: str, timeout: float = 60.0) -> bytes:
    """A read-only git query (no optional locks, no CRLF conversion)."""
    proc = _run(["git", "--no-optional-locks", "-c", "safe.directory=*", "-c", "core.autocrlf=false", "-C", repo,
                 *args], timeout=timeout)
    if proc.returncode != 0:
        raise BenchError(f"git {' '.join(args)} in {repo} failed ({proc.returncode}): "
                         f"{proc.stderr.decode('utf-8', 'replace').strip()[:300]}")
    return proc.stdout


def resolve_commit(repo: str, rev: str = "HEAD") -> str:
    sha = _git(repo, "rev-parse", "--verify", f"{rev}^{{commit}}").decode("ascii", "replace").strip()
    if not re.fullmatch(r"[0-9a-f]{40}", sha):
        raise BenchError(f"{repo}: {rev!r} did not resolve to a commit SHA ({sha!r})")
    return sha


def read_blob(repo: str, commit: str, rel: str) -> bytes:
    """The committed bytes of ``rel`` at ``commit`` (raw blob: no filters, no working-tree edits)."""
    return _git(repo, "cat-file", "blob", f"{commit}:{rel}")


def fidelity_provenance() -> tuple[str, bool]:
    """``(commit, dirty)`` of the fidelity checkout this harness runs from (``"unknown"`` if git cannot say)."""
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    try:
        sha = resolve_commit(here)
        dirty = bool(_git(here, "status", "--porcelain").strip())
    except BenchError:
        return "unknown", True
    return sha, dirty


# ================================================================================================= workspace
@dataclass(frozen=True)
class Workspace:
    root: str
    source: str
    cartridge: str
    ledger: str
    archive: str
    mars: str
    gate: str
    reports: str
    responses: str

    @classmethod
    def at(cls, out_dir: str | os.PathLike[str]) -> Workspace:
        root = os.path.normpath(os.path.abspath(os.fspath(out_dir)))
        ws = cls(root, os.path.join(root, "source"), os.path.join(root, CARTRIDGE_FILE),
                 os.path.join(root, "neptune", "ledger.jsonl"), os.path.join(root, "pluto"),
                 os.path.join(root, "mars"), os.path.join(root, "gate"), os.path.join(root, "reports"),
                 os.path.join(root, "responses"))
        for d in (ws.root, ws.source, os.path.dirname(ws.ledger), ws.archive, ws.mars, ws.gate, ws.reports,
                  ws.responses):
            os.makedirs(d, exist_ok=True)
        return ws


def _put_once(path: str, data: bytes) -> None:
    """Create ``path`` with ``data``, or accept it only if it already holds exactly ``data``."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if os.path.lexists(path):
        if read_regular_bytes(path, max_bytes=max(len(data), 1) + 1) != data:
            raise BenchError(f"{path} already exists with different bytes; use a fresh --out-dir")
        return
    create_exclusive(path, data)


def _json_bytes(obj: Any) -> bytes:
    return (json.dumps(obj, indent=2, sort_keys=True, ensure_ascii=False) + "\n").encode("utf-8")


def _target_paths(target: BenchTarget) -> tuple[str, ...]:
    return (target.module, target.test, *((target.preload,) if target.preload else ()))


def snapshot_sources(target: BenchTarget, commit: str, ws: Workspace) -> dict[str, bytes]:
    """Copy the committed target files into ``ws.source`` (exclusive create or byte-identical re-use)."""
    files: dict[str, bytes] = {}
    for rel in _target_paths(target):
        data = read_blob(target.repo, commit, rel)
        _put_once(os.path.join(ws.source, *rel.split("/")), data)
        files[rel] = data
    return files


# ====================================================================================================== gate
@dataclass(frozen=True)
class GateStep:
    passed: bool
    detail: str
    log: str = ""
    summary: TestSummary | None = None


class Gate(Protocol):
    label: str
    live: bool

    def typecheck(self, module_bytes: bytes) -> GateStep: ...

    def run_tests(self, module_bytes: bytes) -> GateStep: ...


@dataclass(frozen=True)
class NodeToolchain:
    node: str
    node_major: int
    tsc_js: str
    esbuild: str
    types_root: str
    versions: str = ""


def discover_toolchain(repo: str) -> NodeToolchain:
    """The source repo's own TypeScript and esbuild (read from its ``node_modules``, never installed or changed)."""
    node = shutil.which("node")
    if node is None:
        raise BenchError("node is not on PATH")
    version = _run([node, "--version"], timeout=30).stdout.decode("ascii", "replace").strip()
    m = re.fullmatch(r"v(\d+)\.\d+\.\d+", version)
    if not m:
        raise BenchError(f"unrecognised node version {version!r}")
    nm = os.path.join(repo, "node_modules")
    tsc_js = os.path.join(nm, "typescript", "lib", "tsc.js")
    types_root = os.path.join(nm, "@types")
    candidates = []
    esb_dir = os.path.join(nm, "@esbuild")
    if os.path.isdir(esb_dir):
        for plat in sorted(os.listdir(esb_dir)):
            for rel in (("esbuild.exe",), ("bin", "esbuild")):
                candidates.append(os.path.join(esb_dir, plat, *rel))
    esbuild = next((c for c in candidates if os.path.isfile(c)), None)
    missing = [what for what, p in (("typescript/lib/tsc.js", tsc_js),
                                    ("@types/node", os.path.join(types_root, "node", "package.json")))
               if not os.path.isfile(p)]
    if esbuild is None:
        missing.append("@esbuild/<platform>/esbuild")
    if missing:
        raise BenchError(f"{nm}: missing {', '.join(missing)} (the harness never installs packages)")
    try:
        ts_version = strict_json_loads(read_regular_bytes(os.path.join(nm, "typescript", "package.json"),
                                                          max_bytes=1 << 20), "typescript/package.json")["version"]
    except (IntegrityError, OSError, KeyError, TypeError) as e:
        raise BenchError(f"cannot read the TypeScript version: {type(e).__name__}: {e}") from e
    esb_version = _run([esbuild, "--version"], timeout=30).stdout.decode("ascii", "replace").strip()
    return NodeToolchain(node, int(m.group(1)), tsc_js, esbuild, types_root,
                         f"typescript {ts_version}, esbuild {esb_version}, node {version}")


def _scrubbed_env(toolchain: NodeToolchain, scratch: str) -> dict[str, str]:
    """A minimal environment: no inherited secrets, no NODE_OPTIONS; TEMP points into the gate's scratch tree."""
    env = {k: os.environ[k] for k in ("SYSTEMROOT", "SystemRoot", "WINDIR", "COMSPEC", "PATHEXT") if k in os.environ}
    env.update(PATH=os.path.dirname(toolchain.node), TEMP=scratch, TMP=scratch, TMPDIR=scratch, NO_COLOR="1")
    return env


def _clip_log(text: str) -> str:
    return text if len(text) <= MAX_LOG_CHARS else text[:MAX_LOG_CHARS] + "\n[log clipped]"


class NodeGate:
    """tsc strict + esbuild + in-process ``node:test`` against the pinned test, in a fresh scratch tree per step."""
    live = True

    def __init__(self, toolchain: NodeToolchain, target: BenchTarget, pinned: Mapping[str, bytes],
                 work_parent: str, *, timeout_s: float = 180.0) -> None:
        self.toolchain, self.target, self.pinned = toolchain, target, dict(pinned)
        self.work_parent, self.timeout_s = work_parent, timeout_s
        self.label = (f"tsc strict + esbuild bundle + in-process node:test under the permission model "
                      f"({toolchain.versions or f'node v{toolchain.node_major}'})")
        self.logs: list[dict[str, Any]] = []

    def _tree(self, module_bytes: bytes) -> str:
        scratch = tempfile.mkdtemp(prefix="gate-", dir=self.work_parent)
        files = {**self.pinned, self.target.module: module_bytes}
        for rel, data in files.items():
            dest = os.path.join(scratch, *rel.split("/"))
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            create_exclusive(dest, data)
        tsconfig = {"compilerOptions": {          # GolfManager2027 tsconfig.json flags (strict + no-unused)
            "target": "ES2020", "useDefineForClassFields": True, "lib": ["ES2020", "DOM", "DOM.Iterable"],
            "module": "ESNext", "skipLibCheck": True, "types": ["node"], "typeRoots": [self.toolchain.types_root],
            "moduleResolution": "bundler", "allowImportingTsExtensions": True, "isolatedModules": True,
            "noEmit": True, "strict": True, "noUnusedLocals": True, "noUnusedParameters": True,
            "noFallthroughCasesInSwitch": True},
            "files": [self.target.module, self.target.test]}
        create_exclusive(os.path.join(scratch, "tsconfig.json"), _json_bytes(tsconfig))
        return scratch

    def _exec(self, step: str, cmd: Sequence[str], scratch: str) -> tuple[int | None, str]:
        try:
            proc = _run(cmd, cwd=scratch, timeout=self.timeout_s, env=_scrubbed_env(self.toolchain, scratch))
        except subprocess.TimeoutExpired:
            self.logs.append({"step": step, "returncode": None, "log": f"timeout after {self.timeout_s} s"})
            return None, f"timeout after {self.timeout_s} s"
        out = (proc.stdout + b"\n" + proc.stderr).decode("utf-8", "replace").replace("\r\n", "\n")
        self.logs.append({"step": step, "returncode": proc.returncode, "log": _clip_log(out)})
        return proc.returncode, out

    def typecheck(self, module_bytes: bytes) -> GateStep:
        scratch = self._tree(module_bytes)
        try:
            code, out = self._exec("tsc", [self.toolchain.node, self.toolchain.tsc_js, "-p", "tsconfig.json",
                                           "--pretty", "false"], scratch)
        finally:
            shutil.rmtree(scratch, ignore_errors=True)
        if code == 0:
            return GateStep(True, "tsc --noEmit (strict, noUnused*): 0 diagnostics", out)
        diags = [ln.strip() for ln in out.splitlines() if "error TS" in ln]
        return GateStep(False, f"tsc exit {code}: {len(diags)} diagnostic(s): " + " | ".join(diags[:4])[:400], out)

    def run_tests(self, module_bytes: bytes) -> GateStep:
        scratch = self._tree(module_bytes)
        bundle = os.path.join("out", os.path.basename(self.target.test)[:-3] + ".mjs")
        try:
            code, out = self._exec("esbuild", [self.toolchain.esbuild, self.target.test, "--bundle",
                                               "--platform=node", "--format=esm", f"--outfile={bundle}",
                                               "--log-level=warning"], scratch)
            if code != 0:
                return GateStep(False, f"esbuild exit {code}: {out.strip()[:300]}", out)
            # fs/child-process/worker limits only: Node 22 has no --allow-net, so the network is NOT restricted.
            perm = "--permission" if self.toolchain.node_major >= 23 else "--experimental-permission"
            cmd = [self.toolchain.node, perm, f"--allow-fs-read={os.path.join(scratch, '*')}"]
            if self.target.preload:
                cmd += ["--require", "./" + self.target.preload]
            cmd += ["--test-reporter=tap", bundle]   # in-process node:test: no child process to permit
            code, out = self._exec("node:test", cmd, scratch)
        finally:
            shutil.rmtree(scratch, ignore_errors=True)
        if code is None:
            return GateStep(False, out, out)
        summary = parse_test_summary(out)
        want = self.target.expected_tests
        if summary is None or summary.format != "node-tap":
            return GateStep(False, f"node exit {code}: no node:test TAP summary", out, summary)
        ok = (code == 0 and summary.failed == 0 and summary.total == want and summary.passed == want)
        return GateStep(ok, f"node:test exit {code}: tests {summary.total}, pass {summary.passed}, fail "
                            f"{summary.failed} (pre-registered: {want}/{want})", out, summary)


# ================================================================================================== purity
_DENY: Final = ("import", "require", "process", "globalThis", "global", "window", "self", "eval", "Function",
                "constructor", "__proto__", "prototype", "Reflect", "Proxy", "fetch", "XMLHttpRequest", "WebSocket",
                "Worker", "Deno", "Bun", "module", "exports", "__dirname", "__filename", "setTimeout",
                "setInterval", "setImmediate", "queueMicrotask", "Atomics", "SharedArrayBuffer", "WebAssembly")
_DENY_RE: Final = re.compile(r"(?<![\w$])(" + "|".join(_DENY) + r")(?![\w$])")


def _template_exprs(text: str) -> list[str]:
    """Every ``${...}`` expression in raw text (brace-depth matched), so blanked templates cannot hide code."""
    out: list[str] = []
    i = text.find("${")
    while i >= 0:
        depth, j = 1, i + 2
        while j < len(text) and depth:
            depth += {"{": 1, "}": -1}.get(text[j], 0)
            j += 1
        out.append(text[i + 2:j - 1] if depth == 0 else text[i + 2:])
        i = text.find("${", j)
    return out


def purity_violations(text: str) -> list[str]:
    """Lexical purity contract for a zero-import module (a functional check, not a security boundary)."""
    blanked, _, balanced = blank_js_comments_and_strings(text)
    found = [f"code uses {m.group(1)!r}" for m in _DENY_RE.finditer(blanked)]
    for expr in _template_exprs(text):
        found += [f"template expression uses {m.group(1)!r}" for m in _DENY_RE.finditer(expr)]
    if not balanced:
        found.append("file ends inside a comment or string")
    return sorted(set(found))


# ================================================================================================== field
_SIG_RE: Final = re.compile(
    r"^(?:export\s+(?:default\s+)?(?:declare\s+)?)?(?:async\s+)?(?:abstract\s+)?"
    r"(?P<kw>function\s*\*?|class|interface|type|const\s+enum|enum|const|let)\s*(?P<name>[A-Za-z_$][\w$]*)?")


def _sig_key(text: str) -> tuple[str, str, bool] | None:
    """``(keyword, name, exported)`` of an export/constant anchor text, or ``None`` if it is not one."""
    m = _SIG_RE.match(text)
    if not m:
        return None
    kw = re.sub(r"\s+", " ", m.group("kw").replace("*", "")).strip()
    return kw, m.group("name") or "<default>", text.startswith("export")


def _api_keys(rel: str, text: str) -> set[tuple[str, str, bool]]:
    anchors, _ = extract_js(rel, text)
    return {k for a in anchors if a.kind in ("export", "constant") for k in [_sig_key(a.text)] if k is not None}


def invariant_class(invariant: str, target: BenchTarget) -> str:
    """``"structural"`` (pinned-test bytes or the staged-path presence: pass by construction once ``output_set``
    holds), ``"module"`` (checked against the rebuilt module's text/API surface) or ``"unmapped"`` (no check)."""
    source, sep, text = invariant.partition(" :: ")
    if not sep:
        return "unmapped"
    if source == target.test:
        return "structural"
    if source == target.module:
        return "structural" if text == f"module {target.module}" else "module"
    return "unmapped"


def invariant_breakdown(checks: Sequence[Mapping[str, Any]], target: BenchTarget) -> dict[str, dict[str, int]]:
    """``{class: {"passed", "total"}}`` over the report's invariant checks, so a summary never rolls structural
    pass-by-construction checks into the rebuilt-module count."""
    out = {k: {"passed": 0, "total": 0} for k in ("module", "structural", "unmapped")}
    for c in checks:
        if c["kind"] != "invariant":
            continue
        bucket = out[invariant_class(c["name"].removeprefix("invariant:"), target)]
        bucket["total"] += 1
        bucket["passed"] += bool(c["passed"])
    if not out["unmapped"]["total"]:
        del out["unmapped"]
    return out


def _make_invariant_check(invariant: str, target: BenchTarget,
                          pinned_sha: Mapping[str, str]) -> Callable[[StagedOutput], tuple[bool, str]]:
    source, sep, text = invariant.partition(" :: ")

    def check(staged: StagedOutput) -> tuple[bool, str]:
        if not sep:
            return False, "invariant has no 'source :: text' form; no mechanical check exists"
        if source == target.test:                # the test is pinned: its bytes are the Venus input, unchanged
            return True, f"pinned verbatim (sha256 {pinned_sha[target.test][:16]}..); never model-written"
        if source != target.module:
            return False, f"invariant source {source!r} is outside this task; no mechanical check exists"
        data = staged.files.get(target.module)
        if data is None:
            return False, f"{target.module} was not staged"
        staged_text = data.decode("utf-8", "replace")
        if text == f"module {target.module}":
            return True, "module staged at its pre-registered path"
        if text.startswith("comment: "):
            body = text[len("comment: "):]
            return (body in staged_text, "marked comment preserved verbatim" if body in staged_text
                    else "marked invariant comment missing")
        key = _sig_key(text)
        if key is None:
            return False, "no mechanical check for this invariant form"
        found = _api_keys(target.module, staged_text)
        label = f"{'export ' if key[2] else ''}{key[0]} {key[1]}"
        return (key in found, f"API surface keeps {label}" if key in found else f"API surface lost {label}")
    return check


def build_field(target: BenchTarget, gate: Gate, cartridge: Cartridge, pinned: Mapping[str, bytes]) -> Field:
    """The pre-registered Fravashi contract, fixed from the sealed cartridge before any worker is invoked."""
    allowed = {target.module}
    pinned_sha = {rel: sha256_hex(data) for rel, data in pinned.items()}

    def output_set(staged: StagedOutput) -> tuple[bool, str]:
        got = set(staged.files)
        return got == allowed, f"staged {sorted(got)}; pre-registered {sorted(allowed)}"

    def purity(staged: StagedOutput) -> tuple[bool, str]:
        data = staged.files.get(target.module)
        if data is None:
            return False, f"{target.module} was not staged"
        bad = purity_violations(data.decode("utf-8", "replace"))
        return not bad, "no import/require/process/eval/timer/... use" if not bad else "; ".join(bad)[:400]

    def tsc_strict(staged: StagedOutput) -> tuple[bool, str]:
        if set(staged.files) != allowed:
            return False, "not run: output_set failed"
        step = gate.typecheck(staged.files[target.module])
        return step.passed, step.detail

    def pinned_node_tests(staged: StagedOutput) -> tuple[bool, str]:
        if set(staged.files) != allowed:
            return False, "not run: output_set failed (model code is never executed)"
        if purity_violations(staged.files[target.module].decode("utf-8", "replace")):
            return False, "not run: purity failed (model code is never executed)"
        step = gate.run_tests(staged.files[target.module])
        return step.passed, step.detail

    kill = (
        f"any staged path other than {target.module}",
        f"{target.module} uses import/require/process/globalThis/eval/Function/fetch/timers (lexical purity)",
        "tsc --noEmit with GolfManager2027's strict flags reports any diagnostic",
        f"pinned {target.test} (sha256 {pinned_sha[target.test]}) under node:test: fail > 0 or pass != "
        f"{target.expected_tests} of {target.expected_tests}",
        "any core_invariants export or constant missing from the rebuilt module's API surface",
        "Ka budget exceeded, free context headroom < 0.30, worker timeout or malformed worker output",
    )
    invariant_checks = tuple((inv, _make_invariant_check(inv, target, pinned_sha))
                             for inv in cartridge["core_invariants"])
    return Field(checks=(FravashiCheck("output_set", output_set), FravashiCheck("purity", purity),
                         FravashiCheck("tsc_strict", tsc_strict),
                         FravashiCheck("pinned_node_tests", pinned_node_tests)),
                 kill_criteria=kill, invariant_checks=invariant_checks, require_all_invariants_checked=True)


def task_statement(target: BenchTarget, commit: str, pinned: Mapping[str, bytes]) -> str:
    return (f"Shikinen Sengu clean-room rebuild of {target.module} ({target.description}) from GolfManager2027 "
            f"commit {commit}. The original source is withheld. Using only element.core_invariants (the API "
            f"surface Venus extracted from the original module and its test) and the pinned test file in "
            f"spectrum.files (sha256 {sha256_hex(pinned[target.test])}), write the complete TypeScript module "
            f"{target.module} so that it (1) exports every name in core_invariants with the same kind, (2) "
            f"type-checks under tsc strict with noUnusedLocals and noUnusedParameters, (3) passes all "
            f"{target.expected_tests} tests of {target.test} unchanged under node:test, and (4) is pure: no import, "
            f"require, process, globalThis, eval, Function, fetch or timers.")


# ============================================================================================ worker protocol
_HEADER_RE: Final = re.compile(r"^=== FILE: (?P<path>\S+) ===$")
_END_MARK: Final = "=== END FILE ==="
_FENCE_RE: Final = re.compile(r"^```[\w+.-]*$")


def compose_worker_prompt(task_prompt: str, allowed: Sequence[str]) -> str:
    """The one prompt every adapter sends: protocol preamble + Earth's canonical task JSON (Element, Spectrum,
    Texture, Field). Stateless: it carries everything the worker may use."""
    paths = ", ".join(allowed)
    first = allowed[0] if allowed else "<path>"
    return (
        "You are a stateless code worker in the Janus round-trip benchmark. You have no tools, no files and no "
        "prior conversation: everything you may use is in the TASK JSON below (task statement: "
        "spectrum.description; API surface: element.core_invariants; pinned tests: spectrum.files; "
        "pre-registered checks and kill criteria: field).\n\n"
        "OUTPUT PROTOCOL (strict; any deviation fails the run closed):\n"
        f"- Reply with exactly one file block per output path. Allowed output paths: {paths} (nothing else).\n"
        "- A block is a header line, the complete file text, and an end line, each marker on its own line:\n"
        f"=== FILE: {first} ===\n<the complete file text>\n{_END_MARK}\n"
        "- Do not output the test file, shell commands, diffs or any other path. Text outside blocks is ignored.\n\n"
        "TASK (canonical JSON):\n" + task_prompt + "\n")


def parse_file_blocks(text: str, allowed: Collection[str]) -> dict[str, bytes]:
    """Parse a worker reply into ``{path: bytes}``; raise ``MalformedWorkerOutput`` on any protocol breach.

    Normalisations (all stated): CRLF/CR become LF; one code fence wrapping a whole block body is removed; leading
    and trailing blank lines of a body are dropped and the file ends with exactly one newline.
    """
    if not isinstance(text, str):
        raise MalformedWorkerOutput("worker reply is not text")
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    files: dict[str, bytes] = {}
    current: str | None = None
    body: list[str] = []
    for no, raw in enumerate(lines, 1):
        line = raw.rstrip()
        header = _HEADER_RE.match(line)
        if current is None:
            if header:
                path = header.group("path")
                if path not in allowed:
                    raise MalformedWorkerOutput(f"line {no}: path {path!r} is not a pre-registered output")
                if path in files:
                    raise MalformedWorkerOutput(f"line {no}: {path!r} is emitted twice")
                current, body = path, []
            elif line == _END_MARK:
                raise MalformedWorkerOutput(f"line {no}: END FILE without an open block")
        elif line == _END_MARK:
            files[current] = _block_bytes(current, body)
            current = None
        elif header:
            raise MalformedWorkerOutput(f"line {no}: a FILE header inside the open block for {current!r}")
        else:
            body.append(raw)
    if current is not None:
        raise MalformedWorkerOutput(f"the block for {current!r} is never closed (truncated reply?)")
    if not files:
        raise MalformedWorkerOutput("no '=== FILE: <path> ===' block in the reply")
    missing = sorted(set(allowed) - set(files))
    if missing:
        raise MalformedWorkerOutput(f"missing block(s) for {missing}")
    return files


def _block_bytes(path: str, body: list[str]) -> bytes:
    while body and not body[0].strip():
        body = body[1:]
    while body and not body[-1].strip():
        body = body[:-1]
    if len(body) >= 2 and _FENCE_RE.match(body[0].strip()) and body[-1].strip() == "```":
        body = body[1:-1]
    text = "\n".join(body).strip("\n")
    if not text.strip():
        raise MalformedWorkerOutput(f"the block for {path!r} is empty")
    return (text + "\n").encode("utf-8")


@dataclass(frozen=True)
class WorkerReply:
    text: str
    output_tokens: int
    tokens_measured: bool                        # False: a conservative estimate, not the model's count
    meta: Mapping[str, Any] = dc_field(default_factory=dict)


class Worker(Protocol):
    label: str
    live: bool

    def respond(self, prompt: str, task: BaTask) -> WorkerReply: ...


def make_ba(worker: Worker, allowed: Sequence[str], record: dict[str, Any]) -> Ba:
    """Wrap a worker as Earth's ``Ba``: compose -> respond -> parse (fail-closed) -> write only into Mars."""
    def ba(task: BaTask) -> BaUsage:
        prompt = compose_worker_prompt(task.prompt, allowed)
        record["prompt_sha256"] = sha256_hex(prompt.encode("utf-8"))
        reply = worker.respond(prompt, task)
        record["reply"] = {"sha256": sha256_hex(reply.text.encode("utf-8")), "chars": len(reply.text),
                           "output_tokens": reply.output_tokens, "tokens_measured": reply.tokens_measured,
                           "meta": dict(reply.meta)}
        record["reply_text"] = reply.text
        files = parse_file_blocks(reply.text, allowed)
        for rel, data in files.items():          # rel is one of the pre-registered relative paths
            dest = os.path.join(task.staging_dir, *rel.split("/"))
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            create_exclusive(dest, data)
        return BaUsage(reply.output_tokens, 0.0)
    return ba


class FixtureWorker:
    """Deterministic in-memory worker for unit tests only. NON-LIVE (P14): it proves plumbing, never a model."""
    live = False
    label = "fixture (deterministic, NON-LIVE: unit tests only)"

    def __init__(self, reply_text: str, output_tokens: int | None = None) -> None:
        self.reply_text, self.output_tokens = reply_text, output_tokens
        self.prompts: list[str] = []

    def respond(self, prompt: str, task: BaTask) -> WorkerReply:
        self.prompts.append(prompt)
        measured = self.output_tokens is not None
        tokens = self.output_tokens if self.output_tokens is not None else estimate_tokens(self.reply_text)
        return WorkerReply(self.reply_text, tokens, measured, {"adapter": "fixture", "live": False})


HttpOpen = Callable[..., Any]


def _default_open() -> HttpOpen:
    return urllib.request.build_opener(urllib.request.ProxyHandler({})).open   # localhost: never via a proxy


def _http_json(opener: HttpOpen, req: urllib.request.Request, timeout: float, where: str) -> Any:
    try:
        with opener(req, timeout=timeout) as resp:
            body = resp.read(MAX_HTTP_BYTES + 1)
    except urllib.error.HTTPError as e:
        e.close()
        raise BenchError(f"{where}: HTTP {e.code} {e.reason}") from e
    except (urllib.error.URLError, ConnectionError, TimeoutError, OSError) as e:
        raise WorkerUnavailable(f"{where}: unreachable: {type(e).__name__}: {e}") from e
    if len(body) > MAX_HTTP_BYTES:
        raise BenchError(f"{where}: response larger than {MAX_HTTP_BYTES} bytes")
    return strict_json_loads(body, where)


def probe_ollama(host: str = DEFAULT_OLLAMA_HOST, *, timeout: float = 2.0,
                 opener: HttpOpen | None = None) -> list[str]:
    """Installed model names from ``/api/tags`` (raises ``WorkerUnavailable`` when Ollama is not running)."""
    obj = _http_json(opener or _default_open(), urllib.request.Request(f"{host}/api/tags", method="GET"), timeout,
                     "ollama /api/tags")
    models = obj.get("models") if isinstance(obj, dict) else None
    if not isinstance(models, list):
        raise BenchError("ollama /api/tags: no 'models' list")
    return sorted(m["name"] for m in models if isinstance(m, dict) and isinstance(m.get("name"), str))


def pick_model(installed: Sequence[str], requested: str | None) -> str | None:
    """The requested model if installed; else a coder model if any; else the first installed; else ``None``."""
    if requested is not None:
        return requested if requested in installed else None
    coders = [m for m in installed if "coder" in m.lower()]
    return (coders or list(installed) or [None])[0]


class OllamaWorker:
    """Stateless local-model worker: one ``/api/generate`` call, no ``context``/history, deterministic options."""
    live = True

    def __init__(self, model: str, *, host: str = DEFAULT_OLLAMA_HOST, num_ctx: int = 16384,
                 timeout_s: float = 900.0, opener: HttpOpen | None = None) -> None:
        if not isinstance(model, str) or not model.strip():
            raise BenchError("ollama model name is required")
        self.model, self.host, self.num_ctx, self.timeout_s = model, host.rstrip("/"), num_ctx, timeout_s
        self.opener = opener
        self.label = f"ollama {model} @ {self.host} (num_ctx {num_ctx}, temperature 0, seed 0)"

    def build_payload(self, prompt: str, max_output_tokens: int) -> dict[str, Any]:
        return {"model": self.model, "prompt": prompt, "stream": False,
                "options": {"num_ctx": self.num_ctx, "num_predict": max_output_tokens, "temperature": 0,
                            "seed": 0}}

    @staticmethod
    def extract(obj: Any) -> tuple[str, int, int, dict[str, Any]]:
        """``(text, prompt_eval_count, eval_count, meta)`` from a non-streamed reply; refuses to guess counts."""
        if not isinstance(obj, dict):
            raise MalformedWorkerOutput("ollama reply is not a JSON object")
        if obj.get("error"):
            raise BenchError(f"ollama error: {str(obj['error'])[:300]}")
        text, done = obj.get("response"), obj.get("done")
        if not isinstance(text, str) or done is not True:
            raise MalformedWorkerOutput("ollama reply lacks a completed 'response' string")
        counts = []
        for key in ("prompt_eval_count", "eval_count"):
            value = obj.get(key)
            if type(value) is not int or value < 0:
                raise MalformedWorkerOutput(f"ollama reply has no valid {key} (token counts are never guessed)")
            counts.append(value)
        if obj.get("done_reason") == "length":
            raise MalformedWorkerOutput(f"ollama stopped at the output limit (eval_count {counts[1]}): truncated")
        meta = {k: obj.get(k) for k in ("model", "done_reason", "total_duration", "load_duration",
                                         "prompt_eval_duration", "eval_duration") if k in obj}
        meta.update(prompt_eval_count=counts[0], eval_count=counts[1])
        return text, counts[0], counts[1], meta

    def respond(self, prompt: str, task: BaTask) -> WorkerReply:
        payload = self.build_payload(prompt, task.max_output_tokens)
        req = urllib.request.Request(f"{self.host}/api/generate", data=json.dumps(payload).encode("utf-8"),
                                     headers={"Content-Type": "application/json"}, method="POST")
        obj = _http_json(self.opener or _default_open(), req, self.timeout_s, "ollama /api/generate")
        text, prompt_count, eval_count, meta = self.extract(obj)
        if prompt_count + eval_count > self.num_ctx:
            raise MalformedWorkerOutput(f"prompt {prompt_count} + output {eval_count} tokens exceed num_ctx "
                                        f"{self.num_ctx}: the context was truncated")
        return WorkerReply(text, eval_count, True, {"adapter": "ollama", "live": True, **meta})


class HandoffWorker:
    """Consumes a reply saved from a fresh external session; the prompt must be byte-identical to the bundle's."""
    live = True

    def __init__(self, reply_text: str, expected_prompt_sha256: str, *, output_tokens: int | None = None,
                 source: str = "handoff") -> None:
        self.reply_text, self.expected, self.output_tokens = reply_text, expected_prompt_sha256, output_tokens
        self.label = f"handoff reply ({source})"

    def respond(self, prompt: str, task: BaTask) -> WorkerReply:
        got = sha256_hex(prompt.encode("utf-8"))
        if got != self.expected:
            raise BenchError(f"prompt drift: Earth rendered sha256 {got}, the exported bundle was {self.expected}")
        measured = self.output_tokens is not None
        tokens = self.output_tokens if self.output_tokens is not None else estimate_tokens(self.reply_text)
        return WorkerReply(self.reply_text, tokens, measured, {"adapter": "handoff", "live": True})


# =================================================================================================== Ka presets
def ka_for_ollama(num_ctx: int = 16384, max_output_tokens: int = 4096, timeout_s: float = 900.0) -> Ka:
    """Local model: the window is ``num_ctx``. Cost is not metered (workers report 0.0); ``max_cost`` is a cap."""
    return Ka(max_tokens=num_ctx, context_window_tokens=num_ctx, max_output_tokens=max_output_tokens, max_cost=1.0,
              timeout_s=timeout_s)


def ka_for_handoff(context_window_tokens: int = 1_048_576, max_output_tokens: int = 65_536,
                   timeout_s: float = 60.0) -> Ka:
    """External session. The window is an assumption: set it to the real target session's window."""
    return Ka(max_tokens=context_window_tokens, context_window_tokens=context_window_tokens,
              max_output_tokens=max_output_tokens, max_cost=1.0, timeout_s=timeout_s)


_KA_KEYS: Final = frozenset({"max_tokens", "context_window_tokens", "max_output_tokens", "max_cost", "timeout_s"})
_RUN_ID_RE: Final = re.compile(r"[\w.-]{1,128}", re.ASCII)


def handoff_ka_from_json(obj: Any) -> Ka:
    """The manifest's ``ka`` as a ``Ka``, accepted only if it is exactly ``ka_for_handoff(window, max_output)``:
    the five keys, no extras, the same JSON types and values (``max_tokens == window``, ``max_cost`` 1.0, the
    default ``timeout_s``). ``max_output_tokens`` is also bound by the prompt SHA-256 (the task JSON carries it)."""
    if not isinstance(obj, dict) or set(obj) != _KA_KEYS:
        got = sorted(obj) if isinstance(obj, dict) else type(obj).__name__
        raise BenchError(f"manifest ka must have exactly the keys {sorted(_KA_KEYS)}; got {got}")
    try:
        expected = _ka_json(ka_for_handoff(obj["context_window_tokens"], obj["max_output_tokens"]))
    except (IntegrityError, TypeError, ValueError) as e:
        raise BenchError(f"manifest ka is not a valid handoff Ka: {type(e).__name__}: {e}") from e
    if json.dumps(obj, sort_keys=True) != json.dumps(expected, sort_keys=True):    # type-exact: 1 != 1.0 != true
        raise BenchError(f"manifest ka {json.dumps(obj, sort_keys=True)} differs from ka_for_handoff's "
                         f"{json.dumps(expected, sort_keys=True)}")
    return ka_for_handoff(obj["context_window_tokens"], obj["max_output_tokens"])


def check_run_id(run_id: Any) -> str:
    """A run id is used in report/response filenames: ASCII ``[A-Za-z0-9_.-]{1,128}``, never ``.`` or ``..``."""
    if not isinstance(run_id, str) or not _RUN_ID_RE.fullmatch(run_id) or run_id in (".", ".."):
        raise BenchError(f"run_id {run_id!r} must match [A-Za-z0-9_.-]{{1,128}} and not be '.' or '..'")
    return run_id


# ===================================================================================================== pipeline
@dataclass(frozen=True)
class Prepared:
    ws: Workspace
    target: BenchTarget
    commit: str
    fidelity_commit: str
    fidelity_dirty: bool
    pinned: Mapping[str, bytes]
    gate: Gate
    control: tuple[GateStep, GateStep]
    reduced: ReduceResult
    field: Field
    spectrum: Spectrum

    @property
    def allowed(self) -> tuple[str, ...]:
        return (self.target.module,)


@dataclass(frozen=True)
class RunOutcome:
    result: ExpandResult
    observation: Observation
    jubilee: JubileeReport
    report: Mapping[str, Any]
    report_path: str


def _stamps() -> dict[str, str]:
    now = datetime.now(timezone.utc).replace(microsecond=0)
    return {"utc": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "sast": now.astimezone(SAST).strftime("%Y-%m-%d %H:%M:%S SAST")}


def prepare(target: BenchTarget, out_dir: str | os.PathLike[str], *, gate_factory: Callable[[Mapping[str, bytes],
            Workspace], Gate], commit: str | None = None, timestamp_utc: str | None = None,
            run_label: str = "janus-gm27-bench") -> Prepared:
    """Snapshot -> gate calibration on the reference -> Venus reduce -> pre-registered Field and Spectrum."""
    ws = Workspace.at(out_dir)
    sha = resolve_commit(target.repo, commit or "HEAD")
    files = snapshot_sources(target, sha, ws)
    pinned = {rel: data for rel, data in files.items() if rel != target.module}
    gate = gate_factory(pinned, ws)
    reference = files[target.module]
    control = (gate.typecheck(reference), gate.run_tests(reference))
    if not (control[0].passed and control[1].passed):
        raise GateCalibrationError(f"the gate fails on the reference module itself: {control[0].detail}; "
                                   f"{control[1].detail}")
    fid, dirty = fidelity_provenance()
    isnad = make_isnad(
        git_commit=f"GolfManager2027@{sha}; fidelity@{fid}{'+dirty' if dirty else ''}",
        test_run_id=f"{run_label}:control:{target.module}",
        timestamp_utc=timestamp_utc or utc_now(),
        verified_by=f"venus.reduce Barzakh validate_cartridge (shape/checksum only) + control gate on the reference "
                    f"module [{gate.label}]: {control[0].detail}; {control[1].detail}")
    src = lambda rel: os.path.join(ws.source, *rel.split("/"))  # noqa: E731
    reduced = reduce_to_cartridge([src(target.module), src(target.test)], cartridge_path=ws.cartridge,
                                  ledger_path=ws.ledger, archive_dir=ws.archive, cartridge_id=target.cartridge_id,
                                  domain=target.domain, isnad=isnad, root=ws.source, test_log=control[1].log)
    fld = build_field(target, gate, reduced.cartridge, pinned)
    spectrum = Spectrum(ws.source, (target.test,), task_statement(target, sha, pinned))
    return Prepared(ws, target, sha, fid, dirty, pinned, gate, control, reduced, fld, spectrum)


def _token_counter(allowed: Sequence[str]) -> Callable[[str], int]:
    return lambda task_prompt: estimate_tokens(compose_worker_prompt(task_prompt, allowed))


def _ka_json(ka: Ka) -> dict[str, Any]:
    return {"max_tokens": ka.max_tokens, "context_window_tokens": ka.context_window_tokens,
            "max_output_tokens": ka.max_output_tokens, "max_cost": ka.max_cost, "timeout_s": ka.timeout_s}


def run_expand(prep: Prepared, worker: Worker, ka: Ka, *, run_id: str) -> RunOutcome:
    """Earth expand with ``worker`` as ``Ba``, then Kintsugi (on HONEST_NULL), Bob telemetry and the Jubilee."""
    ws, target = prep.ws, prep.target
    report_path = os.path.join(ws.reports, f"{check_run_id(run_id)}.json")
    if os.path.lexists(report_path):
        raise BenchError(f"{report_path} exists: run ids are single-use")
    record: dict[str, Any] = {}
    gate_logs_before = len(getattr(prep.gate, "logs", []))
    result = expand(Ren(run_id, target.cartridge_id), ws.cartridge, ka, make_ba(worker, prep.allowed, record),
                    prep.spectrum, TEXTURE, prep.field, ledger_path=ws.ledger,
                    token_counter=_token_counter(prep.allowed), staging_parent=ws.mars)
    kintsugi: dict[str, Any] | None = None
    if result.status == "HONEST_NULL" and result.cartridge_path is not None:
        receipt = record_kintsugi_regression(result, ws.ledger, archive_dir=ws.archive)
        after = read_verified_cartridge(ws.cartridge).cartridge
        if after["core_checksum"] != result.core_checksum:
            raise BenchError("kintsugi changed core_checksum")
        if after["commentary_log"][-1]["type"] != "kintsugi_regression":
            raise BenchError("kintsugi entry is not the last commentary entry")
        kintsugi = {"core_checksum_unchanged": True, "commentary_entries": len(after["commentary_log"]),
                    "archive_file": os.path.basename(receipt.archive_path)}
    observation = observe_expand(ws.ledger, result)
    jubilee = run_jubilee(ws.ledger, archive_dir=ws.archive)
    reply_text = record.pop("reply_text", None)
    if isinstance(reply_text, str):
        _put_once(os.path.join(ws.responses, f"{run_id}.txt"), reply_text.encode("utf-8"))
    reading = observation.reading
    report = {
        "schema": "janus-gm27-roundtrip-report-v1", "run_id": run_id, "verdict": result.status,
        "end_stage": result.stage, "failures": list(result.failures),
        "worker": {"label": worker.label, "live": worker.live, **record},
        "target": {"repo": target.repo, "commit": prep.commit, "module": target.module, "test": target.test,
                   "expected_tests": target.expected_tests},
        "fidelity_commit": prep.fidelity_commit, "fidelity_dirty": prep.fidelity_dirty,
        "cartridge": {"path": ws.cartridge, "cartridge_id": target.cartridge_id,
                      "core_checksum": result.core_checksum,
                      "core_invariants": len(prep.reduced.cartridge["core_invariants"]),
                      "isnad": dict(prep.reduced.cartridge["isnad"])},
        "control_gate": {"label": prep.gate.label, "live": prep.gate.live,
                         "typecheck": prep.control[0].detail, "tests": prep.control[1].detail},
        "field_fingerprint": result.field_fingerprint, "ka": _ka_json(ka),
        "prompt_tokens_estimate": result.prompt_tokens, "free_headroom_ratio": result.free_headroom_ratio,
        "output_tokens": result.output_tokens,
        "checks": [c.as_json() for c in result.checks], "unchecked_invariants": list(result.unchecked_invariants),
        "invariant_breakdown": invariant_breakdown([c.as_json() for c in result.checks], target),
        "artifacts_sha256": {rel: sha256_hex(data) for rel, data in sorted(result.artifacts.items())},
        "guna": reading.as_json(),
        "breaker": {"tripped": observation.decision.tripped, "reasons": list(observation.decision.reasons),
                    "recommendation": observation.decision.recommendation},
        "kintsugi": kintsugi,
        "jubilee": {"status": jubilee.status, "event_seq": jubilee.event["seq"]},
        "ledger": {"path": ws.ledger, "expand_event_seq": result.ledger_event["seq"],
                   "expand_event_hash": result.ledger_event["event_hash"]},
        "gate_logs": list(getattr(prep.gate, "logs", []))[gate_logs_before:],
        "timestamps": _stamps(),
    }
    create_exclusive(report_path, _json_bytes(report))
    return RunOutcome(result, observation, jubilee, report, report_path)


def _element(cartridge: Cartridge) -> dict[str, Any]:
    """The Element exactly as ``earth.expand`` builds it (any drift is caught by the prompt SHA-256 at consume)."""
    return {"core_invariants": list(cartridge["core_invariants"]), "state_vector": dict(cartridge["state_vector"]),
            "pointers": [dict(p) for p in cartridge["pointers"]]}


def _fence(text: str) -> str:
    longest = max((len(m.group(0)) for m in re.finditer(r"`+", text)), default=0)
    return "`" * max(4, longest + 1)


def _handoff_prompt(prep: Prepared, ka: Ka, run_id: str) -> tuple[str, Any]:
    """``(worker prompt, Ib)``: the exact bytes ``run_expand`` will hand the worker for this run (read-only mount)."""
    ren = Ren(run_id, prep.target.cartridge_id)
    ib = mount_ib(ren, prep.ws.cartridge, prep.ws.ledger)
    task_prompt = render_prompt(ren, _element(ib.cartridge), prep.spectrum, prep.spectrum.read(), TEXTURE,
                                prep.field, ka)
    return compose_worker_prompt(task_prompt, prep.allowed), ib


def export_bundle(prep: Prepared, ka: Ka, *, run_id: str) -> dict[str, Any]:
    """Write the stateless prompt bundle (Markdown for a human paste + JSON manifest) after the Ma pre-flight."""
    ws, target = prep.ws, prep.target
    check_run_id(run_id)
    handoff_ka_from_json(_ka_json(ka))           # export only what consume will accept
    md_path, json_path = os.path.join(ws.root, BUNDLE_MD), os.path.join(ws.root, BUNDLE_JSON)
    for p in (md_path, json_path):
        if os.path.lexists(p):
            raise BenchError(f"{p} exists; export into a fresh --out-dir")
    prompt, ib = _handoff_prompt(prep, ka, run_id)
    tokens = estimate_tokens(prompt)
    failures, ratio = check_ma_headroom(tokens, ka)
    if failures:
        raise BenchError("Ma pre-flight refused the bundle: " + "; ".join(failures))
    stamps = _stamps()
    manifest = {
        "schema": "janus-gm27-handoff-v1", "run_id": run_id, "cartridge_id": target.cartridge_id,
        "cartridge_path": ib.cartridge_path, "cartridge_file_sha256": ib.file_sha256,
        "core_checksum": ib.cartridge["core_checksum"], "core_invariants": len(ib.cartridge["core_invariants"]),
        "gm27_repo": target.repo, "gm27_commit": prep.commit, "fidelity_commit": prep.fidelity_commit,
        "fidelity_dirty": prep.fidelity_dirty, "module": target.module, "test": target.test,
        "pinned_sha256": {rel: sha256_hex(data) for rel, data in sorted(prep.pinned.items())},
        "allowed_outputs": list(prep.allowed), "texture": TEXTURE, "field_fingerprint": prep.field.fingerprint(),
        "kill_criteria": list(prep.field.kill_criteria), "prompt_sha256": sha256_hex(prompt.encode("utf-8")),
        "prompt_bytes": len(prompt.encode("utf-8")), "prompt_tokens_estimate": tokens,
        "free_headroom_ratio": round(ratio, 6), "ka": _ka_json(ka), "exported": stamps,
    }
    fence = _fence(prompt)
    out_dir_arg = ws.root
    md = "\n".join([
        f"# Janus GM27 handoff bundle: {run_id}", "",
        "A stateless prompt bundle for a **brand-new** external model session (for example Gemini) with no prior "
        "history. Everything the worker may use is inside the prompt below.", "",
        "| Field | Value |", "| :--- | :--- |",
        f"| Target | `{target.module}` @ GolfManager2027 `{prep.commit}` |",
        f"| Cartridge | `{target.cartridge_id}`, core_checksum `{manifest['core_checksum']}` |",
        f"| core_invariants | {manifest['core_invariants']} |",
        f"| Pinned test | `{target.test}` sha256 `{manifest['pinned_sha256'][target.test]}` |",
        f"| Field fingerprint | `{manifest['field_fingerprint']}` |",
        f"| Prompt | sha256 `{manifest['prompt_sha256']}`, {manifest['prompt_bytes']} bytes, ~{tokens} tokens "
        "(conservative bytes/3 estimate) |",
        f"| Ma pre-flight | free headroom {ratio:.4f} (>= 0.30 required) of an assumed "
        f"{ka.context_window_tokens}-token window, max output {ka.max_output_tokens} |",
        f"| Exported | {stamps['utc']} ({stamps['sast']}) |", "",
        "## Steps", "",
        "1. Open a brand-new session with no history, tools or files.",
        "2. Paste the text inside the fence below (between the BEGIN and END markers) as the only message.",
        "3. Save the model's raw reply verbatim (no edits) to a text file.",
        "4. Run the consume step (the same `--out-dir`):", "",
        "```bash",
        f'python benchmarks/golf_manager_roundtrip.py --mode consume-response --out-dir "{out_dir_arg}" '
        '--response-file reply.txt',
        "```", "",
        "The reply goes through the same Earth Mars sandbox, Fravashi gate and Bob telemetry as a local run. The "
        "consume step re-renders the prompt from this workspace and refuses the reply if that prompt's SHA-256 "
        "differs from the one above (the workspace cannot drift between export and consume). It cannot see what "
        "was actually pasted, so paste it unedited.", "",
        "## Kill criteria (pre-registered)", "",
        *[f"- {k}" for k in prep.field.kill_criteria], "",
        "## Prompt", "",
        "<!-- BEGIN PROMPT -->", fence + "text", prompt.rstrip("\n"), fence, "<!-- END PROMPT -->", "",
    ])
    create_exclusive(json_path, _json_bytes(manifest))
    create_exclusive(md_path, md.encode("utf-8"))
    return {**manifest, "bundle_md": md_path, "bundle_json": json_path}


def load_manifest(out_dir: str | os.PathLike[str]) -> dict[str, Any]:
    path = os.path.join(os.fspath(out_dir), BUNDLE_JSON)
    obj = strict_json_loads(read_regular_bytes(path, max_bytes=1 << 20), path)
    if not isinstance(obj, dict) or obj.get("schema") != "janus-gm27-handoff-v1":
        raise BenchError(f"{path} is not a janus-gm27-handoff-v1 manifest")
    return obj


def consume_response(target: BenchTarget, out_dir: str | os.PathLike[str], response_file: str, *,
                     gate_factory: Callable[[Mapping[str, bytes], Workspace], Gate],
                     output_tokens: int | None = None) -> RunOutcome:
    """Ingest a saved external reply through the exact same Earth -> Bob pipeline as a local worker run."""
    manifest = load_manifest(out_dir)
    if manifest.get("module") != target.module or manifest.get("test") != target.test:
        raise BenchError("the bundle was exported for a different target")
    run_id = check_run_id(manifest.get("run_id"))           # before any path is built from it
    ka = handoff_ka_from_json(manifest.get("ka"))
    expected_sha = manifest.get("prompt_sha256")
    if not isinstance(expected_sha, str) or not re.fullmatch(r"[0-9a-f]{64}", expected_sha):
        raise BenchError("manifest prompt_sha256 is not a lowercase hex SHA-256")
    commit = manifest.get("gm27_commit")
    if not isinstance(commit, str) or not re.fullmatch(r"[0-9a-f]{40}", commit):   # never fall back to HEAD
        raise BenchError("manifest gm27_commit is not a full lowercase commit SHA")
    prep = prepare(target, out_dir, gate_factory=gate_factory, commit=commit)
    if prep.field.fingerprint() != manifest["field_fingerprint"]:
        raise BenchError("the Field contract differs from the exported bundle's; refusing to judge the reply")
    if prep.reduced.cartridge["core_checksum"] != manifest["core_checksum"]:
        raise BenchError("the live core_checksum differs from the exported bundle's")
    try:
        text = read_regular_bytes(response_file, max_bytes=MAX_REPLY_BYTES).decode("utf-8")
    except UnicodeDecodeError as e:
        raise BenchError(f"{response_file} is not UTF-8") from e
    text = text.removeprefix("\ufeff")
    # Drift is a refused input, not a model run: check it before expand logs HONEST_NULL, consumes the run id or
    # appends a kintsugi_regression. HandoffWorker re-checks the prompt expand itself renders (defence in depth).
    rendered = sha256_hex(_handoff_prompt(prep, ka, run_id)[0].encode("utf-8"))
    if rendered != expected_sha:
        raise BenchError(f"prompt drift: this workspace renders sha256 {rendered}, the exported bundle was "
                         f"{expected_sha}; nothing was run or logged")
    worker = HandoffWorker(text, expected_sha, output_tokens=output_tokens, source=os.path.basename(response_file))
    return run_expand(prep, worker, ka, run_id=run_id)


# ========================================================================================================= CLI
def _node_gate_factory(target: BenchTarget, timeout_s: float) -> Callable[[Mapping[str, bytes], Workspace], Gate]:
    toolchain = discover_toolchain(target.repo)
    return lambda pinned, ws: NodeGate(toolchain, target, pinned, ws.gate, timeout_s=timeout_s)


def _summary_lines(outcome: RunOutcome) -> list[str]:
    r = outcome.report
    g = r["guna"]
    lines = [f"verdict: {r['verdict']} (end stage {r['end_stage']}) worker: {r['worker']['label']}",
             f"clarity {g['clarity']:.4f} churn {g['churn']} drag {g['drag']:.1f} zero_delta {g['zero_delta']} "
             f"breaker {'TRIPPED' if r['breaker']['tripped'] else 'ok'} jubilee {r['jubilee']['status']}"]
    lines += [f"  check {'PASS' if c['passed'] else 'FAIL'} {c['name']}: {c['detail']}" for c in r["checks"]
              if c["kind"] != "invariant" or not c["passed"]]
    b = r["invariant_breakdown"]
    inv_line = (f"  invariant checks: {b['module']['passed']}/{b['module']['total']} module invariants + "
                f"{b['structural']['passed']}/{b['structural']['total']} structural (pinned test bytes, staged path; "
                f"pass by construction once output_set holds)")
    if "unmapped" in b:
        inv_line += f" + {b['unmapped']['passed']}/{b['unmapped']['total']} unmapped"
    lines.append(inv_line)
    lines += [f"  failure: {f}" for f in r["failures"]]
    if r["kintsugi"]:
        lines.append(f"  kintsugi_regression appended; core_checksum unchanged ({r['cartridge']['core_checksum']})")
    lines.append(f"report: {outcome.report_path}")
    return lines


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("--mode", required=True, choices=("reduce", "export-bundle", "consume-response", "ollama", "live"))
    ap.add_argument("--out-dir", required=True, help="isolated run workspace (never inside the source repo)")
    ap.add_argument("--gm-repo", default=DEFAULT_GM_REPO)
    ap.add_argument("--commit", default=None, help="source commit (default: HEAD of --gm-repo)")
    ap.add_argument("--response-file", default=None)
    ap.add_argument("--response-output-tokens", type=int, default=None,
                    help="the external model's real output token count, if known (else estimated)")
    ap.add_argument("--model", default=None)
    ap.add_argument("--ollama-host", default=DEFAULT_OLLAMA_HOST)
    ap.add_argument("--num-ctx", type=int, default=16384)
    ap.add_argument("--max-output-tokens", type=int, default=4096)
    ap.add_argument("--worker-timeout", type=float, default=900.0)
    ap.add_argument("--context-window", type=int, default=1_048_576, help="handoff target window (assumed)")
    ap.add_argument("--gate-timeout", type=float, default=180.0)
    args = ap.parse_args(argv)
    target = gm27_travel(args.gm_repo)
    out = os.path.normpath(os.path.abspath(args.out_dir))
    repo = os.path.normcase(os.path.normpath(os.path.abspath(target.repo)))
    if os.path.normcase(out) == repo or os.path.normcase(out).startswith(repo + os.sep):
        print(f"refused: --out-dir {out} is inside the read-only source repo", file=sys.stderr)
        return 3
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    try:
        factory = _node_gate_factory(target, args.gate_timeout)
        if args.mode == "consume-response":
            if not args.response_file:
                ap.error("--response-file is required for consume-response")
            outcome = consume_response(target, out, args.response_file, gate_factory=factory,
                                       output_tokens=args.response_output_tokens)
            print("\n".join(_summary_lines(outcome)))
            return 0 if outcome.result.status == "PASS" else 1
        prep = prepare(target, out, gate_factory=factory, commit=args.commit)
        c = prep.reduced.cartridge
        print(f"reduce: {prep.reduced.status} {prep.ws.cartridge}")
        print(f"  GolfManager2027 {prep.commit}  fidelity {prep.fidelity_commit}"
              f"{' (dirty)' if prep.fidelity_dirty else ''}")
        print(f"  core_invariants {len(c['core_invariants'])}  core_checksum {c['core_checksum']}")
        print(f"  control gate: {prep.control[0].detail}; {prep.control[1].detail}")
        if args.mode == "reduce":
            return 0
        summary: dict[str, Any] = {"schema": "janus-gm27-live-summary-v1", "timestamps": _stamps(),
                                   "gm27_commit": prep.commit, "fidelity_commit": prep.fidelity_commit,
                                   "core_checksum": c["core_checksum"], "core_invariants": len(c["core_invariants"])}
        if args.mode in ("export-bundle", "live"):
            bundle = export_bundle(prep, ka_for_handoff(args.context_window), run_id=f"gm27-handoff-{stamp}")
            print(f"handoff bundle: {bundle['bundle_md']} (prompt sha256 {bundle['prompt_sha256']}, ~"
                  f"{bundle['prompt_tokens_estimate']} tokens, free headroom {bundle['free_headroom_ratio']})")
            summary["handoff_bundle"] = bundle["bundle_md"]
            if args.mode == "export-bundle":
                return 0
        try:
            installed = probe_ollama(args.ollama_host)
        except (WorkerUnavailable, BenchError) as e:
            summary["ollama"] = {"verdict": "UNEXECUTED", "reason": f"Ollama unavailable: {e}"}
            print(f"ollama: UNEXECUTED (Ollama unavailable: {e})")
            _put_once(os.path.join(prep.ws.reports, f"live-summary-{stamp}.json"), _json_bytes(summary))
            return 2
        model = pick_model(installed, args.model)
        if model is None:
            why = f"model {args.model!r} not installed" if args.model else "no models installed"
            summary["ollama"] = {"verdict": "UNEXECUTED", "reason": f"Ollama running; {why}", "installed": installed}
            print(f"ollama: UNEXECUTED (Ollama running; {why}; installed: {installed})")
            _put_once(os.path.join(prep.ws.reports, f"live-summary-{stamp}.json"), _json_bytes(summary))
            return 2
        worker = OllamaWorker(model, host=args.ollama_host, num_ctx=args.num_ctx, timeout_s=args.worker_timeout)
        outcome = run_expand(prep, worker, ka_for_ollama(args.num_ctx, args.max_output_tokens, args.worker_timeout),
                             run_id=f"gm27-ollama-{stamp}")
        summary["ollama"] = {"verdict": outcome.result.status, "model": model, "report": outcome.report_path,
                             "guna": outcome.report["guna"]}
        _put_once(os.path.join(prep.ws.reports, f"live-summary-{stamp}.json"), _json_bytes(summary))
        print("\n".join(_summary_lines(outcome)))
        return 0 if outcome.result.status == "PASS" else 1
    except (IntegrityError, OSError) as e:
        print(f"refused: {type(e).__name__}: {e}", file=sys.stderr)
        return 3


if __name__ == "__main__":
    raise SystemExit(main())
