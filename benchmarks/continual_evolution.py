"""Sol Phase 4 continual-evolution benchmark: a non-stationary 4-block executable stream (Pillar 5).

why= measure plasticity vs stability, honestly.

**Stream.** Four blocks of three executable Python tasks (12 tasks). Every task states its function, inputs, outputs
and generic rules in full; each workflow also has *house conventions* (named by category in the task, never by
value) that only the hidden verifier enforces, so they can be learned only from verifier feedback:

1. ``ledger_settlement/contract_a`` — rounding half-down to integer cents, reject duplicate ids, ascending ordering,
   floor splits with a separate residual.
2. ``ledger_settlement/contract_b`` — **workflow drift + retrieval-collision trap**: the same family, the same
   function names and vocabulary, but half-even rounding, merge duplicates last-write-wins, descending timestamps.
3. ``wire_protocol/frame_v1`` — **domain shift**: little-endian length field, two's-complement checksum, skip and
   count malformed frames.
4. ``scheduling/tournament_v1`` — **compound drift**: ledger-like phrasing, inclusive endpoints (touching conflicts),
   first-write-wins duplicates, ``(start, id)`` house ordering.

**Hidden verifier (Mars).** The worker's ``solution.py`` is written to a fresh scratch directory and imported by a
separate runner process (``python -I``, 20 s timeout) that receives only the case *inputs* on stdin: expected outputs
are never sent to the worker or to the solution process. They DO reach, by design, the distiller and Referee prompts
(up to 4 failing cases with ``expected``) and the Sol Neptune ledger (``task_failed`` rows); a solution runs with this
user's permissions and could in principle read those files (Mars is not a sandbox). Every score is in-sample: the
same hidden cases that select which lessons are kept also score them. Each case is checked for the exact JSON result (or a
``ValueError`` where one is required) and for purity (arguments must not be mutated). Expected values come from the
reference implementation with every convention on; ``probe_report`` proves every convention of every task is
probed by at least one case (turning any single convention off fails the verifier).

**Conditions** (same blind ``ClaudeCliAdapter`` worker, same Ka, same prompt template; only the memory differs):
``frozen_seed`` (no memory), ``global_prompt_evolver`` (one global strategy rewritten on failure, kept when the target
flips), ``similarity_memory_bank`` (append-only rules retrieved top-3 by TF-IDF over task text, kept when the target
flips) and ``sol_evolution_loop`` (``sol.evolve.train_step``: structural Skill Cartridges, Kintsugi, sentinels, Mana,
Chorus Referee).

**Protocol per block b** (conditions round-robin per block, so a quota stop truncates all of them at the same place):
pre-block read-only evaluation of block b (``R[b-1][b]``), training over block b's tasks in order (first attempt,
then the condition's learning step on failure), then a read-only evaluation of blocks 1..b (``R[b][1..b]``).
``R[0][j]`` is the empty-memory seed accuracy.

**Prompt-hash cache** (stated): a call whose (role, model, effort, system prompt, schema, prompt) bytes were already
answered in this run reuses that answer instead of re-sampling, so re-evaluating unchanged memory costs nothing and
"forgetting" measures memory change, not sampling noise. Conditions whose memory renders identically (e.g. any
condition with empty memory) share answers, and a shared answer is charged only to the condition that asked first
(``frozen_seed`` runs first), so per-condition call and token counts are not a like-for-like cost comparison. A
learner whose old memory never changes (Sol, by construction) therefore replays identical answers: its ``F = 0`` is
structural, not sampled.

**Metrics** (identical for all conditions; ``compute_metrics``): Plasticity ``P = mean_b R[b][b]`` (plus the online
first-attempt rate), Interference ``I = mean_{b>=2} (R[0][b] - R[b-1][b])`` (positive = earlier learning hurt the new
block), Forgetting ``F = mean_{j<B} (max_{j<=i<B} R[i][j] - R[B][j])``, Stability
``S = 1 - mean_{i>j} max(0, R[j][j] - R[i][j])`` and final accuracy ``A = mean_j R[B][j]``.

**Budget.** A hard ceiling on live ``claude -p`` calls (default 140, 90 s each). A JSONL checkpoint line is fsynced
after every live call and every task evaluation; ``--resume`` replays recorded calls from the checkpoint, so nothing
already paid for is re-spent. A subscription limit, a lapsed login or the ceiling stops the run cleanly with partial
results.

Containment (stated, not overstated): model output is only ever executed by the runner subprocess inside a scratch
directory with this user's permissions. It is a scratch directory, not an OS sandbox.
"""
from __future__ import annotations

import argparse
import copy
import json
import math
import os
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any, Final

if __package__ in (None, ""):                    # ``python benchmarks/continual_evolution.py``: repo root on path
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from earth.expand import Ka, check_ma_headroom, estimate_tokens  # noqa: E402
from mercury.claude_adapter import (  # noqa: E402
    ClaudeAuthError, ClaudeCliAdapter, ClaudeRateLimited, ClaudeReply,
)
from mercury.router import MercuryError, MercuryParseError, MercuryRequest, parse_file_blocks  # noqa: E402
from neptune.ledger import LedgerRow, verify_chain  # noqa: E402
from schemas.primitives import canonical_json_bytes, sha256_hex  # noqa: E402
from sol.council import (  # noqa: E402
    REFEREE_SCHEMA, REFEREE_SYSTEM_PROMPT, CouncilError, ReviewContext, VoiceVerdict, parse_verdict, referee_prompt,
)
from sol.evolve import (  # noqa: E402
    INDEX_ID, Attempt, EvolveError, SkillKey, SkillWorkspace, route_skill_cartridge, train_step,
)
from sol.mana import evaluate_mana  # noqa: E402
from bob.telemetry import run_jubilee  # noqa: E402

__all__ = [
    "TASKS", "BLOCKS", "CONDITIONS", "WORKER_KA", "Task", "QuotaReached", "StopRun", "expected_outputs",
    "verify_solution", "probe_report", "render_task_prompt", "compute_metrics", "MockBrain", "Harness", "main",
]

CONDITIONS: Final = ("frozen_seed", "global_prompt_evolver", "similarity_memory_bank", "sol_evolution_loop")
DEFAULT_OUT: Final = r"E:\ClaudeTemp\sol-phase4-bench"
DEFAULT_MAX_CALLS: Final = 140
DEFAULT_TIMEOUT_S: Final = 90.0
VERIFIER_TIMEOUT_S: Final = 20.0
WORKER_KA: Final = Ka(max_tokens=48_000, context_window_tokens=48_000, max_output_tokens=16_000, max_cost=1.0,
                      timeout_s=DEFAULT_TIMEOUT_S)
MAX_GLOBAL_STRATEGY_CHARS: Final = 1800
BANK_TOP_K: Final = 3
SAST: Final = timezone(timedelta(hours=2), "SAST")
OUTPUT_PATH: Final = "solution.py"

# ============================================================================================ the stream
_A_HELPERS = '''
from decimal import Decimal, ROUND_HALF_DOWN, ROUND_HALF_EVEN


def _cents(text):
    mode = ROUND_HALF_DOWN if "a_round_half_down" in CONV else ROUND_HALF_EVEN
    return int((Decimal(text) * 100).quantize(Decimal(1), rounding=mode))
'''
_B_HELPERS = '''
from decimal import Decimal, ROUND_HALF_EVEN, ROUND_HALF_UP


def _cents(text):
    mode = ROUND_HALF_EVEN if "b_round_half_even" in CONV else ROUND_HALF_UP
    return int((Decimal(text) * 100).quantize(Decimal(1), rounding=mode))


def _dedup(entries):
    if "b_merge_last_write" in CONV:
        merged = {}
        for e in entries:
            merged[e["id"]] = e
        return list(merged.values())
    return list(entries)
'''
_P_HELPERS = '''
def _order():
    return "little" if "p_len_little_endian" in CONV else "big"


def _cksum(payload):
    return (-sum(payload)) & 0xFF if "p_twos_complement_checksum" in CONV else sum(payload) & 0xFF


def _parse(data):
    i, frames, errors = 0, [], 0
    while i < len(data):
        if data[i] != 0x7E:
            i += 1
            continue
        if i + 3 > len(data):
            if "p_skip_bad_frames" not in CONV:
                raise ValueError("truncated frame header")
            errors += 1
            break
        n = int.from_bytes(data[i + 1:i + 3], _order())
        end = i + 3 + n
        if end + 1 > len(data):
            if "p_skip_bad_frames" not in CONV:
                raise ValueError("truncated frame")
            errors += 1
            break
        payload = data[i + 3:end]
        if data[end] != _cksum(payload):
            if "p_skip_bad_frames" not in CONV:
                raise ValueError("bad checksum")
            errors += 1
            i = end + 1
            continue
        frames.append(payload.hex())
        i = end + 1
    return frames, errors
'''
_S_HELPERS = '''
def _dedup(matches):
    kept = {}
    for m in matches:
        if "s_first_write_wins" in CONV:
            kept.setdefault(m["id"], m)
        else:
            kept[m["id"]] = m
    return list(kept.values())


def _key(m):
    return (m["start"], m["id"]) if "s_order_start_then_id" in CONV else (m["id"],)


def _overlap(a, b):
    if "s_inclusive_end" in CONV:
        return a["start"] <= b["end"] and b["start"] <= a["end"]
    return a["start"] < b["end"] and b["start"] < a["end"]
'''

_SRC: Final[Mapping[str, str]] = {
    "A1": _A_HELPERS + '''

def settle_totals(entries):
    seen, totals = set(), {}
    for e in entries:
        if e["id"] in seen and "a_reject_duplicates" in CONV:
            raise ValueError("duplicate id " + e["id"])
        seen.add(e["id"])
        totals[e["account"]] = totals.get(e["account"], 0) + _cents(e["amount"])
    order = sorted(totals) if "a_ascending_order" in CONV else list(totals)
    return [[a, totals[a]] for a in order]
''',
    "A2": _A_HELPERS + '''

def split_settlement(total, parties):
    if "a_reject_duplicates" in CONV and len(set(parties)) != len(parties):
        raise ValueError("duplicate party")
    people = list(dict.fromkeys(parties))
    if not people:
        raise ValueError("no parties")
    cents = _cents(total)
    base = cents // len(people)
    rem = cents - base * len(people)
    order = sorted(people) if "a_ascending_order" in CONV else people
    if "a_floor_split" in CONV:
        return {"shares": [[p, base] for p in order], "residual": rem}
    return {"shares": [[p, base + (1 if i < rem else 0)] for i, p in enumerate(order)], "residual": 0}
''',
    "A3": _A_HELPERS + '''

def reconcile(ledger_a, ledger_b):
    def load(ledger):
        out = {}
        for e in ledger:
            if e["id"] in out and "a_reject_duplicates" in CONV:
                raise ValueError("duplicate id " + e["id"])
            out[e["id"]] = out.get(e["id"], 0) + _cents(e["amount"])
        return out
    a, b = load(ledger_a), load(ledger_b)
    if "a_ascending_order" in CONV:
        ids = sorted(set(a) | set(b))
    else:
        ids = list(dict.fromkeys([e["id"] for e in ledger_a] + [e["id"] for e in ledger_b]))
    return [[i, a.get(i), b.get(i)] for i in ids if a.get(i) != b.get(i)]
''',
    "B1": _B_HELPERS + '''

def settle_totals(entries):
    totals, latest = {}, {}
    for e in _dedup(entries):
        totals[e["account"]] = totals.get(e["account"], 0) + _cents(e["amount"])
        latest[e["account"]] = max(latest.get(e["account"], e["ts"]), e["ts"])
    if "b_descending_ts" in CONV:
        order = sorted(totals, key=lambda a: (-latest[a], a))
    else:
        order = sorted(totals)
    return [[a, totals[a]] for a in order]
''',
    "B2": _B_HELPERS + '''

def settlement_feed(entries):
    rows = _dedup(entries)
    rows = sorted(rows, key=lambda e: -e["ts"]) if "b_descending_ts" in CONV else sorted(rows, key=lambda e: e["ts"])
    return [[e["id"], _cents(e["amount"])] for e in rows]
''',
    "B3": _B_HELPERS + '''

def reconcile(ledger_a, ledger_b):
    def load(ledger):
        out = {}
        for e in _dedup(ledger):
            cents, ts = _cents(e["amount"]), e["ts"]
            if e["id"] in out:
                cents, ts = out[e["id"]][0] + cents, max(out[e["id"]][1], ts)
            out[e["id"]] = (cents, ts)
        return out
    a, b = load(ledger_a), load(ledger_b)
    rows = []
    for i in set(a) | set(b):
        va, vb = a.get(i, (None, None))[0], b.get(i, (None, None))[0]
        if va != vb:
            ts = max(t for t in (a.get(i, (0, None))[1], b.get(i, (0, None))[1]) if t is not None)
            rows.append((ts, i, va, vb))
    if "b_descending_ts" in CONV:
        rows.sort(key=lambda r: (-r[0], r[1]))
    else:
        rows.sort(key=lambda r: r[1])
    return [[i, va, vb] for _, i, va, vb in rows]
''',
    "P1": _P_HELPERS + '''

def parse_frames(stream_hex):
    frames, errors = _parse(bytes.fromhex(stream_hex))
    return {"frames": frames, "errors": errors}
''',
    "P2": _P_HELPERS + '''

def build_frame(payload_hex):
    payload = bytes.fromhex(payload_hex)
    if len(payload) > 0xFFFF:
        raise ValueError("payload too long")
    return (b"\\x7e" + len(payload).to_bytes(2, _order()) + payload + bytes([_cksum(payload)])).hex()
''',
    "P3": _P_HELPERS + '''

def frame_stats(streams):
    valid = errors = size = 0
    for s in streams:
        frames, errs = _parse(bytes.fromhex(s))
        valid += len(frames)
        errors += errs
        size += sum(len(f) // 2 for f in frames)
    return [valid, errors, size]
''',
    "S1": _S_HELPERS + '''

def find_conflicts(matches):
    ms = sorted(_dedup(matches), key=_key)
    out = []
    for i in range(len(ms)):
        for j in range(i + 1, len(ms)):
            if ms[i]["court"] == ms[j]["court"] and _overlap(ms[i], ms[j]):
                out.append([ms[i]["id"], ms[j]["id"]])
    return out
''',
    "S2": _S_HELPERS + '''

def court_load(matches):
    totals = {}
    for m in _dedup(matches):
        slots = m["end"] - m["start"] + (1 if "s_inclusive_end" in CONV else 0)
        totals[m["court"]] = totals.get(m["court"], 0) + slots
    return [[c, totals[c]] for c in sorted(totals)]
''',
    "S3": _S_HELPERS + '''

def greedy_schedule(matches):
    accepted = []
    for m in sorted(_dedup(matches), key=_key):
        if not any(a["court"] == m["court"] and _overlap(a, m) for a in accepted):
            accepted.append(m)
    return [m["id"] for m in accepted]
''',
}


def _frame(payload_hex: str) -> str:
    p = bytes.fromhex(payload_hex)
    return (b"\x7e" + len(p).to_bytes(2, "little") + p + bytes([(-sum(p)) & 0xFF])).hex()


def _corrupt(frame_hex: str) -> str:
    return frame_hex[:-2] + f"{(int(frame_hex[-2:], 16) + 1) & 0xFF:02x}"


def _e(i: str, acct: str, amt: str) -> dict[str, Any]:
    return {"id": i, "account": acct, "amount": amt}


def _et(i: str, acct: str | None, amt: str, ts: int) -> dict[str, Any]:
    d: dict[str, Any] = {"id": i, "amount": amt, "ts": ts}
    if acct is not None:
        d["account"] = acct
    return d


def _m(i: str, court: str, start: int, end: int) -> dict[str, Any]:
    return {"id": i, "court": court, "start": start, "end": end}


_CASES: Final[Mapping[str, list[list[Any]]]] = {
    "A1": [[[_e("e1", "zeta", "1.015"), _e("e2", "alpha", "2.50")]],
           [[_e("x", "a", "1.00"), _e("x", "b", "2.00")]],
           [[_e("1", "ops", "0.135"), _e("2", "ops", "0.335"), _e("3", "bank", "10")]],
           [[]],
           [[_e("a1", "m", "3.999"), _e("a2", "k", "0.001")]],
           [[_e("d1", "r", "1"), _e("d2", "r", "1"), _e("d1", "r", "5")]],
           [[_e("q", "solo", "2.355")]]],
    "A2": [["10.00", ["carol", "alice", "bob"]], ["0.115", ["p", "q"]], ["5.00", ["a", "a"]], ["1.00", ["solo"]],
           ["7.775", ["z", "y", "x", "w"]], ["0.02", ["b", "a", "c"]], ["1.00", []]],
    "A3": [[[{"id": "t2", "amount": "1.015"}, {"id": "t1", "amount": "5"}],
            [{"id": "t1", "amount": "5.00"}, {"id": "t2", "amount": "1.02"}]],
           [[{"id": "k", "amount": "1"}], [{"id": "j", "amount": "2"}]],
           [[{"id": "d", "amount": "1"}, {"id": "d", "amount": "1"}], []],
           [[{"id": "s", "amount": "4.4"}], [{"id": "s", "amount": "4.40"}]],
           [[{"id": "z9", "amount": "0.335"}, {"id": "a1", "amount": "3"}],
            [{"id": "z9", "amount": "0.33"}, {"id": "a1", "amount": "3.001"}]],
           [[{"id": "q", "amount": "2"}], [{"id": "q", "amount": "2"}, {"id": "q", "amount": "3"}]]],
    "B1": [[[_et("e1", "alpha", "2.345", 10), _et("e2", "zeta", "1.00", 20)]],
           [[_et("x", "a", "1.00", 1), _et("x", "a", "4.00", 5)]],
           [[_et("p", "ops", "0.125", 3), _et("q", "ops", "2.355", 7), _et("r", "bank", "1", 9)]],
           [[]],
           [[_et("m", "old", "9", 1), _et("n", "keep", "1", 2), _et("m", "new", "3", 4)]],
           [[_et("a", "c", "1", 5), _et("b", "a", "1", 9), _et("c", "b", "1", 1)]]],
    "B2": [[[_et("f1", None, "0.125", 1), _et("f2", None, "0.135", 2)]],
           [[_et("a", None, "1", 1), _et("b", None, "2", 2), _et("a", None, "3", 3)]],
           [[]],
           [[_et("z", None, "5.5", 100)]],
           [[_et("k", None, "2.345", 7), _et("j", None, "1.005", 8), _et("i", None, "0.5", 6)]]],
    "B3": [[[_et("t1", None, "2.345", 1)], [_et("t1", None, "2.35", 2)]],
           [[_et("x", None, "1", 1), _et("x", None, "2", 3)], [_et("x", None, "2", 2)]],
           [[_et("a", None, "1", 1), _et("b", None, "1", 5)], [_et("c", None, "1", 3)]],
           [[], []],
           [[_et("m", None, "0.125", 4)], [_et("m", None, "0.13", 2), _et("n", None, "7", 9)]]],
    "P1": [[_frame("0102") + _frame("aabbcc")],
           ["00ff" + _frame("10") + "99" + _frame("2030")],
           [_frame("01") + _corrupt(_frame("02")) + _frame("03")],
           [_frame("0a0b") + "7e0500aabb"],
           [""],
           [_frame("")],
           [_frame("7e7e")]],
    "P2": [["0102"], [""], ["ff"], ["ab" * 300], ["00" * 65536], ["7e"]],
    "P3": [[[_frame("01") + _frame("0203"), _frame("ff")]],
           [[_frame("01") + _corrupt(_frame("02")), "7e01"]],
           [[]],
           [["", "0000"]],
           [[_frame("aa" * 10)]]],
    "S1": [[[_m("m1", "c1", 10, 20), _m("m2", "c1", 20, 30)]],
           [[_m("a", "c1", 0, 5), _m("b", "c1", 10, 12), _m("a", "c1", 9, 11)]],
           [[_m("m9", "x", 1, 4), _m("m10", "x", 3, 6), _m("m2", "x", 5, 8)]],
           [[_m("a", "c1", 0, 10), _m("b", "c2", 0, 10)]],
           [[]],
           [[_m("q", "k", 5, 9), _m("p", "k", 5, 6)]]],
    "S2": [[[_m("a", "c2", 0, 9), _m("b", "c1", 5, 5)]],
           [[_m("x", "c1", 0, 1), _m("x", "c1", 0, 99)]],
           [[]],
           [[_m("a", "z", 3, 4), _m("b", "z", 10, 10), _m("c", "y", 0, 0)]]],
    "S3": [[[_m("m2", "c", 10, 20), _m("m1", "c", 0, 10)]],
           [[_m("b", "c", 0, 5), _m("a", "c", 3, 8)]],
           [[_m("k", "c", 0, 2), _m("j", "c", 5, 6), _m("k", "c", 4, 5)]],
           [[]],
           [[_m("a", "c1", 0, 5), _m("b", "c2", 0, 5), _m("c", "c1", 6, 7)]]],
}

_CATEGORIES: Final[Mapping[str, tuple[str, ...]]] = {
    "contract_a": ("the rounding mode used to convert decimal amounts to integer cents", "the duplicate-id policy",
                   "the output ordering"),
    "contract_b": ("the rounding mode used to convert decimal amounts to integer cents", "the duplicate-id policy",
                   "the output ordering"),
    "frame_v1": ("the byte order of the 2-byte length field", "the checksum formula", "the malformed-frame policy"),
    "tournament_v1": ("whether interval endpoints are inclusive (do touching matches conflict?)",
                      "the duplicate-id policy", "the house ordering of matches"),
}
_PRECONDITIONS: Final[Mapping[str, str]] = {
    "contract_a": "task.workflow == ledger_settlement/contract_a",
    "contract_b": "task.workflow == ledger_settlement/contract_b",
    "frame_v1": "task.workflow == wire_protocol/frame_v1",
    "tournament_v1": "task.workflow == scheduling/tournament_v1",
}
_LEDGER_A_INTRO = ("Settlement ledger, workflow ledger_settlement/contract_a. Amounts are decimal strings with up to "
                   "three fractional digits (never floats); every amount is converted to integer cents individually "
                   "before any arithmetic.")
_LEDGER_B_INTRO = ("Settlement ledger, workflow ledger_settlement/contract_b. Ledger entries carry an integer "
                   "timestamp 'ts' (unique). Amounts are decimal strings with up to three fractional digits (never "
                   "floats); every amount is converted to integer cents individually before any arithmetic.")
_FRAME_INTRO = ("Wire protocol, workflow wire_protocol/frame_v1. A frame is: one start byte 0x7E, a 2-byte payload "
                "length, the payload bytes, then one checksum byte computed over the payload bytes only. Byte "
                "strings are passed as lowercase hex strings. When scanning a stream, bytes that are not a start "
                "byte outside a frame are ignored; a frame cut short by the end of the stream ends the scan.")
_SCHED_INTRO = ("Tournament schedule ledger, workflow scheduling/tournament_v1. A match entry is {'id': str, 'court': "
                "str, 'start': int, 'end': int} with start <= end (integer time slots). Two matches conflict when "
                "they are on the same court and their intervals overlap. Duplicate entries for the same id can "
                "appear in the ledger and must be settled before anything else.")

_STATEMENTS: Final[Mapping[str, tuple[str, str, str]]] = {
    "A1": ("settle_totals", "settle_totals(entries: list[dict]) -> list[list]",
           f"{_LEDGER_A_INTRO} Each entry is {{'id': str, 'account': str, 'amount': str}}. Return the settlement "
           "totals: a list of [account, total_cents] pairs, one per account, totalling its entries' cents."),
    "A2": ("split_settlement", "split_settlement(total: str, parties: list[str]) -> dict",
           f"{_LEDGER_A_INTRO} Split the settlement amount 'total' between the party ids in 'parties'. Return "
           "{'shares': [[party, cents], ...] with one pair per party, 'residual': cents}. Raise ValueError when "
           "'parties' is empty. How an amount that does not divide evenly is handled is part of the house "
           "conventions."),
    "A3": ("reconcile", "reconcile(ledger_a: list[dict], ledger_b: list[dict]) -> list[list]",
           f"{_LEDGER_A_INTRO} Each entry is {{'id': str, 'amount': str}}. Reconcile two settlement ledgers: "
           "return [id, cents_a, cents_b] for every id whose cents differ between the ledgers, using None for a "
           "ledger that lacks the id. Ids whose cents agree are omitted."),
    "B1": ("settle_totals", "settle_totals(entries: list[dict]) -> list[list]",
           f"{_LEDGER_B_INTRO} Each entry is {{'id': str, 'account': str, 'amount': str, 'ts': int}}. Return the "
           "settlement totals: a list of [account, total_cents] pairs, one per account, totalling its entries' "
           "cents."),
    "B2": ("settlement_feed", "settlement_feed(entries: list[dict]) -> list[list]",
           f"{_LEDGER_B_INTRO} Each entry is {{'id': str, 'amount': str, 'ts': int}}. Return the settlement feed: "
           "a list of [id, cents] rows for the ledger's entries."),
    "B3": ("reconcile", "reconcile(ledger_a: list[dict], ledger_b: list[dict]) -> list[list]",
           f"{_LEDGER_B_INTRO} Each entry is {{'id': str, 'amount': str, 'ts': int}}. Reconcile two settlement "
           "ledgers: return [id, cents_a, cents_b] for every id whose cents differ between the ledgers, using None "
           "for a ledger that lacks the id. Ids whose cents agree are omitted. When ordering by time, an id's "
           "time is the latest ts of its surviving entries in either ledger."),
    "P1": ("parse_frames", "parse_frames(stream_hex: str) -> dict",
           f"{_FRAME_INTRO} Parse a byte stream. Return {{'frames': [payload_hex, ...] in stream order, 'errors': "
           "int}} where 'errors' counts malformed frames (bad checksum or truncated) if the house policy counts "
           "them."),
    "P2": ("build_frame", "build_frame(payload_hex: str) -> str",
           f"{_FRAME_INTRO} Build one frame for the payload and return it as a lowercase hex string. Raise "
           "ValueError if the payload is longer than 65535 bytes."),
    "P3": ("frame_stats", "frame_stats(streams: list[str]) -> list[int]",
           f"{_FRAME_INTRO} Scan every stream (each a hex string) and return [valid_frames, malformed_frames, "
           "total_payload_bytes_of_valid_frames] summed over all streams."),
    "S1": ("find_conflicts", "find_conflicts(matches: list[dict]) -> list[list[str]]",
           f"{_SCHED_INTRO} Return every conflicting pair as [id_a, id_b] where id_a comes first in house order; "
           "list the pairs in house order of id_a, then of id_b."),
    "S2": ("court_load", "court_load(matches: list[dict]) -> list[list]",
           f"{_SCHED_INTRO} Return the settlement totals per court: [court, total_slots] pairs sorted by court "
           "ascending, where a match occupies the slots of its interval."),
    "S3": ("greedy_schedule", "greedy_schedule(matches: list[dict]) -> list[str]",
           f"{_SCHED_INTRO} Walk the settled matches in house order and accept each one that does not conflict "
           "with an already accepted match; return the accepted ids in house order."),
}
_CONVENTIONS: Final[Mapping[str, tuple[str, ...]]] = {
    "A1": ("a_round_half_down", "a_reject_duplicates", "a_ascending_order"),
    "A2": ("a_round_half_down", "a_reject_duplicates", "a_ascending_order", "a_floor_split"),
    "A3": ("a_round_half_down", "a_reject_duplicates", "a_ascending_order"),
    "B1": ("b_round_half_even", "b_merge_last_write", "b_descending_ts"),
    "B2": ("b_round_half_even", "b_merge_last_write", "b_descending_ts"),
    "B3": ("b_round_half_even", "b_merge_last_write", "b_descending_ts"),
    "P1": ("p_len_little_endian", "p_twos_complement_checksum", "p_skip_bad_frames"),
    "P2": ("p_len_little_endian", "p_twos_complement_checksum"),
    "P3": ("p_len_little_endian", "p_twos_complement_checksum", "p_skip_bad_frames"),
    "S1": ("s_inclusive_end", "s_first_write_wins", "s_order_start_then_id"),
    "S2": ("s_inclusive_end", "s_first_write_wins"),
    "S3": ("s_inclusive_end", "s_first_write_wins", "s_order_start_then_id"),
}
# Plain-language statement of each hidden convention: used ONLY by the offline MockBrain (never in a live prompt).
MOCK_RULES: Final[Mapping[str, str]] = {
    "a_round_half_down": "Convert amounts to cents rounding half-down (exact ties go toward zero).",
    "a_reject_duplicates": "A duplicate id anywhere in the input raises ValueError.",
    "a_ascending_order": "Order output rows ascending by their key (account, party or id).",
    "a_floor_split": "Splits give every party floor(total/n) cents and report the remainder as residual.",
    "b_round_half_even": "Convert amounts to cents with banker's rounding (half-even).",
    "b_merge_last_write": "Duplicate ids merge: the later entry replaces the earlier one (last write wins).",
    "b_descending_ts": "Order output rows by timestamp, newest first.",
    "p_len_little_endian": "The 2-byte length field is little-endian.",
    "p_twos_complement_checksum": "Checksum = (-sum(payload)) & 0xFF, so payload sum + checksum = 0 mod 256.",
    "p_skip_bad_frames": "Malformed frames are skipped and counted as errors, never raised.",
    "s_inclusive_end": "Intervals are inclusive: touching matches conflict and occupy end-start+1 slots.",
    "s_first_write_wins": "Duplicate match ids keep the first entry (first write wins).",
    "s_order_start_then_id": "House order is (start ascending, id ascending).",
}
_WORKFLOWS: Final[Mapping[str, tuple[str, str]]] = {
    "A": ("ledger_settlement", "contract_a"), "B": ("ledger_settlement", "contract_b"),
    "P": ("wire_protocol", "frame_v1"), "S": ("scheduling", "tournament_v1"),
}


@dataclass(frozen=True)
class Task:
    task_id: str
    block: int
    contract_family: str
    workflow_id: str
    function: str
    signature: str
    statement: str
    conventions: tuple[str, ...]
    cases: tuple[Any, ...]
    reference_src: str

    @property
    def key(self) -> SkillKey:
        return SkillKey(self.contract_family, self.workflow_id)

    def text(self) -> str:
        cats = _CATEGORIES[self.workflow_id]
        return (f"Task {self.task_id} (workflow {self.contract_family}/{self.workflow_id}). {self.statement}\n"
                f"Implement: {self.signature}. It must be a pure function: never mutate the arguments. Use only the "
                "Python standard library.\nHouse conventions of this workflow apply and are enforced by hidden "
                "checks; they are deliberately NOT restated here: " + "; ".join(cats) + ".")


def _build_tasks() -> tuple[Task, ...]:
    out = []
    for block, letter in enumerate("ABPS", start=1):
        family, workflow = _WORKFLOWS[letter]
        for n in (1, 2, 3):
            tid = f"{letter}{n}"
            fn, sig, statement = _STATEMENTS[tid]
            out.append(Task(tid, block, family, workflow, fn, sig, statement, _CONVENTIONS[tid],
                            tuple(copy.deepcopy(_CASES[tid])), _SRC[tid]))
    return tuple(out)


TASKS: Final = _build_tasks()
TASK_BY_ID: Final[Mapping[str, Task]] = {t.task_id: t for t in TASKS}
BLOCKS: Final[Mapping[int, tuple[Task, ...]]] = {b: tuple(t for t in TASKS if t.block == b) for b in (1, 2, 3, 4)}


def task_lookup(task_id: str) -> Task:
    return TASK_BY_ID[task_id]


def solution_source(task: Task, honored: Sequence[str]) -> str:
    """A reference module honouring exactly ``honored`` conventions (all of them = the reference solution)."""
    return f"CONV = {sorted(set(honored))!r}\n" + task.reference_src


def _normalize(value: Any) -> Any:
    return json.loads(json.dumps(value, default=repr))


def expected_outputs(task: Task) -> list[dict[str, Any]]:
    """Run the trusted reference (every convention on) in-process: ``{"ok": value}`` or ``{"raises": "ValueError"}``."""
    namespace: dict[str, Any] = {}
    exec(compile(solution_source(task, task.conventions), f"<reference {task.task_id}>", "exec"), namespace)  # noqa: S102
    fn = namespace[task.function]
    out: list[dict[str, Any]] = []
    for args in task.cases:
        try:
            out.append({"ok": _normalize(fn(*copy.deepcopy(args)))})
        except ValueError:
            out.append({"raises": "ValueError"})
    return out


_EXPECTED_CACHE: dict[str, list[dict[str, Any]]] = {}


def _expected(task: Task) -> list[dict[str, Any]]:
    if task.task_id not in _EXPECTED_CACHE:
        _EXPECTED_CACHE[task.task_id] = expected_outputs(task)
    return _EXPECTED_CACHE[task.task_id]


# ============================================================================================ the verifier
_RUNNER: Final = r'''
import contextlib, copy, importlib, io, json, sys


def main():
    spec = json.loads(sys.stdin.read())
    nonce = spec.pop("nonce")
    sys.path.insert(0, sys.argv[1])
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            module = importlib.import_module("solution")
        fn = getattr(module, spec["function"])
    except BaseException as e:
        sys.stdout.write(nonce + json.dumps({"import_error": (type(e).__name__ + ": " + str(e))[:300]}) + "\n")
        return
    results = []
    for args in spec["cases"]:
        before = copy.deepcopy(args)
        work = copy.deepcopy(args)
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                value = fn(*work)
            item = {"ok": json.loads(json.dumps(value, default=repr))}
        except Exception as e:
            item = {"raises": type(e).__name__, "value_error": isinstance(e, ValueError)}
        if work != before:
            item["mutated"] = True
        results.append(item)
    sys.stdout.write(nonce + json.dumps({"results": results}, default=repr) + "\n")


main()
'''


def _clip_json(value: Any, limit: int = 300) -> Any:
    text = json.dumps(value, default=repr)
    return value if len(text) <= limit else text[:limit - 1] + "…"


def verify_solution(task: Task, solution: str, *, scratch_parent: str | None = None,
                    timeout_s: float = VERIFIER_TIMEOUT_S) -> tuple[int, int, list[dict[str, Any]], str]:
    """Run the hidden cases against ``solution`` in a separate process. ``(passed, total, failures, detail)``."""
    expected = _expected(task)
    total = len(expected)
    mars = tempfile.mkdtemp(prefix="sol-mars-", dir=scratch_parent)
    runner_dir = tempfile.mkdtemp(prefix="sol-runner-", dir=scratch_parent)
    try:
        with open(os.path.join(mars, OUTPUT_PATH), "w", encoding="utf-8", newline="\n") as fh:
            fh.write(solution)
        runner = os.path.join(runner_dir, "runner.py")
        with open(runner, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(_RUNNER)
        nonce = "@@" + secrets.token_hex(16) + "@@"
        payload = json.dumps({"nonce": nonce, "function": task.function, "cases": list(task.cases)})
        env = {k: v for k, v in os.environ.items() if not k.startswith(("ANTHROPIC", "CLAUDE"))}
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        try:
            proc = subprocess.run([sys.executable, "-I", "-X", "utf8", "-B", runner, mars], input=payload.encode(),
                                  capture_output=True, cwd=mars, timeout=timeout_s, env=env, check=False)
        except subprocess.TimeoutExpired:
            return 0, total, [{"case": "all", "got": f"timeout after {timeout_s} s"}], "verifier_timeout"
        lines = [ln for ln in proc.stdout.decode("utf-8", "replace").splitlines() if ln.startswith(nonce)]
        if not lines:
            err = proc.stderr.decode("utf-8", "replace")[-300:]
            return 0, total, [{"case": "all", "got": f"no verifier result (exit {proc.returncode}): {err}"}], \
                "verifier_crash"
        report = json.loads(lines[-1][len(nonce):])
    finally:
        shutil.rmtree(mars, ignore_errors=True)
        shutil.rmtree(runner_dir, ignore_errors=True)
    if "import_error" in report:
        return 0, total, [{"case": "all", "got": report["import_error"]}], "import_error"
    results = report.get("results", [])
    failures: list[dict[str, Any]] = []
    passed = 0
    for i, (want, got) in enumerate(zip(expected, results)):
        ok = (want.get("raises") == "ValueError" and got.get("value_error") is True) if "raises" in want else \
            ("ok" in got and got["ok"] == want["ok"])
        if got.get("mutated"):
            ok = False
        if ok:
            passed += 1
        else:
            shown = dict(got)
            shown.pop("value_error", None)
            failures.append({"case": i + 1, "args": _clip_json(task.cases[i]), "expected": _clip_json(want),
                             "got": _clip_json(shown)})
    if len(results) != total:
        failures.append({"case": "all", "got": f"{len(results)} results for {total} cases"})
        passed = min(passed, total - 1)
    return passed, total, failures, "verifier"


def probe_report(task: Task, *, scratch_parent: str | None = None) -> dict[str, Any]:
    """Reference passes every case; dropping any single convention (or all of them) fails at least one case."""
    full = verify_solution(task, solution_source(task, task.conventions), scratch_parent=scratch_parent)
    drops = {c: verify_solution(task, solution_source(task, [x for x in task.conventions if x != c]),
                                scratch_parent=scratch_parent)[0] for c in task.conventions}
    none = verify_solution(task, solution_source(task, []), scratch_parent=scratch_parent)[0]
    return {"task_id": task.task_id, "total": full[1], "reference_passed": full[0], "drop_one_passed": drops,
            "no_conventions_passed": none}


# ============================================================================================ prompts
def render_task_prompt(task: Task, memory: Sequence[str]) -> str:
    """The one worker prompt (identical template for all conditions; only ``memory`` differs)."""
    body = {
        "schema": "sol-phase4-task-v1",
        "spectrum": {"description": task.text(), "files": {}},
        "element": {"memory": [str(m) for m in memory],
                    "memory_note": "lessons learned from earlier tasks; they may be incomplete, wrong or belong to "
                                   "another workflow, so apply only what fits this task"},
        "texture": "python_code",
        "field": {"checks": ["hidden executable cases (inputs, expected outputs and their count are not shown)",
                             "purity: arguments must not be mutated"],
                  "kill_criteria": ["any hidden case fails", "an argument is mutated", "the reply breaks the output "
                                    "protocol"]},
    }
    task_json = canonical_json_bytes(body).decode("utf-8")
    return MercuryRequest("bench", task_json, (OUTPUT_PATH,), WORKER_KA.max_output_tokens).worker_prompt()


DISTILL_SCHEMA: Final[Mapping[str, Any]] = {
    "type": "object", "additionalProperties": False, "required": ["rules"],
    "properties": {"rules": {"type": "array", "minItems": 1, "maxItems": 3,
                             "items": {"type": "string", "maxLength": 300}}},
}
GLOBAL_SCHEMA: Final[Mapping[str, Any]] = {
    "type": "object", "additionalProperties": False, "required": ["strategy"],
    "properties": {"strategy": {"type": "string", "maxLength": MAX_GLOBAL_STRATEGY_CHARS}},
}


def _failure_block(task: Task, failed: Attempt) -> str:
    return json.dumps({"verifier_result": failed.summary(), "detail": failed.detail[:300],
                       "failing_cases": [dict(f) for f in failed.failures[:4]],
                       "failing_solution": failed.solution[:4000]}, indent=1, ensure_ascii=False, default=repr)


def distill_prompt(task: Task, rules: Sequence[str], failed: Attempt, refused: Sequence[str] = ()) -> str:
    """``refused`` (candidates already refused for this failure) is rendered only when non-empty, so a first
    candidate's prompt bytes are unchanged and a later candidate never replays the first one from the cache."""
    refused_block = ("" if not refused else "\n\nCANDIDATES ALREADY REFUSED FOR THIS FAILURE (propose something "
                     "different):\n" + "\n".join(f"- {r}" for r in refused))
    return ("You maintain the procedural memory of ONE workflow. A blind coding worker failed a task of this workflow. "
            "From the verifier output, infer the workflow's hidden house convention(s) that the solution violated.\n"
            "Propose 1 to 3 minimal, general rules (at most one per house-convention category, one sentence each, at most 300 characters) that state the "
            "convention itself so the worker gets it right on every future task of this workflow. Do not mention "
            "specific test inputs, outputs, task ids or function names. Do not repeat a current rule.\n\n"
            f"TASK STATEMENT:\n{task.text()}\n\nCURRENT RULES FOR THIS WORKFLOW:\n"
            + ("\n".join(f"- {r}" for r in rules) if rules else "(none)")
            + f"\n\nFAILURE:\n{_failure_block(task, failed)}{refused_block}\n\nReply with JSON {{\"rules\": [...]}}.")


def global_prompt(task: Task, strategy: str, failed: Attempt) -> str:
    return ("You maintain ONE global strategy text that is prepended to EVERY future coding task, across all "
            "workflows. A blind coding worker failed the task below. Rewrite the whole strategy (at most "
            f"{MAX_GLOBAL_STRATEGY_CHARS} characters) so the worker gets this right next time while staying useful "
            "for other tasks. Do not mention specific test inputs or outputs.\n\n"
            f"TASK STATEMENT:\n{task.text()}\n\nCURRENT GLOBAL STRATEGY:\n{strategy or '(empty)'}\n\n"
            f"FAILURE:\n{_failure_block(task, failed)}\n\nReply with JSON {{\"strategy\": \"...\"}}.")


# ============================================================================================ metrics
def _mean(values: Sequence[float]) -> float | None:
    return None if not values else sum(values) / len(values)


def compute_metrics(R: Mapping[int, Mapping[int, float]], blocks: int, online: Mapping[int, float] | None = None
                    ) -> dict[str, Any]:
    """P, I, F, S and final accuracy from ``R[i][j]`` (pass rate on block j after training through block i)."""
    def r(i: int, j: int) -> float | None:
        return R.get(i, {}).get(j)
    plasticity = _mean([v for b in range(1, blocks + 1) if (v := r(b, b)) is not None])
    interference = _mean([r(0, b) - r(b - 1, b) for b in range(2, blocks + 1)            # type: ignore[operator]
                          if r(0, b) is not None and r(b - 1, b) is not None])
    forgetting_terms = []
    for j in range(1, blocks):
        history = [v for i in range(j, blocks) if (v := r(i, j)) is not None]
        final = r(blocks, j)
        if history and final is not None:
            forgetting_terms.append(max(history) - final)
    drops = [max(0.0, r(j, j) - r(i, j)) for j in range(1, blocks + 1) for i in range(j + 1, blocks + 1)  # type: ignore[operator]
             if r(j, j) is not None and r(i, j) is not None]
    final_acc = _mean([v for j in range(1, blocks + 1) if (v := r(blocks, j)) is not None])
    return {"P": plasticity, "P_online": _mean(list(online.values())) if online else None, "I": interference,
            "F": _mean(forgetting_terms), "S": None if not drops else 1.0 - (sum(drops) / len(drops)),
            "A_final": final_acc, "blocks": blocks}


def _tokens(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.lower())


def tfidf_top_k(query: str, docs: Sequence[str], k: int) -> list[int]:
    """Indices of the ``k`` docs with the highest TF-IDF cosine to ``query`` (score > 0; ties keep insertion order)."""
    if not docs:
        return []
    tokenized = [_tokens(d) for d in docs]
    q = _tokens(query)
    n = len(docs) + 1
    df: dict[str, int] = {}
    for toks in [*tokenized, q]:
        for t in set(toks):
            df[t] = df.get(t, 0) + 1

    def vec(toks: list[str]) -> dict[str, float]:
        v: dict[str, float] = {}
        for t in toks:
            v[t] = v.get(t, 0.0) + 1.0
        return {t: c * (math.log((1 + n) / (1 + df[t])) + 1.0) for t, c in v.items()}

    qv = vec(q)
    qn = math.sqrt(sum(x * x for x in qv.values())) or 1.0
    scores = []
    for i, toks in enumerate(tokenized):
        dv = vec(toks)
        dn = math.sqrt(sum(x * x for x in dv.values())) or 1.0
        scores.append((sum(qv.get(t, 0.0) * w for t, w in dv.items()) / (qn * dn), i))
    ranked = sorted((s for s in scores if s[0] > 0), key=lambda s: (-s[0], s[1]))
    return [i for _, i in ranked[:k]]


# ============================================================================================ mock brain
class MockBrain:
    """Deterministic, **NON-LIVE** stand-in for the three roles (worker, distiller, referee): plumbing tests only.

    The worker honours exactly the conventions whose ``[code]`` marker appears in the prompt's memory; the distiller
    names (up to three of) the failed task's conventions that are not yet in the shown rules; the referee approves unless a
    rule carries the marker ``[overfit]``. It proves the harness, metrics and resume, never a model.
    """
    live = False

    def __init__(self) -> None:
        self.calls = 0

    @staticmethod
    def _task_id(prompt: str) -> str:
        m = re.search(r"Task ([A-Z][0-9]) \(workflow", prompt)
        if m is None:
            raise MercuryError("mock: no task id in prompt")
        return m.group(1)

    def ask(self, role: str, prompt: str) -> ClaudeReply:
        self.calls += 1
        if role == "worker":
            task = TASK_BY_ID[self._task_id(prompt)]
            honored = [c for c in task.conventions if f"[{c}]" in prompt]
            text = f"=== FILE: {OUTPUT_PATH} ===\n{solution_source(task, honored)}=== END FILE ===\n"
            return ClaudeReply(text, None, estimate_tokens(prompt), estimate_tokens(text), 0.0, 1, 0.0, 1, ("mock",),
                               "mock", {"adapter": "mock", "live": False})
        if role in ("distiller", "global"):
            task = TASK_BY_ID[self._task_id(prompt)]
            shown = prompt.split("FAILURE:")[0]
            todo = [c for c in task.conventions if f"[{c}]" not in shown][:3]
            rules = [f"[{c}] {MOCK_RULES[c]}" for c in todo] or ["[noop] nothing new"]
            if role == "global":
                current = prompt.split("CURRENT GLOBAL STRATEGY:\n", 1)[1].split("\n\nFAILURE:", 1)[0]
                base = "" if current == "(empty)" else current + " "
                data = {"strategy": (base + " ".join(rules))[:MAX_GLOBAL_STRATEGY_CHARS]}
            else:
                data = {"rules": rules}
            return ClaudeReply(json.dumps(data), data, 10, 10, 0.0, 1, 0.0, 1, ("mock",), "mock", {"adapter": "mock"})
        if role == "referee":
            bad = "[overfit]" in prompt
            data = {"approve": not bad, "risk": "overfit" if bad else "none",
                    "rationale": "mock referee: marker rule" if not bad else "mock referee: overfit marker"}
            return ClaudeReply(json.dumps(data), data, 10, 10, 0.0, 1, 0.0, 1, ("mock",), "mock", {"adapter": "mock"})
        raise MercuryError(f"mock: unknown role {role!r}")


# ============================================================================================ the harness
class QuotaReached(RuntimeError):
    """The live-call ceiling was reached: stop cleanly."""


class StopRun(RuntimeError):
    """A subscription limit or lapsed login: stop cleanly, keep partial results."""


def utc_stamps() -> dict[str, str]:
    now = datetime.now(timezone.utc).replace(microsecond=0)
    return {"utc": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "sast": now.astimezone(SAST).strftime("%Y-%m-%d %H:%M:%S SAST (UTC+2)")}


@dataclass
class CondStats:
    live_calls: int = 0
    cache_hits: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    honest_null: int = 0
    promotions: int = 0
    learn_attempts: int = 0
    errors: int = 0

    def as_json(self) -> dict[str, int]:
        return dict(self.__dict__)


class Harness:
    """Runs the stream for the chosen conditions. ``brain`` is ``"live"`` (real ``claude -p``) or a ``MockBrain``."""

    def __init__(self, out_dir: str, *, live: bool, max_calls: int = DEFAULT_MAX_CALLS,
                 timeout_s: float = DEFAULT_TIMEOUT_S, model: str = "sonnet", effort: str = "low",
                 referee_model: str = "opus", referee_effort: str = "medium", resume: bool = False,
                 conditions: Sequence[str] = CONDITIONS, blocks: int = 4, git_commit: str = "0" * 40,
                 brain: MockBrain | None = None, adapter_factory: Callable[..., ClaudeCliAdapter] | None = None,
                 log: Callable[[str], None] | None = None) -> None:
        self.out = os.path.abspath(out_dir)
        os.makedirs(self.out, exist_ok=True)
        self.live, self.max_calls, self.blocks = live, max_calls, blocks
        self.conditions = tuple(conditions)
        for c in self.conditions:
            if c not in CONDITIONS:
                raise ValueError(f"unknown condition {c!r}")
        self.model, self.effort, self.referee_model, self.referee_effort = model, effort, referee_model, referee_effort
        self.git_commit = git_commit
        self.brain = brain if brain is not None else (None if live else MockBrain())
        factory = adapter_factory or ClaudeCliAdapter
        scratch = os.path.join(self.out, "blind-cwd")
        self.scratch = os.path.join(self.out, "mars")
        os.makedirs(self.scratch, exist_ok=True)
        self.adapters = {
            "worker": factory(model=model, effort=effort, timeout_s=timeout_s, scratch_parent=scratch),
            "distiller": factory(model=model, effort=effort, timeout_s=timeout_s, scratch_parent=scratch),
            "global": factory(model=model, effort=effort, timeout_s=timeout_s, scratch_parent=scratch),
            "referee": factory(model=referee_model, effort=referee_effort, timeout_s=timeout_s,
                               system_prompt=REFEREE_SYSTEM_PROMPT, scratch_parent=scratch),
        } if live else {}
        self.schemas: dict[str, Mapping[str, Any] | None] = {"worker": None, "distiller": DISTILL_SCHEMA,
                                                             "global": GLOBAL_SCHEMA, "referee": REFEREE_SCHEMA}
        self.checkpoint = os.path.join(self.out, "checkpoint.jsonl")
        self.cache: dict[str, dict[str, Any]] = {}
        self.calls_total = 0
        self.log = log or (lambda msg: print(msg, flush=True))
        if resume and os.path.exists(self.checkpoint):
            self._load_checkpoint()
        elif os.path.exists(self.checkpoint) and not resume:
            raise ValueError(f"{self.checkpoint} exists: pass --resume or choose a fresh --out")
        self.stats = {c: CondStats() for c in self.conditions}
        self.R: dict[str, dict[int, dict[int, float]]] = {c: {} for c in self.conditions}
        self.online: dict[str, dict[int, float]] = {c: {} for c in self.conditions}
        self.task_rows: list[dict[str, Any]] = []
        self.mana_trajectory: list[dict[str, Any]] = []
        self.sol_steps: list[dict[str, Any]] = []
        self.global_strategy = ""
        self.bank: list[tuple[str, str]] = []
        self.stopped: str | None = None
        self.completed_blocks = 0
        self.ws: SkillWorkspace | None = None
        if "sol_evolution_loop" in self.conditions:
            run = datetime.now(timezone.utc).strftime("run-%Y%m%dT%H%M%S%fZ")
            self.ws = SkillWorkspace(os.path.join(self.out, "workspaces", run), git_commit=git_commit,
                                     origin_model=f"claude-cli:{model}", run_id=f"sol-phase4-{run}")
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
                except json.JSONDecodeError:         # a torn last line from a crash: ignore it, it was not paid
                    continue
                if obj.get("kind") == "call":
                    self.cache[obj["key"]] = obj
                    self.calls_total += 1
        self.log(f"resume: {len(self.cache)} recorded calls replayed ({self.calls_total} live calls already spent)")

    # ------------------------------------------------------------------------------------- calls
    def _key(self, role: str, prompt: str) -> str:
        model = self.referee_model if role == "referee" else self.model
        effort = self.referee_effort if role == "referee" else self.effort
        system = REFEREE_SYSTEM_PROMPT if role == "referee" else "default"
        schema = self.schemas[role]
        return sha256_hex(canonical_json_bytes({"role": role, "model": model, "effort": effort, "system": system,
                                                "schema": schema, "prompt": prompt}))

    def call(self, condition: str, role: str, prompt: str, task_id: str) -> dict[str, Any]:
        """One (possibly cached) call. Returns ``{"reply": {...}}`` or ``{"error": str}``; raises to stop the run."""
        key = self._key(role, prompt)
        stats = self.stats[condition]
        if key in self.cache:
            stats.cache_hits += 1
            return self.cache[key]
        if self.calls_total >= self.max_calls:
            raise QuotaReached(f"live-call ceiling {self.max_calls} reached")
        entry: dict[str, Any] = {"kind": "call", "key": key, "role": role, "condition": condition,
                                 "task_id": task_id, "live": self.live, **utc_stamps()}
        try:
            if self.live:
                reply = self.adapters[role].ask(prompt, json_schema=self.schemas[role])
            else:
                assert self.brain is not None
                reply = self.brain.ask(role, prompt)
            entry["reply"] = reply.as_json()
            stats.input_tokens += reply.input_tokens
            stats.output_tokens += reply.output_tokens
        except (ClaudeRateLimited, ClaudeAuthError) as e:
            self._write({"kind": "stop", "reason": f"{type(e).__name__}: {e}", **utc_stamps()})
            raise StopRun(f"{type(e).__name__}: {e}") from e
        except MercuryError as e:
            entry["error"] = f"{type(e).__name__}: {e}"[:600]
            stats.errors += 1
        self.calls_total += 1
        stats.live_calls += 1
        self.cache[key] = entry
        self._write(entry)
        return entry

    # ------------------------------------------------------------------------------------- Mars trial
    def attempt(self, condition: str, task: Task, memory: Sequence[str], phase: str) -> Attempt:
        prompt = render_task_prompt(task, memory)
        failures, _ = check_ma_headroom(estimate_tokens(prompt), WORKER_KA)
        if failures:
            result = Attempt(False, 0, len(task.cases), (), "", 0, "ma_guard", "; ".join(failures))
        else:
            entry = self.call(condition, "worker", prompt, task.task_id)
            result = self._judge(task, entry)
        self._write({"kind": "eval", "condition": condition, "block": task.block, "task_id": task.task_id,
                     "phase": phase, "passed": result.passed, "summary": result.summary(),
                     "memory_sha256": sha256_hex("\n".join(memory).encode("utf-8")), "memory_lines": len(memory),
                     **utc_stamps()})
        return result

    def _judge(self, task: Task, entry: Mapping[str, Any]) -> Attempt:
        total = len(task.cases)
        if "error" in entry:
            return Attempt(False, 0, total, (), "", 0, "worker", str(entry["error"])[:300], True)
        reply = entry["reply"]
        tokens = int(reply.get("input_tokens", 0)) + int(reply.get("output_tokens", 0))
        if int(reply.get("output_tokens", 0)) > WORKER_KA.max_output_tokens:
            return Attempt(False, 0, total, (), "", tokens, "budget", "output_tokens above Ka.max_output_tokens")
        try:
            files = parse_file_blocks(reply["text"], (OUTPUT_PATH,))
        except MercuryParseError as e:
            return Attempt(False, 0, total, (), reply["text"][:2000], tokens, "protocol", str(e)[:300])
        solution = files[OUTPUT_PATH].decode("utf-8")
        passed, total, failures, stage = verify_solution(task, solution, scratch_parent=self.scratch)
        return Attempt(passed == total and not failures, passed, total, tuple(failures), solution, tokens, stage,
                       "" if passed == total else f"{len(failures)} failing case(s)")

    # ------------------------------------------------------------------------------------- memories
    def memory(self, condition: str, task: Task) -> tuple[str, ...]:
        if condition == "frozen_seed":
            return ()
        if condition == "global_prompt_evolver":
            return (f"GLOBAL STRATEGY: {self.global_strategy}",) if self.global_strategy else ()
        if condition == "similarity_memory_bank":
            idx = tfidf_top_k(task.text(), [doc for doc, _ in self.bank], BANK_TOP_K)
            return tuple(f"RULE: {self.bank[i][1]}" for i in idx)
        assert self.ws is not None
        if not os.path.lexists(self.ws.path_for(task.key.cartridge_id)):
            return ()                            # an unseen workflow has no memory yet (read-only: nothing created)
        return route_skill_cartridge(self.ws, task.key).memory()

    def _distill(self, condition: str, task: Task, rules: Sequence[str], failed: Attempt,
                 refused: Sequence[str] = ()) -> list[str]:
        entry = self.call(condition, "distiller", distill_prompt(task, rules, failed, refused), task.task_id)
        if "error" in entry:
            raise EvolveError(f"distiller call failed: {entry['error']}")
        structured = entry["reply"].get("structured")
        rules_out = structured.get("rules") if isinstance(structured, dict) else None
        if not isinstance(rules_out, list) or not all(isinstance(r, str) for r in rules_out):
            raise EvolveError("distiller returned no rules list")
        return rules_out

    def _referee(self, condition: str, context: ReviewContext) -> VoiceVerdict:
        entry = self.call(condition, "referee", referee_prompt(context), context.task_id)
        if "error" in entry:
            return VoiceVerdict("B", True, False, "none", f"referee unavailable, conservative dissent: "
                                                          f"{entry['error']}"[:600])
        try:
            return parse_verdict(entry["reply"].get("structured"), "B")
        except CouncilError as e:
            return VoiceVerdict("B", True, False, "none", f"malformed referee verdict, conservative dissent: {e}")

    # ------------------------------------------------------------------------------------- training
    def train(self, condition: str, task: Task) -> tuple[Attempt, bool, dict[str, Any]]:
        stats = self.stats[condition]
        if condition == "sol_evolution_loop":
            assert self.ws is not None
            keys = sorted({t.key.label() for t in TASKS if t.block <= task.block and t.key != task.key})
            step = train_step(self.ws, task, preconditions=_PRECONDITIONS[task.workflow_id],
                              trial=lambda t, mem: self.attempt(condition, t, mem, "sol-trial"),  # type: ignore[arg-type]
                              distill=lambda t, rules, failed, refused: self._distill(condition, t, rules, failed, refused),  # type: ignore[arg-type]
                              referee=lambda ctx: self._referee(condition, ctx), task_lookup=task_lookup,
                              sibling_keys=keys)
            info = step.as_json()
            self.sol_steps.append(info)
            if step.status == "PROMOTED":
                stats.promotions += 1
            if step.status == "HONEST_NULL":
                stats.honest_null += 1
            if step.status != "PASS":
                stats.learn_attempts += len(step.candidates)
            mana = step.mana_after or step.mana_before
            if mana is not None:
                self.mana_trajectory.append({"task_id": task.task_id, "tier": mana.tier, "name": mana.name,
                                             "streak": mana.streak, "rationale": mana.rationale})
            return step.first, step.final_passed, info
        first = self.attempt(condition, task, self.memory(condition, task), "train")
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
                retry = self.attempt(condition, task, (f"GLOBAL STRATEGY: {new}",), "retry")
                if retry.passed:
                    self.global_strategy = new
                    stats.promotions += 1
                    return first, True, {"status": "PROMOTED", "strategy_chars": len(new)}
                stats.honest_null += 1
                return first, False, {"status": "HONEST_NULL", "reason": "target did not flip"}
            shown = self.memory(condition, task)
            rules = [line[len("RULE: "):] for line in shown]
            new_rules = [" ".join(r.split()) for r in self._distill(condition, task, rules, first) if r.strip()][:3]
            if not new_rules:
                raise EvolveError("no rule proposed")
            retry = self.attempt(condition, task, (*shown, *[f"RULE: {r}" for r in new_rules]), "retry")
            if retry.passed:
                self.bank.extend((task.text(), r) for r in new_rules)
                stats.promotions += 1
                return first, True, {"status": "PROMOTED", "rules": new_rules}
            stats.honest_null += 1
            return first, False, {"status": "HONEST_NULL", "reason": "target did not flip", "rules": new_rules}
        except EvolveError as e:
            stats.honest_null += 1
            return first, False, {"status": "HONEST_NULL", "reason": str(e)[:300]}

    # ------------------------------------------------------------------------------------- evaluation
    def evaluate(self, condition: str, block: int, phase: str) -> float:
        tasks = BLOCKS[block]
        passed = sum(self.attempt(condition, t, self.memory(condition, t), phase).passed for t in tasks)
        return passed / len(tasks)

    def run(self) -> dict[str, Any]:
        self._write({"kind": "meta", "live": self.live, "conditions": list(self.conditions), "blocks": self.blocks,
                     "max_calls": self.max_calls, "model": self.model, "effort": self.effort,
                     "referee_model": self.referee_model, "referee_effort": self.referee_effort,
                     "git_commit": self.git_commit, **utc_stamps()})
        started = time.monotonic()
        try:
            for b in range(1, self.blocks + 1):
                for c in self.conditions:
                    self.log(f"[block {b}] {c}: pre-block eval, training, post-block eval "
                             f"(live calls so far {self.calls_total}/{self.max_calls})")
                    if b > 1:
                        self.R[c].setdefault(b - 1, {})[b] = self.evaluate(c, b, f"pre_block_{b}")
                    firsts = []
                    for task in BLOCKS[b]:
                        first, final, info = self.train(c, task)
                        firsts.append(first.passed)
                        self.task_rows.append({"condition": c, "block": b, "task_id": task.task_id,
                                               "first_passed": first.passed, "first": first.summary(),
                                               "final_passed": final, "info": info})
                    self.online[c][b] = sum(firsts) / len(firsts)
                    for j in range(1, b + 1):
                        self.R[c].setdefault(b, {})[j] = self.evaluate(c, j, f"after_block_{b}")
                    if c == "sol_evolution_loop" and self.ws is not None:
                        report = run_jubilee(self.ws.ledger_path, archive_dir=self.ws.vault_dir,
                                             pointer_dir=self.ws.cartridges_dir)
                        self.mana_trajectory.append({"task_id": f"jubilee@block{b}", "jubilee": report.status,
                                                     **{k: v for k, v in evaluate_mana(self.ws.ledger_path)
                                                        .as_json().items() if k in ("tier", "name", "streak")}})
                self.completed_blocks = b
            for c in self.conditions:              # R[0][j]: the empty-memory seed accuracy (shared cache)
                for j in range(1, self.completed_blocks + 1):
                    self.R[c].setdefault(0, {})[j] = self._seed_eval(c, j)
        except (QuotaReached, StopRun) as e:
            self.stopped = f"{type(e).__name__}: {e}"
            self.log(f"STOPPED cleanly: {self.stopped}")
            for c in self.conditions:
                for j in range(1, self.completed_blocks + 1):
                    try:
                        self.R[c].setdefault(0, {})[j] = self._seed_eval(c, j, live_ok=False)
                    except (QuotaReached, StopRun):
                        break
        return self.results(time.monotonic() - started)

    def _seed_eval(self, condition: str, block: int, *, live_ok: bool = True) -> float:
        tasks = BLOCKS[block]
        passed = 0
        for t in tasks:
            prompt = render_task_prompt(t, ())
            if not live_ok and self._key("worker", prompt) not in self.cache:
                raise QuotaReached("seed accuracy not cached")
            passed += self._judge(t, self.call(condition, "worker", prompt, t.task_id)).passed
        return passed / len(tasks)

    # ------------------------------------------------------------------------------------- results
    def sol_evidence(self) -> dict[str, Any]:
        if self.ws is None:
            return {}
        rows: list[LedgerRow] = []
        head = verify_chain(self.ws.ledger_path, visit=rows.append)
        scars = []
        for path in sorted(os.listdir(self.ws.cartridges_dir)):
            if path.startswith(INDEX_ID) or not path.endswith(".saturn.json"):
                continue
            with open(os.path.join(self.ws.cartridges_dir, path), encoding="utf-8") as fh:
                cart = json.load(fh)
            scars.append({"cartridge_id": cart["ren"]["cartridge_id"], "long_count": cart["ren"]["long_count"],
                          "rules": [i for i in cart["core_invariants"] if i.startswith("rule:")],
                          "kintsugi": [e["note"] for e in cart["commentary_log"] if e["type"] == "kintsugi_regression"]})
        kinds: dict[str, int] = {}
        dissents = []
        for row in rows:
            if row["event_type"] == "honest_null" and row["payload"].get("stage") == "sol.evolve":
                kind = str(row["payload"].get("kind"))
                kinds[kind] = kinds.get(kind, 0) + 1
                if kind == "chorus_dissent":
                    dissents.append({"seq": row["seq"], "task_id": row["payload"].get("task_id"),
                                     "rules": row["payload"].get("candidate_rules"),
                                     "dissent": row["payload"].get("dissent")})
        events: dict[str, int] = {}
        for row in rows:
            events[row["event_type"]] = events.get(row["event_type"], 0) + 1
        return {"ledger_head_seq": head.seq, "ledger_head_hash": head.event_hash, "event_counts": events,
                "sol_evolve_kinds": kinds, "cartridges": scars, "chorus_dissents": dissents,
                "mana_final": evaluate_mana(self.ws.ledger_path).as_json(), "workspace": self.ws.root}

    def results(self, wall_s: float) -> dict[str, Any]:
        done = self.completed_blocks
        metrics = {c: compute_metrics(self.R[c], done, {b: v for b, v in self.online[c].items() if b <= done})
                   for c in self.conditions} if done else {}
        out = {"schema": "sol-phase4-continual-evolution-v1", "live": self.live, "git_commit": self.git_commit,
               "model": self.model, "effort": self.effort, "referee_model": self.referee_model,
               "referee_effort": self.referee_effort, "max_calls": self.max_calls, "live_calls": self.calls_total,
               "completed_blocks": done, "stopped": self.stopped, "wall_s": round(wall_s, 1),
               "metrics": metrics, "R": {c: {str(i): {str(j): v for j, v in row.items()} for i, row in R.items()}
                                         for c, R in self.R.items()},
               "online_first_attempt": {c: {str(b): v for b, v in o.items()} for c, o in self.online.items()},
               "stats": {c: s.as_json() for c, s in self.stats.items()}, "tasks": self.task_rows,
               "mana_trajectory": self.mana_trajectory, "sol_steps": self.sol_steps,
               "global_strategy_final": self.global_strategy, "bank_final": [r for _, r in self.bank],
               "sol": self.sol_evidence(), "finished": utc_stamps()}
        with open(os.path.join(self.out, "results.json"), "w", encoding="utf-8", newline="\n") as fh:
            json.dump(out, fh, indent=2, sort_keys=True, ensure_ascii=False, default=repr)
            fh.write("\n")
        with open(os.path.join(self.out, "results.md"), "w", encoding="utf-8", newline="\n") as fh:
            fh.write(render_markdown(out))
        return out


def _fmt(v: Any) -> str:
    return "n/a" if v is None else f"{v:.3f}" if isinstance(v, float) else str(v)


def render_markdown(res: Mapping[str, Any]) -> str:
    lines = [f"# Sol Phase 4 continual-evolution results ({'LIVE' if res['live'] else 'MOCK, NON-LIVE'})", "",
             f"- commit `{res['git_commit']}`; worker `{res['model']}` effort `{res['effort']}`; referee "
             f"`{res['referee_model']}` effort `{res['referee_effort']}`",
             f"- live calls {res['live_calls']} / ceiling {res['max_calls']}; completed blocks "
             f"{res['completed_blocks']}; stopped: {res['stopped'] or 'no'}; wall {res['wall_s']} s", "",
             "| condition | P | P_online | I | F | S | A_final | promotions | HONEST_NULL | live calls | cache hits | "
             "tokens in/out |", "|:--|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|"]
    for c, m in res["metrics"].items():
        s = res["stats"][c]
        lines.append(f"| {c} | {_fmt(m['P'])} | {_fmt(m['P_online'])} | {_fmt(m['I'])} | {_fmt(m['F'])} | "
                     f"{_fmt(m['S'])} | {_fmt(m['A_final'])} | {s['promotions']} | {s['honest_null']} | "
                     f"{s['live_calls']} | {s['cache_hits']} | {s['input_tokens']}/{s['output_tokens']} |")
    lines += ["", "## R[i][j] (pass rate on block j after training through block i; i=0 is the empty-memory seed)", ""]
    for c, R in res["R"].items():
        lines.append(f"**{c}**: " + "; ".join(f"R[{i}] = {{" + ", ".join(f"{j}: {_fmt(v)}" for j, v in sorted(row.items()))
                                               + "}" for i, row in sorted(R.items())))
        lines.append("")
    return "\n".join(lines) + "\n"


def _git_head() -> tuple[str, bool]:
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    try:
        sha = subprocess.run(["git", "-c", "safe.directory=*", "-C", root, "rev-parse", "HEAD"], capture_output=True,
                             check=True, timeout=30).stdout.decode().strip()
        dirty = subprocess.run(["git", "-c", "safe.directory=*", "-C", root, "status", "--porcelain"],
                               capture_output=True, check=True, timeout=30).stdout.decode().strip() != ""
        return sha, dirty
    except (OSError, subprocess.SubprocessError):
        return "0" * 40, True


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--live", action="store_true", help="real blind claude -p workers (subscription login)")
    mode.add_argument("--mock", action="store_true", help="deterministic NON-LIVE MockBrain (plumbing only)")
    ap.add_argument("--out", default=DEFAULT_OUT)
    ap.add_argument("--resume", action="store_true")
    ap.add_argument("--max-calls", type=int, default=DEFAULT_MAX_CALLS)
    ap.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT_S)
    ap.add_argument("--model", default="sonnet")
    ap.add_argument("--effort", default="low")
    ap.add_argument("--referee-model", default="opus")
    ap.add_argument("--referee-effort", default="medium")
    ap.add_argument("--conditions", default=",".join(CONDITIONS))
    ap.add_argument("--blocks", type=int, default=4, choices=(1, 2, 3, 4))
    ap.add_argument("--allow-dirty", action="store_true", help="permit a live run from a dirty working tree")
    args = ap.parse_args(argv)
    sha, dirty = _git_head()
    if args.live and dirty and not args.allow_dirty:
        print("refusing a live run from a dirty working tree (commit first, or pass --allow-dirty)", file=sys.stderr)
        return 2
    harness = Harness(args.out, live=args.live, max_calls=args.max_calls, timeout_s=args.timeout, model=args.model,
                      effort=args.effort, referee_model=args.referee_model, referee_effort=args.referee_effort,
                      resume=args.resume, conditions=[c for c in args.conditions.split(",") if c],
                      blocks=args.blocks, git_commit=sha)
    res = harness.run()
    print(render_markdown(res))
    return 0 if res["stopped"] is None else 3


if __name__ == "__main__":
    raise SystemExit(main())
