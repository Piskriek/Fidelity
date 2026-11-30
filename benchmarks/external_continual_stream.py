"""Sol Phase 5: external-domain executable continual-learning benchmark with a live multi-model Chorus.

why= learn conventions that are executed, not graded by eye.

**Stream (per seed): 3 blocks x 4 sequential tasks = 12 tasks** (``benchmarks.external_sql_api`` holds the domains).

1. ``sql_ledger_conv_a`` (BIRD-style SQL, Convention A): one read-only SQLite ``SELECT`` per task, executed against
   real multi-table ``sqlite3`` databases. A = settled-only revenue, fiscal quarters from April 1, zero-filled regions,
   truncated cents, ascending tie-break. Tasks progress from a single aggregate (``quarterly_totals``) through
   ``region_totals`` and ``account_quarter`` (adjustment joins) to ``region_top_account`` (window function).
2. ``sql_ledger_conv_b`` (look-alike drift trap): the SAME tables, columns, task statements and shared prose, but
   Convention B = settled + pending, calendar quarters, regions without revenue dropped, half-even cents,
   descending tie-break. Only one seeded cue sentence differs per task, and one of the four phrasings per block is
   invisible to the cue lexicon.
3. ``api_workflow_ops`` (BFCL-style stateful tool calling): a JSON plan per scenario, executed by a deterministic
   stateful API simulator; hidden invariants = token use allowance + refresh, pagination until ``next_cursor`` is
   null, idempotency-key reuse on 429 / 503 retries, atomic rollback on a permanent 409 batch member.

Every task has strictly disjoint ``diagnostic_cases`` (drive learning: first attempts, distiller / global /
Referee feedback, sentinels, Mana) and ``heldout_cases`` (other id and name pools, larger magnitudes, boundary
inputs). Held-out cases are executed only in evaluation phases (and, for the opt-in Phase 6 condition only, in one
held-out verification draw per clean promotion, a pass/fail bit for Mana); only their pass counts are recorded. Every
convention dimension of a task changes the expected output of at least one case in EACH suite (probe-complete).

**No oracle tags.** No prompt names a block, family or convention set; task ids are opaque hashes; Sol mounts only
gated rules (``mount_scars=False``).

**Zero cross-stage caching.** Phase 4B keyed its call cache by prompt hash, so a retention re-evaluation with
unchanged memory replayed an earlier reply. Here a checkpoint record is keyed by the logical slot
``(seed, condition, stage, task_id, role, ordinal)`` and is used ONLY to resume a crashed run at the same slot (its
prompt hash must match, else the run refuses). Every entry of the retention matrix ``R[i][j]`` is a fresh live draw
(``cache_hit = False`` on every record; resume replays are counted separately). ``R[0]`` (empty memory, before any
learning) is ONE shared fresh draw per task (the same stage and the same prompt for every condition).

**Conditions** (same blind worker model and prompt template, zero oracle labels): ``frozen_seed``,
``global_prompt_evolver``, ``similarity_memory_bank``, ``sol_phase5_chorus`` (consolidating ``BlindContractRouter`` +
Saturn Skill Cartridges + Mars anti-leakage + intra-cartridge sentinels + 3-voice Chorus [Mars + Claude Opus Voice B +
local ``qwen3.5:9b`` Voice C] + Earned Mana).

**Phase 5B ablation (opt-in, never in the default ``CONDITIONS``):** ``sol_phase5_mars_opus`` is the identical Sol
pipeline (same tasks, verifiers, prompts, consolidating router, Mars anti-leakage check, sentinels, Opus Voice B, Mana,
fresh uncached draws) with ONE change: ``require_voice_c=False`` and no Voice C call (2-voice Chorus: Mars + Voice B).
At most one Sol variant runs per seed harness (they would otherwise share one Skill workspace).

**Phase 6 calibration (opt-in, never in the default ``CONDITIONS``):** ``sol_phase6_calibrated`` is the same Sol pipeline
(consolidating router, Mars anti-leakage, sentinels, Opus Voice B, fresh uncached draws) with the Phase 6 knobs:
Voice C in ``blind_advisory`` mode (sees only the task statement, the cartridge's rules and the candidate; advises,
never vetoes; every advisory prompt is audited for diagnostic literals), the Friction Velocity Brake
(``friction_brake_mode``: adapter clamps / distiller structured retries reported per step) and reachable Mana
(``count_verified_generalizations``: a promoted heal is re-run once on the task's held-out cases, a training-time
pass/fail bit used only by Mana; it never enters any prompt).

**Metrics** (``compute_metrics`` on held-out task pass rates): ``P``, ``I``, ``F``, ``S``, ``A_heldout``;
``A_diagnostic``, ``overfit_gap``; ``T_fwd`` = share of tasks 2-4 of a block that pass their FIRST training
attempt (diagnostic) before any evolution on that task; Sol governance (consolidation ratio, routing accuracy,
misroutes, Voice B / Voice C dissents, B-vs-C agreement, sentinel rollbacks, Mana tiers). Mean +- sample SD over
complete seeds.

Containment (stated): model SQL runs in an in-memory SQLite connection with ``query_only``, a read-only authorizer
and a step cap; model plans run only inside the pure-Python simulator. Nothing model-written is executed as code.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import random
import re
import subprocess
import sys
import time
import urllib.request
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Final

if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from benchmarks.continual_evolution import (  # noqa: E402
    BANK_TOP_K, DISTILL_SCHEMA, GLOBAL_SCHEMA, MAX_GLOBAL_STRATEGY_CHARS, QuotaReached, StopRun, _git_head,
    compute_metrics, tfidf_top_k, utc_stamps,
)
from benchmarks.continual_evolution_v2 import LEAK_POLICY, RoutedTask, mean_sd  # noqa: E402
from benchmarks.external_sql_api import (  # noqa: E402
    API_CONV, API_NAIVE, API_TEMPLATE_BY_ID, API_VALUES, PAGE_SIZE, SQL_CONV, SQL_DDL, SQL_NAIVE, SQL_STATUSES,
    SQL_TEMPLATE_BY_ID, SQL_VALUES, SqlError, canonical_key, db_dump, gen_api_scenarios, gen_sql_cases, judge_plan,
    reference_plan, reference_sql, run_sql, scenario_statement,
)
from bob.telemetry import run_jubilee  # noqa: E402
from earth.expand import estimate_tokens  # noqa: E402
from mercury.claude_adapter import (  # noqa: E402
    DEFAULT_SYSTEM_PROMPT, ClaudeAuthError, ClaudeCliAdapter, ClaudeRateLimited, ClaudeReply,
    ClaudeStructuredOutputError, resolve_claude_cli,
)
from mercury.ollama_adapter import DEFAULT_OLLAMA_MODEL, OllamaAdapter  # noqa: E402
from mercury.router import DEFAULT_OLLAMA_HOST, MercuryError, MercuryParseError, MercuryRequest, parse_file_blocks  # noqa: E402
from neptune.ledger import LedgerRow, verify_chain  # noqa: E402
from schemas.primitives import canonical_json_bytes, sha256_hex  # noqa: E402
from sol.council import (  # noqa: E402
    ADVISORY_SCHEMA, ADVISORY_SYSTEM_PROMPT, HARDENED_REFEREE_SCHEMA, HARDENED_REFEREE_SYSTEM_PROMPT, HARDENED_RISKS,
    AdvisoryContext, CouncilError, LeakageVerdict, ReviewContext, VoiceVerdict, advisory_prompt,
    check_invariant_leakage, diagnostic_leak_audit, diagnostic_literals, hardened_referee_prompt, parse_advisory,
    parse_verdict, voice_agreement,
)
from sol.evolve import (  # noqa: E402
    INDEX_ID, Attempt, EvolveError, Phase6Options, SkillKey, SkillWorkspace, route_skill_cartridge, train_step,
)
from sol.mana import Mana, evaluate_mana  # noqa: E402
from sol.router import (  # noqa: E402
    NEW_CARTRIDGE, PHASE5_CUE_LEXICON, ROUTER_SCHEMA, ROUTER_SYSTEM_PROMPT, BlindContractRouter, RoutingDecision,
)

__all__ = [
    "CONDITIONS", "SOL", "SOL_MARS_OPUS", "SOL_PHASE6", "SOL_VARIANTS", "ALL_CONDITIONS", "FAMILIES", "Task", "build_stream", "render_worker_prompt", "distill_prompt",
    "global_prompt", "MockBrain", "SeedHarness", "aggregate_seeds", "render_evidence", "run_seeds", "main",
    "verify_solution", "expected_for",
]

CONDITIONS: Final = ("frozen_seed", "global_prompt_evolver", "similarity_memory_bank", "sol_phase5_chorus")
SOL: Final = "sol_phase5_chorus"
SOL_MARS_OPUS: Final = "sol_phase5_mars_opus"           # Phase 5B ablation: Voice C removed, nothing else changed
SOL_PHASE6: Final = "sol_phase6_calibrated"          # Phase 6: blind advisory Voice C + friction brake + Mana
SOL_VARIANTS: Final = (SOL, SOL_MARS_OPUS, SOL_PHASE6)
ALL_CONDITIONS: Final = (*CONDITIONS, SOL_MARS_OPUS, SOL_PHASE6)
SHARED: Final = "shared_seed_eval"
FAMILIES: Final = ("sql_ledger_conv_a", "sql_ledger_conv_b", "api_workflow_ops")
BLOCKS: Final = 3
DEFAULT_OUT: Final = r"E:\ClaudeTemp\sol-phase5-bench"
DEFAULT_MAX_CALLS_PER_SEED: Final = 280
DEFAULT_TIMEOUT_S: Final = 240.0
DEFAULT_MODEL: Final = "claude-sonnet-5-5"
N_SQL: Final = {"diagnostic": 3, "heldout": 4}
N_API: Final = {"diagnostic": 2, "heldout": 3}
MAX_WORKER_OUTPUT_TOKENS: Final = 16_000
ROLES: Final = ("worker", "distiller", "global", "router", "referee")

# ============================================================================================== task statements
SQL_INTRO: Final = (
    "SQLite ledger reporting. Write ONE read-only SQLite SELECT statement (a WITH clause is allowed) for the schema "
    "below.\n" + SQL_DDL + "\nColumn notes: amount_mills is an integer amount in thousandths of the currency unit "
    "(10 mills = 1 cent). status is one of " + ", ".join(f"'{s}'" for s in SQL_STATUSES) + ". txn_date is an ISO "
    "date 'YYYY-MM-DD'. accounts.region_id may be NULL; an account without a region is never attributed to any "
    "region. A transaction's adjusted amount is its amount_mills plus the sum of the amount_mills of its "
    "adjustments rows (0 when it has none). Every report converts each final group total from mills to integer "
    "cents with the house cent conversion. House conventions decide which transaction statuses count as revenue, "
    "how house quarters are numbered, whether regions without qualifying revenue are listed, the cent conversion "
    "and the tie-break direction; they are not restated here.")
API_INTRO: Final = (
    "Stateful REST API workflow. For each scenario, return a plan: a JSON array of tool calls executed in order, each "
    "{\"tool\": name, \"args\": {...}}. A string argument of the exact form \"$<n>.<field>\" is replaced by field "
    "<field> of the response to call number <n> (1-based) of the same plan, e.g. \"$1.token\". Tools: "
    "auth_login(user) -> {status, token}; refresh_token(token) -> {status, token} (a new token); "
    "list_page(token, collection, cursor) -> {status, items, next_cursor} (cursor null requests the first page; a "
    f"page holds at most {PAGE_SIZE} items); begin_batch(token) -> {{status, batch_id}}; create_record(token, "
    "collection, record_id, data, idempotency_key, batch_id) -> {status} (batch_id null writes directly); "
    "commit_batch(token, batch_id) -> {status}; rollback_batch(token, batch_id) -> {status}. Status codes: 200/201 "
    "success, 401 unauthorized (the plan stops), 409 conflict (permanent), 429 rate limited, 503 service "
    "unavailable. Each scenario states its server behaviour (which create_record attempts are answered 409, 429 or "
    "503). House workflow conventions govern token lifetime and refresh, pagination, retries and idempotency keys, "
    "and batches with a permanently failed member; they are not restated here.")
CUES: Final[Mapping[str, tuple[str, ...]]] = {
    # index 3 of each SQL family is invisible to PHASE5_CUE_LEXICON (the blind classifier must decide)
    "sql_ledger_conv_a": ("Figures are on the net basis used for the audited close.",
                          "This feeds the closed-books fiscal report.",
                          "Use the fiscal view of the finance office.",
                          "Prepared for the controller's month-end pack."),
    "sql_ledger_conv_b": ("Figures are on the gross basis used for the sales pipeline.",
                          "This feeds the booked-revenue calendar-quarter report.",
                          "Use the calendar-quarter view of the sales office.",
                          "Prepared for the revenue-operations weekly pack."),
    "api_workflow_ops": ("Run it as the nightly operations sync.",
                         "This is the routine job of the integration desk.",
                         "Prepared for the platform team's weekly run.",
                         "Treat it as a standard integration job."),
}
SQL_ORDER: Final = ("quarterly_totals", "region_totals", "account_quarter", "region_top_account")
API_ORDER: Final = ("sync_read", "create_direct", "batch_import", "full_pipeline")


@dataclass(frozen=True)
class Task:
    task_id: str
    seed: int
    block: int
    position: int
    family: str
    domain: str                                   # "sql" | "api"
    template_id: str
    cue: str
    diagnostic_cases: tuple[Any, ...]
    heldout_cases: tuple[Any, ...]

    @property
    def dims(self) -> tuple[str, ...]:
        t = SQL_TEMPLATE_BY_ID[self.template_id] if self.domain == "sql" else API_TEMPLATE_BY_ID[self.template_id]
        return t.dims

    @property
    def conv(self) -> Mapping[str, str]:
        return SQL_CONV[self.family] if self.domain == "sql" else API_CONV

    @property
    def output_path(self) -> str:
        return "query.sql" if self.domain == "sql" else "plans.json"

    def text(self) -> str:
        if self.domain == "sql":
            stmt = SQL_TEMPLATE_BY_ID[self.template_id].statement
            return f"Task {self.task_id}. {SQL_INTRO}\n\nTASK: {stmt} {self.cue}"
        stmt = API_TEMPLATE_BY_ID[self.template_id].statement
        return f"Task {self.task_id}. {API_INTRO}\n\nTASK: {stmt} {self.cue}"

    def cases(self, split: str) -> tuple[Any, ...]:
        return self.diagnostic_cases if split == "diagnostic" else self.heldout_cases

    def meta(self) -> dict[str, Any]:
        return {"task_id": self.task_id, "block": self.block, "position": self.position, "family": self.family,
                "domain": self.domain, "template_id": self.template_id, "cue": self.cue,
                "conventions": {d: self.conv[d] for d in self.dims}, "n_diagnostic": len(self.diagnostic_cases),
                "n_heldout": len(self.heldout_cases)}


_STREAM_CACHE: dict[int, tuple[Task, ...]] = {}


def _tid(seed: int, family: str, template: str) -> str:
    return "t" + hashlib.sha256(f"phase5|{seed}|{family}|{template}".encode()).hexdigest()[:6]


def build_stream(seed: int) -> tuple[Task, ...]:
    """12 tasks: block 1 Convention A SQL, block 2 Convention B SQL, block 3 API (seeded order, cues, cases)."""
    if seed in _STREAM_CACHE:
        return _STREAM_CACHE[seed]
    rng = random.Random(f"phase5-stream|{seed}")
    tasks: list[Task] = []
    for block, family in enumerate(FAMILIES, 1):
        domain = "api" if family == "api_workflow_ops" else "sql"
        order = list(API_ORDER if domain == "api" else SQL_ORDER)
        # the first task stays the simplest shape (forward transfer is measured on tasks 2-4)
        rest = order[1:]
        rng.shuffle(rest)
        order = [order[0], *rest]
        cue_idx = list(range(4))
        rng.shuffle(cue_idx)
        for pos, (tmpl, ci) in enumerate(zip(order, cue_idx), 1):
            if domain == "sql":
                diag = gen_sql_cases(tmpl, family, seed, "diagnostic", N_SQL["diagnostic"])
                held = gen_sql_cases(tmpl, family, seed, "heldout", N_SQL["heldout"])
            else:
                diag = gen_api_scenarios(tmpl, seed, "diagnostic", N_API["diagnostic"])
                held = gen_api_scenarios(tmpl, seed, "heldout", N_API["heldout"])
            tasks.append(Task(_tid(seed, family, tmpl), seed, block, pos, family, domain, tmpl, CUES[family][ci],
                              tuple(diag), tuple(held)))
    _STREAM_CACHE[seed] = tuple(tasks)
    return _STREAM_CACHE[seed]


def case_key(task: Task, case: Any) -> str:
    if task.domain == "sql":
        return sha256_hex(canonical_key(case).encode("utf-8"))
    body = {k: v for k, v in case.items() if k != "id"}
    return sha256_hex(canonical_key(body).encode("utf-8"))


# ================================================================================================ prompts
def display_scenarios(task: Task, splits: Sequence[str]) -> list[tuple[str, str, Mapping[str, Any]]]:
    """``(display_id, split, scenario)`` in a seeded shuffled order; the worker is never told which are held-out."""
    items = [(split, sc) for split in splits for sc in task.cases(split)]
    rng = random.Random(f"display|{task.task_id}|{'+'.join(splits)}")
    rng.shuffle(items)
    return [(f"S{i + 1}", split, sc) for i, (split, sc) in enumerate(items)]


def render_worker_prompt(task: Task, memory: Sequence[str], splits: Sequence[str] = ("diagnostic",)) -> str:
    spectrum: dict[str, Any] = {"description": task.text(), "files": {}}
    if task.domain == "api":
        spectrum["scenarios"] = [scenario_statement(sc, did) for did, _, sc in display_scenarios(task, splits)]
        texture = "tool_call_plans"
        checks = ["every scenario's plan is executed against a deterministic stateful API simulator; protocol stops, "
                  "unfinished reads or batches and the final server state are checked",
                  "plans.json must be ONE JSON object mapping each scenario id to its plan array"]
    else:
        texture = "sqlite_select"
        checks = ["the statement is executed on hidden SQLite databases with this schema (their data, the expected "
                  "rows and their count are not shown); rows must match exactly, in order",
                  "query.sql must hold exactly one read-only SELECT statement"]
    body = {"schema": "sol-phase5-task-v1", "spectrum": spectrum,
            "element": {"memory": [str(m) for m in memory],
                        "memory_note": "lessons learned from earlier tasks; they may be incomplete, wrong or belong to "
                                       "another kind of task, so apply only what fits this task"},
            "texture": texture,
            "field": {"checks": checks, "kill_criteria": ["any hidden case fails", "the reply breaks the output "
                                                          "protocol"]}}
    task_json = canonical_json_bytes(body).decode("utf-8")
    return MercuryRequest("bench", task_json, (task.output_path,), MAX_WORKER_OUTPUT_TOKENS).worker_prompt()


def _failure_block(failed: Attempt) -> str:
    return json.dumps({"verifier_result": failed.summary(), "detail": failed.detail[:300],
                       "failing_cases": [dict(f) for f in failed.failures[:2]],
                       "failing_solution": failed.solution[:4000]}, indent=1, ensure_ascii=False, default=repr)


def distill_prompt(task: Task, rules: Sequence[str], failed: Attempt, refused: Sequence[str] = ()) -> str:
    refused_block = ("" if not refused else "\n\nCANDIDATES ALREADY REFUSED FOR THIS FAILURE (propose something "
                     "different):\n" + "\n".join(f"- {r}" for r in refused))
    return ("You maintain the procedural memory of ONE group of related tasks. A blind worker failed a task of this "
            "group on its diagnostic checks. From the verifier output, infer the hidden house convention(s) that the "
            "answer violated.\nPropose 1 to 3 minimal, general rules (at most one per house-convention category, one "
            "sentence each, at most 300 characters) that state the convention itself so the worker gets it right on "
            f"every future task of this group. {LEAK_POLICY} Do not mention task ids. Do not repeat a current rule."
            f"\n\nTASK STATEMENT:\n{task.text()}\n\nCURRENT RULES:\n"
            + ("\n".join(f"- {r}" for r in rules) if rules else "(none)")
            + f"\n\nFAILURE:\n{_failure_block(failed)}{refused_block}\n\nReply with JSON {{\"rules\": [...]}}.")


def global_prompt(task: Task, strategy: str, failed: Attempt) -> str:
    return ("You maintain ONE global strategy text that is prepended to EVERY future task, across all kinds of tasks. "
            "A blind worker failed the task below on its diagnostic checks. Rewrite the whole strategy (at most "
            f"{MAX_GLOBAL_STRATEGY_CHARS} characters) so the worker gets this right next time while staying useful "
            f"for other tasks. {LEAK_POLICY}\n\nTASK STATEMENT:\n{task.text()}\n\nCURRENT GLOBAL STRATEGY:\n"
            f"{strategy or '(empty)'}\n\nFAILURE:\n{_failure_block(failed)}\n\nReply with JSON {{\"strategy\": \"...\"}}.")


# ================================================================================================ verifier
_EXPECTED: dict[tuple[str, str], list[Any]] = {}


def expected_for(task: Task, split: str) -> list[Any]:
    """SQL: reference rows per case. API: reference final state per scenario (evaluation-side only)."""
    k = (task.task_id, split)
    if k not in _EXPECTED:
        if task.domain == "sql":
            sql = reference_sql(task.template_id, task.conv)
            _EXPECTED[k] = [run_sql(c, sql) for c in task.cases(split)]
        else:
            from benchmarks.external_sql_api import ApiSimulator
            out = []
            for sc in task.cases(split):
                sim = ApiSimulator(sc)
                stop = sim.run(reference_plan(sc, task.template_id, API_CONV))
                if stop is not None:
                    raise RuntimeError(f"reference plan failed: {stop}")
                out.append(sim.final_state())
            _EXPECTED[k] = out
    return _EXPECTED[k]


def _clip_rows(rows: Any, n: int = 12) -> Any:
    return rows[:n] if isinstance(rows, list) else rows


def verify_solution(task: Task, solution: str, split: str,
                    display: Mapping[str, str] | None = None) -> tuple[int, int, list[dict[str, Any]]]:
    """(passed, total, failures). Failure details (data, expected, got) are kept for the diagnostic split only."""
    cases = task.cases(split)
    failures: list[dict[str, Any]] = []
    passed = 0
    if task.domain == "sql":
        want = expected_for(task, split)
        for i, case in enumerate(cases):
            try:
                got: Any = run_sql(case, solution)
            except SqlError as e:
                got = f"error: {e}"
            if got == want[i]:
                passed += 1
            elif split == "diagnostic":
                failures.append({"case": i + 1, "database": db_dump(case), "expected_rows": _clip_rows(want[i]),
                                 "got": _clip_rows(got)})
            else:
                failures.append({"case": i + 1})
        return passed, len(cases), failures
    try:
        plans = json.loads(solution)
    except (ValueError, RecursionError) as e:
        return 0, len(cases), [{"scenario": "all", "reasons": [f"plans.json is not JSON: {e}"[:200]]}]
    if not isinstance(plans, dict):
        return 0, len(cases), [{"scenario": "all", "reasons": ["plans.json is not a JSON object"]}]
    rev = {v: k for k, v in (display or {}).items()}
    for sc in cases:
        did = rev.get(sc["id"], sc["id"])
        ok, reasons = judge_plan(sc, task.template_id, plans.get(did))
        if ok:
            passed += 1
        elif split == "diagnostic":
            failures.append({"scenario": did, "reasons": reasons[:3]})
        else:
            failures.append({"scenario": "heldout"})
    return passed, len(cases), failures


# ================================================================================================ mock brain
_MARK_RE: Final = re.compile(r"\[([a-z]+)=([a-z_]+)\]")
MOCK_TEXT: Final[Mapping[str, str]] = {
    "status=settled_only": "Only transactions whose status is settled count as revenue.",
    "status=settled_pending": "Transactions whose status is settled or pending count as revenue.",
    "period=fiscal_apr": "House quarters are fiscal quarters; quarter 1 starts on April 1.",
    "period=calendar": "House quarters are calendar quarters; quarter 1 starts on January 1.",
    "regions=zero_fill": "List every region; a region without qualifying revenue reports a zero total.",
    "regions=drop_empty": "Leave out regions without qualifying revenue.",
    "cents=truncate": "Convert mills to cents by truncating toward zero.",
    "cents=half_even": "Convert mills to cents rounding half to even.",
    "ties=asc": "The house tie-break orders ascending.",
    "ties=desc": "The house tie-break orders descending.",
    "ttl=refresh_before_expiry": "Refresh the token after every three calls that use it, before using it again.",
    "pagination=until_null": "Keep requesting pages until a page arrives whose next_cursor is null.",
    "idempotency=reuse_key": "Every retry of a record reuses that record's original idempotency key.",
    "rollback=rollback_on_conflict": "If any batch member fails permanently, roll the batch back instead of "
                                     "committing it.",
}


class MockBrain:
    """Deterministic, **NON-LIVE** stand-in for every role: plumbing tests only, never evidence about a model.

    Worker: starts from ``SQL_NAIVE`` / ``API_NAIVE`` and honours every ``[dim=value]`` marker in the prompt's memory
    (the LAST marker of a dimension wins, so a global strategy that kept an old convention misleads it). Distiller /
    global: propose the markers of the task's dimensions that memory gets wrong. Router: picks a candidate whose
    learned markers agree with the task's conventions, else a rule-less candidate, else ``NEW_CARTRIDGE``. Referee
    and Voice C approve unless ``dissent_every`` makes every n-th review a dissent.
    """
    live = False

    def __init__(self, tasks: Sequence[Task], *, b_dissent_every: int = 0, c_dissent_every: int = 0) -> None:
        self.by_id = {t.task_id: t for t in tasks}
        self.calls = 0
        self.b_dissent_every, self.c_dissent_every = b_dissent_every, c_dissent_every
        self.b_reviews = self.c_reviews = 0

    def _task(self, prompt: str) -> Task:
        m = re.search(r"Task (t[0-9a-f]{6})\.", prompt)
        if m is None or m.group(1) not in self.by_id:
            raise MercuryError("mock: no known task id in prompt")
        return self.by_id[m.group(1)]

    @staticmethod
    def _reply(data: Mapping[str, Any] | None, text: str, prompt: str) -> ClaudeReply:
        return ClaudeReply(text, dict(data) if data is not None else None, estimate_tokens(prompt),
                           estimate_tokens(text), 0.0, 1, 0.0, 1, ("mock",), "mock", {"adapter": "mock", "live": False})

    @staticmethod
    def _honoured(task: Task, memory_text: str) -> dict[str, str]:
        conv = dict(SQL_NAIVE if task.domain == "sql" else API_NAIVE)
        values = SQL_VALUES if task.domain == "sql" else API_VALUES
        for dim, val in _MARK_RE.findall(memory_text):
            if dim in values and val in values[dim]:
                conv[dim] = val
        return conv

    def ask(self, role: str, prompt: str) -> ClaudeReply:
        self.calls += 1
        if role == "worker":
            task = self._task(prompt)
            body = json.loads(prompt.split("TASK (canonical JSON):\n", 1)[1])
            conv = self._honoured(task, " ".join(body["element"]["memory"]))
            if task.domain == "sql":
                text = reference_sql(task.template_id, conv)
            else:
                plans = {}
                by_stmt = {}
                for split in ("diagnostic", "heldout"):
                    for sc in task.cases(split):
                        by_stmt[canonical_key({k: v for k, v in scenario_statement(sc, "x").items()
                                               if k != "scenario"})] = sc
                for st in body["spectrum"]["scenarios"]:
                    sc = by_stmt[canonical_key({k: v for k, v in st.items() if k != "scenario"})]
                    plans[st["scenario"]] = reference_plan(sc, task.template_id, {**API_CONV, **conv})
                text = json.dumps(plans)
            return self._reply(None, f"=== FILE: {task.output_path} ===\n{text}\n=== END FILE ===\n", prompt)
        if role in ("distiller", "global"):
            task = self._task(prompt)
            shown = prompt.split("FAILURE:")[0].split("CURRENT RULES:" if role == "distiller" else
                                                      "CURRENT GLOBAL STRATEGY:")[-1]
            have = self._honoured(task, shown)
            todo = [d for d in task.dims if have.get(d) != task.conv[d]][:3]
            rules = [f"[{d}={task.conv[d]}] {MOCK_TEXT[f'{d}={task.conv[d]}']}" for d in todo] or ["[noop] none"]
            if role == "distiller":
                data: dict[str, Any] = {"rules": rules}
            else:
                current = prompt.split("CURRENT GLOBAL STRATEGY:\n", 1)[1].split("\n\nFAILURE:", 1)[0]
                base = "" if current == "(empty)" else current + " "
                data = {"strategy": (base + " ".join(rules))[-MAX_GLOBAL_STRATEGY_CHARS:]}
            return self._reply(data, json.dumps(data), prompt)
        if role == "referee":
            self.b_reviews += 1
            bad = "[overfit]" in prompt or (self.b_dissent_every and self.b_reviews % self.b_dissent_every == 0)
            data = {"approve": not bad, "risk": "overfit" if bad else "none",
                    "rationale": "mock referee dissent" if bad else "mock referee: general rule"}
            return self._reply(data, json.dumps(data), prompt)
        if role == "router":
            task = self._task(prompt)
            body = json.loads(prompt.split("\n\n")[1])
            choice, conf = NEW_CARTRIDGE, 0.8
            mems = body["existing_skill_memories"]
            for mem in mems:
                marks = _MARK_RE.findall(" ".join(mem["learned_rules"]))
                if marks and all(task.conv.get(d, v) == v for d, v in marks):
                    choice, conf = mem["id"], 0.9
                    break
            else:
                empty = [m["id"] for m in mems if not m["learned_rules"]]
                if empty:
                    choice, conf = empty[0], 0.75
            data = {"choice": choice, "confidence": conf, "rationale": "mock router"}
            return self._reply(data, json.dumps(data), prompt)
        raise MercuryError(f"mock: unknown role {role!r}")

    def voice_c(self, prompt: str) -> dict[str, Any]:
        self.c_reviews += 1
        bad = self.c_dissent_every and self.c_reviews % self.c_dissent_every == 0
        return {"approve": not bad, "risk": "overfit" if bad else "none",
                "rationale": "mock voice C dissent" if bad else "mock voice C: general rule"}


# ============================================================================================ the seed harness
@dataclass
class Stats:
    live_calls: int = 0
    resume_replays: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    errors: int = 0
    tool_use_failures: int = 0
    structured_retries: int = 0
    bounds_clamped: int = 0
    honest_null: int = 0
    promotions: int = 0
    learn_attempts: int = 0
    eval_worker_calls: int = 0
    fresh_eval_draws: int = 0
    ollama_calls: int = 0
    ollama_tokens_in: int = 0
    ollama_tokens_out: int = 0
    by_role: dict[str, int] = field(default_factory=dict)

    def as_json(self) -> dict[str, Any]:
        return {**{k: v for k, v in self.__dict__.items() if k != "by_role"}, "by_role": dict(self.by_role)}


@dataclass
class EvalOutcome:
    diag: Attempt
    held_passed: int = 0
    held_total: int = 0

    @property
    def held_ok(self) -> bool:
        return self.held_total > 0 and self.held_passed == self.held_total


class ResumeDivergence(RuntimeError):
    """A resumed run reached a recorded slot with a different prompt (the replay is not the same run)."""


_TOOL_USE_RE: Final = re.compile(r"error_max_turns|stop_reason='tool_use'|'stop_reason': 'tool_use'")


class SeedHarness:
    """One seed: 12 tasks x 4 conditions, round-robin per block (a stop truncates every condition at one place)."""

    def __init__(self, out_dir: str, seed: int, *, live: bool, max_calls: int = DEFAULT_MAX_CALLS_PER_SEED,
                 timeout_s: float = DEFAULT_TIMEOUT_S, model: str = DEFAULT_MODEL, effort: str = "low",
                 referee_model: str = "opus", referee_effort: str = "medium", router_model: str = DEFAULT_MODEL,
                 router_effort: str = "low", ollama_model: str = DEFAULT_OLLAMA_MODEL,
                 ollama_host: str = DEFAULT_OLLAMA_HOST, resume: bool = False,
                 conditions: Sequence[str] = CONDITIONS, blocks: int = BLOCKS, git_commit: str = "0" * 40,
                 git_dirty: bool | None = None,
                 brain: MockBrain | None = None, adapter_factory: Callable[..., Any] | None = None,
                 ollama_adapter: Any = None, log: Callable[[str], None] | None = None) -> None:
        self.seed = seed
        self.out = os.path.abspath(os.path.join(out_dir, f"seed_{seed}"))
        os.makedirs(self.out, exist_ok=True)
        self.tasks = build_stream(seed)
        self.blocks_n = blocks
        self.by_block = {b: tuple(t for t in self.tasks if t.block == b) for b in range(1, BLOCKS + 1)}
        self.live, self.max_calls = live, max_calls
        self.conditions = tuple(conditions)
        for c in self.conditions:
            if c not in ALL_CONDITIONS:
                raise ValueError(f"unknown condition {c!r}")
        sols = [c for c in self.conditions if c in SOL_VARIANTS]
        if len(sols) > 1:
            raise ValueError(f"at most one Sol variant per run (they would share one workspace), got {sols}")
        self.sol: str | None = sols[0] if sols else None
        self.require_voice_c = self.sol == SOL
        self.voice_c_mode = "blind_advisory" if self.sol == SOL_PHASE6 else "veto"
        self.phase6 = self.sol == SOL_PHASE6
        self.friction_counters = {"bounds_clamped": 0, "distiller_retries": 0}
        self._friction_seen = dict(self.friction_counters)
        self.advisory_audit: list[dict[str, Any]] = []
        self.heldout_checks: list[dict[str, Any]] = []
        self._last_failed: dict[str, Attempt] = {}
        self.model, self.effort = model, effort
        self.referee_model, self.referee_effort = referee_model, referee_effort
        self.router_model, self.router_effort = router_model, router_effort
        self.ollama_model = ollama_model
        self.git_commit, self.git_dirty = git_commit, git_dirty
        self.call_log: list[dict[str, Any]] = []
        self.brain = brain if brain is not None else (None if live else MockBrain(self.tasks))
        scratch = os.path.join(self.out, "blind-cwd")
        self.role_cfg: dict[str, tuple[str, str, str, Mapping[str, Any] | None]] = {
            "worker": (model, effort, DEFAULT_SYSTEM_PROMPT, None),
            "distiller": (model, effort, DEFAULT_SYSTEM_PROMPT, DISTILL_SCHEMA),
            "global": (model, effort, DEFAULT_SYSTEM_PROMPT, GLOBAL_SCHEMA),
            "router": (router_model, router_effort, ROUTER_SYSTEM_PROMPT, ROUTER_SCHEMA),
            "referee": (referee_model, referee_effort, HARDENED_REFEREE_SYSTEM_PROMPT, HARDENED_REFEREE_SCHEMA),
        }
        factory = adapter_factory or ClaudeCliAdapter
        self.adapters = {role: factory(model=m, effort=e, timeout_s=timeout_s, system_prompt=sp,
                                       scratch_parent=scratch) for role, (m, e, sp, _) in self.role_cfg.items()} \
            if live else {}
        self.ollama = ollama_adapter if ollama_adapter is not None else \
            (OllamaAdapter(ollama_model, host=ollama_host) if live and (self.require_voice_c or self.phase6)
             else None)
        self.checkpoint = os.path.join(self.out, "checkpoint.jsonl")
        self.resume_cache: dict[str, dict[str, Any]] = {}
        self.slot_counter: dict[tuple[str, ...], int] = {}
        self.verify_cache: dict[str, tuple[int, int, list[dict[str, Any]]]] = {}
        self.calls_total = 0
        self.stage = "init"
        self.log = log or (lambda msg: print(msg, flush=True))
        if os.path.exists(self.checkpoint):
            if not resume:
                raise ValueError(f"{self.checkpoint} exists: pass --resume or choose a fresh --out")
            self._load_checkpoint()
        self.stats: dict[str, Stats] = {c: Stats() for c in (SHARED, *self.conditions)}
        self.R_held: dict[str, dict[int, dict[int, float]]] = {c: {} for c in self.conditions}
        self.R_diag: dict[str, dict[int, dict[int, float]]] = {c: {} for c in self.conditions}
        self.case_held: dict[str, dict[int, dict[int, float]]] = {c: {} for c in self.conditions}
        self.R0_held: dict[int, float] = {}
        self.R0_diag: dict[int, float] = {}
        self.R0_case: dict[int, float] = {}
        self.online: dict[str, dict[int, float]] = {c: {} for c in self.conditions}
        self.task_rows: list[dict[str, Any]] = []
        self.mana_trajectory: list[dict[str, Any]] = []
        self.sol_steps: list[dict[str, Any]] = []
        self.routing: list[dict[str, Any]] = []
        self.global_strategy = ""
        self.bank: list[tuple[str, str]] = []
        self.stopped: str | None = None
        self.completed_blocks = 0
        self.ws: SkillWorkspace | None = None
        self.owner: dict[str, str] = {}          # cartridge id -> family of its creating task (evaluation-only)
        self.created: list[str] = []
        self.sol_assign: dict[str, SkillKey] = {}
        self.routed: dict[str, RoutedTask] = {}
        if self.sol is not None:
            run = datetime.now(timezone.utc).strftime("run-%Y%m%dT%H%M%S%fZ")
            self.ws = SkillWorkspace(os.path.join(self.out, "workspaces", run), git_commit=git_commit,
                                     origin_model=f"claude-cli:{model}", run_id=f"sol-phase5-s{seed}-{run}")
            self.ws.init()

    # ------------------------------------------------------------------------------------- checkpoint
    def _write(self, obj: Mapping[str, Any]) -> None:
        line = json.dumps(dict(obj), ensure_ascii=False, sort_keys=True, default=repr) + "\n"
        with open(self.checkpoint, "a", encoding="utf-8", newline="\n") as fh:
            fh.write(line)
            fh.flush()
            os.fsync(fh.fileno())

    def _load_checkpoint(self) -> None:
        with open(self.checkpoint, encoding="utf-8") as fh:
            for raw in fh:
                raw = raw.strip()
                if not raw:
                    continue
                try:
                    obj = json.loads(raw)
                except json.JSONDecodeError:
                    continue
                if obj.get("kind") == "call" and obj.get("slot_key") not in self.resume_cache:
                    self.resume_cache[obj["slot_key"]] = obj
        self.log(f"seed {self.seed} resume: {len(self.resume_cache)} recorded slots available for crash recovery")

    # ------------------------------------------------------------------------------------- calls
    def _slot(self, condition: str, role: str, task_id: str) -> tuple[str, int]:
        base = (condition, self.stage, task_id, role)
        n = self.slot_counter[base] = self.slot_counter.get(base, 0) + 1
        key = sha256_hex(canonical_json_bytes({"seed": self.seed, "condition": condition, "stage": self.stage,
                                               "task_id": task_id, "role": role, "ordinal": n}))
        return key, n

    def _log_call(self, entry: Mapping[str, Any]) -> None:
        """Per-call provenance for results.json (slot, stage, cache_hit, models, tokens; never prompt text)."""
        reply = entry.get("reply") or {}
        self.call_log.append({**{k: entry.get(k) for k in ("slot", "role", "stage", "condition", "task_id",
                                                             "cache_hit", "prompt_sha256", "utc")},
                              "error": "error" in entry, "models": reply.get("models") or reply.get("model"),
                              "input_tokens": reply.get("input_tokens", reply.get("prompt_tokens")),
                              "output_tokens": reply.get("output_tokens")})

    def call(self, condition: str, role: str, prompt: str, task_id: str) -> dict[str, Any]:
        """One logical call at the current stage: a FRESH draw unless this exact slot is being crash-resumed."""
        key, ordinal = self._slot(condition, role, task_id)
        stats = self.stats[condition]
        psha = sha256_hex(prompt.encode("utf-8"))
        evaluating = role == "worker" and (self.stage.startswith(("after_block", "pre_block")) or
                                           self.stage == "seed_eval")
        if key in self.resume_cache:
            entry = dict(self.resume_cache.pop(key))
            if entry.get("prompt_sha256") != psha:
                raise ResumeDivergence(f"slot {condition}/{self.stage}/{task_id}/{role}#{ordinal}: prompt changed")
            entry["cache_hit"] = True
            stats.resume_replays += 1
            if evaluating:
                stats.eval_worker_calls += 1
            self._log_call(entry)
            return entry
        if self.calls_total >= self.max_calls:
            raise QuotaReached(f"seed {self.seed}: live-call ceiling {self.max_calls} reached")
        entry: dict[str, Any] = {"kind": "call", "slot_key": key, "slot": [condition, self.stage, task_id, role,
                                                                          ordinal],
                                 "role": role, "condition": condition, "stage": self.stage, "task_id": task_id,
                                 "prompt_sha256": psha, "live": self.live, "cache_hit": False, **utc_stamps()}
        try:
            if self.live:
                reply = self.adapters[role].ask(prompt, json_schema=self.role_cfg[role][3])
            else:
                assert self.brain is not None
                reply = self.brain.ask(role, prompt)
            entry["reply"] = reply.as_json()
            stats.input_tokens += reply.input_tokens
            stats.output_tokens += reply.output_tokens
            stats.structured_retries += int(reply.meta.get("structured_retries", 0) or 0)
            stats.bounds_clamped += int(reply.meta.get("bounds_clamped", 0) or 0)
            if condition == SOL_PHASE6:          # Phase 6 friction telemetry (adapter-level, never muted)
                self.friction_counters["bounds_clamped"] += int(reply.meta.get("bounds_clamped", 0) or 0)
                if role == "distiller":
                    self.friction_counters["distiller_retries"] += int(reply.meta.get("structured_retries", 0)
                                                                       or 0)
        except (ClaudeRateLimited, ClaudeAuthError) as e:
            self._write({"kind": "stop", "reason": f"{type(e).__name__}: {e}", **utc_stamps()})
            raise StopRun(f"{type(e).__name__}: {e}") from e
        except MercuryError as e:
            entry["error"] = f"{type(e).__name__}: {e}"[:900]
            stats.errors += 1
            if _TOOL_USE_RE.search(entry["error"]):
                stats.tool_use_failures += 1
            if isinstance(e, ClaudeStructuredOutputError):
                entry["structured_attempts"] = int(e.attempts)
        # adapter-level structured retries are real CLI invocations: charge them to the ceiling and the call count
        extra = int((entry.get("reply") or {}).get("meta", {}).get("structured_retries", 0) or 0) + \
            max(0, int(entry.get("structured_attempts", 1)) - 1)
        self.calls_total += 1 + extra
        stats.live_calls += 1 + extra
        stats.by_role[role] = stats.by_role.get(role, 0) + 1
        if evaluating:
            stats.eval_worker_calls += 1
            stats.fresh_eval_draws += 1
        self._write(entry)
        self._log_call(entry)
        return entry

    def call_voice_c(self, condition: str, prompt: str, task_id: str, *, advisory: bool = False) -> dict[str, Any]:
        """Voice C (local Ollama): checkpointed like every call, never charged to the Claude call ceiling.

        ``advisory`` (Phase 6) asks with the blind advisory system prompt and schema instead of the hardened ones."""
        key, ordinal = self._slot(condition, "voice_c", task_id)
        stats = self.stats[condition]
        psha = sha256_hex(prompt.encode("utf-8"))
        if key in self.resume_cache:
            entry = dict(self.resume_cache.pop(key))
            if entry.get("prompt_sha256") != psha:
                raise ResumeDivergence(f"slot {condition}/{self.stage}/{task_id}/voice_c#{ordinal}: prompt changed")
            entry["cache_hit"] = True
            stats.resume_replays += 1
            self._log_call(entry)
            return entry
        entry: dict[str, Any] = {"kind": "call", "slot_key": key, "slot": [condition, self.stage, task_id, "voice_c",
                                                                          ordinal],
                                 "role": "voice_c", "condition": condition, "stage": self.stage, "task_id": task_id,
                                 "prompt_sha256": psha, "live": self.live, "cache_hit": False,
                                 "model": self.ollama_model, **utc_stamps()}
        try:
            if self.live or self.ollama is not None:
                if self.ollama is None:
                    raise MercuryError("voice C: no Ollama adapter configured")
                reply = self.ollama.ask(prompt, system=ADVISORY_SYSTEM_PROMPT if advisory else
                                        HARDENED_REFEREE_SYSTEM_PROMPT,
                                        json_format=dict(ADVISORY_SCHEMA if advisory else HARDENED_REFEREE_SCHEMA))
                entry["reply"] = reply.as_json()
                stats.ollama_tokens_in += reply.prompt_tokens
                stats.ollama_tokens_out += reply.output_tokens
            else:
                assert self.brain is not None
                verdict = self.brain.voice_c(prompt)
                if advisory:
                    verdict = {"status": "clear" if verdict["approve"] else "friction_warning",
                               "concern": "none" if verdict["approve"] else "over_specific",
                               "rationale": verdict["rationale"]}
                entry["reply"] = {"structured": verdict, "model": "mock", "prompt_tokens": 0, "output_tokens": 0}
        except MercuryError as e:
            entry["error"] = f"{type(e).__name__}: {e}"[:900]
            stats.errors += 1
        stats.ollama_calls += 1
        stats.by_role["voice_c"] = stats.by_role.get("voice_c", 0) + 1
        self._write(entry)
        self._log_call(entry)
        return entry

    # ------------------------------------------------------------------------------------- Mars
    def _verify(self, task: Task, solution: str, split: str, display: Mapping[str, str] | None
                ) -> tuple[int, int, list[dict[str, Any]]]:
        k = f"{task.task_id}:{split}:{sha256_hex(solution.encode('utf-8'))}:{canonical_key(dict(display or {}))}"
        if k not in self.verify_cache:
            self.verify_cache[k] = verify_solution(task, solution, split, display)
        return self.verify_cache[k]

    def attempt(self, condition: str, task: Task, memory: Sequence[str], phase: str, *,
                heldout: bool = False) -> EvalOutcome:
        """One fresh worker draw. Training (``heldout=False``) shows only diagnostic scenarios; held-out cases are
        executed only in evaluation phases (plus the opt-in Phase 6 held-out verification draw) and only their pass
        counts are kept."""
        splits = ("diagnostic", "heldout") if heldout else ("diagnostic",)
        prompt = render_worker_prompt(task, memory, splits)
        display = {did: sc["id"] for did, _, sc in display_scenarios(task, splits)} if task.domain == "api" else None
        total = len(task.diagnostic_cases)
        entry = self.call(condition, "worker", prompt, task.task_id)
        held_total = len(task.heldout_cases) if heldout else 0
        if "error" in entry:
            out = EvalOutcome(Attempt(False, 0, total, (), "", 0, "worker", str(entry["error"])[:300]), 0, held_total)
        else:
            reply = entry["reply"]
            tokens = int(reply.get("input_tokens", 0)) + int(reply.get("output_tokens", 0))
            try:
                files = parse_file_blocks(reply["text"], (task.output_path,))
                solution = files[task.output_path].decode("utf-8")
            except (MercuryParseError, UnicodeDecodeError) as e:
                out = EvalOutcome(Attempt(False, 0, total, (), reply["text"][:2000], tokens, "protocol",
                                          str(e)[:300]), 0, held_total)
            else:
                passed, tot, failures = self._verify(task, solution, "diagnostic", display)
                diag = Attempt(passed == tot, passed, tot, tuple(failures), solution, tokens, "verifier",
                               "" if passed == tot else f"{len(failures)} failing case(s)")
                out = EvalOutcome(diag)
                if heldout:
                    hp, ht, _ = self._verify(task, solution, "heldout", display)
                    out.held_passed, out.held_total = hp, ht
        self._write({"kind": "eval", "condition": condition, "block": task.block, "task_id": task.task_id,
                     "stage": self.stage, "phase": phase, "cache_hit": bool(entry.get("cache_hit")),
                     "diag_passed": out.diag.passed, "diag": out.diag.summary(),
                     **({"heldout_passed": out.held_ok, "heldout": f"{out.held_passed}/{out.held_total}"}
                        if heldout else {}),
                     "memory_sha256": sha256_hex("\n".join(memory).encode("utf-8")), "memory_lines": len(memory),
                     **utc_stamps()})
        return out

    # ------------------------------------------------------------------------------------- Sol
    def _router(self, task: Task) -> BlindContractRouter:
        assert self.ws is not None
        return BlindContractRouter(self.ws, classifier=self._classifier(task), consolidation_mode=True,
                                   lexicon=PHASE5_CUE_LEXICON)

    def _classifier(self, task: Task) -> Callable[[str], Mapping[str, Any]]:
        def classify(prompt: str) -> Mapping[str, Any]:
            entry = self.call(str(self.sol), "router", prompt, task.task_id)
            if "error" in entry:
                raise MercuryError(str(entry["error"]))
            s = entry["reply"].get("structured")
            if not isinstance(s, dict):
                raise MercuryError("router call returned no structured object")
            return s
        return classify

    def _record_route(self, task: Task, d: RoutingDecision, phase: str) -> None:
        existing_owner = set(self.owner.values())
        if d.is_new:
            correct = task.family not in existing_owner
            misroute = False
        else:
            correct = self.owner.get(d.predicted_cartridge) == task.family
            misroute = not correct
        row = {"task_id": task.task_id, "phase": phase, "stage": self.stage, "block": task.block,
               "position": task.position, "true_family": task.family, "predicted_cartridge": d.predicted_cartridge,
               "predicted_owner": self.owner.get(d.predicted_cartridge), "correct": correct, "misroute": misroute,
               "fragmentation": d.is_new and not correct, "method": d.method, "confidence": d.confidence,
               "reason": d.reason[:300], "candidates": list(d.candidates), "contradicted": list(d.contradicted),
               "task_cues": list(d.task_cues)}
        self.routing.append(row)
        self._write({"kind": "route", **row, **utc_stamps()})

    def sol_memory(self, task: Task, phase: str) -> tuple[str, ...]:
        assert self.ws is not None
        key = self.sol_assign.get(task.task_id)
        if key is None:                          # an unseen task: route read-only (nothing is created or noted)
            decision = self._router(task).route(task.text())
            self._record_route(task, decision, phase)
            if decision.is_new or decision.key is None:
                return ()
            key = decision.key
        return route_skill_cartridge(self.ws, key).memory(scars=False)

    def _leak_guard(self, routed: Any, candidate: tuple[str, ...], failed: Attempt) -> list[LeakageVerdict]:
        task: Task = routed.task
        lits: list[Any] = list(task.diagnostic_cases)
        if task.domain == "sql":
            lits += expected_for(task, "diagnostic")
        forbidden = diagnostic_literals(lits)
        return [check_invariant_leakage(r, failed.failures, forbidden, allowed_text=task.text()) for r in candidate]

    def _distill(self, condition: str, task: Task, rules: Sequence[str], failed: Attempt,
                 refused: Sequence[str] = ()) -> list[str]:
        entry = self.call(condition, "distiller", distill_prompt(task, rules, failed, refused), task.task_id)
        if "error" in entry:
            raise EvolveError(f"distiller call failed: {entry['error']}")
        structured = entry["reply"].get("structured")
        out = structured.get("rules") if isinstance(structured, dict) else None
        if not isinstance(out, list) or not all(isinstance(r, str) for r in out):
            raise EvolveError("distiller returned no rules list")
        return out

    def _referee(self, condition: str, context: ReviewContext) -> VoiceVerdict:
        entry = self.call(condition, "referee", hardened_referee_prompt(context), context.task_id)
        base = {"voice_id": "B", "model": self.referee_model}
        if "error" in entry:
            return VoiceVerdict("B", True, False, "none", f"referee unavailable, conservative dissent: "
                                                          f"{entry['error']}"[:600], {**base, "error": True})
        models = entry["reply"].get("models") or []
        detail = {**base, "model": ",".join(models) if models else self.referee_model}
        try:
            v = parse_verdict(entry["reply"].get("structured"), "B", risks=HARDENED_RISKS)
        except CouncilError as e:
            return VoiceVerdict("B", True, False, "none", f"malformed referee verdict, conservative dissent: {e}",
                                {**detail, "error": True})
        return VoiceVerdict("B", True, v.approve, v.risk, v.rationale, detail)

    def _voice_c(self, condition: str, context: ReviewContext) -> VoiceVerdict:
        entry = self.call_voice_c(condition, hardened_referee_prompt(context), context.task_id)
        model = str(entry.get("reply", {}).get("model") or self.ollama_model)
        base = {"voice_id": "C", "model": model}
        if "error" in entry:
            return VoiceVerdict("C", True, False, "none", f"voice C unavailable, conservative dissent: "
                                                          f"{entry['error']}"[:600], {**base, "error": True})
        try:
            v = parse_verdict(entry["reply"].get("structured"), "C", risks=HARDENED_RISKS)
        except CouncilError as e:
            return VoiceVerdict("C", True, False, "none", f"malformed voice C verdict, conservative dissent: {e}",
                                {**base, "error": True})
        return VoiceVerdict("C", True, v.approve, v.risk, v.rationale, base)

    # ------------------------------------------------------------------------------------- Phase 6
    def _voice_c_advisory(self, condition: str, actx: AdvisoryContext) -> VoiceVerdict:
        """Blind advisory Voice C; every rendered prompt is audited for diagnostic literals before the call."""
        prompt = advisory_prompt(actx)
        task = next(t for t in self.tasks if t.task_id == actx.task_id)
        failed = self._last_failed.get(actx.task_id)
        diag: list[Any] = [list(failed.failures) if failed else [], list(task.diagnostic_cases)]
        if task.domain == "sql":
            diag.append(expected_for(task, "diagnostic"))
        allowed = "\n".join([actx.task_specification, *actx.existing_invariants, *actx.candidate_rules])
        leaked = diagnostic_leak_audit(prompt, diag, allowed_text=allowed)
        self.advisory_audit.append({"task_id": actx.task_id, "stage": self.stage,
                                    "prompt_sha256": sha256_hex(prompt.encode("utf-8")),
                                    "failing_cases_key": "failing_cases" in prompt, "leaked_literals": list(leaked),
                                    "failure_values_checked": len(diagnostic_literals(diag))})
        entry = self.call_voice_c(condition, prompt, actx.task_id, advisory=True)
        model = str(entry.get("reply", {}).get("model") or self.ollama_model)
        base = {"voice_id": "C", "model": model, "mode": "blind_advisory"}
        if "error" in entry:
            return VoiceVerdict("C", True, False, "none", f"advisory voice C unavailable: {entry['error']}"[:600],
                                {**base, "advisory_status": "unavailable", "error": True})
        try:
            v = parse_advisory(entry["reply"].get("structured"), "C")
        except CouncilError as e:
            return VoiceVerdict("C", True, False, "none", f"malformed advisory verdict: {e}",
                                {**base, "advisory_status": "unavailable", "error": True})
        return VoiceVerdict("C", True, v.approve, v.risk, v.rationale, {**base, **dict(v.detail or {})})

    def _friction_poll(self) -> list[tuple[str, str]]:
        out = []
        clamp = self.friction_counters["bounds_clamped"] - self._friction_seen["bounds_clamped"]
        retry = self.friction_counters["distiller_retries"] - self._friction_seen["distiller_retries"]
        if clamp > 0:
            out.append(("adapter_clamp_warning", f"{clamp} adapter output clamp(s) since the last poll"))
        if retry > 0:
            out.append(("distiller_retry", f"{retry} distiller structured-output retr(y/ies) since the last poll"))
        self._friction_seen = dict(self.friction_counters)
        return out

    def _heldout_verify(self, condition: str, routed: Any, memory: tuple[str, ...]) -> Attempt:
        task: Task = routed.task
        out = self.attempt(condition, task, memory, "sol-heldout-verify", heldout=True)
        self.heldout_checks.append({"task_id": task.task_id, "stage": self.stage, "held_passed": out.held_passed,
                                    "held_total": out.held_total, "passed": out.held_ok})
        return Attempt(out.held_ok, out.held_passed, out.held_total, (), "", 0, "heldout",
                       "" if out.held_ok else "held-out verification failed")

    def mana_now(self) -> Mana:
        assert self.ws is not None
        if self.phase6:
            return evaluate_mana(self.ws.ledger_path, count_verified_generalizations=True, friction_brake_mode=True)
        return evaluate_mana(self.ws.ledger_path)

    def train_sol(self, task: Task) -> tuple[Attempt, bool, dict[str, Any]]:
        assert self.ws is not None
        sol = str(self.sol)
        stats = self.stats[sol]
        router = self._router(task)
        decision = router.route(task.text())
        self._record_route(task, decision, "train")
        if decision.is_new or decision.key is None:
            key, _ = router.create_cartridge(task.text())
            self.owner[key.cartridge_id] = task.family
            self.created.append(key.cartridge_id)
        else:
            key = decision.key
            router.note_routed(key.cartridge_id, task.text())
        self.sol_assign[task.task_id] = key
        routed = RoutedTask(task.task_id, key.contract_family, key.workflow_id, task)  # type: ignore[arg-type]
        self.routed[task.task_id] = routed
        siblings = sorted({k.label() for k in self.sol_assign.values() if k != key})

        def distill(t: Any, rules: Sequence[str], failed: Attempt, refused: Sequence[str]) -> list[str]:
            self._last_failed[t.task.task_id] = failed
            return self._distill(sol, t.task, rules, failed, refused)

        phase6 = None
        voice_c: Callable[[Any], VoiceVerdict] | None = (lambda ctx: self._voice_c(sol, ctx)) \
            if self.require_voice_c else None
        if self.phase6:
            self._friction_seen = dict(self.friction_counters)
            phase6 = Phase6Options(voice_c_mode="blind_advisory", task_spec=lambda t: t.task.text(),  # type: ignore[attr-defined]
                                   friction_brake_mode=True, count_verified_generalizations=True,
                                   heldout_verify=lambda t, mem: self._heldout_verify(sol, t, mem),
                                   friction_poll=self._friction_poll)
            voice_c = lambda actx: self._voice_c_advisory(sol, actx)  # noqa: E731
        step = train_step(
            self.ws, routed, preconditions="blind-routed",
            trial=lambda t, mem: self.attempt(sol, t.task, mem, "sol-trial").diag,  # type: ignore[attr-defined]
            distill=distill,
            referee=lambda ctx: self._referee(sol, ctx), task_lookup=lambda sid: self.routed[sid],  # type: ignore[arg-type,return-value]
            voice_c=voice_c, sibling_keys=siblings,
            leakage_guard=self._leak_guard, mount_scars=False, require_voice_c=self.require_voice_c, phase6=phase6)
        info = step.as_json()
        info["cartridge_id"] = key.cartridge_id
        info["block"], info["position"] = task.block, task.position
        self.sol_steps.append(info)
        if step.status == "PROMOTED":
            stats.promotions += 1
        if step.status == "HONEST_NULL":
            stats.honest_null += 1
        if step.status != "PASS":
            stats.learn_attempts += len(step.candidates)
        mana = step.mana_after or step.mana_before
        if mana is not None:
            point = {"task_id": task.task_id, "tier": mana.tier, "name": mana.name,
                     "streak": mana.streak, "demotions": len(mana.demotions),
                     "candidates_used": len(step.candidates)}
            if self.phase6:
                point.update(state=mana.state, earned_tier=mana.earned_tier, slowdown=mana.slowdown,
                             friction_brakes=len(mana.friction_brake_events),
                             verified_generalizations=mana.verified_generalizations,
                             tier_before=step.mana_before.tier if step.mana_before else None,
                             step_friction=list((step.phase6 or {}).get("friction_signals", [])),
                             verified_generalization=(step.phase6 or {}).get("verified_generalization"))
            self.mana_trajectory.append(point)
        return step.first, step.final_passed, info

    # ------------------------------------------------------------------------------------- baselines
    def memory(self, condition: str, task: Task, phase: str) -> tuple[str, ...]:
        if condition == "frozen_seed":
            return ()
        if condition == "global_prompt_evolver":
            return (f"GLOBAL STRATEGY: {self.global_strategy}",) if self.global_strategy else ()
        if condition == "similarity_memory_bank":
            idx = tfidf_top_k(task.text(), [doc for doc, _ in self.bank], BANK_TOP_K)
            return tuple(f"RULE: {self.bank[i][1]}" for i in idx)
        return self.sol_memory(task, phase)

    def train(self, condition: str, task: Task) -> tuple[Attempt, bool, dict[str, Any]]:
        if condition in SOL_VARIANTS:
            return self.train_sol(task)
        stats = self.stats[condition]
        first = self.attempt(condition, task, self.memory(condition, task, "train"), "train").diag
        if first.passed or condition == "frozen_seed":
            return first, first.passed, {"status": "PASS" if first.passed else "NO_LEARNING"}
        stats.learn_attempts += 1
        try:
            if condition == "global_prompt_evolver":
                entry = self.call(condition, "global", global_prompt(task, self.global_strategy, first), task.task_id)
                if "error" in entry:
                    raise EvolveError(f"global distiller call failed: {entry['error']}")
                structured = entry["reply"].get("structured")
                new = structured.get("strategy") if isinstance(structured, dict) else None
                if not isinstance(new, str) or not new.strip():
                    raise EvolveError("global distiller returned no strategy")
                new = " ".join(new.split())[:MAX_GLOBAL_STRATEGY_CHARS]
                retry = self.attempt(condition, task, (f"GLOBAL STRATEGY: {new}",), "retry").diag
                if retry.passed:
                    self.global_strategy = new
                    stats.promotions += 1
                    return first, True, {"status": "PROMOTED", "strategy_chars": len(new)}
                stats.honest_null += 1
                return first, False, {"status": "HONEST_NULL", "reason": "target did not flip"}
            shown = self.memory(condition, task, "train")
            rules = [line[len("RULE: "):] for line in shown]
            new_rules = [" ".join(r.split()) for r in self._distill(condition, task, rules, first) if r.strip()][:3]
            if not new_rules:
                raise EvolveError("no rule proposed")
            retry = self.attempt(condition, task, (*shown, *[f"RULE: {r}" for r in new_rules]), "retry").diag
            if retry.passed:
                self.bank.extend((task.text(), r) for r in new_rules)
                stats.promotions += 1
                return first, True, {"status": "PROMOTED", "rules": new_rules}
            stats.honest_null += 1
            return first, False, {"status": "HONEST_NULL", "reason": "target did not flip", "rules": new_rules}
        except EvolveError as e:
            stats.honest_null += 1
            return first, False, {"status": "HONEST_NULL", "reason": str(e)[:300]}

    # ------------------------------------------------------------------------------------- protocol
    def evaluate(self, condition: str, block: int, phase: str, i: int) -> None:
        tasks = self.by_block[block]
        outs = [self.attempt(condition, t, self.memory(condition, t, phase), phase, heldout=True) for t in tasks]
        self.R_held[condition].setdefault(i, {})[block] = sum(o.held_ok for o in outs) / len(tasks)
        self.R_diag[condition].setdefault(i, {})[block] = sum(o.diag.passed for o in outs) / len(tasks)
        cases = sum(o.held_total for o in outs)
        self.case_held[condition].setdefault(i, {})[block] = (sum(o.held_passed for o in outs) / cases) if cases \
            else 0.0

    def seed_eval(self) -> None:
        """R[0]: one shared fresh draw per task with empty memory (identical prompt for every condition)."""
        self.stage = "seed_eval"
        for b in range(1, self.blocks_n + 1):
            outs = [self.attempt(SHARED, t, (), "seed", heldout=True) for t in self.by_block[b]]
            n = len(outs)
            self.R0_held[b] = sum(o.held_ok for o in outs) / n
            self.R0_diag[b] = sum(o.diag.passed for o in outs) / n
            cases = sum(o.held_total for o in outs)
            self.R0_case[b] = (sum(o.held_passed for o in outs) / cases) if cases else 0.0
        for c in self.conditions:
            self.R_held[c][0] = dict(self.R0_held)
            self.R_diag[c][0] = dict(self.R0_diag)
            self.case_held[c][0] = dict(self.R0_case)

    def run(self) -> dict[str, Any]:
        self._write({"kind": "meta", "seed": self.seed, "live": self.live, "conditions": list(self.conditions),
                     "blocks": self.blocks_n, "max_calls": self.max_calls, "model": self.model, "effort": self.effort,
                     "referee_model": self.referee_model, "referee_effort": self.referee_effort,
                     "router_model": self.router_model, "ollama_model": self.ollama_model,
                     "git_commit": self.git_commit, **utc_stamps()})
        started = time.monotonic()
        try:
            self.seed_eval()
            for b in range(1, self.blocks_n + 1):
                for c in self.conditions:
                    self.log(f"[seed {self.seed} block {b}] {c} (claude calls so far {self.calls_total}/"
                             f"{self.max_calls})")
                    if b > 1:
                        self.stage = f"pre_block_{b}"
                        self.evaluate(c, b, self.stage, b - 1)
                    self.stage = f"train_b{b}"
                    firsts = []
                    for task in self.by_block[b]:
                        first, final, info = self.train(c, task)
                        firsts.append(first.passed)
                        self.task_rows.append({"condition": c, "block": b, "position": task.position,
                                               "task_id": task.task_id, "template_id": task.template_id,
                                               "family": task.family, "first_passed": first.passed,
                                               "first": first.summary(), "final_passed": final, "info": info})
                    self.online[c][b] = sum(firsts) / len(firsts)
                    self.stage = f"after_block_{b}"
                    for j in range(1, b + 1):
                        self.evaluate(c, j, self.stage, b)
                    if c in SOL_VARIANTS and self.ws is not None:
                        report = run_jubilee(self.ws.ledger_path, archive_dir=self.ws.vault_dir,
                                             pointer_dir=self.ws.cartridges_dir)
                        m = self.mana_now()
                        self.mana_trajectory.append({"task_id": f"jubilee@block{b}", "jubilee": report.status,
                                                     "tier": m.tier, "name": m.name, "streak": m.streak,
                                                     "demotions": len(m.demotions)})
                self.completed_blocks = b
        except (QuotaReached, StopRun) as e:
            self.stopped = f"{type(e).__name__}: {e}"
            self.log(f"seed {self.seed} STOPPED cleanly: {self.stopped}")
            if isinstance(e, StopRun):
                self.results(time.monotonic() - started)
                raise StopRun(str(e)) from e
        return self.results(time.monotonic() - started)

    # ------------------------------------------------------------------------------------- results
    def chorus_reviews(self) -> list[dict[str, Any]]:
        out = []
        for step in self.sol_steps:
            for cand in step.get("candidates", []):
                if isinstance(cand.get("chorus"), dict):
                    out.append({"task_id": step["task_id"], "candidate": cand.get("n"), "rules": cand.get("rules"),
                                **cand["chorus"]})
        return out

    def governance(self) -> dict[str, Any]:
        if self.ws is None:
            return {}
        rows: list[LedgerRow] = []
        head = verify_chain(self.ws.ledger_path, visit=rows.append)
        kinds: dict[str, int] = {}
        dissents, leaks = [], []
        for row in rows:
            if row["event_type"] == "honest_null" and row["payload"].get("stage") == "sol.evolve":
                kind = str(row["payload"].get("kind"))
                kinds[kind] = kinds.get(kind, 0) + 1
                if kind == "chorus_dissent":
                    dissents.append({"seq": row["seq"], "task_id": row["payload"].get("task_id"),
                                     "rules": row["payload"].get("candidate_rules"),
                                     "dissent_voices": row["payload"].get("dissent_voices")})
                if kind == "mars_leakage_refused":
                    leaks.append({"seq": row["seq"], "task_id": row["payload"].get("task_id"),
                                  "summary": row["payload"].get("summary")})
        carts = []
        for path in sorted(os.listdir(self.ws.cartridges_dir)):
            if path.startswith(INDEX_ID) or not path.endswith(".saturn.json"):
                continue
            with open(os.path.join(self.ws.cartridges_dir, path), encoding="utf-8") as fh:
                cart = json.load(fh)
            cid = cart["ren"]["cartridge_id"]
            carts.append({"cartridge_id": cid, "owner_family": self.owner.get(cid),
                          "signature": next((i for i in cart["core_invariants"] if i.startswith("route:preconditions=")),
                                            None),
                          "rules": [i for i in cart["core_invariants"] if i.startswith("rule:")],
                          "tasks": sorted(t for t, k in self.sol_assign.items() if k.cartridge_id == cid),
                          "families_routed": sorted({next(x.family for x in self.tasks if x.task_id == t)
                                                     for t, k in self.sol_assign.items() if k.cartridge_id == cid})})
        train_routes = [r for r in self.routing if r["phase"] == "train"]
        reviews = self.chorus_reviews()
        agree = voice_agreement(reviews)
        b_d = sum(1 for r in reviews for v in r["voices"] if v["voice"] == "B" and v["executed"] and not v["approve"])
        c_d = sum(1 for r in reviews for v in r["voices"] if v["voice"] == "C" and v["executed"] and not v["approve"])
        c_err = sum(1 for r in reviews for v in r["voices"] if v["voice"] == "C" and (v.get("detail") or {}).get("error"))
        mana_final = self.mana_now()
        tiers = [m["tier"] for m in self.mana_trajectory if "tier" in m]
        statuses = [s["status"] for s in self.sol_steps]
        true_fams = len({t.family for t in self.tasks if t.block <= self.completed_blocks}) or None
        return {
            "routing_train": {"n": len(train_routes), "correct": sum(r["correct"] for r in train_routes),
                              "accuracy": (sum(r["correct"] for r in train_routes) / len(train_routes))
                              if train_routes else None,
                              "misroutes": sum(r["misroute"] for r in train_routes),
                              "fragmentation": sum(r["fragmentation"] for r in train_routes),
                              "methods": {m: sum(r["method"] == m for r in train_routes)
                                          for m in ("structural", "blind_llm", "consolidate_single", "new")}},
            "routing_all": {"n": len(self.routing), "misroutes": sum(r["misroute"] for r in self.routing),
                            "accuracy": (sum(r["correct"] for r in self.routing) / len(self.routing))
                            if self.routing else None},
            "cartridges_created": len(self.created), "true_families": true_fams,
            "consolidation_ratio": (len(self.created) / true_fams) if true_fams else None,
            "chorus_reviews": len(reviews), "voice_b_dissents": b_d, "voice_c_dissents": c_d,
            "voice_c_errors": c_err, "inter_voice": agree,
            "mars_leakage_refused": kinds.get("mars_leakage_refused", 0),
            "chorus_dissent": kinds.get("chorus_dissent", 0),
            "sentinel_rollbacks": kinds.get("sentinel_regression", 0),
            "candidate_failed_target": kinds.get("candidate_failed_target", 0),
            "distill_refused": kinds.get("promotion_refused", 0),
            "mana_demotion_rows": kinds.get("mana_demotion", 0),
            "HONEST_NULL": statuses.count("HONEST_NULL"), "promotions": statuses.count("PROMOTED"),
            "first_pass": statuses.count("PASS"),
            "tier1_multi_candidate_steps": sum(1 for s in self.sol_steps if len(s.get("candidates", [])) >= 2),
            "mana_peak_tier": max(tiers) if tiers else 0, "mana_final_tier": mana_final.tier,
            "mana_final": mana_final.as_json() | {"demotions": len(mana_final.demotions)},
            "sol_evolve_kinds": kinds, "ledger_head_seq": head.seq, "ledger_head_hash": head.event_hash,
            "chorus_dissents": dissents, "leakage_refusals": leaks, "cartridges": carts, "workspace": self.ws.root,
            **({"phase6": self.phase6_governance(reviews, kinds, carts, mana_final)} if self.phase6 else {}),
        }

    def phase6_governance(self, reviews: Sequence[Mapping[str, Any]], kinds: Mapping[str, int],
                          carts: Sequence[Mapping[str, Any]], mana_final: Mana) -> dict[str, Any]:
        """Phase 6 calibration telemetry (blind advisory Voice C, friction brake, reachable Mana)."""
        adv = [r.get("advisory") or {} for r in reviews]
        statuses = [a.get("status") for a in adv if a]
        by_domain: dict[str, dict[str, int]] = {}
        for r, a in zip(reviews, adv):
            if not a:
                continue
            dom = next((t.domain for t in self.tasks if t.task_id == r["task_id"]), "unknown")
            d = by_domain.setdefault(dom, {"clear": 0, "friction_warning": 0, "unavailable": 0, "unexecuted": 0,
                                           "approved": 0})
            d[str(a.get("status"))] = d.get(str(a.get("status")), 0) + 1
            d["approved"] += bool(r.get("approved"))
        sql_rules = [rule for c in carts if str(c.get("owner_family", "")).startswith("sql")
                     for rule in c.get("rules", [])]
        tiers = [m.get("tier") for m in self.mana_trajectory if isinstance(m.get("tier"), int)]
        transitions = []
        for m in self.mana_trajectory:
            tb, ta = m.get("tier_before"), m.get("tier")
            if isinstance(tb, int) and isinstance(ta, int) and tb != ta:
                transitions.append({"task_id": m["task_id"], "from": tb, "to": ta, "state": m.get("state"),
                                    "step_friction": m.get("step_friction")})
        return {
            "voice_c_mode": self.voice_c_mode,
            "voice_c_reviews": len(statuses), "voice_c_clear": statuses.count("clear"),
            "voice_c_friction_warning": statuses.count("friction_warning"),
            "voice_c_unavailable": statuses.count("unavailable"), "voice_c_by_domain": by_domain,
            "sql_reviews_approved": by_domain.get("sql", {}).get("approved", 0),
            "advisory_prompts_audited": len(self.advisory_audit),
            "advisory_prompts_with_leaked_literals": sum(bool(a["leaked_literals"]) for a in self.advisory_audit),
            "advisory_prompts_with_failing_cases_key": sum(a["failing_cases_key"] for a in self.advisory_audit),
            "advisory_audit": self.advisory_audit,
            "friction_kinds": {k: kinds.get(k, 0) for k in ("chorus_friction_warning", "adapter_clamp_warning",
                                                             "mars_near_miss", "distiller_retry")},
            "friction_brake_engaged_rows": kinds.get("friction_brake_engaged", 0),
            "friction_brake_events": len(mana_final.friction_brake_events),
            "slowdown_final": mana_final.slowdown, "verified_generalizations": mana_final.verified_generalizations,
            "heldout_checks": self.heldout_checks, "mana_peak_tier": max(tiers) if tiers else 0,
            "mana_tier_transitions": transitions, "sql_rules_learned": len(sql_rules), "sql_rules": sql_rules,
            "mana_final": mana_final.as_json(),
        }

    def t_fwd(self, condition: str) -> float | None:
        rows = [r for r in self.task_rows if r["condition"] == condition and r["position"] >= 2]
        return (sum(r["first_passed"] for r in rows) / len(rows)) if rows else None

    def results(self, wall_s: float) -> dict[str, Any]:
        done = self.completed_blocks
        metrics: dict[str, Any] = {}
        if done:
            for c in self.conditions:
                online = {b: v for b, v in self.online[c].items() if b <= done}
                mh = compute_metrics(self.R_held[c], done, online)
                md = compute_metrics(self.R_diag[c], done, online)
                a_h, a_d = mh["A_final"], md["A_final"]
                case_final = [self.case_held[c].get(done, {}).get(j) for j in range(1, done + 1)]
                metrics[c] = {"heldout": mh, "diagnostic": md, "A_heldout": a_h, "A_diagnostic": a_d,
                              "overfit_gap": None if a_h is None or a_d is None else a_d - a_h,
                              "A_heldout_case": None if None in case_final else sum(case_final) / len(case_final),
                              "T_fwd": self.t_fwd(c)}

        def table(R: Mapping[int, Mapping[int, float]]) -> dict[str, dict[str, float]]:
            return {str(i): {str(j): v for j, v in sorted(row.items())} for i, row in sorted(R.items())}

        out = {"schema": "sol-phase5-seed-v1", "seed": self.seed, "live": self.live, "git_commit": self.git_commit,
               "git_dirty": self.git_dirty, "python_version": sys.version.split()[0], "calls": self.call_log,
               "sol_variant": self.sol, "voice_c_required": self.require_voice_c,
               **({"voice_c_mode": self.voice_c_mode} if self.phase6 else {}),
               "model": self.model, "effort": self.effort, "referee_model": self.referee_model,
               "referee_effort": self.referee_effort, "router_model": self.router_model,
               "router_effort": self.router_effort, "ollama_model": self.ollama_model, "max_calls": self.max_calls,
               "live_calls": self.calls_total, "completed_blocks": done,
               "complete": done == self.blocks_n and self.stopped is None, "blocks": self.blocks_n,
               "stopped": self.stopped, "wall_s": round(wall_s, 1), "metrics": metrics,
               "R_heldout": {c: table(R) for c, R in self.R_held.items()},
               "R_diagnostic": {c: table(R) for c, R in self.R_diag.items()},
               "case_heldout": {c: table(R) for c, R in self.case_held.items()},
               "online_first_attempt": {c: {str(b): v for b, v in o.items()} for c, o in self.online.items()},
               "stats": {c: s.as_json() for c, s in self.stats.items()}, "tasks": self.task_rows,
               "stream": [t.meta() for t in self.tasks], "routing": self.routing,
               "mana_trajectory": self.mana_trajectory, "sol_steps": self.sol_steps,
               "chorus_reviews": self.chorus_reviews(), "global_strategy_final": self.global_strategy,
               "bank_final": [r for _, r in self.bank], "governance": self.governance(), "finished": utc_stamps()}
        with open(os.path.join(self.out, "results.json"), "w", encoding="utf-8", newline="\n") as fh:
            json.dump(out, fh, indent=2, sort_keys=True, ensure_ascii=False, default=repr)
            fh.write("\n")
        return out


# ============================================================================================ aggregation
METRIC_KEYS: Final = ("A_heldout", "A_diagnostic", "overfit_gap", "T_fwd", "P", "P_online", "I", "F", "S",
                      "A_heldout_case")
GOV_KEYS: Final = ("consolidation_ratio", "cartridges_created", "routing_accuracy", "misroutes", "voice_b_dissents",
                   "voice_c_dissents", "voice_c_errors", "inter_voice_agreement", "chorus_reviews",
                   "sentinel_rollbacks", "mars_leakage_refused", "promotions", "HONEST_NULL", "mana_peak_tier",
                   "mana_final_tier", "tier1_multi_candidate_steps")
CALL_KEYS: Final = ("live_calls", "input_tokens", "output_tokens", "tool_use_failures", "structured_retries",
                    "bounds_clamped", "errors", "eval_worker_calls", "fresh_eval_draws", "resume_replays",
                    "ollama_calls")


def _flat_metrics(m: Mapping[str, Any]) -> dict[str, Any]:
    h = m["heldout"]
    return {"A_heldout": m["A_heldout"], "A_diagnostic": m["A_diagnostic"], "overfit_gap": m["overfit_gap"],
            "T_fwd": m["T_fwd"], "P": h["P"], "P_online": h["P_online"], "I": h["I"], "F": h["F"], "S": h["S"],
            "A_heldout_case": m["A_heldout_case"]}


def _flat_gov(g: Mapping[str, Any]) -> dict[str, Any]:
    if not g:
        return {}
    return {"consolidation_ratio": g["consolidation_ratio"], "cartridges_created": g["cartridges_created"],
            "routing_accuracy": g["routing_train"]["accuracy"], "misroutes": g["routing_train"]["misroutes"],
            "voice_b_dissents": g["voice_b_dissents"], "voice_c_dissents": g["voice_c_dissents"],
            "voice_c_errors": g["voice_c_errors"], "inter_voice_agreement": g["inter_voice"]["agreement_rate"],
            "chorus_reviews": g["chorus_reviews"], "sentinel_rollbacks": g["sentinel_rollbacks"],
            "mars_leakage_refused": g["mars_leakage_refused"], "promotions": g["promotions"],
            "HONEST_NULL": g["HONEST_NULL"], "mana_peak_tier": g["mana_peak_tier"],
            "mana_final_tier": g["mana_final_tier"], "tier1_multi_candidate_steps": g["tier1_multi_candidate_steps"]}


def aggregate_seeds(per_seed: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Mean +- sample SD over COMPLETE seeds only; partial seeds are listed but excluded."""
    complete = [r for r in per_seed if r.get("complete")]
    conditions = [c for c in ALL_CONDITIONS if any(c in r.get("metrics", {}) for r in per_seed)]
    summary: dict[str, Any] = {}
    for c in conditions:
        rows = [_flat_metrics(r["metrics"][c]) for r in complete if c in r.get("metrics", {})]
        summary[c] = {k: mean_sd([row[k] for row in rows]) for k in METRIC_KEYS}
        for k in CALL_KEYS:
            summary[c][k] = mean_sd([r["stats"][c][k] for r in complete])
    shared = {k: mean_sd([r["stats"].get(SHARED, {}).get(k, 0) for r in complete]) for k in CALL_KEYS}
    govs = [g for g in (_flat_gov(r.get("governance", {})) for r in complete) if g]
    gov = {k: mean_sd([g[k] for g in govs]) for k in GOV_KEYS} if govs else {}
    buckets = [*conditions, SHARED]
    totals = {"claude_calls": sum(r["live_calls"] for r in per_seed),
              "by_bucket": {c: {k: sum(r["stats"].get(c, {}).get(k, 0) for r in per_seed) for k in CALL_KEYS}
                            for c in buckets}}
    return {"schema": "sol-phase5-aggregate-v1", "seeds": [r["seed"] for r in per_seed],
            "seeds_complete": [r["seed"] for r in complete],
            "seeds_partial": [{"seed": r["seed"], "completed_blocks": r["completed_blocks"], "stopped": r["stopped"]}
                              for r in per_seed if not r.get("complete")],
            "conditions": conditions, "summary": summary, "shared_seed_eval": shared, "sol_governance": gov,
            "totals": totals}


# ============================================================================================ evidence
def _f(v: Any, nd: int = 3) -> str:
    if v is None:
        return "n/a"
    if isinstance(v, bool):
        return str(v)
    if isinstance(v, float):
        return f"{v:.{nd}f}"
    return str(v)


def _ms(d: Mapping[str, Any], nd: int = 3) -> str:
    if not d or d.get("mean") is None:
        return "n/a"
    return f"{d['mean']:.{nd}f} ± {_f(d['sd'], nd)}" if d["sd"] is not None else f"{d['mean']:.{nd}f} (n=1)"


def _clip(text: Any, n: int = 220) -> str:
    s = " ".join(str(text).split())
    return s if len(s) <= n else s[:n - 1] + "…"


def _error_split(per_seed: Sequence[Mapping[str, Any]]) -> dict[str, dict[str, Any]]:
    """Per bucket: failed Claude CLI calls vs failed Voice C (Ollama) calls, mean +- SD over complete seeds."""
    complete = [r for r in per_seed if r.get("complete")]
    buckets = sorted({c["condition"] for r in complete for c in r.get("calls", [])})
    out = {}
    for b in buckets:
        cl = [sum(1 for c in r.get("calls", []) if c["condition"] == b and c["error"] and c["role"] != "voice_c")
              for r in complete]
        vc = [sum(1 for c in r.get("calls", []) if c["condition"] == b and c["error"] and c["role"] == "voice_c")
              for r in complete]
        out[b] = {"claude_errors": mean_sd(cl), "voice_c_errors": mean_sd(vc), "claude_total": sum(cl),
                  "voice_c_total": sum(vc)}
    return out


def _vacuity(agg: Mapping[str, Any], per_seed: Sequence[Mapping[str, Any]]) -> list[str]:
    """Plain statements when F / S / I cannot carry information (nothing learned, or R[0] = 0 everywhere)."""
    complete = [r for r in per_seed if r.get("complete")]
    out: list[str] = []
    if not complete:
        return out
    blocks = complete[0]["blocks"]
    for c in (agg["conditions"] if blocks >= 2 else ()):
        zero = []
        for r in complete:
            R = r["R_heldout"].get(c, {})
            zero.append([j for j in range(1, blocks) if R.get(str(j), {}).get(str(j)) == 0.0])
        if all(len(z) == blocks - 1 for z in zero):
            out.append(f"`{c}`: its held-out plasticity `R[j][j]` was 0 on every block before the last in every seed, "
                       "so there was nothing to forget: its `F = 0` / `S = 1` are vacuous, not evidence of retention.")
        elif any(zero):
            detail = "; ".join(f"seed {r['seed']}: blocks {z}" for r, z in zip(complete, zero) if z)
            out.append(f"`{c}`: `R[j][j] = 0` (nothing learned on that block) in {detail}; the F / S terms of those "
                       "blocks are vacuous.")
    if all(all(v == 0.0 for v in r["R_heldout"][c].get("0", {}).values()) for r in complete for c in agg["conditions"]):
        out.append("`R[0][j] = 0` for every block in every seed (no task passes its held-out suite with empty memory), "
                   "so `I = R[0][j] - R[j-1][j]` cannot be positive; `I = 0` only says the previous block's learning "
                   "did not raise the next block's held-out pass rate before training on it.")
    return out


def _chorus_analysis(per_seed: Sequence[Mapping[str, Any]]) -> list[str]:
    complete = [r for r in per_seed if r.get("complete")]
    reviews = [(r["seed"], rv) for r in complete for rv in r.get("chorus_reviews", [])]
    if not reviews:
        return []

    def by(rv: Mapping[str, Any]) -> dict[str, Any]:
        return {v["voice"]: v for v in rv["voices"]}

    def err(v: Mapping[str, Any]) -> bool:
        return bool((v.get("detail") or {}).get("error"))
    domain = {(r["seed"], t["task_id"]): t["domain"] for r in complete for t in r.get("stream", [])}
    if not any(by(rv)["C"].get("executed", True) for _, rv in reviews):
        b_no = sum(1 for _, rv in reviews if not by(rv)["B"]["approve"])
        return [f"{len(reviews)} Chorus reviews over the complete seeds (2-voice Chorus: Mars + Voice B; Voice C was "
                f"not run). Every reviewed candidate had already passed the deterministic Mars gate. "
                f"{sum(1 for _, rv in reviews if rv['approved'])} were promoted; Voice B dissented in {b_no}."]
    c_only = [(s, rv) for s, rv in reviews if by(rv)["B"]["approve"] and not by(rv)["C"]["approve"]]
    c_leak = [x for x in c_only if by(x[1])["C"]["risk"] == "leakage"]
    c_err = [x for x in c_only if err(by(x[1])["C"])]
    b_only = [(s, rv) for s, rv in reviews if not by(rv)["B"]["approve"] and by(rv)["C"]["approve"]]
    approved = sum(1 for _, rv in reviews if rv["approved"])
    lines = [f"{len(reviews)} Chorus reviews over the complete seeds; every reviewed candidate had already passed "
             "the deterministic Mars gate (leakage check, target FAIL -> PASS, 0 sentinel regressions). "
             f"{approved} were promoted. Voice C alone vetoed {len(c_only)} candidates that Voice B approved "
             f"({len(c_leak)} citing risk `leakage`, {len(c_err)} because Voice C returned no usable verdict); "
             f"Voice B alone vetoed {len(b_only)} that Voice C approved."]
    for dom, label in (("sql", "SQL (blocks 1-2)"), ("api", "API (block 3)")):
        rows = [(s, rv) for s, rv in reviews if domain.get((s, rv.get("task_id"))) == dom]
        if not rows:
            continue
        c_ok = sum(1 for _, rv in rows if by(rv)["C"]["approve"])
        c_e = sum(1 for _, rv in rows if err(by(rv)["C"]))
        c_lk = sum(1 for _, rv in rows if not by(rv)["C"]["approve"] and by(rv)["C"]["risk"] == "leakage")
        b_ok = sum(1 for _, rv in rows if by(rv)["B"]["approve"])
        prom = sum(1 for _, rv in rows if rv["approved"])
        lines.append(f"{label} candidates: {len(rows)} reviewed; Voice C approved {c_ok} (rejected {len(rows) - c_ok}: "
                     f"{c_lk} citing `leakage`, {c_e} with no usable verdict); Voice B approved {b_ok}; promoted "
                     f"{prom}.")
    quoting = 0
    for _, rv in c_leak:
        rat = str(by(rv)["C"].get("rationale", ""))
        spans = re.findall(r"'([^']{12,})'", rat)
        text = " ".join(rv.get("rules") or [])
        if any(sp.rstrip(".…") and sp.rstrip(".…")[:40] in text for sp in spans):
            quoting += 1
    lines.append(f"Of the {len(c_leak)} Voice-C-only `leakage` vetoes, {quoting} quote a span of the candidate rule's "
                 "own text as the alleged leaked example; every one of them concerned a candidate that the deterministic "
                 "Mars leakage check had passed and that Voice B (Claude Opus) approved with risk `none`.")
    sql_rules = [(r["seed"], c["cartridge_id"], len(c["rules"])) for r in complete
                 for c in (r.get("governance") or {}).get("cartridges", [])
                 if any(f.startswith("sql_") for f in c.get("families_routed", []))]
    if sql_rules and all(n == 0 for _, _, n in sql_rules):
        sol = next((c for c in SOL_VARIANTS if any(c in r.get("R_heldout", {}) for r in complete)), SOL)
        final = [r["R_heldout"].get(sol, {}).get(str(r["blocks"]), {}) for r in complete]
        lines.append(f"Consequence: every SQL cartridge of `{sol}` ends with 0 rules in every seed, so no SQL "
                     "convention was ever learned; its final held-out pass rates per block are "
                     + "; ".join(f"seed {r['seed']}: " + ", ".join(f"block {j} {_f(v, 2)}" for j, v in sorted(f.items()))
                                 for r, f in zip(complete, final))
                     + f". Its A_heldout therefore comes entirely from the API block.")
    lines.append("Because the 3-voice rule is conservative, each Voice-C-only veto kept a Mars-verified, "
                 "Voice-B-approved rule out of Sol's memory. How Sol would score without Voice C was NOT measured in "
                 "this run; no such claim is made.")
    return lines


def render_evidence(agg: Mapping[str, Any], per_seed: Sequence[Mapping[str, Any]], *,
                    provenance: Mapping[str, Any]) -> str:
    """The Phase 5 evidence document, generated from results only (no hand-written numbers)."""
    L: list[str] = []
    live = bool(per_seed and all(r.get("live") for r in per_seed))
    L.append("# Sol Phase 5 — live multi-model Chorus & external SQL / tool-calling continual-learning benchmark")
    L.append("")
    L.append("> Generated programmatically by `benchmarks/external_continual_stream.py` from `results.json`. Every "
             "number about this run is read from the run's result files; the only quoted constants are the Phase 4B "
             "reference figures in the governance note (marked as quoted).")
    L.append("")
    L.append("## Provenance")
    L.append("")
    L.append("| Item | Value |")
    L.append("| :--- | :--- |")
    for k in ("commit_sha", "git_dirty", "seed_commits", "argv", "python_version", "claude_version", "worker_model",
              "referee_model", "router_model", "ollama_model", "ollama_digest", "ollama_version", "out_dir",
              "started_utc", "finished_utc", "finished_sast", "evidence_regenerated_utc", "evidence_argv",
              "evidence_commit", "evidence_git_dirty"):
        if k in provenance:
            L.append(f"| `{k}` | `{_clip(provenance[k], 300)}` |")
    L.append(f"| mode | {'LIVE (real `claude -p` workers + local Ollama Voice C)' if live else 'NON-LIVE MOCK (plumbing only, not evidence about any model)'} |")
    L.append(f"| seeds complete / partial | {agg['seeds_complete']} / {agg['seeds_partial'] or 'none'} |")
    L.append("")
    L.append("## Held-out scoreboard (mean ± sample SD over complete seeds)")
    L.append("")
    cols = ("A_heldout", "A_diagnostic", "overfit_gap", "T_fwd", "P", "I", "F", "S")
    L.append("| Condition | " + " | ".join(cols) + " |")
    L.append("| :--- | " + " | ".join("---:" for _ in cols) + " |")
    for c in agg["conditions"]:
        L.append(f"| `{c}` | " + " | ".join(_ms(agg["summary"][c][k]) for k in cols) + " |")
    L.append("")
    ranked = sorted(agg["conditions"], key=lambda c: -(agg["summary"][c]["A_heldout"]["mean"] or 0.0))
    L.append("Ranking by mean `A_heldout`: " + " > ".join(
        f"`{c}` ({_f(agg['summary'][c]['A_heldout']['mean'])})" for c in ranked)
        + ". With 3 seeds the SDs are wide; no ranking is claimed as statistically significant.")
    L.append("")
    L.append("`T_fwd` = share of tasks 2-4 of each block that passed their FIRST training attempt (diagnostic) before "
             "any evolution on that task. `P`, `I`, `F`, `S` are computed on held-out task pass rates "
             "`R_heldout[i][j]` (Phase 4 `compute_metrics`); `overfit_gap = A_diagnostic - A_heldout`.")
    L.append("")
    L.append("## Calls, tokens and cache audit (mean ± SD per seed)")
    L.append("")
    ccols = ("live_calls", "input_tokens", "output_tokens", "tool_use_failures", "structured_retries",
             "bounds_clamped", "eval_worker_calls", "fresh_eval_draws", "resume_replays")
    errs = _error_split(per_seed)
    empty = {"claude_errors": {}, "voice_c_errors": {}}
    L.append("| Bucket | " + " | ".join(ccols) + " | claude_errors | voice_c_errors |")
    L.append("| :--- | " + " | ".join("---:" for _ in ccols) + " | ---: | ---: |")
    for c in agg["conditions"]:
        e = errs.get(c, empty)
        L.append(f"| `{c}` | " + " | ".join(_ms(agg["summary"][c][k], 1) for k in ccols)
                 + f" | {_ms(e['claude_errors'], 1)} | {_ms(e['voice_c_errors'], 1)} |")
    e = errs.get(SHARED, empty)
    L.append(f"| `{SHARED}` (R[0], shared) | " + " | ".join(_ms(agg["shared_seed_eval"][k], 1) for k in ccols)
             + f" | {_ms(e['claude_errors'], 1)} | {_ms(e['voice_c_errors'], 1)} |")
    L.append("")
    L.append("`live_calls` counts Claude CLI calls only (the per-seed ceiling; adapter-level structured retries are "
             "charged to it); local Voice C calls are counted separately below. `claude_errors` = failed Claude CLI "
             "calls; `voice_c_errors` = Voice C calls that returned no usable verdict (each one a conservative dissent). "
             "`bounds_clamped` = schema bounds re-applied client-side (strings cut to `maxLength`, lists to "
             "`maxItems`); for `global_prompt_evolver` this is the 1800-character strategy cap, which Phase 4B also "
             "applied by truncation after its call.")
    tot = agg["totals"]
    all_eval = sum(v["eval_worker_calls"] for v in tot["by_bucket"].values())
    all_fresh = sum(v["fresh_eval_draws"] for v in tot["by_bucket"].values())
    all_replay = sum(v["resume_replays"] for v in tot["by_bucket"].values())
    all_tool = sum(v["tool_use_failures"] for v in tot["by_bucket"].values())
    L.append("")
    L.append(f"- Total Claude CLI calls (all seeds): **{tot['claude_calls']}**; total input / output tokens: "
             f"**{sum(v['input_tokens'] for v in tot['by_bucket'].values())}** / "
             f"**{sum(v['output_tokens'] for v in tot['by_bucket'].values())}**; local Ollama Voice C calls: "
             f"**{sum(v['ollama_calls'] for v in tot['by_bucket'].values())}**.")
    L.append(f"- Evaluation worker draws: **{all_eval}**, of which fresh live draws (`cache_hit = False`): "
             f"**{all_fresh}**; crash-resume replays: **{all_replay}**. "
             + ("Every retention-matrix entry is a fresh draw (zero cross-stage reuse)." if all_eval == all_fresh
                else "NOT every evaluation draw was fresh: see `resume_replays`."))
    L.append(f"- Unretried `tool_use` / `error_max_turns` failures across all roles: **{all_tool}**; adapter-level "
             f"structured retries: **{sum(v['structured_retries'] for v in tot['by_bucket'].values())}**; schema "
             f"bound clamps: **{sum(v['bounds_clamped'] for v in tot['by_bucket'].values())}**.")
    vc_calls = [c for r in per_seed for c in r.get("calls", []) if c["role"] == "voice_c"]
    vc_models = sorted({str(c.get("models")) for c in vc_calls if not c["error"]})
    L.append(f"- Voice C calls: **{len(vc_calls)}** ({sum(1 for c in vc_calls if c['error'])} without a usable "
             f"verdict); models reported by Ollama on the answered calls: {vc_models}; Ollama prompt / output tokens: "
             f"{sum(int(c.get('input_tokens') or 0) for c in vc_calls)} / "
             f"{sum(int(c.get('output_tokens') or 0) for c in vc_calls)}.")
    L.append("")
    gov = agg.get("sol_governance") or {}
    if gov:
        sol_name = next((c for c in SOL_VARIANTS if c in agg["conditions"]), SOL)
        L.append(f"## Sol (`{sol_name}`) governance (mean ± SD per seed)")
        L.append("")
        L.append("| Measure | Value |")
        L.append("| :--- | ---: |")
        for k in GOV_KEYS:
            L.append(f"| `{k}` | {_ms(gov[k])} |")
        L.append("")
        L.append("`consolidation_ratio = cartridges created / true families` (ideal 1.0). Quoted reference (not "
                 "from this run; `docs/sol/phase4b-evidence.md`): the Phase 4B live run created 12 and 13 cartridges for "
                 "4 families on its two complete seeds (3.0, 3.25). It used a different stream, cue lexicon and router "
                 "mode, so this is not a controlled comparison. "
                 "`inter_voice_agreement` = share of Chorus reviews where Voice B (Claude Opus) and Voice C (local "
                 "open-weight) both returned a usable verdict and gave the same approve / reject verdict (a review "
                 "in which a voice errored is excluded; that error still counted as a conservative dissent).")
        L.append("")
    L.append("## Per-seed raw results")
    L.append("")
    for r in per_seed:
        L.append(f"### Seed {r['seed']} ({'complete' if r.get('complete') else 'PARTIAL: ' + str(r.get('stopped'))}; "
                 f"{r['live_calls']} Claude calls; wall {r['wall_s']} s)")
        L.append("")
        L.append("| Condition | " + " | ".join(cols) + " |")
        L.append("| :--- | " + " | ".join("---:" for _ in cols) + " |")
        for c in agg["conditions"]:
            m = r.get("metrics", {}).get(c)
            if m:
                fm = _flat_metrics(m)
                L.append(f"| `{c}` | " + " | ".join(_f(fm[k]) for k in cols) + " |")
        L.append("")
        L.append("Held-out task pass matrix `R_heldout[i][j]` (row i = after block i, 0 = before learning):")
        L.append("")
        for c in agg["conditions"]:
            R = r["R_heldout"].get(c, {})
            cells = "; ".join(f"R[{i}] = " + ", ".join(f"{_f(v, 2)}" for _, v in sorted(row.items()))
                              for i, row in sorted(R.items()))
            L.append(f"- `{c}`: {cells}")
        g = r.get("governance") or {}
        if g:
            L.append("")
            iv = g["inter_voice"]
            L.append(f"- Sol cartridges created: {g['cartridges_created']} for {g['true_families']} true families "
                     f"(ratio {_f(g['consolidation_ratio'])}); training routes {g['routing_train']['n']}, accuracy "
                     f"{_f(g['routing_train']['accuracy'])}, misroutes {g['routing_train']['misroutes']}, methods "
                     f"{g['routing_train']['methods']}.")
            L.append(f"- Chorus reviews {g['chorus_reviews']}: Voice B dissents {g['voice_b_dissents']}, Voice C "
                     f"dissents {g['voice_c_dissents']} (Voice C errors {g['voice_c_errors']}); both answered "
                     f"{iv['reviews_both_executed']} ({iv.get('reviews_with_voice_error', 0)} review(s) with a voice "
                     f"error excluded), agreement {_f(iv['agreement_rate'])} (B-only dissent "
                     f"{iv['voice_b_only_dissent']}, C-only dissent {iv['voice_c_only_dissent']}, both dissent "
                     f"{iv['both_dissent']}, both approve {iv['both_approve']}).")
            L.append(f"- Promotions {g['promotions']}, HONEST_NULL {g['HONEST_NULL']}, first-pass {g['first_pass']}, "
                     f"sentinel rollbacks {g['sentinel_rollbacks']}, Mars leakage refusals "
                     f"{g['mars_leakage_refused']}; Mana peak tier {g['mana_peak_tier']}, final tier "
                     f"{g['mana_final_tier']}, Tier-1 multi-candidate steps {g['tier1_multi_candidate_steps']}.")
            for cart in g["cartridges"]:
                L.append(f"  - `{cart['cartridge_id']}` (created by a `{cart['owner_family']}` task; families routed "
                         f"here {cart['families_routed']}; {len(cart['tasks'])} task(s); {len(cart['rules'])} rule(s))")
        L.append("")
    chorus_lines = _chorus_analysis(per_seed)
    if chorus_lines:
        L.append("## Multi-model Chorus: what the voices did")
        L.append("")
        for line in chorus_lines:
            L.append(f"- {line}")
        L.append("")
    dissent_rows = [(r["seed"], d) for r in per_seed for d in (r.get("governance") or {}).get("chorus_dissents", [])]
    if dissent_rows:
        L.append("## Chorus dissent log (verbatim from Neptune `chorus_dissent` rows, clipped)")
        L.append("")
        for seed, d in dissent_rows[:24]:
            for v in d.get("dissent_voices") or []:
                L.append(f"- seed {seed} `{d['task_id']}` voice **{v['voice_id']}** (`{v['model']}`, risk "
                         f"`{v['risk']}`): {_clip(v['rationale'], 260)}")
        if len(dissent_rows) > 24:
            L.append(f"- … {len(dissent_rows) - 24} more dissent rows in the per-seed `results.json`.")
        L.append("")
    L.append("## Data-driven disclosures")
    L.append("")
    disc = []
    if agg["seeds_partial"]:
        disc.append(f"Partial seeds (excluded from mean ± SD): {agg['seeds_partial']}.")
    if all_tool:
        disc.append(f"{all_tool} call(s) still ended in `tool_use` / `error_max_turns` after the adapter retry.")
    if all_replay:
        disc.append(f"{all_replay} call(s) were crash-resume replays of the same slot (not fresh draws).")
    for b, e in errs.items():
        if e["claude_total"]:
            disc.append(f"`{b}`: {e['claude_total']} failed Claude CLI call(s) over the complete seeds (each counted "
                        "as a failed attempt).")
        if e["voice_c_total"]:
            disc.append(f"`{b}`: {e['voice_c_total']} Voice C call(s) returned no usable verdict (each a conservative "
                        "dissent).")
    disc.extend(_vacuity(agg, per_seed))
    gaps = [r["metrics"][c]["overfit_gap"] for r in per_seed if r.get("complete") for c in agg["conditions"]]
    if gaps and all(g == 0 for g in gaps):
        disc.append("`overfit_gap` is 0 in every condition x seed cell. `A_diagnostic` is scored on the same evaluation "
                    "draw as `A_heldout` (one SQL query is run on both suites; an API evaluation prompt carries both "
                    "suites' scenarios, unlabelled), so the gap measures memory that fits the diagnostic cases but not "
                    "the held-out ones; with little or no learned memory there was nothing to overfit.")
    if gov and (gov.get("mana_peak_tier", {}).get("mean") or 0) == 0:
        disc.append("Earned Mana never left Tier 0 (`SANDBOX_ONLY`): Tier 1 needs 3 consecutive qualifying first-try "
                    "passes and a healed task does not qualify (churn > 0), so every Sol failure got one candidate.")
    disc.append("The structural cue lexicon (`sol.router.PHASE5_CUE_LEXICON`) was hand-written by the benchmark author "
                "from this stream's own cue sentences, so its two behavioural categories (accounting basis, period "
                "calendar) mirror the Convention A / B partition, and its cue labels are shown to the blind "
                "classifier. In each SQL block one of the four cue phrasings matches no behavioural cue; the API "
                "block's cues carry no behavioural cue at all. Routes the lexicon could not settle went to the blind "
                "classifier (per-seed `methods` above).")
    disc.append("Routing accuracy and misroutes use the evaluation-only true family of each task; no prompt sees it.")
    disc.append("Conventions are synthetic house conventions modelled on BIRD (SQL drift) and BFCL (stateful tool "
                "calling); no BIRD / BFCL data is used.")
    for d in disc:
        L.append(f"- {d}")
    L.append("")
    return "\n".join(L)


# ============================================================================================ running
def _claude_version(live: bool) -> str:
    if not live:
        return "mock (no CLI call)"
    try:
        cli = resolve_claude_cli()
        return subprocess.run([cli, "--version"], capture_output=True, timeout=60, check=False
                              ).stdout.decode("utf-8", "replace").strip()
    except (OSError, subprocess.SubprocessError, MercuryError) as e:
        return f"unavailable ({type(e).__name__})"


def _ollama_info(model: str, host: str, live: bool) -> dict[str, Any]:
    if not live:
        return {"ollama_model": f"{model} (mock, not called)", "ollama_digest": None, "ollama_version": None}
    info = OllamaAdapter(model, host=host).probe() or {}
    version = None
    try:
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(f"{host}/api/version",
                                                                               timeout=5) as resp:
            version = json.loads(resp.read(4096)).get("version")
    except (OSError, ValueError):
        pass
    return {"ollama_model": model, "ollama_digest": info.get("digest"), "ollama_version": version,
            "ollama_details": info.get("details")}


def run_seeds(out_dir: str, seeds: Sequence[int], *, live: bool, log: Callable[[str], None] | None = None,
              brain_factory: Callable[[Sequence[Task]], MockBrain] | None = None, **kw: Any) -> dict[str, Any]:
    """Run every seed in order; a rate limit / lapsed login stops the run and keeps the seeds already written."""
    per_seed: list[dict[str, Any]] = []
    stopped: str | None = None
    for k in seeds:
        brain = brain_factory(build_stream(k)) if brain_factory is not None and not live else None
        h = SeedHarness(out_dir, k, live=live, brain=brain, log=log, **kw)
        if live and h.ollama is not None:
            h.ollama.warm()                       # model load is not part of any measurement
        try:
            per_seed.append(h.run())
        except StopRun as e:
            stopped = f"seed {k}: {e}"
            path = os.path.join(h.out, "results.json")
            if os.path.exists(path):
                with open(path, encoding="utf-8") as fh:
                    per_seed.append(json.load(fh))
            break
    agg = aggregate_seeds(per_seed)
    agg["stopped"] = stopped
    agg["live"] = live
    return {"aggregate": agg, "per_seed": per_seed}


def load_seed_results(out_dir: str, seeds: Sequence[int]) -> list[dict[str, Any]]:
    """Per-seed results; derived Chorus agreement is recomputed from the raw ``chorus_reviews`` with the current
    ``voice_agreement`` (the stored value is kept as ``inter_voice_as_run``)."""
    out = []
    for k in seeds:
        path = os.path.join(out_dir, f"seed_{k}", "results.json")
        if os.path.isfile(path):
            with open(path, encoding="utf-8") as fh:
                r = json.load(fh)
            g = r.get("governance")
            if g and "chorus_reviews" in r:
                g.setdefault("inter_voice_as_run", g.get("inter_voice"))
                g["inter_voice"] = voice_agreement(r["chorus_reviews"])
            out.append(r)
    return out


def write_top(out_dir: str, agg: Mapping[str, Any], per_seed: Sequence[Mapping[str, Any]],
              provenance: Mapping[str, Any]) -> None:
    with open(os.path.join(out_dir, "results.json"), "w", encoding="utf-8", newline="\n") as fh:
        json.dump({"provenance": dict(provenance), "aggregate": dict(agg),
                   "per_seed_files": [os.path.join(out_dir, f"seed_{r['seed']}", "results.json") for r in per_seed]},
                  fh, indent=2, sort_keys=True, ensure_ascii=False, default=repr)
        fh.write("\n")


_PARENT_ONLY: Final = ("--seeds", "--jobs", "--evidence-doc")


def child_argv(raw_argv: Sequence[str]) -> list[str]:
    """The parent's arguments minus the parent-only options (and their values), for one ``--seeds k`` child."""
    out: list[str] = []
    skip = False
    for a in raw_argv:
        if skip:
            skip = False
            continue
        if a in _PARENT_ONLY:
            skip = True
            continue
        if a.startswith(tuple(f"{o}=" for o in _PARENT_ONLY)):
            continue
        out.append(a)
    return out


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--live", action="store_true", help="real blind claude -p calls + local Ollama Voice C")
    mode.add_argument("--mock", action="store_true", help="deterministic NON-LIVE MockBrain (plumbing only)")
    mode.add_argument("--evidence-only", action="store_true", help="re-aggregate seed results and regenerate the doc")
    ap.add_argument("--seeds", default="0,1,2")
    ap.add_argument("--out", default=DEFAULT_OUT)
    ap.add_argument("--resume", action="store_true")
    ap.add_argument("--jobs", type=int, default=1, help="run seeds in parallel child processes")
    ap.add_argument("--no-aggregate", action="store_true", help=argparse.SUPPRESS)
    ap.add_argument("--max-calls-per-seed", type=int, default=DEFAULT_MAX_CALLS_PER_SEED)
    ap.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT_S)
    ap.add_argument("--model", default=DEFAULT_MODEL)
    ap.add_argument("--effort", default="low")
    ap.add_argument("--referee-model", default="opus")
    ap.add_argument("--referee-effort", default="medium")
    ap.add_argument("--router-model", default=DEFAULT_MODEL)
    ap.add_argument("--router-effort", default="low")
    ap.add_argument("--ollama-model", default=DEFAULT_OLLAMA_MODEL)
    ap.add_argument("--ollama-host", default=DEFAULT_OLLAMA_HOST)
    ap.add_argument("--conditions", default=",".join(CONDITIONS))
    ap.add_argument("--blocks", type=int, default=BLOCKS, choices=(1, 2, 3))
    ap.add_argument("--evidence-doc", default=None, help="write the generated evidence markdown here")
    ap.add_argument("--allow-dirty", action="store_true")
    args = ap.parse_args(argv)
    raw_argv = list(argv if argv is not None else sys.argv[1:])
    out = os.path.abspath(args.out)
    seeds = [int(s) for s in args.seeds.split(",") if s.strip()]
    sha, dirty = _git_head()
    if args.live and dirty and not args.allow_dirty and not args.evidence_only:
        print("refusing a live run from a dirty working tree (commit first, or pass --allow-dirty)", file=sys.stderr)
        return 2
    os.makedirs(out, exist_ok=True)
    started = utc_stamps()
    if not args.evidence_only:
        if args.jobs > 1 and len(seeds) > 1:
            child_args = child_argv(raw_argv)
            procs = []
            for k in seeds:
                logf = open(os.path.join(out, f"seed_{k}.log"), "a", encoding="utf-8")  # noqa: SIM115
                procs.append((k, logf, subprocess.Popen(
                    [sys.executable, "-X", "utf8", os.path.abspath(__file__), *child_args, "--seeds", str(k),
                     "--no-aggregate"], stdout=logf, stderr=subprocess.STDOUT)))
            codes = {}
            for k, logf, p in procs:
                codes[k] = p.wait()
                logf.close()
            print(f"seed processes finished: {codes}", flush=True)
            if all(code == 2 for code in codes.values()):
                print("every seed process refused its arguments; nothing was run", file=sys.stderr)
                return 2
        else:
            res = run_seeds(out, seeds, live=args.live, max_calls=args.max_calls_per_seed, timeout_s=args.timeout,
                            model=args.model, effort=args.effort, referee_model=args.referee_model,
                            referee_effort=args.referee_effort, router_model=args.router_model,
                            router_effort=args.router_effort, ollama_model=args.ollama_model,
                            ollama_host=args.ollama_host, resume=args.resume,
                            conditions=[c for c in args.conditions.split(",") if c], blocks=args.blocks,
                            git_commit=sha, git_dirty=dirty)
            if args.no_aggregate:
                return 0 if not res["aggregate"].get("stopped") and not res["aggregate"]["seeds_partial"] else 3
    per_seed = load_seed_results(out, seeds)
    agg = aggregate_seeds(per_seed)
    live = bool(per_seed) and all(r.get("live") for r in per_seed)
    prov: dict[str, Any] = {
        "commit_sha": per_seed[0]["git_commit"] if per_seed else sha,
        "git_dirty": any(bool(r.get("git_dirty")) for r in per_seed) if per_seed else dirty,
        "seed_commits": sorted({r["git_commit"] for r in per_seed}),
        "argv": "python -X utf8 benchmarks/external_continual_stream.py " + " ".join(raw_argv),
        "python_version": sys.version.split()[0], "claude_version": _claude_version(live),
        "worker_model": args.model, "referee_model": args.referee_model, "router_model": args.router_model,
        **_ollama_info(args.ollama_model, args.ollama_host, live), "out_dir": out,
        "started_utc": started["utc"],
        "finished_utc": max((r["finished"]["utc"] for r in per_seed), default=started["utc"]),
        "finished_sast": max((r["finished"]["sast"] for r in per_seed), default=started["sast"]),
    }
    top_path = os.path.join(out, "results.json")
    if args.evidence_only and os.path.isfile(top_path):
        with open(top_path, encoding="utf-8") as fh:
            run_prov = json.load(fh).get("provenance") or {}
        if run_prov:                             # keep the RUN's provenance; record the regeneration separately
            prov = {**run_prov, "git_dirty": prov["git_dirty"], "seed_commits": prov["seed_commits"],
                    "evidence_regenerated_utc": started["utc"], "evidence_argv": prov["argv"], "evidence_commit": sha,
                    "evidence_git_dirty": dirty}
    write_top(out, agg, per_seed, prov)
    doc = render_evidence(agg, per_seed, provenance=prov)
    if args.evidence_doc:
        with open(args.evidence_doc, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(doc)
    print(doc)
    return 0 if per_seed and not agg["seeds_partial"] and len(per_seed) == len(seeds) else 3


if __name__ == "__main__":
    raise SystemExit(main())
