"""Sol Phase 7: a bounded, live 2-cycle Living Workshop dogfooding proof (``python -m sol.workshop`` end to end).

why= prove the session lifecycle on a real Sol engineering task, with the real CLI, under a hard call budget.

Two cycles on Sol's own invariants, driven through the real CLI (``python -m sol.workshop`` subprocesses, cwd = the
repository) in a fresh workspace ``<out>/workspace``:

* **Cycle 1** — ``orientation init --human-confirm``; ``boot`` for task 1 ("implement Sol's canonical JSON bytes",
  checked against ``schemas.primitives.canonical_json_bytes``); up to ``C1_MAX_ATTEMPTS`` worker attempts (the worker
  sees the boot prompt and, on a retry, its own failed checks from THIS session); a distiller call turns the passing
  solution into 1-3 candidate rules (it sees the task and the passing code, never a failing case); ``debrief`` with
  Voice B (hardened Opus Referee) and blind advisory Voice C (local ``qwen3.5:9b``) cold-archives the failure
  transcript, promotes the rule and builds / refreshes the parent Meta-Cartridge, and stages a *pending* orientation
  proposal. The harness then proves the gate: ``boot --proposal-id <pending>`` and ``orientation approve`` without
  ``--human-confirm`` must both be refused, and the live card's checksum must be unchanged.
* **Cycle 2 (clean re-veil)** — ``boot`` for task 2 ("implement Neptune's ledger event hash", checked against
  ``neptune.ledger.compute_event_hash``): the cycle-1 rule must be mounted, Ma >= 30% must hold, the selected
  Meta-Cartridge's checksum must equal the one the debrief wrote, and NO 48-character window, NO transcript line of
  >= 16 characters and NO substring longer than the reported longest common substring of the cycle-1 raw transcript
  may appear in the cycle-2 packet. One worker attempt (a retry only on failure), then ``debrief`` (no new
  candidates). A second cycle-2 boot with ``--target qwen`` (8192-token window) is answered once by local
  ``qwen3.5:9b`` as a portability check of the same packet format.

Checks run the worker's code in a separate ``python -I`` process that receives the case INPUTS only (the cases are
built by ``CASES_SRC`` in both processes); expected outputs are computed in this process from Sol's real functions and
never sent to the worker. The failure transcript that cycle 1 cold-archives is that process's real report (mismatch
lines and any traceback). If no worker attempt fails, the harness verifies a deliberately naive probe solution once and
archives THAT transcript, labelled as a harness probe (disclosed in the evidence doc).

``--live`` refuses a dirty tree (unless ``--allow-dirty``), checks ``claude auth status`` (``loggedIn: true``) and the
Ollama model, and stops at ``--max-calls`` (default 15) live calls. ``--mock`` runs the same flow with deterministic
offline replies (used by the unit tests). ``--evidence-only`` re-renders the evidence doc from ``results.json``.
Standard library only.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable, Mapping, Sequence
from datetime import datetime, timedelta, timezone
from typing import Any, Final

ROOT: Final = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from neptune.ledger import compute_event_hash  # noqa: E402
from schemas.primitives import canonical_json_bytes, sha256_hex, strict_json_loads  # noqa: E402
from sol import workshop as W  # noqa: E402

DEFAULT_MAX_CALLS: Final = 15
C1_MAX_ATTEMPTS: Final = 3
C2_MAX_ATTEMPTS: Final = 2
WORKER_MODEL: Final = "sonnet"
DISTILL_MODEL: Final = "sonnet"
QWEN_MODEL: Final = "qwen3.5:9b"
CHECK_TIMEOUT_S: Final = 60

CARD: Final[Mapping[str, Any]] = {
    "focus": "Sol core hashing and canonical serialisation invariants (Neptune ledger, Saturn checksums)",
    "priorities": ["Promote only invariants proven by an executed check in this session",
                   "Keep every rule general: no example values, no special cases"],
    "guardrails": ["Never edit Phase 1-3 modules or any locked evidence document",
                   "Never merge to main or force-push; a human runs merges",
                   "Standard library only; no network or file access from worker code"],
    "stop_rules": ["Stop the session when a check cannot be run or its result cannot be read",
                   "Stop when the live-call budget is reached"],
    "fork_rules": ["Fork a new skill when a task's contract contradicts the mounted rules"],
}
SUGGESTED_CARD: Final[Mapping[str, Any]] = {
    **CARD, "priorities": [*CARD["priorities"], "Next: carry the canonical-bytes invariant into ledger hashing tasks"]}

TASK1: Final = (
    "Implement a Python function `sol_canonical_json(value)` that returns the canonical JSON bytes Sol hashes for "
    "every ledger row and cartridge checksum (the reference implementation is "
    "`schemas/primitives.py::canonical_json_bytes`, which you cannot read). The house convention fixes four things: "
    "the key order, the separators, how text outside ASCII is encoded in the bytes, and which Python values are "
    "refused instead of being converted. A refusal raises ValueError (or a subclass of it). Values are built from "
    "dicts, lists, strings, ints, floats, bools and None.")
TASK2: Final = (
    "Implement a Python function `ledger_event_hash(row)` for the Neptune ledger (the reference implementation is "
    "`neptune/ledger.py::compute_event_hash`, which you cannot read). It returns the lowercase SHA-256 hex digest of "
    "Sol's canonical JSON bytes of the row with any 'event_hash' key removed; the input dict must not be modified. "
    "Rows are JSON-like dicts whose payloads may hold nested dicts, lists and text in any language.")
WORKER_SUFFIX: Final = ("\n\nReply with exactly one Python code block that defines the function. Standard library "
                        "only. No file, network or subprocess access.")

# Case INPUTS only; executed identically in this process (to compute expected outputs) and in the check process.
CASES_SRC: Final = r'''
def cases_1():
    return [
        ("nested_order", {"b": 1, "a": [1, 2, {"d": None, "c": True}]}),
        ("latin_text", {"name": "caf\u00e9", "sym": "\u03a9"}),
        ("numbers", {"x": 1.5, "y": -0.25, "z": 10 ** 20, "w": 0}),
        ("empties", {"l": [], "d": {}, "s": ""}),
        ("astral_text", {"glyph": "\U0001f600", "k": "plain"}),
        ("deep_text", {"n": {"z": {"y": {"x": "\u00fcber"}}}}),
        ("refuse_nan", {"bad": float("nan")}),
        ("refuse_inf", {"bad": float("inf")}),
        ("refuse_int_key", {1: "int key"}),
        ("refuse_tuple", {"t": (1, 2)}),
    ]


def cases_2():
    return [
        ("plain_row", {"seq": 1, "event_type": "honest_null", "payload": {"b": 2, "a": 1}, "prev_hash": "GENESIS"}),
        ("drops_event_hash", {"seq": 2, "payload": {"k": "v"}, "event_hash": "ab" * 32}),
        ("unicode_payload", {"seq": 3, "payload": {"note": "na\u00efve r\u00e9sum\u00e9 \u2013 \u65e5\u672c"}}),
        ("nested_lists", {"seq": 4, "payload": {"rows": [{"z": 1, "a": [3, 2, 1]}, {"m": None}]}}),
        ("float_values", {"seq": 5, "payload": {"ratio": 0.3, "neg": -12.5}}),
        ("refuse_nan_payload", {"seq": 6, "payload": {"x": float("nan")}}),
        ("refuse_int_key", {"seq": 7, "payload": {2: "two"}}),
    ]
'''

CHECK_RUNNER: Final = r'''
import copy, importlib.util, json, sys, traceback
ns = {}
exec(compile(sys.stdin.read(), "<cases>", "exec"), ns)
sol_dir, fn_name, which = sys.argv[1], sys.argv[2], sys.argv[3]
out = {"import_error": None, "results": []}
try:
    spec = importlib.util.spec_from_file_location("solution", sol_dir + "/solution.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    fn = getattr(mod, fn_name)
except BaseException:
    out["import_error"] = traceback.format_exc(limit=4)
    print(json.dumps(out))
    sys.exit(0)
for label, value in ns[which]():
    before = repr(value)
    try:
        got = fn(copy.deepcopy(value)) if which == "cases_1" else fn(value)
        mutated = repr(value) != before
        if isinstance(got, (bytes, bytearray)):
            out["results"].append({"label": label, "kind": "bytes", "hex": bytes(got).hex(), "mutated": mutated})
        else:
            out["results"].append({"label": label, "kind": type(got).__name__, "repr": repr(got)[:300],
                                   "mutated": mutated})
    except ValueError as e:
        out["results"].append({"label": label, "kind": "raised", "valueerror": True, "exc": type(e).__name__})
    except BaseException as e:
        out["results"].append({"label": label, "kind": "raised", "valueerror": False, "exc": type(e).__name__,
                               "traceback": traceback.format_exc(limit=3)})
print(json.dumps(out))
'''

NAIVE_PROBE: Final = ("import json\n\ndef sol_canonical_json(value):\n"
                      "    return json.dumps(value, sort_keys=True, separators=(',', ':')).encode('utf-8')\n")
MOCK_GOOD_1: Final = ("import json, math\n\ndef _check(v):\n    if isinstance(v, bool) or v is None or isinstance(v, (int, str)):\n"
                      "        return\n    if isinstance(v, float):\n        if not math.isfinite(v):\n"
                      "            raise ValueError('non-finite')\n        return\n    if isinstance(v, list):\n"
                      "        for x in v:\n            _check(x)\n        return\n    if isinstance(v, dict):\n"
                      "        for k, x in v.items():\n            if not isinstance(k, str):\n"
                      "                raise ValueError('key')\n            _check(x)\n        return\n"
                      "    raise ValueError('type')\n\ndef sol_canonical_json(value):\n    _check(value)\n"
                      "    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False,\n"
                      "                      allow_nan=False).encode('utf-8')\n")
MOCK_GOOD_2: Final = (MOCK_GOOD_1 + "\nimport hashlib\n\ndef ledger_event_hash(row):\n"
                      "    body = {k: v for k, v in row.items() if k != 'event_hash'}\n"
                      "    return hashlib.sha256(sol_canonical_json(body)).hexdigest()\n")
MOCK_RULES: Final = ["Canonical JSON bytes sort every object's keys, use compact separators, write text outside "
                     "ASCII as raw UTF-8 rather than escapes, and refuse non-finite floats, non-string keys and "
                     "non-JSON types with ValueError instead of converting them."]
DISTILL_SCHEMA: Final[Mapping[str, Any]] = {
    "type": "object", "additionalProperties": False, "required": ["rules"],
    "properties": {"rules": {"type": "array", "items": {"type": "string"}}}}
DISTILL_SYSTEM: Final = ("You distil verified engineering conventions into short, general, falsifiable rules. No tools, "
                         "no files, no prior conversation. Reply with the JSON object only.")


class QuotaReached(RuntimeError):
    pass


# ============================================================================================== checks
def _ns() -> dict[str, Any]:
    ns: dict[str, Any] = {}
    exec(compile(CASES_SRC, "<cases>", "exec"), ns)
    return ns


def expected(which: str) -> list[tuple[str, dict[str, Any]]]:
    ns = _ns()
    fn = canonical_json_bytes if which == "cases_1" else compute_event_hash
    out = []
    for label, value in ns[which]():
        try:
            got = fn(value)
            out.append((label, {"kind": "bytes", "hex": got.hex()} if isinstance(got, bytes) else
                        {"kind": "str", "repr": repr(got)}))
        except ValueError:
            out.append((label, {"kind": "raised", "valueerror": True}))
    return out


def extract_code(reply: str) -> str:
    blocks = re.findall(r"```(?:python|py)?[ \t]*\n(.*?)```", reply, re.DOTALL)
    return max(blocks, key=len) if blocks else reply


def _render_outcome(r: Mapping[str, Any]) -> str:
    kind = r.get("kind")
    if kind == "bytes":
        return f"bytes 0x{r.get('hex', '')}" + (" with the argument mutated" if r.get("mutated") else "")
    if kind == "raised":
        return "a ValueError refusal" if r.get("valueerror") else f"exception {r.get('exc', '?')} (not a ValueError)"
    if kind == "missing":
        return "no result reported"
    if r.get("mutated"):
        return f"{kind} {r.get('repr', '')} with the argument mutated"
    return f"{kind} {r.get('repr', '')}"


def run_checks(code: str, which: str, fn_name: str) -> dict[str, Any]:
    """Run ``code`` in a separate ``python -I`` process on case inputs; compare with Sol's real functions here."""
    exp = expected(which)
    with tempfile.TemporaryDirectory(prefix="sol-ws-check-") as d:
        with open(os.path.join(d, "solution.py"), "w", encoding="utf-8", newline="\n") as fh:
            fh.write(code)
        runner = os.path.join(d, "runner.py")
        with open(runner, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(CHECK_RUNNER)
        try:
            cp = subprocess.run([sys.executable, "-I", "-X", "utf8", runner, d, fn_name, which], input=CASES_SRC,
                                capture_output=True, text=True, encoding="utf-8", timeout=CHECK_TIMEOUT_S, cwd=d)
            stdout, stderr, rc = cp.stdout, cp.stderr, cp.returncode
        except subprocess.TimeoutExpired:
            stdout, stderr, rc = "", f"check process timed out after {CHECK_TIMEOUT_S} s", -1
    lines: list[str] = []
    failures: list[dict[str, Any]] = []
    try:
        res = json.loads(stdout.strip().splitlines()[-1]) if stdout.strip() else None
    except (json.JSONDecodeError, IndexError):
        res = None
    if res is None or res.get("import_error"):
        detail = (res or {}).get("import_error") or stderr or f"check process exit {rc} with no report"
        lines.append(f"solution could not be loaded or run:\n{detail}")
        return {"passed": False, "checks_passed": 0, "checks_total": len(exp), "failures": [{"case": "import",
                "got": detail[-600:]}], "transcript": "\n".join(lines) + (f"\nstderr:\n{stderr}" if stderr else "")}
    got_by = {r["label"]: r for r in res["results"]}
    passed = 0
    for label, want in exp:
        got = got_by.get(label, {"kind": "missing"})
        ok = (want["kind"] == "raised" and got.get("kind") == "raised" and got.get("valueerror") is True) or \
             (want["kind"] == "bytes" and got.get("kind") == "bytes" and got.get("hex") == want["hex"]) or \
             (want["kind"] == "str" and got.get("kind") == "str" and got.get("repr") == want["repr"])
        if ok and got.get("mutated"):
            ok = False
        if ok:
            passed += 1
            continue
        # compact one-string renderings, so the Mars literal check sees case values, not schema tags ("raised", ...)
        exp_s, got_s = _render_outcome(want), _render_outcome(got)
        failures.append({"case": label, "expected": exp_s, "got": got_s})
        lines.append(f"FAIL {label}: expected {exp_s} got {got_s}")
        if got.get("traceback"):
            lines.append(got["traceback"].rstrip())
    if stderr.strip():
        lines.append("stderr:\n" + stderr.strip()[-2000:])
    return {"passed": passed == len(exp), "checks_passed": passed, "checks_total": len(exp), "failures": failures,
            "transcript": "\n".join(lines)}


# ============================================================================================== model calls
class Calls:
    def __init__(self, max_calls: int) -> None:
        self.max_calls, self.n, self.log = max_calls, 0, []

    def reserve(self, k: int, what: str) -> None:
        if self.n + k > self.max_calls:
            raise QuotaReached(f"live-call ceiling {self.max_calls} would be passed by {what} ({self.n} + {k})")

    def charge(self, role: str, model: str) -> None:
        if self.n >= self.max_calls:
            raise QuotaReached(f"live-call ceiling {self.max_calls} reached before {role}")
        self.n += 1
        self.log.append({"n": self.n, "role": role, "model": model, "utc": _utc()})


def _utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _sast(utc: str) -> str:
    t = datetime.strptime(utc, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc) + timedelta(hours=2)
    return t.strftime("%Y-%m-%d %H:%M:%S SAST (UTC+2)")


class LiveModels:
    def __init__(self, calls: Calls, scratch: str) -> None:
        from mercury.claude_adapter import ClaudeCliAdapter
        from mercury.ollama_adapter import OllamaAdapter
        self.calls = calls
        self.worker = ClaudeCliAdapter(model=WORKER_MODEL, effort="low", timeout_s=180, scratch_parent=scratch)
        self.distiller = ClaudeCliAdapter(model=DISTILL_MODEL, effort="low", timeout_s=180, json_schema=DISTILL_SCHEMA,
                                          system_prompt=DISTILL_SYSTEM, scratch_parent=scratch)
        self.qwen = OllamaAdapter(QWEN_MODEL, timeout_s=300)

    def work(self, prompt: str) -> tuple[str, dict[str, Any]]:
        self.calls.charge("worker", WORKER_MODEL)
        r = self.worker.ask(prompt)
        return r.text, {"models": list(r.models), "input_tokens": r.input_tokens, "output_tokens": r.output_tokens}

    def work_qwen(self, prompt: str) -> tuple[str, dict[str, Any]]:
        self.calls.charge("worker_qwen_portability", QWEN_MODEL)
        r = self.qwen.ask(prompt)
        return r.text, {"model": r.model, "prompt_tokens": r.prompt_tokens, "output_tokens": r.output_tokens}

    def distill(self, task: str, code: str) -> list[str]:
        self.calls.charge("distiller", DISTILL_MODEL)
        r = self.distiller.ask(_distill_prompt(task, code), json_schema=DISTILL_SCHEMA)
        for _ in range(int(r.meta.get("structured_retries", 0) or 0)):   # an adapter retry is one more CLI call
            self.calls.n += 1
            self.calls.log.append({"n": self.calls.n, "role": "distiller_structured_retry", "model": DISTILL_MODEL,
                                   "utc": _utc()})
        rules = (r.structured or {}).get("rules", [])
        return [str(x) for x in rules][:3]


class MockModels:
    def __init__(self, calls: Calls) -> None:
        self.calls, self.n = calls, 0

    def work(self, prompt: str) -> tuple[str, dict[str, Any]]:
        self.calls.charge("worker", "mock")
        self.n += 1
        if "ledger_event_hash" in prompt:
            return f"```python\n{MOCK_GOOD_2}```", {"models": ["mock"]}
        return (f"```python\n{NAIVE_PROBE if self.n == 1 else MOCK_GOOD_1}```", {"models": ["mock"]})

    def work_qwen(self, prompt: str) -> tuple[str, dict[str, Any]]:
        self.calls.charge("worker_qwen_portability", "mock")
        return f"```python\n{MOCK_GOOD_2}```", {"model": "mock"}

    def distill(self, task: str, code: str) -> list[str]:
        self.calls.charge("distiller", "mock")
        return list(MOCK_RULES)


def _distill_prompt(task: str, code: str) -> str:
    return ("A coding task and a solution that passed every executed check are below. State 1 to 3 general, "
            "falsifiable house conventions that the solution follows and that a future worker on related Sol "
            "hashing / serialisation tasks must follow. Each rule is one sentence of at most 300 characters. Do NOT "
            "quote example values, test inputs or outputs, or code; do not mention the function name. Avoid the words "
            "'input', 'output' and 'diagnostic'.\n\nTASK:\n" + task + "\n\nPASSING SOLUTION:\n" + code +
            '\n\nReturn {"rules": [rule, ...]}.')


# ============================================================================================== CLI driving
def cli(args: Sequence[str], *, repo: str) -> dict[str, Any]:
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
    cp = subprocess.run([sys.executable, "-X", "utf8", "-Werror::ResourceWarning", "-m", "sol.workshop", *args],
                        cwd=repo, capture_output=True, text=True, encoding="utf-8", env=env, timeout=900)
    out: dict[str, Any] = {"argv": ["python", "-m", "sol.workshop", *args], "exit": cp.returncode,
                           "stderr": cp.stderr.strip()[-800:]}
    try:
        out["json"] = json.loads(cp.stdout) if cp.stdout.strip() else None
    except json.JSONDecodeError:
        out["json"] = None
        out["stdout"] = cp.stdout[-800:]
    return out


def _need(res: Mapping[str, Any], what: str) -> dict[str, Any]:
    if res["exit"] != 0 or res.get("json") is None:
        raise RuntimeError(f"{what} failed (exit {res['exit']}): {res.get('stderr')}")
    return res["json"]


def longest_common_substring(a: str, b: str) -> int:
    """Length of the longest common substring (binary search over the length with substring sets)."""
    if not a or not b:
        return 0
    lo, hi = 0, min(len(a), len(b))
    while lo < hi:
        mid = (lo + hi + 1) // 2
        subs = {a[i:i + mid] for i in range(len(a) - mid + 1)}
        if any(b[j:j + mid] in subs for j in range(len(b) - mid + 1)):
            lo = mid
        else:
            hi = mid - 1
    return lo


def _rt(path: str) -> str:
    with open(path, encoding="utf-8") as fh:
        return fh.read()


def _git(repo: str, *args: str) -> str:
    cp = subprocess.run(["git", "-c", "safe.directory=*", *args], cwd=repo, capture_output=True, text=True,
                        timeout=60, check=False)
    return cp.stdout.strip()


def _attempt_loop(models: Any, prompt: str, which: str, fn: str, max_attempts: int, session: str
                  ) -> tuple[list[dict[str, Any]], list[str]]:
    attempts: list[dict[str, Any]] = []
    codes: list[str] = []
    feedback = ""
    for n in range(1, max_attempts + 1):
        reply, meta = models.work(prompt + WORKER_SUFFIX + feedback)
        code = extract_code(reply)
        codes.append(code)
        chk = run_checks(code, which, fn)
        attempts.append({"n": n, "passed": chk["passed"], "checks_passed": chk["checks_passed"],
                         "checks_total": chk["checks_total"], "failures": chk["failures"],
                         "transcript": "" if chk["passed"] else chk["transcript"], "worker": meta,
                         "session": session})
        if chk["passed"]:
            break
        feedback = ("\n\nYour previous attempt in THIS session failed these executed checks:\n" + chk["transcript"]
                    + "\nFix the function and reply with the full code block again.")
    return attempts, codes


# ============================================================================================== the proof
def run(out: str, *, live: bool, repo: str, max_calls: int, allow_dirty: bool) -> dict[str, Any]:
    started = _utc()
    commit, dirty = _git(repo, "rev-parse", "HEAD"), bool(_git(repo, "status", "--porcelain"))
    if live and dirty and not allow_dirty:
        raise SystemExit("refusing --live on a dirty tree (commit first, or pass --allow-dirty)")
    wsdir = os.path.join(out, "workspace")
    if os.path.exists(wsdir):
        raise SystemExit(f"{wsdir} exists: use a fresh --out directory")
    os.makedirs(out, exist_ok=True)
    calls = Calls(max_calls)
    prov: dict[str, Any] = {"commit_sha": commit, "git_dirty": dirty, "mode": "live" if live else "mock",
                            "argv": " ".join(["python", "-X", "utf8", "benchmarks/workshop_dogfood_proof.py",
                                              *sys.argv[1:]]),
                            "python_version": sys.version.split()[0], "started_utc": started, "out_dir": out}
    if live:
        from mercury.claude_adapter import resolve_claude_cli
        from mercury.ollama_adapter import OllamaAdapter
        cli_path = resolve_claude_cli()
        st = json.loads(subprocess.run([cli_path, "auth", "status"], capture_output=True, text=True,
                                       timeout=60).stdout)
        ver = subprocess.run([cli_path, "--version"], capture_output=True, text=True, timeout=60).stdout.strip()
        if st.get("loggedIn") is not True:
            raise SystemExit("claude auth status: loggedIn is not true; sign in first")
        probe = OllamaAdapter(QWEN_MODEL).probe()
        if probe is None:
            raise SystemExit(f"Ollama model {QWEN_MODEL} is not available")
        prov.update(claude_version=ver, claude_logged_in=True, claude_auth_method=st.get("authMethod"),
                    worker_model=WORKER_MODEL, distiller_model=DISTILL_MODEL, voice_b="opus (hardened, effort medium)",
                    voice_c=f"{QWEN_MODEL} (blind advisory)", ollama_digest=probe.get("digest"))
        scratch = os.path.join(out, "scratch")
        models: Any = LiveModels(calls, scratch)
        voices = ["--voice-b", "opus", "--voice-c", "qwen"]
    else:
        prov.update(claude_version="mock (no CLI call)", worker_model="mock", distiller_model="mock",
                    voice_b="none (mock)", voice_c="none (mock)", ollama_digest=None)
        models = MockModels(calls)
        voices = ["--voice-b", "none", "--voice-c", "none"]
    res: dict[str, Any] = {"provenance": prov, "status": "running"}
    try:
        res.update(_cycles(out, wsdir, repo, models, voices, live))
        res["status"] = "complete"
    except QuotaReached as e:
        res["status"] = f"stopped: {e}"
    res["calls"] = {"total": calls.n, "ceiling": max_calls, "by_role": _count(calls.log), "log": calls.log}
    prov["finished_utc"] = _utc()
    prov["finished_sast"] = _sast(prov["finished_utc"])
    with open(os.path.join(out, "results.json"), "w", encoding="utf-8", newline="\n") as fh:
        json.dump(res, fh, indent=1, sort_keys=True, ensure_ascii=False)
        fh.write("\n")
    return res


def _count(log: Sequence[Mapping[str, Any]]) -> dict[str, int]:
    out: dict[str, int] = {}
    for e in log:
        out[e["role"]] = out.get(e["role"], 0) + 1
    return out


def _cycles(out: str, wsdir: str, repo: str, models: Any, voices: list[str], live: bool) -> dict[str, Any]:
    card_file = os.path.join(out, "card.json")
    with open(card_file, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(CARD, fh, indent=1)
    init = _need(cli(["orientation", "init", "--workspace", wsdir, "--card-file", card_file, "--human-confirm",
                      "--approver", "harness on the owner's standing instruction"], repo=repo), "orientation init")
    card0 = init["core_checksum"]
    refused_init = cli(["orientation", "init", "--workspace", wsdir, "--card-file", card_file], repo=repo)

    # ------------------------------------------------------------------ cycle 1
    c1_dir = os.path.join(out, "cycle1")
    b1 = _need(cli(["boot", "--workspace", wsdir, "--task", TASK1, "--repo", repo, "--target", "claude",
                    "--session-id", "cycle1", "--out-dir", c1_dir], repo=repo), "cycle 1 boot")
    prompt1 = _rt(b1["prompt_path"])
    attempts, codes = _attempt_loop(models, prompt1, "cases_1", "sol_canonical_json", C1_MAX_ATTEMPTS, "cycle1")
    probe_used = False
    extra_transcripts: list[str] = []
    if not any(not a["passed"] for a in attempts):
        probe = run_checks(NAIVE_PROBE, "cases_1", "sol_canonical_json")
        extra_transcripts.append("[harness probe of a naive solution, not a worker attempt]\n" + probe["transcript"])
        probe_used = True
    passing = next((a for a in attempts if a["passed"]), None)
    candidates = []
    if passing is not None:
        rules = models.distill(TASK1, codes[passing["n"] - 1])
        candidates.append({"rules": rules, "evidence_attempt": passing["n"]})
    log1 = {"schema": W.SESSION_SCHEMA, "boot_packet_sha256": b1["packet_sha256"],
            "attempts": [{k: a[k] for k in ("n", "passed", "checks_passed", "checks_total", "failures", "transcript")}
                         for a in attempts],
            "failure_transcripts": extra_transcripts, "candidate_invariants": candidates,
            "friction": {"friction_warning": 0, "warnings": 0, "retries": 0},
            "orientation_suggestion": {"card": SUGGESTED_CARD, "reason": "cycle 1 promoted a canonical-bytes "
                                       "invariant; suggest ledger hashing as the next priority"},
            "worker": {"attempts": [a["worker"] for a in attempts]}}
    if live:
        # Voice B + Voice C per candidate, plus one possible Voice B structured-output retry (not visible here)
        models.calls.reserve(3 * len(candidates), "the cycle-1 debrief Chorus (Voice B + retry + Voice C)")
    log1_path = os.path.join(c1_dir, "session_log.json")
    with open(log1_path, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(log1, fh, indent=1, ensure_ascii=False)
    d1 = _need(cli(["debrief", "--workspace", wsdir, "--session-log", log1_path, "--out-dir", c1_dir, *voices],
                   repo=repo), "cycle 1 debrief")
    rec1 = json.loads(_rt(os.path.join(c1_dir, "debrief.json")))
    raw1 = [a["transcript"] for a in log1["attempts"] if not a["passed"] and a["transcript"]] + extra_transcripts
    for c in rec1["candidates"]:
        for v in ("voice_b", "voice_c"):
            ch = (c.get("chorus") or {}).get(v)
            if isinstance(ch, dict) and ch.get("executed"):
                models.calls.charge(f"chorus_{v}", "opus" if v == "voice_b" else QWEN_MODEL)
    pid = (d1.get("pending_proposal") or {}).get("proposal_id")
    gate = {"proposal_id": pid}
    if pid:
        g1 = cli(["boot", "--workspace", wsdir, "--task", TASK2, "--repo", repo, "--proposal-id", pid,
                  "--out-dir", os.path.join(out, "gate_probe")], repo=repo)
        g2 = cli(["orientation", "approve", "--workspace", wsdir, "--proposal-id", pid], repo=repo)
        show = _need(cli(["orientation", "show", "--workspace", wsdir], repo=repo), "orientation show")
        gate.update(boot_with_pending_exit=g1["exit"], boot_with_pending_stderr=g1["stderr"].splitlines()[0]
                    if g1["stderr"] else "", approve_without_confirm_exit=g2["exit"],
                    approve_without_confirm_stderr=g2["stderr"].splitlines()[0] if g2["stderr"] else "",
                    card_after=show["orientation"]["core_checksum"],
                    proposal_status=next((p["status"] for p in show["proposals"] if p["proposal_id"] == pid), None))
    gate["card_before"] = card0
    gate["card_unchanged"] = gate.get("card_after") == card0

    # ------------------------------------------------------------------ cycle 2 (clean re-veil)
    c2_dir = os.path.join(out, "cycle2")
    b2 = _need(cli(["boot", "--workspace", wsdir, "--task", TASK2, "--repo", repo, "--target", "claude",
                    "--session-id", "cycle2", "--out-dir", c2_dir], repo=repo), "cycle 2 boot")
    packet2 = json.loads(_rt(b2["packet_path"]))
    prompt2 = _rt(b2["prompt_path"])
    packet2_text = _rt(b2["packet_path"])
    promoted_rules = [r for p in rec1["promoted"] for r in p["rules"]]
    mounted = (packet2.get("mounted_skill") or {}).get("rules", [])
    meta_written = {m["meta"]: m["core_checksum"] for m in rec1["meta_cartridges"]}
    meta_booted = {m["cartridge_id"]: m["core_checksum"] for m in packet2["route"]["selected_metas"]}
    both = prompt2 + "\n" + packet2_text
    norm_both = " ".join(both.split())
    leak = {"transcripts": len(raw1), "transcript_bytes": sum(len(t.encode("utf-8")) for t in raw1),
            "shared_48char_windows": sum(W.shared_windows(both, t) for t in raw1),
            "transcript_lines_ge16_in_packet": sum(1 for t in raw1 for ln in t.splitlines()
                                                   if len(ln.strip()) >= 16 and " ".join(ln.split()) in norm_both),
            "longest_common_substring_chars": max((longest_common_substring(" ".join(t.split()), norm_both)
                                                   for t in raw1), default=0),
            "traceback_marker_in_packet": "Traceback" in both, "fail_marker_in_packet": "FAIL " in both}
    attempts2, codes2 = _attempt_loop(models, prompt2, "cases_2", "ledger_event_hash", C2_MAX_ATTEMPTS, "cycle2")
    log2 = {"schema": W.SESSION_SCHEMA, "boot_packet_sha256": b2["packet_sha256"],
            "attempts": [{k: a[k] for k in ("n", "passed", "checks_passed", "checks_total", "failures", "transcript")}
                         for a in attempts2],
            "candidate_invariants": [], "friction": {"friction_warning": 0, "warnings": 0, "retries": 0},
            "worker": {"attempts": [a["worker"] for a in attempts2]}}
    log2_path = os.path.join(c2_dir, "session_log.json")
    with open(log2_path, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(log2, fh, indent=1, ensure_ascii=False)
    d2 = _need(cli(["debrief", "--workspace", wsdir, "--session-log", log2_path, "--out-dir", c2_dir, *voices],
                   repo=repo), "cycle 2 debrief")

    # portability: the same task booted for a local 8192-token window, answered once by qwen3.5:9b
    q_dir = os.path.join(out, "cycle2_qwen")
    bq = _need(cli(["boot", "--workspace", wsdir, "--task", TASK2, "--repo", repo, "--target", "qwen",
                    "--session-id", "cycle2-qwen", "--out-dir", q_dir], repo=repo), "qwen boot")
    promptq = _rt(bq["prompt_path"])
    replyq, metaq = models.work_qwen(promptq + WORKER_SUFFIX)
    chq = run_checks(extract_code(replyq), "cases_2", "ledger_event_hash")
    status = _need(cli(["status", "--workspace", wsdir], repo=repo), "status")
    return {
        "orientation": {"init_core_checksum": card0, "init_without_confirm_exit": refused_init["exit"]},
        "cycle1": {"boot": b1, "attempts": [{k: a[k] for k in ("n", "passed", "checks_passed", "checks_total")}
                                            for a in attempts],
                   "worker_meta": [a["worker"] for a in attempts], "probe_transcript_used": probe_used,
                   "candidates": candidates, "debrief": d1, "debrief_record": rec1, "gate": gate,
                   "raw_transcript_sha256": [sha256_hex(t.encode("utf-8")) for t in raw1]},
        "cycle2": {"boot": b2, "mounted_rules": mounted, "promoted_rules_cycle1": promoted_rules,
                   "all_cycle1_rules_mounted": bool(promoted_rules) and all(r in mounted for r in promoted_rules),
                   "meta_written_by_debrief1": meta_written, "meta_selected_at_boot2": meta_booted,
                   "meta_checksum_match": bool(meta_booted) and all(meta_written.get(k) == v
                                                                     for k, v in meta_booted.items()),
                   "leak_audit": leak,
                   "attempts": [{k: a[k] for k in ("n", "passed", "checks_passed", "checks_total")} for a in attempts2],
                   "worker_meta": [a["worker"] for a in attempts2], "debrief": d2},
        "qwen_portability": {"boot": bq, "reply_meta": metaq,
                             "check": {k: chq[k] for k in ("passed", "checks_passed", "checks_total")}},
        "final_status": status,
    }


# ============================================================================================== evidence doc
def _f(v: Any) -> str:
    return str(v)                                # raw recorded value (ratios are already rounded to 4 dp by boot)


def render_doc(res: Mapping[str, Any]) -> str:
    p = res["provenance"]
    L = ["# Sol Phase 7 — Living Workshop: live 2-cycle dogfooding proof", "",
         "> Generated programmatically by `benchmarks/workshop_dogfood_proof.py` from "
         f"`{os.path.join(p['out_dir'], 'results.json')}`. No number is typed by hand.", "",
         "## Provenance", "", "| Item | Value |", "| :--- | :--- |"]
    for k in ("commit_sha", "git_dirty", "mode", "argv", "python_version", "claude_version", "claude_logged_in",
              "claude_auth_method", "worker_model", "distiller_model", "voice_b", "voice_c", "ollama_digest",
              "out_dir", "started_utc", "finished_utc", "finished_sast"):
        if k in p:
            L.append(f"| `{k}` | `{p[k]}` |")
    L += [f"| status | {res['status']} |", ""]
    L += ["## Claim strength (Check 15)", "", "| Part | Claim strength | What it does NOT show |", "| :--- | :--- | :--- |",
          "| Workshop mechanics (gate, cold archive, re-veil, Ma, Present-State Lock) | **Deterministic checks on one "
          "live run** (each property is asserted by code over the run's own files) | That the properties hold for "
          "other tasks, longer horizons or adversarial session logs beyond the unit tests |",
          "| Cycle-2 benefit of the cycle-1 rule | **Single live draw (n = 1), not a controlled comparison** | Any "
          "causal or statistical claim: no cycle-2 run without the rule was made |",
          "| Human approval | **Mechanism only**: `--human-confirm` was passed by the harness on the owner's standing "
          "instruction | A human judgement of the card's content |", ""]
    if res["status"] != "complete":
        L += [f"**The run did not complete: {res['status']}.**", ""]
        return "\n".join(L) + "\n"
    c1, c2, q, g = res["cycle1"], res["cycle2"], res["qwen_portability"], res["cycle1"]["gate"]
    rec1 = c1["debrief_record"]
    calls = res["calls"]
    promoted = [r for p_ in rec1["promoted"] for r in p_["rules"]]
    voices = [c.get("chorus", {}) for c in rec1["candidates"]]
    vb = next((v["voice_b"] for v in voices if isinstance(v.get("voice_b"), dict)), None)
    vc = next((v["voice_c"] for v in voices if isinstance(v.get("voice_c"), dict)), None)
    L += ["## Headline metrics (machine-read by `docs/paper/reproduce_tables.py`)", "", "| key | value |",
          "| :--- | ---: |"]
    m = {
        "live_calls_total": calls["total"], "live_calls_ceiling": calls["ceiling"],
        "c1_attempts": len(c1["attempts"]),
        "c1_prompt_tokens": c1["boot"]["budget"]["prompt_tokens"],
        "c1_free_headroom_ratio": c1["boot"]["budget"]["free_headroom_ratio"],
        "c1_first_attempt_checks": f"{c1['attempts'][0]['checks_passed']}/{c1['attempts'][0]['checks_total']}",
        "c1_final_passed": c1["attempts"][-1]["passed"],
        "c1_cold_archived_transcripts": len(rec1["cold_archive"]),
        "c1_probe_transcript_used": c1["probe_transcript_used"],
        "c1_promoted_rules": len(promoted),
        "c1_voice_b_approve": None if vb is None else vb.get("approve"),
        "c1_voice_c_status": None if vc is None else (vc.get("detail") or {}).get("advisory_status"),
        "c1_meta_action": ",".join(f"{x['meta']}:{x['action']}" for x in rec1["meta_cartridges"]) or "none",
        "c1_proposal_status": g.get("proposal_status"),
        "gate_boot_with_pending_exit": g.get("boot_with_pending_exit"),
        "gate_approve_without_confirm_exit": g.get("approve_without_confirm_exit"),
        "gate_card_unchanged": g.get("card_unchanged"),
        "init_without_confirm_exit": res["orientation"]["init_without_confirm_exit"],
        "c2_route_method": c2["boot"]["route"], "c2_mounted_rules": len(c2["mounted_rules"]),
        "c2_all_cycle1_rules_mounted": c2["all_cycle1_rules_mounted"],
        "c2_meta_checksum_match": c2["meta_checksum_match"],
        "c2_prompt_tokens": c2["boot"]["budget"]["prompt_tokens"],
        "c2_window_tokens": c2["boot"]["budget"]["window_tokens"],
        "c2_max_output_tokens": c2["boot"]["budget"]["max_output_tokens"],
        "c2_free_headroom_ratio": c2["boot"]["budget"]["free_headroom_ratio"],
        "c2_shared_48char_windows": c2["leak_audit"]["shared_48char_windows"],
        "c2_transcript_lines_in_packet": c2["leak_audit"]["transcript_lines_ge16_in_packet"],
        "c2_longest_common_substring_chars": c2["leak_audit"]["longest_common_substring_chars"],
        "c1_transcript_bytes": c2["leak_audit"]["transcript_bytes"],
        "c2_first_attempt_checks": f"{c2['attempts'][0]['checks_passed']}/{c2['attempts'][0]['checks_total']}",
        "c2_attempts": len(c2["attempts"]),
        "qwen_prompt_tokens": q["boot"]["budget"]["prompt_tokens"],
        "qwen_window_tokens": q["boot"]["budget"]["window_tokens"],
        "qwen_max_output_tokens": q["boot"]["budget"]["max_output_tokens"],
        "qwen_free_headroom_ratio": q["boot"]["budget"]["free_headroom_ratio"],
        "qwen_check": f"{q['check']['checks_passed']}/{q['check']['checks_total']}",
        "final_mana_tier": res["final_status"]["mana"]["tier"],
        "final_mana_state": res["final_status"]["mana"]["state"],
        "final_status_healthy": res["final_status"]["healthy"],
    }
    L += [f"| `{k}` | {_f(v)} |" for k, v in m.items()]
    L += ["", "## Cycle 1 — boot, work, debrief", "",
          f"- Boot `{c1['boot']['packet_sha256'][:16]}…`: route `{c1['boot']['route']}` (fresh workspace, no skill "
          f"memory yet), {c1['boot']['budget']['prompt_tokens']} prompt tokens of a "
          f"{c1['boot']['budget']['window_tokens']}-token window, free headroom "
          f"{c1['boot']['budget']['free_headroom_ratio']}; cold-separation audit {c1['boot']['cold_archive_separation']}.",
          "- Attempts (executed checks, separate `python -I` process): " + "; ".join(
              f"#{a['n']} {'PASS' if a['passed'] else 'FAIL'} {a['checks_passed']}/{a['checks_total']}"
              for a in c1["attempts"]) + ".",
          f"- Cold archive: {len(rec1['cold_archive'])} transcript(s) -> " + ", ".join(
              f"`{c['sha256'][:16]}…` ({c['bytes']} bytes, {c['source']})" for c in rec1["cold_archive"]) + "."]
    if c1["probe_transcript_used"]:
        L.append("- No worker attempt failed, so the archived transcript is the harness's naive-solution probe "
                 "(labelled as such inside the blob), not a worker failure.")
    for c in rec1["candidates"]:
        L.append(f"- Candidate group {c['group']}: **{c['outcome']}**")
        for r in c.get("rules", []):
            L.append(f"  - {r}")
        ch = c.get("chorus") or {}
        for v in ("voice_b", "voice_c"):
            x = ch.get(v)
            if isinstance(x, dict):
                L.append(f"  - {v}: executed {x.get('executed')}, approve {x.get('approve')}, risk `{x.get('risk')}`; "
                         f"rationale: {str(x.get('rationale'))[:400]}")
            elif x is not None:
                L.append(f"  - {v}: {x}")
    L += [f"- Meta-Cartridges: " + ", ".join(f"`{x['meta']}` {x['action']} (core `{x['core_checksum'][:16]}…`)"
                                              for x in rec1["meta_cartridges"]),
          f"- Mana: {rec1['mana_before']['name']} ({rec1['mana_before']['state']}) -> "
          f"{rec1['mana_after']['name']} ({rec1['mana_after']['state']}).",
          "", "**Anti-Meta-Ego gate (measured on the CLI):**", "",
          f"- Debrief staged proposal `{g.get('proposal_id')}` with status `{g.get('proposal_status')}`.",
          f"- `boot --proposal-id <pending>` exit {g.get('boot_with_pending_exit')}: "
          f"`{g.get('boot_with_pending_stderr', '')[:200]}`",
          f"- `orientation approve` without `--human-confirm` exit {g.get('approve_without_confirm_exit')}: "
          f"`{g.get('approve_without_confirm_stderr', '')[:200]}`",
          f"- `orientation init` a second time without `--human-confirm` exit "
          f"{res['orientation']['init_without_confirm_exit']}.",
          f"- Live card before `{g['card_before'][:16]}…`, after `{str(g.get('card_after'))[:16]}…`: unchanged = "
          f"{g['card_unchanged']}.", "",
          "## Cycle 2 — clean re-veil", "",
          f"- Boot `{c2['boot']['packet_sha256'][:16]}…`: route `{c2['boot']['route']}` -> "
          f"`{c2['boot']['predicted_cartridge']}`, {len(c2['mounted_rules'])} mounted rule(s); all cycle-1 rules "
          f"mounted: {c2['all_cycle1_rules_mounted']}.",
          f"- Meta-Cartridge checksum written by debrief 1 {c2['meta_written_by_debrief1']} vs selected at boot 2 "
          f"{c2['meta_selected_at_boot2']}: match = {c2['meta_checksum_match']} (boot re-verified it under the "
          "Present-State Lock).",
          f"- Ma: {c2['boot']['budget']['prompt_tokens']} prompt tokens + {c2['boot']['budget']['max_output_tokens']} "
          f"reserved of {c2['boot']['budget']['window_tokens']}; free headroom "
          f"{c2['boot']['budget']['free_headroom_ratio']} (>= 0.30 required).",
          f"- Leak audit of the cycle-2 packet (prompt + JSON) against the {c2['leak_audit']['transcripts']} cycle-1 "
          f"raw transcript(s) ({c2['leak_audit']['transcript_bytes']} bytes): shared 48-char windows "
          f"{c2['leak_audit']['shared_48char_windows']}; transcript lines of >= 16 chars found "
          f"{c2['leak_audit']['transcript_lines_ge16_in_packet']}; longest common substring "
          f"{c2['leak_audit']['longest_common_substring_chars']} chars (ordinary shared words, below the 48-char "
          f"window); `Traceback` in packet {c2['leak_audit']['traceback_marker_in_packet']}; `FAIL ` in packet "
          f"{c2['leak_audit']['fail_marker_in_packet']}.",
          *(["- **What this audit can and cannot show.** In this run the archived transcript was the harness probe; "
             "it reached no distiller, no reviewer and no candidate rule (the distiller saw only the task and the "
             "passing code). The zero-overlap result therefore shows that boot does not copy cold-archive content "
             "into a packet; it does not test isolation of a transcript that did reach the distiller or a candidate "
             "rule, which is covered by the unit tests only."] if c1["probe_transcript_used"] else []),
          "- Attempts: " + "; ".join(f"#{a['n']} {'PASS' if a['passed'] else 'FAIL'} "
                                     f"{a['checks_passed']}/{a['checks_total']}" for a in c2["attempts"]) + ".",
          "", "## Portability check (same task, `--target qwen`, local `qwen3.5:9b`)", "",
          f"- Packet {q['boot']['budget']['prompt_tokens']} prompt tokens of an "
          f"{q['boot']['budget']['window_tokens']}-token window, free headroom "
          f"{q['boot']['budget']['free_headroom_ratio']}; one answer, checks {q['check']['checks_passed']}/"
          f"{q['check']['checks_total']} (passed {q['check']['passed']}). One draw; not a model comparison.",
          "", "## Calls", "",
          f"- Counted live calls: {calls['total']} of the {calls['ceiling']} ceiling; by role {calls['by_role']} "
          "(Voice B adapter retries inside the CLI debrief are not visible to this counter; see below).", "",
          "## Final `status`", "", "```json", json.dumps(res["final_status"], indent=1, sort_keys=True), "```", "",
          "## Not checked / stated limitations", "",
          "- One live run of two cycles: no variance, no significance, no control run without the cycle-1 rule.",
          "- The cue lexicon (`sol.workshop.WORKSHOP_CUE_LEXICON`) is hand-written by the same author as the tasks.",
          "- The 48-character window check cannot see a leaked fragment shorter than 48 characters. Boot packets are "
          "also marker-checked and promoted rules pass the Mars literal check, which covers short literals there; "
          "debrief outputs get the window check only. The longest common substring is reported above.",
          "- Debrief trusts the session log's record of which attempt passed; here that record was produced by "
          "executing the checks in a separate process, but the CLI does not re-run them.",
          "- Token counts are `ceil(bytes / 3)` estimates, not a tokenizer.",
          "- Voice B / Voice C calls made inside the CLI debrief are counted from the debrief record (one per executed "
          "voice); an adapter-level Voice B structured-output retry there would not be visible to the harness "
          "counter, so three calls per candidate were reserved under the ceiling before the debrief ran.",
          *([f"- The brief's cycle 1 asks the debrief to refresh the parent Meta-Cartridge; this run "
             f"{'built' if all(x['action'] == 'built' for x in rec1['meta_cartridges']) else 'refreshed'} it "
             f"({', '.join(x['meta'] + ':' + x['action'] for x in rec1['meta_cartridges'])}) because the fresh "
             "workspace had no parent yet; the refresh path is covered by the unit tests only."]
            if any(x["action"] == "built" for x in rec1["meta_cartridges"]) else []),
          "- `--human-confirm` is an unauthenticated flag: it keeps every automated path (debrief, propose) from "
          "changing the card, not an actor with shell access to the workspace.",
          "- No multi-week or multi-user longitudinal use was run.", ""]
    return "\n".join(L) + "\n"


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--live", action="store_true")
    mode.add_argument("--mock", action="store_true")
    mode.add_argument("--evidence-only", action="store_true")
    ap.add_argument("--out", required=True)
    ap.add_argument("--repo", default=ROOT)
    ap.add_argument("--max-calls", type=int, default=DEFAULT_MAX_CALLS)
    ap.add_argument("--allow-dirty", action="store_true")
    ap.add_argument("--doc")
    a = ap.parse_args(argv)
    if a.evidence_only:
        with open(os.path.join(a.out, "results.json"), encoding="utf-8") as fh:
            res = json.load(fh)
    else:
        t0 = time.monotonic()
        res = run(os.path.abspath(a.out), live=a.live, repo=os.path.abspath(a.repo), max_calls=a.max_calls,
                  allow_dirty=a.allow_dirty)
        res["provenance"]["wall_s"] = round(time.monotonic() - t0, 1)
        with open(os.path.join(a.out, "results.json"), "w", encoding="utf-8", newline="\n") as fh:
            json.dump(res, fh, indent=1, sort_keys=True, ensure_ascii=False)
            fh.write("\n")
    if a.doc:
        text = render_doc(res)
        with open(a.doc, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
    print(json.dumps({"status": res["status"], "calls": res.get("calls", {}).get("total")}))
    return 0 if res["status"] == "complete" else 1


if __name__ == "__main__":
    raise SystemExit(main())
