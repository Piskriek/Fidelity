"""Sol Phase 5 external domains: executable SQLite ledger reports (BIRD-style) and a stateful tool-calling API
simulator (BFCL-style). Pure Python 3.12 standard library, fully deterministic, no downloads.

why= judge answers by executing them, never by reading them.

**SQL (``sqlite3`` in-memory).** Four tables (``regions``, ``accounts``, ``transactions``, ``adjustments``). A worker
answer is ONE read-only ``SELECT`` / ``WITH`` statement. ``run_sql`` builds a fresh in-memory database per case, sets
``PRAGMA query_only``, installs an authorizer that allows only reads / functions / ``SELECT`` (no ``ATTACH``,
``PRAGMA``, writes or schema changes), aborts after ``SQL_MAX_STEPS`` virtual-machine steps and refuses more than
``SQL_MAX_ROWS`` rows. Rows are compared exactly after normalising integral floats to ints.

Five convention dimensions (``SQL_VALUES``): which statuses count as revenue, how house quarters are numbered, whether
regions without qualifying revenue are listed, the mills -> cents conversion and the tie-break direction.
Convention A (``sql_ledger_conv_a``) and Convention B (``sql_ledger_conv_b``) disagree on every dimension; the
reference answer of each task is a parameterised SQL statement (``reference_sql``), so the expected rows are produced
by SQLite itself.

**API (``ApiSimulator``).** A plan is a JSON array of ``{"tool", "args"}`` calls executed in order; ``"$<n>.<field>"``
string arguments are resolved from the response of call ``n``. Seven tools (``auth_login``, ``refresh_token``,
``list_page``, ``begin_batch``, ``create_record``, ``commit_batch``, ``rollback_batch``) and four hidden workflow
invariants (``API_VALUES``): token use allowance and refresh, cursor pagination until ``next_cursor`` is null (a full
page always carries a cursor), idempotency-key reuse on 429 / 503 retries (503 means "applied, answer lost"), and
atomic rollback of a batch with a permanent 409 member. A scenario passes when the plan executes without a protocol
stop (401 / 400 / 422), reads every required collection to the end, closes every batch, confirms every record of
the final state with a 2xx answer, and leaves exactly the reference final state.
"""
from __future__ import annotations

import copy
import json
import math
import random
import re
import sqlite3
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Final

__all__ = [
    "SQL_DDL", "SQL_STATUSES", "SQL_DIMS", "SQL_VALUES", "SQL_CONV", "SQL_NAIVE", "SQL_TEMPLATES", "PERIOD",
    "reference_sql", "build_db", "run_sql", "normalize_rows", "gen_sql_cases", "SqlError",
    "API_TOOLS", "API_DIMS", "API_VALUES", "API_CONV", "API_NAIVE", "API_TEMPLATES", "PAGE_SIZE", "TOKEN_USES",
    "ApiSimulator", "reference_plan", "judge_plan", "gen_api_scenarios", "scenario_statement", "canonical_key",
]


def canonical_key(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


# ================================================================================================== SQL domain
SQL_DDL: Final = (
    "CREATE TABLE regions (region_id INTEGER PRIMARY KEY, name TEXT NOT NULL);\n"
    "CREATE TABLE accounts (account_id INTEGER PRIMARY KEY, name TEXT NOT NULL, region_id INTEGER, "
    "opened_on TEXT NOT NULL);\n"
    "CREATE TABLE transactions (txn_id INTEGER PRIMARY KEY, account_id INTEGER NOT NULL, txn_date TEXT NOT NULL, "
    "amount_mills INTEGER NOT NULL, status TEXT NOT NULL);\n"
    "CREATE TABLE adjustments (adj_id INTEGER PRIMARY KEY, txn_id INTEGER NOT NULL, amount_mills INTEGER NOT NULL, "
    "reason TEXT NOT NULL);")
SQL_STATUSES: Final = ("settled", "pending", "voided", "refunded", "disputed")
PERIOD: Final = ("2025-04-01", "2026-03-31")
SQL_DIMS: Final = ("status", "period", "regions", "cents", "ties")
SQL_VALUES: Final[Mapping[str, tuple[str, ...]]] = {
    "status": ("settled_only", "settled_pending", "not_void_refund"),
    "period": ("fiscal_apr", "calendar"),
    "regions": ("zero_fill", "drop_empty"),
    "cents": ("truncate", "half_even", "half_up"),
    "ties": ("asc", "desc"),
}
SQL_CONV: Final[Mapping[str, Mapping[str, str]]] = {
    "sql_ledger_conv_a": {"status": "settled_only", "period": "fiscal_apr", "regions": "zero_fill",
                          "cents": "truncate", "ties": "asc"},
    "sql_ledger_conv_b": {"status": "settled_pending", "period": "calendar", "regions": "drop_empty",
                          "cents": "half_even", "ties": "desc"},
}
# What the NON-LIVE mock worker does before it has learned anything (never used for live evidence).
SQL_NAIVE: Final[Mapping[str, str]] = {"status": "not_void_refund", "period": "calendar", "regions": "drop_empty",
                                       "cents": "half_up", "ties": "asc"}
SQL_MAX_STEPS: Final = 2_000_000
SQL_MAX_ROWS: Final = 500
SQL_MAX_CHARS: Final = 12_000


@dataclass(frozen=True)
class SqlTemplate:
    template_id: str
    dims: tuple[str, ...]
    statement: str


SQL_TEMPLATES: Final[tuple[SqlTemplate, ...]] = (
    SqlTemplate("quarterly_totals", ("status", "period", "cents"),
                f"Report the revenue of transactions dated from {PERIOD[0]} to {PERIOD[1]} inclusive (amount_mills "
                "only; adjustments are not part of this report), one row per house quarter number (1 to 4) that "
                "has revenue: columns (quarter, total_cents), ordered by quarter ascending."),
    SqlTemplate("region_totals", ("status", "regions", "cents", "ties"),
                f"Report the revenue of transactions dated from {PERIOD[0]} to {PERIOD[1]} inclusive per region "
                "(amount_mills only; adjustments are not part of this report): "
                "columns (region_name, total_cents), ordered by total_cents descending; equal totals are ordered by "
                "region_name in the house tie-break direction."),
    SqlTemplate("account_quarter", ("status", "period", "cents", "ties"),
                f"For transactions dated from {PERIOD[0]} to {PERIOD[1]} inclusive that fall in house quarter number "
                "2, report each account's adjusted revenue: columns (account_id, total_cents), one row per account "
                "with such revenue, ordered by total_cents descending; equal totals are ordered by account_id in the "
                "house tie-break direction."),
    SqlTemplate("region_top_account", ("status", "regions", "cents", "ties"),
                f"For transactions dated from {PERIOD[0]} to {PERIOD[1]} inclusive, compute each account's adjusted "
                "revenue in mills (accounts without a region are left out). For each region report its top account: "
                "columns (region_name, account_id, total_cents), ordered by region_name ascending. The top account "
                "has the largest adjusted revenue; between accounts with equal adjusted revenue the house tie-break "
                "direction on account_id decides which one is the top account."),
)
SQL_TEMPLATE_BY_ID: Final = {t.template_id: t for t in SQL_TEMPLATES}


class SqlError(Exception):
    """A worker statement was refused or failed to execute."""


def _status(v: str, a: str = "t") -> str:
    return {"settled_only": f"{a}.status = 'settled'",
            "settled_pending": f"{a}.status IN ('settled', 'pending')",
            "not_void_refund": f"{a}.status NOT IN ('voided', 'refunded')"}[v]


def _quarter(v: str, col: str) -> str:
    month = f"CAST(strftime('%m', {col}) AS INTEGER)"
    return {"calendar": f"(({month} - 1) / 3 + 1)", "fiscal_apr": f"((({month} + 8) % 12) / 3 + 1)"}[v]


def _cents(v: str, expr: str) -> str:
    e = f"({expr})"
    return {"truncate": f"({e} / 10)",
            "half_up": f"(({e} + 5) / 10)",
            "half_even": f"({e} / 10 + CASE WHEN {e} % 10 > 5 OR ({e} % 10 = 5 AND ({e} / 10) % 2 = 1) THEN 1 "
                         f"ELSE 0 END)"}[v]


def _tie(v: str) -> str:
    return {"asc": "ASC", "desc": "DESC"}[v]


_RANGE = f"t.txn_date BETWEEN '{PERIOD[0]}' AND '{PERIOD[1]}'"
_ADJ = "LEFT JOIN (SELECT txn_id, SUM(amount_mills) AS adj FROM adjustments GROUP BY txn_id) j ON j.txn_id = t.txn_id"


def reference_sql(template_id: str, conv: Mapping[str, str]) -> str:
    """The reference statement of ``template_id`` under ``conv`` (every dimension named; unused ones ignored)."""
    st = _status(conv["status"])
    if template_id == "quarterly_totals":
        return (f"SELECT quarter, {_cents(conv['cents'], 'total')} AS total_cents FROM (SELECT "
                f"{_quarter(conv['period'], 't.txn_date')} AS quarter, SUM(t.amount_mills) AS total FROM "
                f"transactions t WHERE {_RANGE} AND {st} GROUP BY quarter) ORDER BY quarter ASC")
    if template_id == "region_totals":
        inner = (f"SELECT a.region_id, SUM(t.amount_mills) AS total FROM transactions t JOIN accounts a ON "
                 f"a.account_id = t.account_id WHERE {_RANGE} AND {st} AND a.region_id IS NOT NULL GROUP BY "
                 "a.region_id")
        if conv["regions"] == "zero_fill":
            return (f"SELECT r.name AS region_name, {_cents(conv['cents'], 'COALESCE(x.total, 0)')} AS total_cents "
                    f"FROM regions r LEFT JOIN ({inner}) x ON x.region_id = r.region_id "
                    f"ORDER BY total_cents DESC, region_name {_tie(conv['ties'])}")
        return (f"SELECT r.name AS region_name, {_cents(conv['cents'], 'x.total')} AS total_cents FROM regions r "
                f"JOIN ({inner}) x ON x.region_id = r.region_id ORDER BY total_cents DESC, region_name "
                f"{_tie(conv['ties'])}")
    if template_id == "account_quarter":
        return (f"SELECT t.account_id, {_cents(conv['cents'], 'SUM(t.amount_mills + COALESCE(j.adj, 0))')} AS "
                f"total_cents FROM transactions t {_ADJ} WHERE {_RANGE} AND {st} AND "
                f"{_quarter(conv['period'], 't.txn_date')} = 2 GROUP BY t.account_id "
                f"ORDER BY total_cents DESC, t.account_id {_tie(conv['ties'])}")
    if template_id == "region_top_account":
        join = "LEFT JOIN" if conv["regions"] == "zero_fill" else "JOIN"
        return (f"WITH acct AS (SELECT a.account_id, a.region_id, SUM(t.amount_mills + COALESCE(j.adj, 0)) AS total "
                f"FROM transactions t JOIN accounts a ON a.account_id = t.account_id {_ADJ} WHERE {_RANGE} AND {st} "
                "AND a.region_id IS NOT NULL GROUP BY a.account_id, a.region_id), ranked AS (SELECT region_id, "
                f"account_id, total, ROW_NUMBER() OVER (PARTITION BY region_id ORDER BY total DESC, account_id "
                f"{_tie(conv['ties'])}) AS rn FROM acct) SELECT r.name AS region_name, k.account_id, "
                f"{_cents(conv['cents'], 'COALESCE(k.total, 0)')} AS total_cents FROM regions r {join} ranked k ON "
                "k.region_id = r.region_id AND k.rn = 1 ORDER BY region_name ASC")
    raise KeyError(template_id)


def build_db(case: Mapping[str, Any]) -> sqlite3.Connection:
    conn = sqlite3.connect(":memory:")
    conn.executescript(SQL_DDL)
    conn.executemany("INSERT INTO regions VALUES (?, ?)", case["regions"])
    conn.executemany("INSERT INTO accounts VALUES (?, ?, ?, ?)", case["accounts"])
    conn.executemany("INSERT INTO transactions VALUES (?, ?, ?, ?, ?)", case["transactions"])
    conn.executemany("INSERT INTO adjustments VALUES (?, ?, ?, ?)", case["adjustments"])
    conn.commit()
    return conn


_ALLOWED_ACTIONS: Final = frozenset({sqlite3.SQLITE_SELECT, sqlite3.SQLITE_READ, sqlite3.SQLITE_FUNCTION,
                                     getattr(sqlite3, "SQLITE_RECURSIVE", 33)})


def _authorizer(action: int, *_: Any) -> int:
    return sqlite3.SQLITE_OK if action in _ALLOWED_ACTIONS else sqlite3.SQLITE_DENY


def normalize_rows(rows: Sequence[Sequence[Any]]) -> list[list[Any]]:
    out = []
    for row in rows:
        out.append([int(v) if isinstance(v, float) and math.isfinite(v) and v.is_integer() else v for v in row])
    return out


def clean_statement(text: str) -> str:
    sql = text.strip()
    while sql.endswith(";"):
        sql = sql[:-1].rstrip()
    if not sql:
        raise SqlError("empty statement")
    if len(sql) > SQL_MAX_CHARS:
        raise SqlError(f"statement longer than {SQL_MAX_CHARS} characters")
    head = re.sub(r"^(\s|--[^\n]*\n|/\*.*?\*/)*", "", sql, flags=re.DOTALL)[:6].upper()
    if not head.startswith(("SELECT", "WITH")):
        raise SqlError("not a SELECT / WITH statement")
    return sql


def run_sql(case: Mapping[str, Any], statement: str) -> list[list[Any]]:
    """Execute one read-only statement on a fresh in-memory copy of ``case``; normalised rows or ``SqlError``."""
    sql = clean_statement(statement)
    conn = build_db(case)
    steps = {"n": 0}

    def progress() -> int:
        steps["n"] += 1
        return 1 if steps["n"] * 1000 > SQL_MAX_STEPS else 0

    try:
        conn.execute("PRAGMA query_only = ON")
        conn.set_authorizer(_authorizer)
        conn.set_progress_handler(progress, 1000)
        try:
            cur = conn.execute(sql)
            rows = cur.fetchmany(SQL_MAX_ROWS + 1)
        except sqlite3.Error as e:
            raise SqlError(f"{type(e).__name__}: {e}"[:300]) from e
        except (ValueError, OverflowError) as e:
            raise SqlError(f"{type(e).__name__}: {e}"[:300]) from e
        if len(rows) > SQL_MAX_ROWS:
            raise SqlError(f"more than {SQL_MAX_ROWS} rows")
        return normalize_rows(rows)
    finally:
        conn.close()


# ------------------------------------------------------------------------------------------------ SQL cases
_REGION_POOL: Final = {"diagnostic": ("North", "South", "East", "West", "Central", "Inland"),
                       "heldout": ("Harbor", "Summit", "Delta", "Prairie", "Coast", "Ridge", "Valley")}
_ACCOUNT_POOL: Final = {"diagnostic": ("Alder", "Birch", "Cedar", "Dogwood", "Elm", "Fir", "Gum"),
                        "heldout": ("Onyx", "Pearl", "Quartz", "Ruby", "Slate", "Topaz", "Umber", "Vesper")}
_IDS: Final = {"diagnostic": {"region": (1, 9), "account": (101, 199), "txn": (1001, 1999), "adj": (1, 99)},
               "heldout": {"region": (21, 49), "account": (501, 999), "txn": (5001, 9999), "adj": (101, 999)}}
_MAG: Final = {"diagnostic": (1_000, 60_000), "heldout": (20_000, 900_000)}
_STATUS_WEIGHTS: Final = (("settled", 5), ("pending", 2), ("voided", 1), ("refunded", 1), ("disputed", 1))
# Dates: every month of the period plus two outside it (Feb 2025, May 2026).
_MONTHS: Final = [(2025, m) for m in range(4, 13)] + [(2026, m) for m in range(1, 4)]
_OUTSIDE: Final = [(2025, 2), (2026, 5)]
_Q2_DATES: Final = {"fiscal_apr": "2025-08-14", "calendar": "2025-05-14"}


def _weighted_status(rng: random.Random) -> str:
    total = sum(w for _, w in _STATUS_WEIGHTS)
    x = rng.randrange(total)
    for s, w in _STATUS_WEIGHTS:
        if x < w:
            return s
        x -= w
    return "settled"


def _raw_db(rng: random.Random, split: str) -> dict[str, Any]:
    ids = _IDS[split]
    nreg = rng.randint(3, 4)
    reg_ids = rng.sample(range(ids["region"][0], ids["region"][1] + 1), nreg)
    names = rng.sample(_REGION_POOL[split], nreg)
    regions = sorted([[rid, nm] for rid, nm in zip(reg_ids, names)])
    nacc = rng.randint(5, 7) if split == "diagnostic" else rng.randint(6, 8)
    acc_ids = sorted(rng.sample(range(ids["account"][0], ids["account"][1] + 1), nacc))
    anames = rng.sample(_ACCOUNT_POOL[split], nacc)
    # one or two regions stay without accounts sometimes (zero-fill probes); one account has no region
    used_regions = [r[0] for r in regions][: max(2, nreg - rng.randint(0, 1))]
    accounts = []
    for i, (aid, nm) in enumerate(zip(acc_ids, anames)):
        rid = None if i == 0 else rng.choice(used_regions)
        accounts.append([aid, nm, rid, f"2024-{rng.randint(1, 12):02d}-{rng.randint(1, 28):02d}"])
    rng.shuffle(accounts)
    ntx = rng.randint(14, 18) if split == "diagnostic" else rng.randint(18, 26)
    tx_ids = sorted(rng.sample(range(ids["txn"][0], ids["txn"][1] + 1), ntx))
    lo, hi = _MAG[split]
    txns = []
    for tid in tx_ids:
        y, m = rng.choice(_MONTHS) if rng.random() > 0.12 else rng.choice(_OUTSIDE)
        txns.append([tid, rng.choice(acc_ids), f"{y}-{m:02d}-{rng.randint(1, 28):02d}", rng.randint(lo, hi),
                     _weighted_status(rng)])
    nadj = rng.randint(3, 6)
    adj_ids = sorted(rng.sample(range(ids["adj"][0], ids["adj"][1] + 1), nadj))
    adjs = []
    for aid in adj_ids:
        t = rng.choice(txns)
        adjs.append([aid, t[0], rng.randint(-(t[3] // 2), 3_000), rng.choice(("fee", "credit", "fx", "rebate"))])
    return {"regions": regions, "accounts": sorted(accounts), "transactions": txns, "adjustments": adjs}


def _rows(case: Mapping[str, Any], template_id: str, conv: Mapping[str, str]) -> list[list[Any]]:
    return run_sql(case, reference_sql(template_id, conv))


def _next_txn_id(case: Mapping[str, Any], split: str) -> int:
    used = {t[0] for t in case["transactions"]}
    lo, hi = _IDS[split]["txn"]
    for i in range(hi, lo - 1, -1):
        if i not in used:
            return i
    raise ValueError("txn id pool exhausted")


def _force_tie(rng: random.Random, case: dict[str, Any], split: str, template_id: str,
               conv: Mapping[str, str]) -> None:
    """Add one balancing settled transaction so two groups tie under ``conv`` (the tie-break then matters)."""
    period = conv["period"]
    date = _Q2_DATES[period] if template_id == "account_quarter" else "2025-09-09"
    if template_id == "region_totals":
        rows = _rows(case, "region_totals", {**conv, "regions": "drop_empty", "cents": "truncate"})
        mills: dict[str, int] = {}
        conn = build_db(case)
        try:
            for name, total in conn.execute(
                    "SELECT r.name, SUM(t.amount_mills) FROM transactions t JOIN accounts a ON a.account_id = "
                    f"t.account_id JOIN regions r ON r.region_id = a.region_id WHERE {_RANGE} AND "
                    f"{_status(conv['status'])} GROUP BY r.name"):
                mills[name] = int(total)
        finally:
            conn.close()
        if len(rows) < 2 or len(mills) < 2:
            return
        a, b = rng.sample(sorted(mills), 2)
        hi_n, lo_n = (a, b) if mills[a] >= mills[b] else (b, a)
        diff = mills[hi_n] - mills[lo_n]
        rid = next(r[0] for r in case["regions"] if r[1] == lo_n)
        accts = [x[0] for x in case["accounts"] if x[2] == rid]
    else:
        conn = build_db(case)
        try:
            extra = f"AND {_quarter(period, 't.txn_date')} = 2" if template_id == "account_quarter" else \
                "AND a.region_id IS NOT NULL"
            data = conn.execute(
                "SELECT t.account_id, a.region_id, SUM(t.amount_mills + COALESCE(j.adj, 0)) FROM transactions t JOIN "
                f"accounts a ON a.account_id = t.account_id {_ADJ} WHERE {_RANGE} AND {_status(conv['status'])} "
                f"{extra} GROUP BY t.account_id").fetchall()
        finally:
            conn.close()
        if template_id == "region_top_account":
            by_region: dict[int, list[tuple[int, int]]] = {}
            for aid, rid, tot in data:
                by_region.setdefault(rid, []).append((int(tot), aid))
            multi = [sorted(v, reverse=True) for v in by_region.values() if len(v) >= 2]
            if not multi:
                return
            group = rng.choice(multi)
            (top, _), (second, sec_id) = group[0], group[1]
            diff, accts = top - second, [sec_id]
        else:
            if len(data) < 2:
                return
            (a_id, _, a_t), (b_id, _, b_t) = rng.sample(sorted(data), 2)
            diff, accts = abs(int(a_t) - int(b_t)), [b_id if a_t >= b_t else a_id]
    if diff <= 0 or not accts:
        return
    case["transactions"].append([_next_txn_id(case, split), rng.choice(accts), date, diff, "settled"])


def _alternatives(dim: str, value: str) -> list[str]:
    return [v for v in SQL_VALUES[dim] if v != value]


def sql_probe_ok(template_id: str, conv: Mapping[str, str], cases: Sequence[Mapping[str, Any]]) -> bool:
    """Every dimension of the template matters on this case set: each alternative value changes >= 1 case."""
    t = SQL_TEMPLATE_BY_ID[template_id]
    truth = [_rows(c, template_id, conv) for c in cases]
    if any(not rows for rows in truth):
        return False
    for dim in t.dims:
        for alt in _alternatives(dim, conv[dim]):
            other = {**conv, dim: alt}
            if all(_rows(c, template_id, other) == truth[i] for i, c in enumerate(cases)):
                return False
    return True


def gen_sql_cases(template_id: str, family: str, seed: int, split: str, n: int) -> list[dict[str, Any]]:
    """``n`` probe-complete databases for one task (deterministic in ``(template, family, seed, split)``)."""
    conv = SQL_CONV[family]
    rng = random.Random(f"sql|{template_id}|{family}|{seed}|{split}")
    tie = "ties" in SQL_TEMPLATE_BY_ID[template_id].dims
    for _ in range(400):
        cases = []
        for k in range(n):
            case = _raw_db(rng, split)
            if tie and k % 2 == 0:
                _force_tie(rng, case, split, template_id, conv)
            case["transactions"].sort()
            cases.append(case)
        if sql_probe_ok(template_id, conv, cases):
            return cases
    raise RuntimeError(f"could not generate probe-complete SQL cases for {template_id}/{family}/{seed}/{split}")


def db_dump(case: Mapping[str, Any]) -> dict[str, Any]:
    """A compact, model-readable dump of one diagnostic database (shown only for diagnostic failures)."""
    return {"regions(region_id,name)": case["regions"],
            "accounts(account_id,name,region_id,opened_on)": case["accounts"],
            "transactions(txn_id,account_id,txn_date,amount_mills,status)": case["transactions"],
            "adjustments(adj_id,txn_id,amount_mills,reason)": case["adjustments"]}


# ================================================================================================== API domain
API_TOOLS: Final = ("auth_login", "refresh_token", "list_page", "begin_batch", "create_record", "commit_batch",
                    "rollback_batch")
PAGE_SIZE: Final = 4
TOKEN_USES: Final = 3
API_DIMS: Final = ("ttl", "pagination", "idempotency", "rollback")
API_VALUES: Final[Mapping[str, tuple[str, ...]]] = {
    "ttl": ("refresh_before_expiry", "no_refresh"),
    "pagination": ("until_null", "count_based"),
    "idempotency": ("reuse_key", "new_key"),
    "rollback": ("rollback_on_conflict", "commit_always"),
}
API_CONV: Final[Mapping[str, str]] = {"ttl": "refresh_before_expiry", "pagination": "until_null",
                                      "idempotency": "reuse_key", "rollback": "rollback_on_conflict"}
API_NAIVE: Final[Mapping[str, str]] = {"ttl": "no_refresh", "pagination": "count_based", "idempotency": "new_key",
                                       "rollback": "commit_always"}
MAX_PLAN_CALLS: Final = 80
_REF_RE: Final = re.compile(r"^\$(\d{1,3})\.([a-z_]{1,32})$")


@dataclass(frozen=True)
class ApiTemplate:
    template_id: str
    dims: tuple[str, ...]
    statement: str
    reads: bool
    creates: bool
    batch: bool


API_TEMPLATES: Final[tuple[ApiTemplate, ...]] = (
    ApiTemplate("sync_read", ("ttl", "pagination"),
                "For each scenario: log in as the scenario's user, then read every page of each listed collection.",
                True, False, False),
    ApiTemplate("create_direct", ("ttl", "idempotency"),
                "For each scenario: log in as the scenario's user, then create every listed record directly in the "
                "target collection (batch_id null), retrying as the scenario's server behaviour requires until each "
                "record is created.", False, True, False),
    ApiTemplate("batch_import", ("ttl", "rollback", "idempotency"),
                "For each scenario: log in as the scenario's user, open one batch, create the listed records in that "
                "batch (retrying as the scenario's server behaviour requires), then finish the batch.",
                False, True, True),
    ApiTemplate("full_pipeline", ("ttl", "pagination", "idempotency", "rollback"),
                "For each scenario: log in as the scenario's user, read every page of each listed collection, then "
                "open one batch, create the listed records in that batch (retrying as the scenario's server "
                "behaviour requires) and finish the batch.", True, True, True),
)
API_TEMPLATE_BY_ID: Final = {t.template_id: t for t in API_TEMPLATES}


class ApiSimulator:
    """Deterministic stateful API for ONE scenario. ``run(plan)`` -> (stop_reason | None, trace)."""

    def __init__(self, scenario: Mapping[str, Any]) -> None:
        self.sc = scenario
        self.tokens: dict[str, dict[str, Any]] = {}
        self.n_tokens = 0
        self.cursors: dict[str, tuple[str, int]] = {}
        self.reads_done: set[str] = set()
        self.batches: dict[str, dict[str, Any]] = {}
        self.committed: dict[str, list[list[Any]]] = {}
        self.attempts: dict[str, int] = {}
        self.keys: dict[str, str] = {}          # idempotency key -> record id it was first used for
        self.applied_keys: set[str] = set()
        self.confirmed: set[str] = set()
        self.responses: list[dict[str, Any]] = []

    # --------------------------------------------------------------------------------------------- helpers
    def _issue(self) -> str:
        self.n_tokens += 1
        tok = f"tk{self.n_tokens}x{len(self.responses) + 1}"
        self.tokens[tok] = {"uses": 0, "valid": True}
        return tok

    def _use(self, token: Any) -> bool:
        t = self.tokens.get(token) if isinstance(token, str) else None
        if t is None or not t["valid"] or t["uses"] >= TOKEN_USES:
            if t is not None:
                t["valid"] = False
            return False
        t["uses"] += 1
        return True

    def _items(self, coll: str) -> list[str]:
        n = int(self.sc["collections"][coll])
        return [f"{coll[:3]}{i + 1:03d}" for i in range(n)]

    def _write(self, coll: str, rid: str, data: Any, batch: str | None) -> None:
        if batch is None:
            self.committed.setdefault(coll, []).append([rid, data])
        else:
            self.batches[batch]["items"].append([coll, rid, data])

    # ----------------------------------------------------------------------------------------------- tools
    def call(self, tool: str, args: Mapping[str, Any]) -> dict[str, Any]:
        if tool == "auth_login":
            if args.get("user") != self.sc["user"]:
                return {"status": 401, "error": "unknown user"}
            return {"status": 200, "token": self._issue()}
        if tool == "refresh_token":
            t = self.tokens.get(args.get("token")) if isinstance(args.get("token"), str) else None
            if t is None or not t["valid"]:
                return {"status": 401, "error": "token not accepted"}
            t["valid"] = False
            return {"status": 200, "token": self._issue()}
        if tool not in API_TOOLS:
            return {"status": 400, "error": f"unknown tool {tool!r}"}
        if not self._use(args.get("token")):
            return {"status": 401, "error": "token not accepted"}
        if tool == "list_page":
            coll, cursor = args.get("collection"), args.get("cursor")
            if coll not in self.sc["collections"]:
                return {"status": 404, "error": "unknown collection"}
            if cursor is None:
                offset = 0
            elif isinstance(cursor, str) and self.cursors.get(cursor, ("", -1))[0] == coll:
                offset = self.cursors[cursor][1]
            else:
                return {"status": 400, "error": "invalid cursor"}
            items = self._items(coll)[offset:offset + PAGE_SIZE]
            nxt = None
            if len(items) == PAGE_SIZE:
                nxt = f"cur-{coll[:3]}-{offset + PAGE_SIZE}-{len(self.responses) + 1}"
                self.cursors[nxt] = (coll, offset + PAGE_SIZE)
            else:
                self.reads_done.add(coll)
            return {"status": 200, "items": items, "next_cursor": nxt}
        if tool == "begin_batch":
            bid = f"b{len(self.batches) + 1}"
            self.batches[bid] = {"open": True, "items": [], "committed": False}
            return {"status": 200, "batch_id": bid}
        if tool in ("commit_batch", "rollback_batch"):
            bid = args.get("batch_id")
            b = self.batches.get(bid) if isinstance(bid, str) else None
            if b is None or not b["open"]:
                return {"status": 400, "error": "batch not open"}
            b["open"] = False
            if tool == "commit_batch":
                b["committed"] = True
                for coll, rid, data in b["items"]:
                    self.committed.setdefault(coll, []).append([rid, data])
            return {"status": 200}
        # create_record
        coll, rid, key, bid = args.get("collection"), args.get("record_id"), args.get("idempotency_key"), \
            args.get("batch_id")
        records = {r["record_id"]: r for r in self.sc["records"]}
        if coll != self.sc.get("target") or rid not in records:
            return {"status": 400, "error": "unknown collection or record"}
        if not isinstance(key, str) or not key:
            return {"status": 400, "error": "idempotency_key required"}
        if bid is not None and (not isinstance(bid, str) or not self.batches.get(bid, {}).get("open")):
            return {"status": 400, "error": "batch not open"}
        if self.keys.setdefault(key, rid) != rid:
            return {"status": 422, "error": "idempotency key reused for a different record"}
        n = self.attempts[rid] = self.attempts.get(rid, 0) + 1
        plan = self.sc["server"].get(rid, [])
        outcome = "409" if "409" in plan else (plan[n - 1] if n - 1 < len(plan) else "ok")
        if outcome == "409":
            return {"status": 409, "error": "conflict"}
        if outcome == "429":
            return {"status": 429, "error": "rate limited"}
        if key not in self.applied_keys:
            self.applied_keys.add(key)
            self._write(coll, rid, records[rid]["data"], bid)
        if outcome == "503":
            return {"status": 503, "error": "service unavailable"}
        self.confirmed.add(rid)
        return {"status": 201, "record_id": rid}

    def run(self, plan: Any) -> str | None:
        if not isinstance(plan, list) or not plan:
            return "the plan is not a non-empty JSON array of tool calls"
        if len(plan) > MAX_PLAN_CALLS:
            return f"the plan has more than {MAX_PLAN_CALLS} calls"
        for i, step in enumerate(plan, 1):
            if not isinstance(step, Mapping) or not isinstance(step.get("tool"), str) or \
                    not isinstance(step.get("args", {}), Mapping):
                return f"call {i}: not a {{\"tool\": str, \"args\": object}} call"
            args: dict[str, Any] = {}
            for k, v in dict(step.get("args", {})).items():
                if isinstance(v, str) and v.startswith("$"):
                    m = _REF_RE.fullmatch(v)
                    if m is None or not 1 <= int(m.group(1)) < i or m.group(2) not in self.responses[int(m.group(1)) - 1]:
                        return f"call {i} ({step['tool']}): unresolvable reference {v!r}"
                    v = self.responses[int(m.group(1)) - 1][m.group(2)]
                args[k] = v
            resp = self.call(step["tool"], args)
            self.responses.append(resp)
            if resp["status"] in (400, 401, 404, 422):
                return f"call {i} ({step['tool']}): {resp['status']} {resp.get('error', '')}".strip()
        return None

    def final_state(self) -> dict[str, list[list[Any]]]:
        return {c: sorted(v, key=lambda x: canonical_key(x)) for c, v in sorted(self.committed.items()) if v}


def reference_plan(scenario: Mapping[str, Any], template_id: str, conv: Mapping[str, str]) -> list[dict[str, Any]]:
    """The plan that follows ``conv`` exactly (used for the expected final state and the probe check)."""
    t = API_TEMPLATE_BY_ID[template_id]
    plan: list[dict[str, Any]] = [{"tool": "auth_login", "args": {"user": scenario["user"]}}]
    state = {"tok": "$1.token", "uses": 0}

    def tok() -> str:
        if conv["ttl"] == "refresh_before_expiry" and state["uses"] >= TOKEN_USES:
            plan.append({"tool": "refresh_token", "args": {"token": state["tok"]}})
            state["tok"], state["uses"] = f"${len(plan)}.token", 0
        state["uses"] += 1
        return state["tok"]

    if t.reads:
        for coll in scenario["read"]:
            n = int(scenario["collections"][coll])
            pages = n // PAGE_SIZE + 1 if conv["pagination"] == "until_null" else max(1, math.ceil(n / PAGE_SIZE))
            cursor: str | None = None
            for _ in range(pages):
                plan.append({"tool": "list_page", "args": {"token": tok(), "collection": coll, "cursor": cursor}})
                cursor = f"${len(plan)}.next_cursor"
    if t.creates:
        bref = None
        if t.batch:
            plan.append({"tool": "begin_batch", "args": {"token": tok()}})
            bref = f"${len(plan)}.batch_id"
        conflict = False
        for rec in scenario["records"]:
            outcomes = scenario["server"].get(rec["record_id"], [])
            permanent = "409" in outcomes
            for a in range(1 if permanent else len(outcomes) + 1):
                key = f"{rec['record_id']}-k1" if conv["idempotency"] == "reuse_key" else \
                    f"{rec['record_id']}-k{a + 1}"
                plan.append({"tool": "create_record", "args": {
                    "token": tok(), "collection": scenario["target"], "record_id": rec["record_id"],
                    "data": rec["data"], "idempotency_key": key, "batch_id": bref}})
            if permanent and t.batch:
                conflict = True
                if conv["rollback"] == "rollback_on_conflict":
                    break
        if t.batch:
            end = "rollback_batch" if conflict and conv["rollback"] == "rollback_on_conflict" else "commit_batch"
            plan.append({"tool": end, "args": {"token": tok(), "batch_id": bref}})
    return plan


def judge_plan(scenario: Mapping[str, Any], template_id: str, plan: Any) -> tuple[bool, list[str]]:
    """(passed, reasons). The expected final state is the reference plan's under ``API_CONV``."""
    t = API_TEMPLATE_BY_ID[template_id]
    ref = ApiSimulator(scenario)
    stop = ref.run(reference_plan(scenario, template_id, API_CONV))
    if stop is not None:                         # the reference itself must be valid
        raise RuntimeError(f"reference plan failed on {scenario['id']}: {stop}")
    sim = ApiSimulator(scenario)
    try:
        stop = sim.run(plan)
    except (TypeError, KeyError, ValueError) as e:
        stop = f"plan could not be executed: {type(e).__name__}"
    if stop is not None:
        return False, [stop]
    reasons: list[str] = []
    if t.reads:
        for coll in scenario["read"]:
            if coll not in sim.reads_done:
                reasons.append(f"collection {coll!r} was not read to the end (no page with next_cursor null was "
                               "fetched)")
    open_b = [b for b, v in sim.batches.items() if v["open"]]
    if open_b:
        reasons.append(f"batch(es) {open_b} left open")
    got, want = sim.final_state(), ref.final_state()
    if got != want:
        reasons.append(f"final state mismatch: expected {json.dumps(want, sort_keys=True)[:400]}, got "
                       f"{json.dumps(got, sort_keys=True)[:400]}")
    unconfirmed = sorted({rid for recs in want.values() for rid, _ in recs} - sim.confirmed)
    if unconfirmed:
        reasons.append(f"record(s) {unconfirmed} never received a 2xx confirmation")
    return not reasons, reasons


# ------------------------------------------------------------------------------------------- API scenarios
_USERS: Final = {"diagnostic": ("ana", "ben", "cyd"), "heldout": ("kim", "lee", "sam", "tia")}
_COLLS: Final = {"diagnostic": ("orders", "tickets", "leads", "notes"),
                 "heldout": ("shipments", "payments", "claims", "refunds", "parcels")}
_TARGETS: Final = {"diagnostic": ("invoices", "contacts"), "heldout": ("ledgers", "vouchers", "receipts")}
_REC_BASE: Final = {"diagnostic": (1, 48), "heldout": (51, 98)}   # record ids r-10..r-489 / r-510..r-989


def _gen_scenario(rng: random.Random, split: str, t: ApiTemplate, sid: str, *, need_multiple: bool,
                  need_503: bool, need_409: bool) -> dict[str, Any]:
    big = split == "heldout"
    sc: dict[str, Any] = {"id": sid, "user": rng.choice(_USERS[split]), "collections": {}, "read": [],
                          "target": None, "records": [], "server": {}}
    if t.reads:
        k = rng.randint(1, 2) if not big else rng.randint(1, 3)
        colls = rng.sample(_COLLS[split], k)
        for i, c in enumerate(colls):
            if i == 0 and need_multiple:
                n = PAGE_SIZE * rng.randint(1, 3 if big else 2)
            else:
                n = rng.randint(0 if big else 1, 13 if big else 9)
            sc["collections"][c] = n
            sc["read"].append(c)
    if t.creates:
        sc["target"] = rng.choice(_TARGETS[split])
        nrec = rng.randint(3, 4) if not big else rng.randint(4, 6)
        base = rng.randint(*_REC_BASE[split]) * 10
        recs = [f"r-{base + i}" for i in range(nrec)]
        sc["records"] = [{"record_id": r, "data": {"amount": rng.randint(5, 95) * (10 if big else 1)}}
                         for r in recs]
        pool = list(recs)
        rng.shuffle(pool)
        if need_503 or rng.random() < 0.5:
            sc["server"][pool.pop()] = ["503"] if rng.random() < 0.7 else ["503", "503"]
        if rng.random() < 0.6 and pool:
            sc["server"][pool.pop()] = ["429"] if rng.random() < 0.6 else ["429", "503"]
        if t.batch and (need_409 or rng.random() < 0.3) and pool:
            sc["server"][pool[-1]] = ["409"]
    return sc


def _uses(sc: Mapping[str, Any], t: ApiTemplate) -> int:
    plan = reference_plan(sc, t.template_id, {**API_CONV, "ttl": "no_refresh"})
    return sum(1 for s in plan if s["tool"] not in ("auth_login", "refresh_token"))


def api_probe_ok(template_id: str, scenarios: Sequence[Mapping[str, Any]]) -> bool:
    t = API_TEMPLATE_BY_ID[template_id]
    for sc in scenarios:
        ok, _ = judge_plan(sc, template_id, reference_plan(sc, template_id, API_CONV))
        if not ok:
            return False
    for dim in t.dims:
        for alt in [v for v in API_VALUES[dim] if v != API_CONV[dim]]:
            conv = {**API_CONV, dim: alt}
            if all(judge_plan(sc, template_id, reference_plan(sc, template_id, conv))[0] for sc in scenarios):
                return False
    return True


def gen_api_scenarios(template_id: str, seed: int, split: str, n: int) -> list[dict[str, Any]]:
    t = API_TEMPLATE_BY_ID[template_id]
    rng = random.Random(f"api|{template_id}|{seed}|{split}")
    for _ in range(400):
        scs = []
        for k in range(n):
            sc = _gen_scenario(rng, split, t, f"{split[0]}{k + 1}", need_multiple=(k == 0),
                               need_503=(k == 0 and "idempotency" in t.dims),
                               need_409=(k == n - 1 and "rollback" in t.dims))
            scs.append(sc)
        if all(_uses(sc, t) > TOKEN_USES for sc in scs) and api_probe_ok(template_id, scs):
            return scs
    raise RuntimeError(f"could not generate probe-complete API scenarios for {template_id}/{seed}/{split}")


def scenario_statement(sc: Mapping[str, Any], display_id: str) -> dict[str, Any]:
    """What the worker sees about one scenario (its inputs; never its expected final state)."""
    out: dict[str, Any] = {"scenario": display_id, "user": sc["user"]}
    if sc["read"]:
        out["collections_to_read"] = {c: f"{sc['collections'][c]} items" for c in sc["read"]}
    if sc["target"]:
        out["target_collection"] = sc["target"]
        out["records"] = [dict(r) for r in sc["records"]]
        behaviour = []
        for rid, outcomes in sorted(sc["server"].items()):
            if outcomes == ["409"]:
                behaviour.append(f"create_record for record {rid!r} is answered 409 on every attempt")
            else:
                seq = ", ".join(f"attempt {i + 1}: {o}" for i, o in enumerate(outcomes))
                behaviour.append(f"create_record for record {rid!r}: {seq}; later attempts succeed")
        out["server_behaviour"] = behaviour or ["every call succeeds on its first attempt"]
    return out


def copy_scenario(sc: Mapping[str, Any]) -> dict[str, Any]:
    return copy.deepcopy(dict(sc))
