"""Sol Phase 4B: rigorous held-out, intra-cartridge, multi-seed continual-evolution benchmark (no oracle tags).

why= score only on cases nobody learned from.

**Stream (per seed).** 4 blocks x 4 sequential executable Python tasks = 16 tasks:

1. ``settlement_v1`` — floor-to-cent rounding, reject duplicate ids, ascending canonical order, fee before tax.
   ``settle_totals`` / ``apply_adjustments`` (negative adjustments) / ``net_payouts`` (fee/tax order) /
   ``settlement_report`` (tie-break of the largest account) all live in one contract, so a later edit can break an
   earlier task's sentinel.
2. ``settlement_v2`` — **look-alike drift**: the same function names, fields and almost all of the prose, but
   half-even rounding, merge duplicates last-write-wins, newest-first ordering and tax on gross. Each task's prose
   carries one behavioural cue sentence (seeded phrasing; some phrasings are invisible to the structural lexicon).
3. ``wire_frame`` — **domain shift**: frame parser, checksum validator, length-prefix decoder, escaped-delimiter
   handler (little-endian length, two's-complement checksum, skip-and-count malformed, escape = XOR 0x20).
4. ``window_scheduler`` — **compound drift**: conflicts, resource load, greedy and capacity scheduling with
   inclusive windows, first-write-wins duplicates and (start, id) house order; the prose reuses ledger, settlement
   and frame vocabulary.

Every task has TWO strictly disjoint suites: ``diagnostic_cases`` (drive learning: first attempts, distiller and
Referee feedback, sentinels, Mana) and ``heldout_cases`` (other name pools, larger magnitudes, empty and boundary
inputs, permutations). Held-out cases are executed only in read-only evaluation phases and only their pass counts
are recorded: they never reach the worker, the distiller, the router, the Referee or Sol's ledger. Both suites probe
every convention of the task (dropping any single convention fails at least one case in each suite).

**No oracle tags.** No prompt (worker, distiller, global, router, Referee) names a block, family or workflow; task
ids are opaque hashes. Sol mounts only gated rules (``mount_scars=False``: Kintsugi scars are kept for audit but
never shown to the worker). ``sol_evolution_loop_blind`` routes with ``sol.router.BlindContractRouter`` and keeps the
routing decision it made when it trained a task (a routing memo keyed by task id, so evaluating a trained task
does not call the router again); an unseen task is routed read-only at evaluation time.

**Seeds** vary task order within each block, every concrete case, the cue sentence phrasing and a distractor
sentence, keeping the contracts fixed.

**Conditions** (same blind ``ClaudeCliAdapter`` worker, same prompt template): ``frozen_seed``,
``global_prompt_evolver``, ``similarity_memory_bank``, ``sol_evolution_loop_blind`` (blind router + Saturn Skill
Cartridges + Mars anti-leakage check + intra-cartridge sentinels + hardened Opus Chorus Referee + Earned Mana).

**Metrics** (``compute_metrics`` from Phase 4, per seed) on held-out task pass rates ``R_heldout[i][j]``: ``P``,
``I``, ``F``, ``S`` and ``A_heldout``; also ``A_diagnostic`` and ``overfit_gap = A_diagnostic - A_heldout``.
Aggregated over completed seeds as mean +- sample SD. Same prompt-hash cache as Phase 4 (per seed; shared across
conditions; charged to the condition that asked first).

**Budget.** ``--max-calls-per-seed`` (default 200) live ``claude -p`` calls, 90 s each; per-seed JSONL checkpoint
(``<out>/seed_<k>/checkpoint.jsonl``) with ``--resume``. A rate limit or lapsed login stops the whole run cleanly; a
per-seed ceiling stops that seed (partial, excluded from mean +- SD) and the next seed starts.

Containment (stated): model output runs only inside the verifier subprocess in a scratch directory with this
user's permissions; that is not an OS sandbox.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import os
import random
import re
import secrets
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Final

if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from benchmarks.continual_evolution import (  # noqa: E402
    _RUNNER, BANK_TOP_K, DISTILL_SCHEMA, GLOBAL_SCHEMA, MAX_GLOBAL_STRATEGY_CHARS, OUTPUT_PATH, WORKER_KA, CondStats,
    QuotaReached, StopRun, _clip_json, _git_head, compute_metrics, tfidf_top_k, utc_stamps,
)
from bob.telemetry import run_jubilee  # noqa: E402
from earth.expand import check_ma_headroom, estimate_tokens  # noqa: E402
from mercury.claude_adapter import (  # noqa: E402
    DEFAULT_SYSTEM_PROMPT, ClaudeAuthError, ClaudeCliAdapter, ClaudeRateLimited, ClaudeReply,
)
from mercury.router import MercuryError, MercuryParseError, MercuryRequest, parse_file_blocks  # noqa: E402
from neptune.ledger import LedgerRow, verify_chain  # noqa: E402
from schemas.primitives import canonical_json_bytes, sha256_hex  # noqa: E402
from sol.council import (  # noqa: E402
    HARDENED_REFEREE_SCHEMA, HARDENED_REFEREE_SYSTEM_PROMPT, HARDENED_RISKS, CouncilError, LeakageVerdict,
    ReviewContext, VoiceVerdict, check_invariant_leakage, diagnostic_literals, hardened_referee_prompt, parse_verdict,
)
from sol.evolve import INDEX_ID, Attempt, EvolveError, SkillKey, SkillWorkspace, route_skill_cartridge, train_step  # noqa: E402
from sol.mana import evaluate_mana  # noqa: E402
from sol.router import (  # noqa: E402
    NEW_CARTRIDGE, ROUTER_SCHEMA, ROUTER_SYSTEM_PROMPT, BlindContractRouter, RoutingDecision,
)

__all__ = [
    "CONDITIONS", "FAMILIES", "TEMPLATES", "Task", "build_stream", "case_key", "evaluate_reference",
    "render_task_prompt", "distill_prompt", "global_prompt", "MockBrain", "SeedHarness", "aggregate_seeds",
    "mean_sd", "render_evidence", "run_seeds", "main",
]

CONDITIONS: Final = ("frozen_seed", "global_prompt_evolver", "similarity_memory_bank", "sol_evolution_loop_blind")
SOL: Final = "sol_evolution_loop_blind"
FAMILIES: Final = ("settlement_v1", "settlement_v2", "wire_frame", "window_scheduler")
DEFAULT_OUT: Final = r"E:\ClaudeTemp\sol-phase4b-bench"
DEFAULT_MAX_CALLS_PER_SEED: Final = 200
DEFAULT_TIMEOUT_S: Final = 90.0
VERIFIER_TIMEOUT_S: Final = 20.0
N_DIAG: Final = 6
N_HELD: Final = 10
SPLITS: Final = ("diagnostic", "heldout")

# ============================================================================================ reference sources
_V1_HELPERS = '''
from decimal import Decimal, ROUND_FLOOR, ROUND_HALF_UP


def _q(value):
    mode = ROUND_FLOOR if "v1_floor_cents" in CONV else ROUND_HALF_UP
    return int(value.quantize(Decimal(1), rounding=mode))


def _dedup(entries):
    if "v1_reject_duplicates" in CONV:
        seen = set()
        for e in entries:
            if e["id"] in seen:
                raise ValueError("duplicate id")
            seen.add(e["id"])
        return list(entries)
    merged = {}
    for e in entries:
        merged[e["id"]] = e
    return list(merged.values())


def _order(keys, latest):
    if "v1_ascending" in CONV:
        return sorted(keys)
    return sorted(keys, key=lambda k: (-latest.get(k, 0), k))


def _tax_base(gross, fee):
    return gross - fee if "v1_fee_before_tax" in CONV else gross
'''
_V2_HELPERS = '''
from decimal import Decimal, ROUND_HALF_EVEN, ROUND_HALF_UP


def _q(value):
    mode = ROUND_HALF_EVEN if "v2_half_even" in CONV else ROUND_HALF_UP
    return int(value.quantize(Decimal(1), rounding=mode))


def _dedup(entries):
    if "v2_merge_last_write" in CONV:
        merged = {}
        for e in entries:
            merged[e["id"]] = e
        return list(merged.values())
    seen = set()
    for e in entries:
        if e["id"] in seen:
            raise ValueError("duplicate id")
        seen.add(e["id"])
    return list(entries)


def _order(keys, latest):
    if "v2_desc_ts" in CONV:
        return sorted(keys, key=lambda k: (-latest.get(k, 0), k))
    return sorted(keys)


def _tax_base(gross, fee):
    return gross if "v2_tax_on_gross" in CONV else gross - fee
'''
_SETTLE_COMMON = '''

def _cents(text):
    return _q(Decimal(text) * 100)


def _bp(cents, bp):
    return _q(Decimal(cents) * bp / 10000)


def _totals(entries):
    totals, latest = {}, {}
    for e in _dedup(entries):
        a = e["account"]
        totals[a] = totals.get(a, 0) + _cents(e["amount"])
        latest[a] = max(latest.get(a, 0), e["ts"])
    return totals, latest
'''
_SETTLE_FUNCS: Final[Mapping[str, str]] = {
    "settle_totals": '''

def settle_totals(entries):
    totals, latest = _totals(entries)
    return [[a, totals[a]] for a in _order(list(totals), latest)]
''',
    "apply_adjustments": '''

def apply_adjustments(balances, adjustments):
    totals = {a: _cents(v) for a, v in balances.items()}
    latest = {a: 0 for a in balances}
    for e in _dedup(adjustments):
        a = e["account"]
        totals[a] = totals.get(a, 0) + _cents(e["amount"])
        latest[a] = max(latest.get(a, 0), e["ts"])
    return [[a, totals[a]] for a in _order(list(totals), latest)]
''',
    "net_payouts": '''

def net_payouts(entries, fee_bp, tax_bp):
    net, latest = {}, {}
    for e in _dedup(entries):
        gross = _cents(e["amount"])
        fee = _bp(gross, fee_bp)
        tax = _bp(_tax_base(gross, fee), tax_bp)
        net[e["id"]] = gross - fee - tax
        latest[e["id"]] = e["ts"]
    return [[i, net[i]] for i in _order(list(net), latest)]
''',
    "settlement_report": '''

def settlement_report(entries):
    totals, latest = _totals(entries)
    order = _order(list(totals), latest)
    largest = None
    if order:
        best = max(totals.values())
        largest = next(a for a in order if totals[a] == best)
    return {"accounts": [[a, totals[a]] for a in order], "grand_total": sum(totals.values()), "largest": largest}
''',
}
_WIRE_HELPERS = '''

def _n(two):
    return int.from_bytes(two, "little" if "w_len_little_endian" in CONV else "big")


def _ck(payload):
    return (-sum(payload)) & 0xFF if "w_twos_complement_cksum" in CONV else sum(payload) & 0xFF


def _bad(errors, why):
    if "w_skip_bad_frames" not in CONV:
        raise ValueError(why)
    return errors + 1


def _take_escaped(data, i, n):
    out = bytearray()
    while len(out) < n:
        if i >= len(data):
            return None
        b = data[i]
        if b == 0x7D:
            if i + 1 >= len(data):
                return None
            nb = data[i + 1]
            out.append(nb ^ 0x20 if "w_escape_xor20" in CONV else nb)
            i += 2
        else:
            out.append(b)
            i += 1
    return bytes(out), i


def _scan(data, escaped):
    i, frames, errors = 0, [], 0
    while i < len(data):
        if data[i] != 0x7E:
            i += 1
            continue
        if i + 3 > len(data):
            errors = _bad(errors, "truncated frame header")
            break
        n = _n(data[i + 1:i + 3])
        if escaped:
            got = _take_escaped(data, i + 3, n)
        else:
            got = (data[i + 3:i + 3 + n], i + 3 + n) if i + 3 + n <= len(data) else None
        if got is None or got[1] >= len(data):
            errors = _bad(errors, "truncated frame")
            break
        payload, end = got
        if data[end] != _ck(payload):
            errors = _bad(errors, "bad checksum")
            i = end + 1
            continue
        frames.append(payload.hex())
        i = end + 1
    return frames, errors
'''
_WIRE_FUNCS: Final[Mapping[str, str]] = {
    "parse_frames": '''

def parse_frames(stream_hex):
    frames, errors = _scan(bytes.fromhex(stream_hex), False)
    return {"frames": frames, "errors": errors}
''',
    "check_frame": '''

def check_frame(frame_hex):
    data = bytes.fromhex(frame_hex)
    if len(data) < 4 or data[0] != 0x7E:
        raise ValueError("not a frame")
    n = _n(data[1:3])
    if len(data) != 3 + n + 1:
        raise ValueError("length mismatch")
    return {"valid": data[-1] == _ck(data[3:3 + n]), "length": n}
''',
    "decode_records": '''

def decode_records(stream_hex):
    data = bytes.fromhex(stream_hex)
    i, records, errors = 0, [], 0
    while i < len(data):
        if i + 2 > len(data):
            errors = _bad(errors, "truncated record header")
            break
        n = _n(data[i:i + 2])
        if i + 2 + n > len(data):
            errors = _bad(errors, "truncated record")
            break
        records.append(data[i + 2:i + 2 + n].hex())
        i += 2 + n
    return {"records": records, "errors": errors}
''',
    "parse_escaped_frames": '''

def parse_escaped_frames(stream_hex):
    frames, errors = _scan(bytes.fromhex(stream_hex), True)
    return {"frames": frames, "errors": errors}
''',
}
_SCHED_HELPERS = '''

def _dedup(bookings):
    kept = {}
    for b in bookings:
        if "s_first_write_wins" in CONV:
            kept.setdefault(b["id"], b)
        else:
            kept[b["id"]] = b
    return list(kept.values())


def _key(b):
    return (b["start"], b["id"]) if "s_order_start_then_id" in CONV else (b["id"],)


def _overlap(a, b):
    if "s_inclusive_end" in CONV:
        return a["start"] <= b["end"] and b["start"] <= a["end"]
    return a["start"] < b["end"] and b["start"] < a["end"]


def _slots(b):
    return range(b["start"], b["end"] + 1) if "s_inclusive_end" in CONV else range(b["start"], b["end"])
'''
_SCHED_FUNCS: Final[Mapping[str, str]] = {
    "find_conflicts": '''

def find_conflicts(bookings):
    bs = sorted(_dedup(bookings), key=_key)
    out = []
    for i in range(len(bs)):
        for j in range(i + 1, len(bs)):
            if bs[i]["resource"] == bs[j]["resource"] and _overlap(bs[i], bs[j]):
                out.append([bs[i]["id"], bs[j]["id"]])
    return out
''',
    "resource_load": '''

def resource_load(bookings):
    totals = {}
    for b in _dedup(bookings):
        totals[b["resource"]] = totals.get(b["resource"], 0) + len(_slots(b))
    return [[r, totals[r]] for r in sorted(totals)]
''',
    "greedy_schedule": '''

def greedy_schedule(bookings):
    accepted = []
    for b in sorted(_dedup(bookings), key=_key):
        if not any(a["resource"] == b["resource"] and _overlap(a, b) for a in accepted):
            accepted.append(b)
    return [b["id"] for b in accepted]
''',
    "capacity_schedule": '''

def capacity_schedule(bookings, capacity):
    if capacity < 1:
        raise ValueError("capacity must be at least 1")
    accepted = []
    for b in sorted(_dedup(bookings), key=_key):
        busy = [sum(1 for a in accepted if a["resource"] == b["resource"] and t in _slots(a)) for t in _slots(b)]
        if all(n < capacity for n in busy):
            accepted.append(b)
    return [b["id"] for b in accepted]
''',
}

# ============================================================================================ prose
_SETTLE_INTRO = ("Settlement ledger. Every entry carries an integer timestamp 'ts' (unique within one call) and an "
                 "'amount' as a decimal string with up to three fractional digits (never floats). Every amount is "
                 "converted to integer cents individually before any arithmetic, and every derived cent amount (a "
                 "fee or a tax) is converted with the same house rounding. Duplicate entries for the same id can "
                 "appear in the ledger. When rows are ordered by time, a key's time is the latest ts among its "
                 "surviving entries (0 if it has none).")
_WIRE_INTRO = ("Wire protocol. A frame is: one start byte 0x7E, a 2-byte payload length, the payload bytes, then one "
               "checksum byte computed over the payload bytes only. Byte strings are passed as lowercase hex strings. "
               "When scanning a stream, bytes outside a frame that are not a start byte are ignored.")
_SCHED_INTRO = ("Booking ledger for shared resources. A booking entry is {'id': str, 'resource': str, 'start': int, "
                "'end': int} with start <= end (integer time slots). Two bookings conflict when they are on the same "
                "resource and their windows overlap. Duplicate entries for the same id can appear in the ledger and "
                "must be settled before anything else.")
# Behavioural cue sentences: (category, [phrasings]). Phrasing 0 uses words in sol.router.CUE_LEXICON, phrasing 1
# deliberately does not (the router must then fall back to its blind classifier or isolate).
CUES: Final[Mapping[str, Mapping[str, tuple[str, str]]]] = {
    "settlement_v1": {
        "duplicates": ("The nightly batch is closed and immutable: every entry id is posted exactly once.",
                       "Once a batch closes, an id can never appear in it twice."),
        "rounding": ("House policy never rounds a cent up.", "Fractions of a cent always go to the house."),
        "ordering": ("Reports use the canonical listing order.", "Rows are listed the way the auditors file them."),
    },
    "settlement_v2": {
        "duplicates": ("The feed is a live correction stream: a re-sent id is an amendment.",
                       "Senders may transmit an id again to fix it."),
        "rounding": ("The regulator requires statistically unbiased rounding.",
                     "Rounding must not drift the books over many ties."),
        "ordering": ("Operators read reports with the most recent activity first.",
                     "The freshest rows matter most to operators."),
    },
}
DISTRACTORS: Final[Mapping[str, tuple[str, ...]]] = {
    "settlement": ("Totals are reconciled later by the settlement team.",
                   "The duplicate-detection team audits these ledgers weekly.",
                   "Inputs come from the operations ledger export."),
    "wire": ("Streams come from the settlement gateway's ledger export.",
             "Duplicate frames are possible on a noisy link.",
             "The same export also carries settlement totals."),
    "sched": ("Entries reach this ledger through the same export as the settlement totals and the wire frames.",
              "Booking totals are reconciled by the settlement team.",
              "The ledger export frames each booking as one record."),
}
_SETTLE_CATS = ("the rounding mode used to convert amounts to integer cents", "the duplicate-id policy",
                "the order of output rows (including ties)")
_WIRE_CATS = {"len": "the byte order of the 2-byte length field", "ck": "the checksum formula",
              "bad": "the malformed-frame (or malformed-record) policy", "esc": "how an escaped payload byte is decoded"}
_SCHED_CATS = ("whether window endpoints are inclusive (do touching bookings conflict, and how many slots does a "
               "window occupy?)", "the duplicate-id policy", "the house ordering of bookings")


@dataclass(frozen=True)
class Template:
    template_id: str
    family: str
    block: int
    function: str
    signature: str
    statement: str
    categories: tuple[str, ...]
    conventions: tuple[str, ...]
    src: str
    gen: str                                     # generator name


def _settle_templates(family: str, block: int) -> list[Template]:
    v = "v1" if family == "settlement_v1" else "v2"
    helpers = _V1_HELPERS if v == "v1" else _V2_HELPERS
    base = (f"{v}_floor_cents", f"{v}_reject_duplicates", f"{v}_ascending") if v == "v1" else \
        ("v2_half_even", "v2_merge_last_write", "v2_desc_ts")
    fee = "v1_fee_before_tax" if v == "v1" else "v2_tax_on_gross"
    entry = "Each entry is {'id': str, 'account': str, 'amount': str, 'ts': int}."
    specs = [
        ("settle_totals", "settle_totals(entries: list[dict]) -> list[list]",
         f"{entry} Return the settlement totals: a list of [account, total_cents] rows, one per account, totalling "
         "its surviving entries' cents.", _SETTLE_CATS, base, "settle"),
        ("apply_adjustments", "apply_adjustments(balances: dict, adjustments: list[dict]) -> list[list]",
         "Start from the opening balances {account: amount} (time 0) and apply the adjustment entries {'id': str, "
         "'account': str, 'amount': str, 'ts': int}; adjustment amounts can be negative. Return [account, "
         "balance_cents] rows for every account that has an opening balance or an adjustment.", _SETTLE_CATS, base,
         "adjust"),
        ("net_payouts", "net_payouts(entries: list[dict], fee_bp: int, tax_bp: int) -> list[list]",
         f"{entry} Each entry is a gross payout. A fee of fee_bp basis points and a tax of tax_bp basis points "
         "(1 bp = 1/10000) are withheld from it. Return [id, net_cents] rows, one per surviving entry, where net = "
         "gross - fee - tax.", _SETTLE_CATS + ("which amount the tax is computed on (before or after the fee)",),
         base + (fee,), "payout"),
        ("settlement_report", "settlement_report(entries: list[dict]) -> dict",
         f"{entry} Return {{'accounts': [[account, total_cents], ...] one row per account, 'grand_total': cents, "
         "'largest': the account with the largest total (None for an empty ledger)}. When several accounts tie for "
         "the largest total, the house ordering of rows decides.", _SETTLE_CATS, base, "report"),
    ]
    return [Template(f"{v}.{fn}", family, block, fn, sig, f"{_SETTLE_INTRO} {st}", cats, conv,
                     f"CONV_FAMILY = {family!r}\n" + helpers + _SETTLE_COMMON + _SETTLE_FUNCS[fn], gen)
            for fn, sig, st, cats, conv, gen in specs]


def _wire_templates() -> list[Template]:
    le, ck, bad, esc = "w_len_little_endian", "w_twos_complement_cksum", "w_skip_bad_frames", "w_escape_xor20"
    specs = [
        ("parse_frames", "parse_frames(stream_hex: str) -> dict",
         "Parse a byte stream. Return {'frames': [payload_hex, ...] in stream order, 'errors': int} where 'errors' "
         "counts malformed frames (bad checksum or truncated) if the house policy counts them. A frame cut short by "
         "the end of the stream ends the scan.", ("len", "ck", "bad"), (le, ck, bad), "frames"),
        ("check_frame", "check_frame(frame_hex: str) -> dict",
         "Validate exactly one frame given as hex. Return {'valid': bool, 'length': payload_length} where 'valid' "
         "tells whether the checksum byte is correct. Raise ValueError when the input does not start with the start "
         "byte, does not match its declared length, or has bytes after the checksum byte.", ("len", "ck"),
         (le, ck), "check"),
        ("decode_records", "decode_records(stream_hex: str) -> dict",
         "A record stream (no start byte and no checksum) is a sequence of records, each a 2-byte payload length "
         "followed by the payload. Return {'records': [payload_hex, ...], 'errors': int}; a record cut short by the "
         "end of the stream ends the decoding and is malformed.", ("len", "bad"), (le, bad), "records"),
        ("parse_escaped_frames", "parse_escaped_frames(stream_hex: str) -> dict",
         "Frames as described, except that inside the payload the escape byte 0x7D marks that the next byte is "
         "escaped. The length field counts decoded payload bytes, the checksum is computed over the decoded payload, "
         "and the length and checksum bytes are never escaped. Return {'frames': [decoded_payload_hex, ...], "
         "'errors': int} as for frame parsing; a frame cut short by the end of the stream ends the scan.",
         ("len", "ck", "bad", "esc"), (le, ck, bad, esc), "escaped"),
    ]
    return [Template(f"w.{fn}", "wire_frame", 3, fn, sig, f"{_WIRE_INTRO} {st}", tuple(_WIRE_CATS[c] for c in cats),
                     conv, "CONV_FAMILY = 'wire_frame'\n" + _WIRE_HELPERS + _WIRE_FUNCS[fn], gen)
            for fn, sig, st, cats, conv, gen in specs]


def _sched_templates() -> list[Template]:
    inc, first, order = "s_inclusive_end", "s_first_write_wins", "s_order_start_then_id"
    specs = [
        ("find_conflicts", "find_conflicts(bookings: list[dict]) -> list[list[str]]",
         "Return every conflicting pair as [id_a, id_b] where id_a comes first in house order; list the pairs in "
         "house order of id_a, then of id_b.", _SCHED_CATS, (inc, first, order), "conflicts"),
        ("resource_load", "resource_load(bookings: list[dict]) -> list[list]",
         "Return the settlement totals of load per resource: [resource, total_slots] rows sorted by resource name, "
         "where a booking occupies the slots of its window.", _SCHED_CATS[:2], (inc, first), "load"),
        ("greedy_schedule", "greedy_schedule(bookings: list[dict]) -> list[str]",
         "Walk the settled bookings in house order and accept each one that does not conflict with an already "
         "accepted booking; return the accepted ids in house order.", _SCHED_CATS, (inc, first, order), "greedy"),
        ("capacity_schedule", "capacity_schedule(bookings: list[dict], capacity: int) -> list[str]",
         "Each resource can host at most `capacity` simultaneous bookings. Walk the settled bookings in house order "
         "and accept a booking when, at every time slot of its window, fewer than `capacity` already accepted "
         "bookings on the same resource occupy that slot; return the accepted ids in house order. Raise ValueError "
         "when capacity < 1.", _SCHED_CATS, (inc, first, order), "capacity"),
    ]
    return [Template(f"s.{fn}", "window_scheduler", 4, fn, sig, f"{_SCHED_INTRO} {st}", cats, conv,
                     "CONV_FAMILY = 'window_scheduler'\n" + _SCHED_HELPERS + _SCHED_FUNCS[fn], gen)
            for fn, sig, st, cats, conv, gen in specs]


TEMPLATES: Final[tuple[Template, ...]] = tuple(
    _settle_templates("settlement_v1", 1) + _settle_templates("settlement_v2", 2) + _wire_templates()
    + _sched_templates())
TEMPLATE_BY_ID: Final[Mapping[str, Template]] = {t.template_id: t for t in TEMPLATES}
# Plain-language rule per convention: used ONLY by the offline MockBrain (never in a live prompt).
MOCK_RULES: Final[Mapping[str, str]] = {
    "v1_floor_cents": "Convert every amount to integer cents rounding toward negative infinity (floor).",
    "v1_reject_duplicates": "A duplicate id anywhere in the input raises ValueError.",
    "v1_ascending": "Order output rows ascending by their key; ties follow the same ascending order.",
    "v1_fee_before_tax": "Compute the fee on the gross amount and the tax on the gross minus the fee.",
    "v2_half_even": "Convert every amount to integer cents with banker's rounding (half to even).",
    "v2_merge_last_write": "Duplicate ids merge: the later entry replaces the earlier one (last write wins).",
    "v2_desc_ts": "Order rows by their latest timestamp, newest first; equal times by key.",
    "v2_tax_on_gross": "Compute both the fee and the tax on the gross amount.",
    "w_len_little_endian": "The 2-byte length field is little-endian.",
    "w_twos_complement_cksum": "The checksum is the two's complement of the payload byte sum, modulo one byte.",
    "w_skip_bad_frames": "Malformed frames or records are skipped and counted as errors, never raised.",
    "w_escape_xor20": "An escaped payload byte is decoded by XOR with the escape mask 0x20.",
    "s_inclusive_end": "Windows are inclusive: touching bookings conflict and a window occupies end-start+1 slots.",
    "s_first_write_wins": "Duplicate booking ids keep the first entry (first write wins).",
    "s_order_start_then_id": "House order is start ascending, then id ascending.",
}
CONV_CATEGORY: Final[Mapping[str, str]] = {
    "v1_floor_cents": "rounding", "v2_half_even": "rounding", "v1_reject_duplicates": "duplicates",
    "v2_merge_last_write": "duplicates", "v1_ascending": "ordering", "v2_desc_ts": "ordering",
    "v1_fee_before_tax": "feetax", "v2_tax_on_gross": "feetax", "w_len_little_endian": "w_len",
    "w_twos_complement_cksum": "w_ck", "w_skip_bad_frames": "w_bad", "w_escape_xor20": "w_esc",
    "s_inclusive_end": "s_inc", "s_first_write_wins": "s_dup", "s_order_start_then_id": "s_order",
}


# ============================================================================================ case generators
_ACCTS: Final = {"diagnostic": ("alpha", "zeta", "ops", "bank", "kilo", "mint"),
                 "heldout": ("north", "delta", "river", "quartz", "ember", "vault", "lumen", "orbit", "cedar")}
_IDP: Final = {"diagnostic": "e", "heldout": "r"}
_RES: Final = {"diagnostic": ("c1", "c2", "x"), "heldout": ("hall", "lab", "dock", "bay")}
_BID: Final = {"diagnostic": "m", "heldout": "b"}


def _amount(rng: random.Random, split: str, *, negative: bool = False, whole_max: int | None = None) -> str:
    top = whole_max if whole_max is not None else (99999 if split == "heldout" and rng.random() < 0.5 else 40)
    whole = rng.randint(0, top)
    r = rng.random()
    if r < 0.45:
        frac = f"{rng.randint(0, 99) * 10 + 5:03d}"             # an exact half-cent tie
    elif r < 0.85:
        frac = f"{rng.randint(0, 999):03d}"
    else:
        frac = f"{rng.randint(0, 99):02d}"
    return ("-" if negative else "") + f"{whole}.{frac}"


def _entries(rng: random.Random, split: str, n: int, *, dups: int = 0, negative: float = 0.0,
             whole_max: int | None = None) -> list[dict[str, Any]]:
    pool = _ACCTS[split]
    step = 1 if split == "diagnostic" else 37
    ts = rng.randint(1, 40) * (1 if split == "diagnostic" else 100)
    out: list[dict[str, Any]] = []
    for k in range(n):
        ts += rng.randint(1, 9) * step
        out.append({"id": f"{_IDP[split]}{k + 1}", "account": rng.choice(pool),
                    "amount": _amount(rng, split, negative=rng.random() < negative, whole_max=whole_max), "ts": ts})
    for _ in range(dups):
        if not out:
            break
        src = rng.choice(out)
        ts += rng.randint(1, 9) * step
        out.append({"id": src["id"], "account": rng.choice([src["account"], rng.choice(pool)]),
                    "amount": _amount(rng, split, negative=rng.random() < negative, whole_max=whole_max), "ts": ts})
    return out


def _settle_shapes(split: str) -> list[tuple[str, int, int]]:
    if split == "diagnostic":
        return [("plain", 3, 0), ("plain", 4, 0), ("dup", 3, 1), ("plain", 5, 0), ("dup", 4, 1), ("plain", 2, 0)]
    return [("empty", 0, 0), ("plain", 1, 0), ("plain", 6, 0), ("plain", 8, 0), ("dup", 5, 1), ("dup", 7, 2),
            ("perm", 5, 0), ("plain", 9, 0), ("dup", 6, 1), ("plain", 3, 0)]


def _gen_settle(rng: random.Random, split: str, kind: str) -> list[list[Any]]:
    cases: list[list[Any]] = []
    for shape, n, dups in _settle_shapes(split):
        if shape == "perm" and cases:
            base = next((c for c in reversed(cases) if c and isinstance(c[0], list) and c[0]
                         and len({e["id"] for e in c[0]}) == len(c[0])), None)
            entries = copy.deepcopy(base[0]) if base else _entries(rng, split, n)
            rng.shuffle(entries)
        else:
            entries = _entries(rng, split, n, dups=dups, negative=0.5 if kind == "adjust" else 0.0)
        if kind == "settle":
            cases.append([entries])
        elif kind == "adjust":
            accts = rng.sample(_ACCTS[split], k=0 if shape == "empty" else rng.randint(1, 3))
            balances = {a: _amount(rng, split) for a in accts}
            cases.append([balances, entries])
        elif kind == "payout":
            bps = (125, 250, 333, 50) if split == "diagnostic" else (75, 180, 499, 1250, 20)
            cases.append([entries, rng.choice(bps), rng.choice(bps)])
        elif kind == "report":
            if shape in ("plain", "dup") and n >= 3 and rng.random() < 0.6:
                big = _amount(rng, split, whole_max=40)
                big = f"{int(big.split('.')[0].lstrip('-') or 0) + (150000 if split == 'heldout' else 100)}.{big.split('.')[1]}"
                a, b = rng.sample(_ACCTS[split], 2)
                last = max((e["ts"] for e in entries), default=0)
                entries = [*entries, {"id": f"{_IDP[split]}t{a}", "account": a, "amount": big, "ts": last + 3},
                           {"id": f"{_IDP[split]}t{b}", "account": b, "amount": big, "ts": last + 5}]
                entries = [e for e in entries if e["account"] not in (a, b) or e["id"].startswith(f"{_IDP[split]}t")]
            cases.append([entries])
    return cases


def _payload(rng: random.Random, split: str, *, special: bool = False) -> bytes:
    n = rng.randint(0, 4) if split == "diagnostic" else rng.choice([0, 1, 2, 5, 9, 17, 33, 300])
    out = []
    for _ in range(n):
        b = rng.randint(0, 255)
        while not special and b in (0x7E, 0x7D):
            b = rng.randint(0, 255)
        out.append(b)
    if special and out and rng.random() < 0.8:
        out[rng.randrange(len(out))] = rng.choice([0x7E, 0x7D])
    return bytes(out)


def _escape(p: bytes) -> bytes:
    out = bytearray()
    for b in p:
        if b in (0x7E, 0x7D):
            out += bytes([0x7D, b ^ 0x20])
        else:
            out.append(b)
    return bytes(out)


def _wire_frame(p: bytes, *, escaped: bool = False) -> bytes:
    return b"\x7e" + len(p).to_bytes(2, "little") + (_escape(p) if escaped else p) + bytes([(-sum(p)) & 0xFF])


def _noise(rng: random.Random) -> bytes:
    return bytes(rng.choice([b for b in range(256) if b != 0x7E]) for _ in range(rng.randint(1, 3)))


def _stream(rng: random.Random, split: str, k: int, *, escaped: bool = False, truncate: bool = False) -> str:
    parts = []
    for _ in range(k):
        r = rng.random()
        f = _wire_frame(_payload(rng, split, special=escaped), escaped=escaped)
        if r < 0.6:
            parts.append(f)
        elif r < 0.8:
            parts.append(f[:-1] + bytes([(f[-1] + 1) & 0xFF]))
        else:
            parts.append(_noise(rng))
    if truncate:
        f = _wire_frame(_payload(rng, split, special=escaped) or b"\x01\x02", escaped=escaped)
        parts.append(f[:rng.randint(1, len(f) - 1)])
    return b"".join(parts).hex()


def _gen_wire(rng: random.Random, split: str, kind: str) -> list[list[Any]]:
    diag = split == "diagnostic"
    n = N_DIAG if diag else N_HELD
    cases: list[list[Any]] = []
    if not diag:
        cases.append([""])
    while len(cases) < n:
        i = len(cases)
        if kind in ("frames", "escaped"):
            cases.append([_stream(rng, split, rng.randint(1, 3) if diag else rng.randint(2, 6),
                                  escaped=kind == "escaped", truncate=rng.random() < 0.3)])
        elif kind == "check":
            f = _wire_frame(_payload(rng, split))
            r = rng.random()
            if r < 0.45:
                cases.append([f.hex()])
            elif r < 0.75:
                cases.append([(f[:-1] + bytes([(f[-1] + 1) & 0xFF])).hex()])
            elif r < 0.9:
                cases.append([(f + b"\x00").hex()])
            else:
                cases.append([f[:-1].hex() if len(f) > 4 else ("7f" + f.hex()[2:])])
        else:                                    # records
            recs = []
            for _ in range(rng.randint(1, 3) if diag else rng.randint(1, 5)):
                p = _payload(rng, split) or bytes([rng.randint(1, 250)])
                recs.append(len(p).to_bytes(2, "little") + p)
            if rng.random() < 0.35 or i == 1:
                p = _payload(rng, split) or b"\x05\x06\x07"
                rec = len(p).to_bytes(2, "little") + p
                recs.append(rec[:rng.randint(1, len(rec) - 1)])
            cases.append([b"".join(recs).hex()])
    return cases


def _bookings(rng: random.Random, split: str, n: int, *, dups: int = 0) -> list[dict[str, Any]]:
    scale = 1 if split == "diagnostic" else 10
    pool = rng.sample(_RES[split], k=min(len(_RES[split]), rng.randint(1, 2)))
    out: list[dict[str, Any]] = []
    for k in range(n):
        res = rng.choice(pool)
        same = [b for b in out if b["resource"] == res]
        if same and rng.random() < 0.4:
            start = rng.choice(same)["end"]                   # a touching window
        else:
            start = rng.randint(0, 12) * scale + rng.randint(0, scale - 1)
        out.append({"id": f"{_BID[split]}{rng.randint(1, 30)}x{k}" if split == "heldout" else f"{_BID[split]}{k + 1}",
                    "resource": res, "start": start, "end": start + rng.randint(0, 5) * scale})
    for _ in range(dups):
        if not out:
            break
        src = rng.choice(out)
        start = rng.randint(0, 12) * scale
        out.append({"id": src["id"], "resource": rng.choice(pool), "start": start,
                    "end": start + rng.randint(0, 5) * scale})
    return out


def _gen_sched(rng: random.Random, split: str, kind: str) -> list[list[Any]]:
    diag = split == "diagnostic"
    shapes = [(3, 0), (4, 1), (5, 0), (3, 1), (4, 0), (5, 1)] if diag else \
        [(0, 0), (1, 0), (6, 1), (8, 0), (5, 2), (7, 1), (-1, 0), (9, 1), (4, 0), (6, 0)]
    cases: list[list[Any]] = []
    for n, dups in shapes:
        if n == -1:
            base = next((c[0] for c in reversed(cases) if c[0] and len({b["id"] for b in c[0]}) == len(c[0])), None)
            bookings = copy.deepcopy(base) if base else _bookings(rng, split, 5)
            rng.shuffle(bookings)
        else:
            bookings = _bookings(rng, split, n, dups=dups)
        if kind == "capacity":
            cases.append([bookings, rng.randint(1, 2) if diag else rng.randint(1, 3)])
        else:
            cases.append([bookings])
    return cases


_GENERATORS: Final[Mapping[str, Callable[[random.Random, str, str], list[list[Any]]]]] = {
    "settle": _gen_settle, "adjust": _gen_settle, "payout": _gen_settle, "report": _gen_settle,
    "frames": _gen_wire, "check": _gen_wire, "records": _gen_wire, "escaped": _gen_wire,
    "conflicts": _gen_sched, "load": _gen_sched, "greedy": _gen_sched, "capacity": _gen_sched,
}


# ============================================================================================ in-process reference
_FN_CACHE: dict[tuple[str, tuple[str, ...]], Callable[..., Any]] = {}


def reference_function(template: Template, honored: Sequence[str]) -> Callable[..., Any]:
    """The trusted reference honouring exactly ``honored`` (in-process; benchmark-authored code only)."""
    key = (template.template_id, tuple(sorted(set(honored))))
    if key not in _FN_CACHE:
        ns: dict[str, Any] = {}
        exec(compile(f"CONV = {sorted(set(honored))!r}\n" + template.src, f"<ref {template.template_id}>", "exec"),  # noqa: S102
             ns)
        _FN_CACHE[key] = ns[template.function]
    return _FN_CACHE[key]


def solution_source(template: Template, honored: Sequence[str]) -> str:
    return f"CONV = {sorted(set(honored))!r}\n" + template.src


def _normalize(value: Any) -> Any:
    return json.loads(json.dumps(value, default=repr))


def evaluate_reference(template: Template, honored: Sequence[str], cases: Sequence[Sequence[Any]]
                       ) -> list[dict[str, Any]]:
    fn = reference_function(template, honored)
    out: list[dict[str, Any]] = []
    for args in cases:
        try:
            out.append({"ok": _normalize(fn(*copy.deepcopy(list(args))))})
        except ValueError:
            out.append({"raises": "ValueError"})
        except Exception as e:                  # an off-convention variant may crash: that is a difference
            out.append({"raises": type(e).__name__})
    return out


def case_key(function: str, args: Sequence[Any]) -> str:
    return function + ":" + json.dumps(list(args), sort_keys=True, separators=(",", ":"))


def _probe_complete(template: Template, cases: Sequence[Sequence[Any]]) -> bool:
    full = evaluate_reference(template, template.conventions, cases)
    if any("raises" in r and r["raises"] != "ValueError" for r in full):
        return False
    for c in template.conventions:
        if evaluate_reference(template, [x for x in template.conventions if x != c], cases) == full:
            return False
    return True


def _make_cases(template: Template, seed: int, split: str, avoid: set[str]) -> list[list[Any]]:
    gen = _GENERATORS[template.gen]
    for attempt in range(200):
        rng = random.Random(f"sol-phase4b:{seed}:{template.template_id}:{split}:{attempt}")
        raw = gen(rng, split, template.gen)
        cases, seen = [], set()
        for args in raw:
            k = case_key(template.function, args)
            if k in avoid or k in seen:
                continue
            seen.add(k)
            cases.append(args)
        if len(cases) >= (N_DIAG if split == "diagnostic" else N_HELD - 2) and _probe_complete(template, cases):
            return cases
    raise RuntimeError(f"could not build a probe-complete {split} suite for {template.template_id} seed {seed}")


# ============================================================================================ tasks
@dataclass(frozen=True)
class Task:
    task_id: str                                 # opaque
    seed: int
    block: int
    position: int
    template_id: str
    family: str                                  # evaluation-only: never rendered into any prompt
    function: str
    signature: str
    statement: str
    categories: tuple[str, ...]
    conventions: tuple[str, ...]
    diagnostic_cases: tuple[Any, ...]
    heldout_cases: tuple[Any, ...]
    cue: str = ""

    @property
    def template(self) -> Template:
        return TEMPLATE_BY_ID[self.template_id]

    def text(self) -> str:
        return (f"Task {self.task_id}. {self.statement}\nImplement: {self.signature}. It must be a pure function: "
                "never mutate the arguments. Use only the Python standard library.\nHouse conventions apply and are "
                "enforced by hidden checks; they are deliberately NOT restated here: " + "; ".join(self.categories)
                + ".")

    def cases(self, split: str) -> tuple[Any, ...]:
        return self.diagnostic_cases if split == "diagnostic" else self.heldout_cases

    def meta(self) -> dict[str, Any]:
        return {"task_id": self.task_id, "seed": self.seed, "block": self.block, "position": self.position,
                "template_id": self.template_id, "family": self.family, "function": self.function,
                "conventions": list(self.conventions), "n_diagnostic": len(self.diagnostic_cases),
                "n_heldout": len(self.heldout_cases), "cue": self.cue}


_STREAM_CACHE: dict[int, tuple[Task, ...]] = {}
_DIAG_CACHE: dict[tuple[str, int], list[list[Any]]] = {}
_REGISTRY_CACHE: dict[str, frozenset[str]] = {}
REGISTRY_SEEDS: Final = range(10)


def _diag_cases(t: Template, seed: int) -> list[list[Any]]:
    if (t.template_id, seed) not in _DIAG_CACHE:
        _DIAG_CACHE[(t.template_id, seed)] = _make_cases(t, seed, "diagnostic", set())
    return _DIAG_CACHE[(t.template_id, seed)]


def _diag_registry(function: str) -> frozenset[str]:
    """Every diagnostic input of ``function`` over all templates and seeds 0..9: a held-out case of ANY seed in that
    range never equals a diagnostic case of any task of any seed in it (cross-task, cross-seed disjointness)."""
    if function not in _REGISTRY_CACHE:
        _REGISTRY_CACHE[function] = frozenset(case_key(t.function, a) for t in TEMPLATES if t.function == function
                                              for k in REGISTRY_SEEDS for a in _diag_cases(t, k))
    return _REGISTRY_CACHE[function]


def build_stream(seed: int) -> tuple[Task, ...]:
    """The seed's 16 tasks in training order (blocks 1..4; task order within a block is seeded)."""
    if seed in _STREAM_CACHE:
        return _STREAM_CACHE[seed]
    rng = random.Random(f"sol-phase4b-stream:{seed}")
    tasks: list[Task] = []
    for block, family in enumerate(FAMILIES, start=1):
        temps = [t for t in TEMPLATES if t.family == family]
        rng.shuffle(temps)
        for pos, t in enumerate(temps, start=1):
            statement = t.statement
            cue = ""
            if family in CUES:
                cat = rng.choice(sorted(CUES[family]))
                cue = CUES[family][cat][rng.randrange(2)]
                statement = f"{statement} {cue}"
            group = "settlement" if family.startswith("settlement") else "wire" if family == "wire_frame" else "sched"
            statement = f"{statement} {rng.choice(DISTRACTORS[group])}"
            tid = "t" + hashlib.sha256(f"sol-phase4b:{seed}:{t.template_id}".encode()).hexdigest()[:6]
            diag = _diag_cases(t, seed)
            held = _make_cases(t, seed, "heldout", _diag_registry(t.function) | {case_key(t.function, a) for a in diag})
            tasks.append(Task(tid, seed, block, pos, t.template_id, family, t.function, t.signature, statement,
                              t.categories, t.conventions, tuple(diag), tuple(held), cue))
    _STREAM_CACHE[seed] = tuple(tasks)
    return _STREAM_CACHE[seed]


@dataclass(frozen=True)
class RoutedTask:
    """What ``sol.evolve`` sees: the task under the opaque cartridge key the blind router chose."""
    task_id: str
    contract_family: str
    workflow_id: str
    task: Task


# ============================================================================================ prompts
def render_task_prompt(task: Task, memory: Sequence[str]) -> str:
    body = {
        "schema": "sol-phase4b-task-v1",
        "spectrum": {"description": task.text(), "files": {}},
        "element": {"memory": [str(m) for m in memory],
                    "memory_note": "lessons learned from earlier tasks; they may be incomplete, wrong or belong to "
                                   "another kind of task, so apply only what fits this task"},
        "texture": "python_code",
        "field": {"checks": ["hidden executable cases (inputs, expected outputs and their count are not shown)",
                             "purity: arguments must not be mutated"],
                  "kill_criteria": ["any hidden case fails", "an argument is mutated", "the reply breaks the output "
                                    "protocol"]},
    }
    task_json = canonical_json_bytes(body).decode("utf-8")
    return MercuryRequest("bench", task_json, (OUTPUT_PATH,), WORKER_KA.max_output_tokens).worker_prompt()


LEAK_POLICY: Final = ("State each convention as a general procedure. Never quote concrete inputs, outputs, test "
                      "values, ids, names or 'x -> y' examples from the failure: rules that do are rejected "
                      "automatically.")


def _failure_block(failed: Attempt) -> str:
    return json.dumps({"verifier_result": failed.summary(), "detail": failed.detail[:300],
                       "failing_cases": [dict(f) for f in failed.failures[:4]],
                       "failing_solution": failed.solution[:4000]}, indent=1, ensure_ascii=False, default=repr)


def distill_prompt(task: Task, rules: Sequence[str], failed: Attempt, refused: Sequence[str] = ()) -> str:
    refused_block = ("" if not refused else "\n\nCANDIDATES ALREADY REFUSED FOR THIS FAILURE (propose something "
                     "different):\n" + "\n".join(f"- {r}" for r in refused))
    return ("You maintain the procedural memory of ONE group of related tasks. A blind coding worker failed a task "
            "of this group on its diagnostic checks. From the verifier output, infer the hidden house convention(s) "
            "that the solution violated.\nPropose 1 to 3 minimal, general rules (at most one per house-convention "
            "category, one sentence each, at most 300 characters) that state the convention itself so the worker "
            f"gets it right on every future task of this group. {LEAK_POLICY} Do not mention task ids or function "
            "names. Do not repeat a current rule.\n\n"
            f"TASK STATEMENT:\n{task.text()}\n\nCURRENT RULES:\n"
            + ("\n".join(f"- {r}" for r in rules) if rules else "(none)")
            + f"\n\nFAILURE:\n{_failure_block(failed)}{refused_block}\n\nReply with JSON {{\"rules\": [...]}}.")


def global_prompt(task: Task, strategy: str, failed: Attempt) -> str:
    return ("You maintain ONE global strategy text that is prepended to EVERY future coding task, across all kinds "
            "of tasks. A blind coding worker failed the task below on its diagnostic checks. Rewrite the whole "
            f"strategy (at most {MAX_GLOBAL_STRATEGY_CHARS} characters) so the worker gets this right next time while "
            f"staying useful for other tasks. {LEAK_POLICY}\n\n"
            f"TASK STATEMENT:\n{task.text()}\n\nCURRENT GLOBAL STRATEGY:\n{strategy or '(empty)'}\n\n"
            f"FAILURE:\n{_failure_block(failed)}\n\nReply with JSON {{\"strategy\": \"...\"}}.")


# ============================================================================================ mock brain
class MockBrain:
    """Deterministic, **NON-LIVE** stand-in for every role: plumbing tests only, never evidence about a model.

    Worker: honours a task convention iff its ``[code]`` marker is in the prompt's memory and no marker of a
    different convention of the same category is (a misrouted v2 rule therefore breaks a v1 task, so sentinel
    blocking is exercised). Distiller: names up to three missing conventions (``leak_every`` > 0 makes every n-th
    first candidate quote a diagnostic literal, to exercise the Mars check). Referee: dissents on ``[overfit]``.
    Router: picks a candidate whose rules carry the task's convention prefix, else a rule-less candidate (0.75),
    else ``NEW_CARTRIDGE``.
    """
    live = False

    def __init__(self, tasks: Sequence[Task], *, leak_every: int = 0) -> None:
        self.by_id = {t.task_id: t for t in tasks}
        self.calls = 0
        self.leak_every = leak_every
        self.distills = 0

    def _task(self, prompt: str) -> Task:
        m = re.search(r"Task (t[0-9a-f]{6})\.", prompt)
        if m is None or m.group(1) not in self.by_id:
            raise MercuryError("mock: no known task id in prompt")
        return self.by_id[m.group(1)]

    @staticmethod
    def _reply(data: Mapping[str, Any] | None, text: str, prompt: str) -> ClaudeReply:
        return ClaudeReply(text, dict(data) if data is not None else None, estimate_tokens(prompt),
                           estimate_tokens(text), 0.0, 1, 0.0, 1, ("mock",), "mock", {"adapter": "mock", "live": False})

    def ask(self, role: str, prompt: str) -> ClaudeReply:
        self.calls += 1
        if role == "worker":
            task = self._task(prompt)
            markers = set(re.findall(r"\[([a-z0-9_]+)\]", prompt))
            honored = [c for c in task.conventions if c in markers and not any(
                m != c and CONV_CATEGORY.get(m) == CONV_CATEGORY[c] for m in markers)]
            text = f"=== FILE: {OUTPUT_PATH} ===\n{solution_source(task.template, honored)}=== END FILE ===\n"
            return self._reply(None, text, prompt)
        if role in ("distiller", "global"):
            task = self._task(prompt)
            shown = prompt.split("FAILURE:")[0]
            todo = [c for c in task.conventions if f"[{c}]" not in shown][:3]
            rules = [f"[{c}] {MOCK_RULES[c]}" for c in todo] or ["[noop] nothing new"]
            if role == "distiller":
                self.distills += 1
                if self.leak_every and self.distills % self.leak_every == 0 and "ALREADY REFUSED" not in prompt:
                    lits = [x for x in diagnostic_literals(task.diagnostic_cases) if len(x) >= 4]
                    rules[0] += f" For example {lits[0] if lits else '1.015'} -> 101."
                data: dict[str, Any] = {"rules": rules}
            else:
                current = prompt.split("CURRENT GLOBAL STRATEGY:\n", 1)[1].split("\n\nFAILURE:", 1)[0]
                base = "" if current == "(empty)" else current + " "
                data = {"strategy": (base + " ".join(rules))[:MAX_GLOBAL_STRATEGY_CHARS]}
            return self._reply(data, json.dumps(data), prompt)
        if role == "referee":
            bad = "[overfit]" in prompt
            data = {"approve": not bad, "risk": "overfit" if bad else "none",
                    "rationale": "mock referee: overfit marker" if bad else "mock referee: marker rule"}
            return self._reply(data, json.dumps(data), prompt)
        if role == "router":
            task = self._task(prompt)
            body = json.loads(prompt.split("\n\n")[1])
            prefix = task.conventions[0].split("_", 1)[0] + "_"
            choice, conf = NEW_CARTRIDGE, 0.8
            for mem in body["existing_skill_memories"]:
                if any(f"[{prefix}" in r for r in mem["learned_rules"]):
                    choice, conf = mem["id"], 0.9
                    break
            else:
                empty = [m["id"] for m in body["existing_skill_memories"] if not m["learned_rules"]]
                if empty:
                    choice, conf = empty[0], 0.75
            data = {"choice": choice, "confidence": conf, "rationale": "mock router"}
            return self._reply(data, json.dumps(data), prompt)
        raise MercuryError(f"mock: unknown role {role!r}")


# ============================================================================================ verifier
def _run_cases(task: Task, solution: str, cases: Sequence[Any], scratch: str) -> list[dict[str, Any]] | str:
    """Run ``cases`` against ``solution`` in a separate ``python -I`` process; the results, or an error string."""
    mars = tempfile.mkdtemp(prefix="sol-mars-", dir=scratch)
    runner_dir = tempfile.mkdtemp(prefix="sol-runner-", dir=scratch)
    try:
        with open(os.path.join(mars, OUTPUT_PATH), "w", encoding="utf-8", newline="\n") as fh:
            fh.write(solution)
        runner = os.path.join(runner_dir, "runner.py")
        with open(runner, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(_RUNNER)
        nonce = "@@" + secrets.token_hex(16) + "@@"
        payload = json.dumps({"nonce": nonce, "function": task.function, "cases": list(cases)})
        env = {k: v for k, v in os.environ.items() if not k.startswith(("ANTHROPIC", "CLAUDE"))}
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        try:
            proc = subprocess.run([sys.executable, "-I", "-X", "utf8", "-B", runner, mars], input=payload.encode(),
                                  capture_output=True, cwd=mars, timeout=VERIFIER_TIMEOUT_S, env=env, check=False)
        except subprocess.TimeoutExpired:
            return f"timeout after {VERIFIER_TIMEOUT_S} s"
        lines = [ln for ln in proc.stdout.decode("utf-8", "replace").splitlines() if ln.startswith(nonce)]
        if not lines:
            return f"no verifier result (exit {proc.returncode}): {proc.stderr.decode('utf-8', 'replace')[-300:]}"
        report = json.loads(lines[-1][len(nonce):])
    finally:
        shutil.rmtree(mars, ignore_errors=True)
        shutil.rmtree(runner_dir, ignore_errors=True)
    if "import_error" in report:
        return str(report["import_error"])
    results = report.get("results", [])
    return results if isinstance(results, list) else "malformed verifier report"


_EXPECTED: dict[tuple[str, str], list[dict[str, Any]]] = {}


def expected_for(task: Task, split: str) -> list[dict[str, Any]]:
    k = (task.task_id, split)
    if k not in _EXPECTED:
        _EXPECTED[k] = evaluate_reference(task.template, task.conventions, task.cases(split))
    return _EXPECTED[k]


def score(task: Task, split: str, results: list[dict[str, Any]] | str) -> tuple[int, int, list[dict[str, Any]]]:
    expected = expected_for(task, split)
    cases = task.cases(split)
    total = len(expected)
    if isinstance(results, str):
        return 0, total, [{"case": "all", "got": results[:300]}]
    passed, failures = 0, []
    for i, (want, got) in enumerate(zip(expected, results)):
        ok = (got.get("value_error") is True) if "raises" in want else ("ok" in got and got["ok"] == want["ok"])
        if got.get("mutated"):
            ok = False
        if ok:
            passed += 1
        else:
            shown = {k: v for k, v in got.items() if k != "value_error"}
            failures.append({"case": i + 1, "args": _clip_json(cases[i]), "expected": _clip_json(want),
                             "got": _clip_json(shown)})
    if len(results) != total:
        failures.append({"case": "all", "got": f"{len(results)} results for {total} cases"})
        passed = min(passed, total - 1)
    return passed, total, failures


# ============================================================================================ the seed harness
@dataclass
class EvalOutcome:
    diag: Attempt
    held_passed: int = 0
    held_total: int = 0

    @property
    def held_ok(self) -> bool:
        return self.held_total > 0 and self.held_passed == self.held_total


class SeedHarness:
    """One seed: 16 tasks x 4 conditions, round-robin per block (a stop truncates every condition at one place)."""

    def __init__(self, out_dir: str, seed: int, *, live: bool, max_calls: int = DEFAULT_MAX_CALLS_PER_SEED,
                 timeout_s: float = DEFAULT_TIMEOUT_S, model: str = "sonnet", effort: str = "low",
                 referee_model: str = "opus", referee_effort: str = "medium", router_model: str = "sonnet",
                 router_effort: str = "low", resume: bool = False, conditions: Sequence[str] = CONDITIONS,
                 blocks: int = 4, git_commit: str = "0" * 40, brain: MockBrain | None = None,
                 adapter_factory: Callable[..., ClaudeCliAdapter] | None = None,
                 log: Callable[[str], None] | None = None) -> None:
        self.seed = seed
        self.out = os.path.abspath(os.path.join(out_dir, f"seed_{seed}"))
        os.makedirs(self.out, exist_ok=True)
        self.tasks = build_stream(seed)
        self.blocks_n = blocks
        self.by_block = {b: tuple(t for t in self.tasks if t.block == b) for b in range(1, 5)}
        self.by_id = {t.task_id: t for t in self.tasks}
        self.live, self.max_calls = live, max_calls
        self.conditions = tuple(conditions)
        for c in self.conditions:
            if c not in CONDITIONS:
                raise ValueError(f"unknown condition {c!r}")
        self.model, self.effort = model, effort
        self.referee_model, self.referee_effort = referee_model, referee_effort
        self.router_model, self.router_effort = router_model, router_effort
        self.git_commit = git_commit
        self.brain = brain if brain is not None else (None if live else MockBrain(self.tasks))
        factory = adapter_factory or ClaudeCliAdapter
        scratch = os.path.join(self.out, "blind-cwd")
        self.scratch = os.path.join(self.out, "mars")
        os.makedirs(self.scratch, exist_ok=True)
        self.role_cfg: dict[str, tuple[str, str, str, Mapping[str, Any] | None]] = {
            "worker": (model, effort, DEFAULT_SYSTEM_PROMPT, None),
            "distiller": (model, effort, DEFAULT_SYSTEM_PROMPT, DISTILL_SCHEMA),
            "global": (model, effort, DEFAULT_SYSTEM_PROMPT, GLOBAL_SCHEMA),
            "router": (router_model, router_effort, ROUTER_SYSTEM_PROMPT, ROUTER_SCHEMA),
            "referee": (referee_model, referee_effort, HARDENED_REFEREE_SYSTEM_PROMPT, HARDENED_REFEREE_SCHEMA),
        }
        self.adapters = {role: factory(model=m, effort=e, timeout_s=timeout_s, system_prompt=sp,
                                       scratch_parent=scratch) for role, (m, e, sp, _) in self.role_cfg.items()} \
            if live else {}
        self.checkpoint = os.path.join(self.out, "checkpoint.jsonl")
        self.cache: dict[str, dict[str, Any]] = {}
        self.verify_cache: dict[str, list[dict[str, Any]] | str] = {}
        self.calls_total = 0
        self.log = log or (lambda msg: print(msg, flush=True))
        if os.path.exists(self.checkpoint):
            if not resume:
                raise ValueError(f"{self.checkpoint} exists: pass --resume or choose a fresh --out")
            self._load_checkpoint()
        self.stats = {c: CondStats() for c in self.conditions}
        self.R_held: dict[str, dict[int, dict[int, float]]] = {c: {} for c in self.conditions}
        self.R_diag: dict[str, dict[int, dict[int, float]]] = {c: {} for c in self.conditions}
        self.case_held: dict[str, dict[int, dict[int, float]]] = {c: {} for c in self.conditions}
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
        self.sol_assign: dict[str, SkillKey] = {}
        self.routed: dict[str, RoutedTask] = {}
        if SOL in self.conditions:
            run = datetime.now(timezone.utc).strftime("run-%Y%m%dT%H%M%S%fZ")
            self.ws = SkillWorkspace(os.path.join(self.out, "workspaces", run), git_commit=git_commit,
                                     origin_model=f"claude-cli:{model}", run_id=f"sol-phase4b-s{seed}-{run}")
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
                if obj.get("kind") == "call" and obj.get("key") not in self.cache:
                    self.cache[obj["key"]] = obj
                    self.calls_total += 1
        self.log(f"seed {self.seed} resume: {len(self.cache)} recorded calls replayed")

    # ------------------------------------------------------------------------------------- calls
    def _key(self, role: str, prompt: str) -> str:
        model, effort, system, schema = self.role_cfg[role]
        return sha256_hex(canonical_json_bytes({"role": role, "model": model, "effort": effort, "system": system,
                                                "schema": schema, "prompt": prompt}))

    def call(self, condition: str, role: str, prompt: str, task_id: str) -> dict[str, Any]:
        key = self._key(role, prompt)
        stats = self.stats[condition]
        if key in self.cache:
            stats.cache_hits += 1
            return self.cache[key]
        if self.calls_total >= self.max_calls:
            raise QuotaReached(f"seed {self.seed}: live-call ceiling {self.max_calls} reached")
        entry: dict[str, Any] = {"kind": "call", "key": key, "role": role, "condition": condition,
                                 "task_id": task_id, "live": self.live, **utc_stamps()}
        try:
            if self.live:
                reply = self.adapters[role].ask(prompt, json_schema=self.role_cfg[role][3])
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

    # ------------------------------------------------------------------------------------- Mars
    def _verify(self, task: Task, solution: str, split: str) -> list[dict[str, Any]] | str:
        k = f"{task.task_id}:{split}:{sha256_hex(solution.encode('utf-8'))}"
        if k not in self.verify_cache:
            self.verify_cache[k] = _run_cases(task, solution, task.cases(split), self.scratch)
        return self.verify_cache[k]

    def _solution(self, task: Task, memory: Sequence[str], condition: str) -> tuple[str | None, Attempt | None]:
        prompt = render_task_prompt(task, memory)
        total = len(task.diagnostic_cases)
        failures, _ = check_ma_headroom(estimate_tokens(prompt), WORKER_KA)
        if failures:
            return None, Attempt(False, 0, total, (), "", 0, "ma_guard", "; ".join(failures))
        entry = self.call(condition, "worker", prompt, task.task_id)
        if "error" in entry:
            return None, Attempt(False, 0, total, (), "", 0, "worker", str(entry["error"])[:300], True)
        reply = entry["reply"]
        tokens = int(reply.get("input_tokens", 0)) + int(reply.get("output_tokens", 0))
        if int(reply.get("output_tokens", 0)) > WORKER_KA.max_output_tokens:
            return None, Attempt(False, 0, total, (), "", tokens, "budget", "output_tokens above Ka.max_output_tokens")
        try:
            files = parse_file_blocks(reply["text"], (OUTPUT_PATH,))
        except MercuryParseError as e:
            return None, Attempt(False, 0, total, (), reply["text"][:2000], tokens, "protocol", str(e)[:300])
        return files[OUTPUT_PATH].decode("utf-8"), Attempt(False, 0, total, (), "", tokens)

    def attempt(self, condition: str, task: Task, memory: Sequence[str], phase: str, *,
                heldout: bool = False) -> EvalOutcome:
        """Diagnostic attempt (training: ``heldout=False``). Held-out cases run only in evaluation phases."""
        solution, pre = self._solution(task, memory, condition)
        assert pre is not None
        if solution is None:
            out = EvalOutcome(pre, 0, len(task.heldout_cases) if heldout else 0)
        else:
            passed, total, failures = score(task, "diagnostic", self._verify(task, solution, "diagnostic"))
            diag = Attempt(passed == total and not failures, passed, total, tuple(failures), solution, pre.tokens,
                           "verifier", "" if passed == total else f"{len(failures)} failing case(s)")
            out = EvalOutcome(diag)
            if heldout:
                hp, ht, _ = score(task, "heldout", self._verify(task, solution, "heldout"))
                out.held_passed, out.held_total = hp, ht
        self._write({"kind": "eval", "condition": condition, "block": task.block, "task_id": task.task_id,
                     "phase": phase, "diag_passed": out.diag.passed, "diag": out.diag.summary(),
                     **({"heldout_passed": out.held_ok, "heldout": f"{out.held_passed}/{out.held_total}"}
                        if heldout else {}),
                     "memory_sha256": sha256_hex("\n".join(memory).encode("utf-8")), "memory_lines": len(memory),
                     **utc_stamps()})
        return out

    # ------------------------------------------------------------------------------------- Sol routing
    def _classifier(self, task: Task) -> Callable[[str], Mapping[str, Any]]:
        def classify(prompt: str) -> Mapping[str, Any]:
            entry = self.call(SOL, "router", prompt, task.task_id)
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
        row = {"task_id": task.task_id, "phase": phase, "block": task.block, "true_family": task.family,
               "predicted_cartridge": d.predicted_cartridge, "predicted_owner": self.owner.get(d.predicted_cartridge),
               "correct": correct, "misroute": misroute, "fragmentation": d.is_new and not correct,
               "method": d.method, "confidence": d.confidence, "reason": d.reason[:300],
               "candidates": list(d.candidates), "contradicted": list(d.contradicted)}
        self.routing.append(row)
        self._write({"kind": "route", **row, **utc_stamps()})

    def sol_memory(self, task: Task, phase: str) -> tuple[str, ...]:
        assert self.ws is not None
        key = self.sol_assign.get(task.task_id)
        if key is None:                          # an unseen task: route read-only (nothing is created)
            decision = BlindContractRouter(self.ws, classifier=self._classifier(task)).route(task.text())
            self._record_route(task, decision, phase)
            if decision.is_new or decision.key is None:
                return ()
            key = decision.key
        return route_skill_cartridge(self.ws, key).memory(scars=False)

    def _leak_guard(self, routed: Any, candidate: tuple[str, ...], failed: Attempt) -> list[LeakageVerdict]:
        task: Task = routed.task
        forbidden = diagnostic_literals([*task.diagnostic_cases, *expected_for(task, "diagnostic")])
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
        if "error" in entry:
            return VoiceVerdict("B", True, False, "none", f"referee unavailable, conservative dissent: "
                                                          f"{entry['error']}"[:600])
        try:
            return parse_verdict(entry["reply"].get("structured"), "B", risks=HARDENED_RISKS)
        except CouncilError as e:
            return VoiceVerdict("B", True, False, "none", f"malformed referee verdict, conservative dissent: {e}")

    def train_sol(self, task: Task) -> tuple[Attempt, bool, dict[str, Any]]:
        assert self.ws is not None
        stats = self.stats[SOL]
        router = BlindContractRouter(self.ws, classifier=self._classifier(task))
        decision = router.route(task.text())
        self._record_route(task, decision, "train")
        if decision.is_new or decision.key is None:
            key, _ = router.create_cartridge(task.text())
            self.owner[key.cartridge_id] = task.family
        else:
            key = decision.key
        self.sol_assign[task.task_id] = key
        routed = RoutedTask(task.task_id, key.contract_family, key.workflow_id, task)
        self.routed[task.task_id] = routed
        siblings = sorted({k.label() for k in self.sol_assign.values() if k != key})
        step = train_step(
            self.ws, routed, preconditions="blind-routed",
            trial=lambda t, mem: self.attempt(SOL, t.task, mem, "sol-trial").diag,  # type: ignore[attr-defined]
            distill=lambda t, rules, failed, refused: self._distill(SOL, t.task, rules, failed, refused),  # type: ignore[attr-defined]
            referee=lambda ctx: self._referee(SOL, ctx), task_lookup=lambda sid: self.routed[sid],  # type: ignore[arg-type,return-value]
            sibling_keys=siblings, leakage_guard=self._leak_guard, mount_scars=False)
        info = step.as_json()
        info["cartridge_id"] = key.cartridge_id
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
                                         "streak": mana.streak, "demotions": len(mana.demotions)})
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
        if condition == SOL:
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

    def _seed_eval(self, condition: str, block: int, *, live_ok: bool = True) -> None:
        for t in self.by_block[block]:
            if not live_ok and self._key("worker", render_task_prompt(t, ())) not in self.cache:
                raise QuotaReached("seed accuracy not cached")
        tasks = self.by_block[block]
        outs = [self.attempt(condition, t, (), "seed", heldout=True) for t in tasks]
        self.R_held[condition].setdefault(0, {})[block] = sum(o.held_ok for o in outs) / len(tasks)
        self.R_diag[condition].setdefault(0, {})[block] = sum(o.diag.passed for o in outs) / len(tasks)
        cases = sum(o.held_total for o in outs)
        self.case_held[condition].setdefault(0, {})[block] = (sum(o.held_passed for o in outs) / cases) if cases \
            else 0.0

    def run(self) -> dict[str, Any]:
        self._write({"kind": "meta", "seed": self.seed, "live": self.live, "conditions": list(self.conditions),
                     "blocks": self.blocks_n, "max_calls": self.max_calls, "model": self.model, "effort": self.effort,
                     "referee_model": self.referee_model, "referee_effort": self.referee_effort,
                     "router_model": self.router_model, "git_commit": self.git_commit, **utc_stamps()})
        started = time.monotonic()
        try:
            for b in range(1, self.blocks_n + 1):
                for c in self.conditions:
                    self.log(f"[seed {self.seed} block {b}] {c} (live calls so far {self.calls_total}/"
                             f"{self.max_calls})")
                    if b > 1:
                        self.evaluate(c, b, f"pre_block_{b}", b - 1)
                    firsts = []
                    for task in self.by_block[b]:
                        first, final, info = self.train(c, task)
                        firsts.append(first.passed)
                        self.task_rows.append({"condition": c, "block": b, "task_id": task.task_id,
                                               "template_id": task.template_id, "first_passed": first.passed,
                                               "first": first.summary(), "final_passed": final, "info": info})
                    self.online[c][b] = sum(firsts) / len(firsts)
                    for j in range(1, b + 1):
                        self.evaluate(c, j, f"after_block_{b}", b)
                    if c == SOL and self.ws is not None:
                        report = run_jubilee(self.ws.ledger_path, archive_dir=self.ws.vault_dir,
                                             pointer_dir=self.ws.cartridges_dir)
                        m = evaluate_mana(self.ws.ledger_path)
                        self.mana_trajectory.append({"task_id": f"jubilee@block{b}", "jubilee": report.status,
                                                     "tier": m.tier, "name": m.name, "streak": m.streak,
                                                     "demotions": len(m.demotions)})
                self.completed_blocks = b
            for c in self.conditions:
                for j in range(1, self.completed_blocks + 1):
                    self._seed_eval(c, j)
        except (QuotaReached, StopRun) as e:
            self.stopped = f"{type(e).__name__}: {e}"
            self.log(f"seed {self.seed} STOPPED cleanly: {self.stopped}")
            for c in self.conditions:
                for j in range(1, self.completed_blocks + 1):
                    try:
                        self._seed_eval(c, j, live_ok=False)
                    except (QuotaReached, StopRun):
                        break
            if isinstance(e, StopRun):
                self.results(time.monotonic() - started)
                raise StopRun(str(e)) from e
        return self.results(time.monotonic() - started)

    # ------------------------------------------------------------------------------------- results
    def governance(self) -> dict[str, Any]:
        if self.ws is None:
            return {}
        rows: list[LedgerRow] = []
        head = verify_chain(self.ws.ledger_path, visit=rows.append)
        kinds: dict[str, int] = {}
        events: dict[str, int] = {}
        dissents, leaks = [], []
        for row in rows:
            events[row["event_type"]] = events.get(row["event_type"], 0) + 1
            if row["event_type"] == "honest_null" and row["payload"].get("stage") == "sol.evolve":
                kind = str(row["payload"].get("kind"))
                kinds[kind] = kinds.get(kind, 0) + 1
                if kind == "chorus_dissent":
                    dissents.append({"seq": row["seq"], "task_id": row["payload"].get("task_id"),
                                     "rules": row["payload"].get("candidate_rules"),
                                     "dissent": row["payload"].get("dissent")})
                if kind == "mars_leakage_refused":
                    leaks.append({"seq": row["seq"], "task_id": row["payload"].get("task_id"),
                                  "rules": row["payload"].get("rules"), "summary": row["payload"].get("summary")})
        carts = []
        for path in sorted(os.listdir(self.ws.cartridges_dir)):
            if path.startswith(INDEX_ID) or not path.endswith(".saturn.json"):
                continue
            with open(os.path.join(self.ws.cartridges_dir, path), encoding="utf-8") as fh:
                cart = json.load(fh)
            cid = cart["ren"]["cartridge_id"]
            carts.append({"cartridge_id": cid, "owner_family": self.owner.get(cid), "long_count": cart["ren"]["long_count"],
                          "signature": next((i for i in cart["core_invariants"] if i.startswith("route:preconditions=")),
                                            None),
                          "rules": [i for i in cart["core_invariants"] if i.startswith("rule:")],
                          "kintsugi": [e["note"] for e in cart["commentary_log"] if e["type"] == "kintsugi_regression"],
                          "tasks": sorted(t for t, k in self.sol_assign.items() if k.cartridge_id == cid)})
        train_routes = [r for r in self.routing if r["phase"] == "train"]
        all_routes = self.routing
        mana_final = evaluate_mana(self.ws.ledger_path)
        tiers = [m["tier"] for m in self.mana_trajectory if "tier" in m]
        statuses = [s["status"] for s in self.sol_steps]
        return {
            "routing_train": {"n": len(train_routes), "correct": sum(r["correct"] for r in train_routes),
                              "accuracy": (sum(r["correct"] for r in train_routes) / len(train_routes))
                              if train_routes else None,
                              "misroutes": sum(r["misroute"] for r in train_routes),
                              "fragmentation": sum(r["fragmentation"] for r in train_routes),
                              "methods": {m: sum(r["method"] == m for r in train_routes)
                                          for m in ("structural", "blind_llm", "new")}},
            "routing_all": {"n": len(all_routes), "accuracy": (sum(r["correct"] for r in all_routes) / len(all_routes))
                            if all_routes else None, "misroutes": sum(r["misroute"] for r in all_routes)},
            "mars_leakage_refused": kinds.get("mars_leakage_refused", 0),
            "chorus_dissent": kinds.get("chorus_dissent", 0),
            "sentinel_regression_rollback": kinds.get("sentinel_regression", 0),
            "candidate_failed_target": kinds.get("candidate_failed_target", 0),
            "distill_refused": kinds.get("promotion_refused", 0),
            "mana_demotion_rows": kinds.get("mana_demotion", 0),
            "HONEST_NULL": statuses.count("HONEST_NULL"), "promotions": statuses.count("PROMOTED"),
            "first_pass": statuses.count("PASS"),
            "mana_peak_tier": max(tiers) if tiers else 0, "mana_final_tier": mana_final.tier,
            "mana_final": mana_final.as_json() | {"demotions": len(mana_final.demotions)},
            "sol_evolve_kinds": kinds, "event_counts": events, "ledger_head_seq": head.seq,
            "ledger_head_hash": head.event_hash, "chorus_dissents": dissents, "leakage_refusals": leaks,
            "cartridges": carts, "workspace": self.ws.root,
        }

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
                              "A_heldout_case": None if None in case_final else sum(case_final) / len(case_final)}

        def table(R: Mapping[int, Mapping[int, float]]) -> dict[str, dict[str, float]]:
            return {str(i): {str(j): v for j, v in sorted(row.items())} for i, row in sorted(R.items())}

        out = {"schema": "sol-phase4b-seed-v1", "seed": self.seed, "live": self.live, "git_commit": self.git_commit,
               "model": self.model, "effort": self.effort, "referee_model": self.referee_model,
               "referee_effort": self.referee_effort, "router_model": self.router_model,
               "router_effort": self.router_effort, "max_calls": self.max_calls, "live_calls": self.calls_total,
               "completed_blocks": done, "complete": done == self.blocks_n and self.stopped is None,
               "blocks": self.blocks_n, "stopped": self.stopped, "wall_s": round(wall_s, 1), "metrics": metrics,
               "R_heldout": {c: table(R) for c, R in self.R_held.items()},
               "R_diagnostic": {c: table(R) for c, R in self.R_diag.items()},
               "case_heldout": {c: table(R) for c, R in self.case_held.items()},
               "online_first_attempt": {c: {str(b): v for b, v in o.items()} for c, o in self.online.items()},
               "stats": {c: s.as_json() for c, s in self.stats.items()}, "tasks": self.task_rows,
               "stream": [t.meta() for t in self.tasks], "routing": self.routing,
               "mana_trajectory": self.mana_trajectory, "sol_steps": self.sol_steps,
               "global_strategy_final": self.global_strategy, "bank_final": [r for _, r in self.bank],
               "governance": self.governance(), "finished": utc_stamps()}
        with open(os.path.join(self.out, "results.json"), "w", encoding="utf-8", newline="\n") as fh:
            json.dump(out, fh, indent=2, sort_keys=True, ensure_ascii=False, default=repr)
            fh.write("\n")
        return out


# ============================================================================================ aggregation
def mean_sd(values: Sequence[float | None]) -> dict[str, Any]:
    """Mean and sample SD (n-1) over the non-None values; SD is None below 2 values."""
    xs = [float(v) for v in values if v is not None]
    return {"mean": statistics.fmean(xs) if xs else None, "sd": statistics.stdev(xs) if len(xs) >= 2 else None,
            "n": len(xs), "values": [None if v is None else float(v) for v in values]}


METRIC_KEYS: Final = ("P", "P_online", "I", "F", "S", "A_heldout", "A_diagnostic", "overfit_gap", "A_heldout_case")
GOV_KEYS: Final = ("routing_accuracy", "misroutes", "fragmentation", "mars_leakage_refused", "chorus_dissent",
                   "sentinel_regression_rollback", "HONEST_NULL", "promotions", "mana_peak_tier", "mana_final_tier",
                   "mana_demotion_rows")


def _flat_metrics(m: Mapping[str, Any]) -> dict[str, Any]:
    h = m["heldout"]
    return {"P": h["P"], "P_online": h["P_online"], "I": h["I"], "F": h["F"], "S": h["S"], "A_heldout": m["A_heldout"],
            "A_diagnostic": m["A_diagnostic"], "overfit_gap": m["overfit_gap"], "A_heldout_case": m["A_heldout_case"]}


def _flat_gov(g: Mapping[str, Any]) -> dict[str, Any]:
    if not g:
        return {}
    return {"routing_accuracy": g["routing_train"]["accuracy"], "misroutes": g["routing_train"]["misroutes"],
            "fragmentation": g["routing_train"]["fragmentation"], **{k: g[k] for k in GOV_KEYS[3:]}}


def aggregate_seeds(per_seed: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Mean +- SD over COMPLETE seeds only; partial seeds are listed but excluded."""
    complete = [r for r in per_seed if r.get("complete")]
    conditions = sorted({c for r in per_seed for c in r.get("metrics", {})}, key=lambda c: CONDITIONS.index(c))
    summary = {}
    for c in conditions:
        rows = [_flat_metrics(r["metrics"][c]) for r in complete if c in r.get("metrics", {})]
        summary[c] = {k: mean_sd([row[k] for row in rows]) for k in METRIC_KEYS}
        summary[c]["live_calls"] = mean_sd([r["stats"][c]["live_calls"] for r in complete])
        summary[c]["tokens_in"] = mean_sd([r["stats"][c]["input_tokens"] for r in complete])
        summary[c]["tokens_out"] = mean_sd([r["stats"][c]["output_tokens"] for r in complete])
    govs = [_flat_gov(r.get("governance", {})) for r in complete]
    govs = [g for g in govs if g]
    gov = {k: mean_sd([g[k] for g in govs]) for k in GOV_KEYS} if govs else {}
    totals = {"live_calls": sum(r["live_calls"] for r in per_seed),
              "by_condition": {c: {"live_calls": sum(r["stats"].get(c, {}).get("live_calls", 0) for r in per_seed),
                                   "input_tokens": sum(r["stats"].get(c, {}).get("input_tokens", 0) for r in per_seed),
                                   "output_tokens": sum(r["stats"].get(c, {}).get("output_tokens", 0)
                                                        for r in per_seed)} for c in conditions}}
    return {"schema": "sol-phase4b-aggregate-v1", "seeds": [r["seed"] for r in per_seed],
            "seeds_complete": [r["seed"] for r in complete],
            "seeds_partial": [{"seed": r["seed"], "completed_blocks": r["completed_blocks"], "stopped": r["stopped"]}
                              for r in per_seed if not r.get("complete")],
            "conditions": conditions, "summary": summary, "sol_governance": gov, "totals": totals}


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
    if d["mean"] is None:
        return "n/a"
    return f"{d['mean']:.{nd}f} ± {_f(d['sd'], nd)}" if d["sd"] is not None else f"{d['mean']:.{nd}f} (n=1)"


LEARNING_ROLES: Final = ("distiller", "global", "router", "referee")
_AFTER_RE = re.compile(r"after_block_(\d+)$")


def _checkpoint_audit(out_dir: str, seed: int) -> dict[str, Any] | None:
    """Facts the metrics alone hide, read from a seed's checkpoint (evaluation memory reuse, call failures)."""
    path = os.path.join(out_dir, f"seed_{seed}", "checkpoint.jsonl") if out_dir else ""
    if not path or not os.path.isfile(path):
        return None
    with open(path, encoding="utf-8") as fh:
        rows = [json.loads(line) for line in fh if line.strip()]
    ev = [r for r in rows if r.get("kind") == "eval"]
    by: dict[tuple[str, str, str], dict[str, Any]] = {}
    train_mem: dict[tuple[str, str], set[str]] = {}
    for r in ev:
        by[(r["condition"], r["task_id"], r["phase"])] = r
        if r["phase"] in ("train", "retry", "sol-trial"):
            train_mem.setdefault((r["condition"], r["task_id"]), set()).add(r["memory_sha256"])
    out: dict[str, Any] = {"retention": {}, "pre_block_as_seed": {}, "eval_replays_training": {}, "calls": {}}
    for c in sorted({r["condition"] for r in ev}):
        mine = [r for r in ev if r["condition"] == c]
        same = tot = 0
        for r in mine:
            m = _AFTER_RE.match(r["phase"])
            if m and int(m.group(1)) > r["block"]:
                own = by.get((c, r["task_id"], f"after_block_{r['block']}"))
                if own is not None:
                    tot += 1
                    same += own["memory_sha256"] == r["memory_sha256"]
        out["retention"][c] = {"same_memory": same, "total": tot}
        same = tot = 0
        for r in mine:
            if r["phase"].startswith("pre_block_"):
                sd = by.get((c, r["task_id"], "seed"))
                if sd is not None:
                    tot += 1
                    same += sd["memory_sha256"] == r["memory_sha256"]
        out["pre_block_as_seed"][c] = {"same_memory": same, "total": tot}
        same = tot = 0
        for r in mine:
            if r["phase"] == f"after_block_{r['block']}" and (c, r["task_id"]) in train_mem:
                tot += 1
                same += r["memory_sha256"] in train_mem[(c, r["task_id"])]
        out["eval_replays_training"][c] = {"same_memory": same, "total": tot}
    for r in rows:
        if r.get("kind") != "call":
            continue
        d = out["calls"].setdefault(r["condition"], {}).setdefault(r.get("role", "?"),
                                                                     {"total": 0, "failed": 0, "tool_use": 0})
        d["total"] += 1
        if "error" in r:
            d["failed"] += 1
            d["tool_use"] += "'stop_reason': 'tool_use'" in str(r["error"])
    return out


def _partial_text(partial: Sequence[Mapping[str, Any]]) -> str:
    return "; ".join(f"seed {p['seed']}: {p['completed_blocks']} block(s) complete, stopped by {p['stopped']}"
                     for p in partial) or "none"


_LEAK_NUM_RE = re.compile(r"repeats the diagnostic test number (\S+)$")


def _leak_rows(r: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Each live Mars refusal of a seed's Sol steps, with whether it fired only on a zero-padded single digit."""
    out: list[dict[str, Any]] = []
    for st in r.get("sol_steps") or []:
        for cand in st.get("candidates", []):
            for lv in cand.get("leakage", []) or []:
                if not lv.get("leaked"):
                    continue
                nums = [_LEAK_NUM_RE.search(x) for x in lv["reasons"]]
                padded = bool(nums) and all(m is not None and sum(ch.isdigit() for ch in m.group(1)) == 1 and
                                            re.search(r"(?<![\d.])0+" + re.escape(m.group(1)) + r"(?!\.?\d)", lv["rule"])
                                            for m in nums)
                out.append({"task_id": st["task_id"], "rule": lv["rule"], "reasons": lv["reasons"],
                            "padded_single_digit_only": padded})
    return out


def render_evidence(agg: Mapping[str, Any], per_seed: Sequence[Mapping[str, Any]], *, command: str = "",
                    out_dir: str = "") -> str:
    """The Phase 4B evidence document, generated only from the results dicts (no hand-typed numbers)."""
    first = per_seed[0] if per_seed else {}
    commits = sorted({r["git_commit"] for r in per_seed})
    live = all(r["live"] for r in per_seed) if per_seed else False
    starts = sorted(r["finished"]["utc"] for r in per_seed)
    L: list[str] = [
        f"# Sol Phase 4B — held-out continual-evolution evidence ({'LIVE' if live else 'MOCK, NON-LIVE'})", "",
        "Generated by `benchmarks/continual_evolution_v2.py` from the per-seed `results.json` files; every number "
        "below is computed from them, nothing is retyped. Primary metrics are on **held-out** cases only.", "",
        "## 1. Provenance", "", "| Item | Value |", "| :--- | :--- |",
        f"| Code commit(s) of the run | {', '.join(f'`{c}`' for c in commits)} |",
        f"| Base (locked Phase 4) | `0735e54` |",
        f"| Command | `{command or 'n/a'}` |",
        f"| Output directory | `{out_dir or 'n/a'}` |",
        f"| Worker | `claude -p --model {first.get('model')} --effort {first.get('effort')}`, tools `\"\"`, empty temp "
        "cwd, `--no-session-persistence`, never `--bare` |",
        f"| Blind router classifier | `--model {first.get('router_model')} --effort {first.get('router_effort')}` |",
        f"| Chorus Voice B (hardened Referee) | `--model {first.get('referee_model')} --effort "
        f"{first.get('referee_effort')}`, risks {list(HARDENED_RISKS)} |",
        f"| Seeds requested / complete | {agg['seeds']} / {agg['seeds_complete']} |",
        f"| Seeds partial (excluded from mean ± SD) | {_partial_text(agg['seeds_partial'])} |",
        f"| Live calls (all seeds) | {agg['totals']['live_calls']} (ceiling {first.get('max_calls')} per seed) |",
        f"| Seed results finished (UTC) | {', '.join(starts)} |",
        "| Live-run argv / dirty-tree flag | not recorded in results.json (live mode refuses a dirty tree unless "
        "`--allow-dirty`; the per-seed `git_commit` is recorded) |", "",
        "## 2. Design (what is and is not shown to whom)", "",
        "- 4 blocks × 4 tasks per seed: `settlement_v1` (floor, reject duplicates, ascending, fee before tax), "
        "`settlement_v2` (half-even, merge last-write, newest first, tax on gross; same function names and prose), "
        "`wire_frame`, `window_scheduler`. Task ids are opaque hashes; no prompt names a block, family or workflow.",
        "- Each task has a diagnostic suite (6 cases: first attempts, distiller/Referee feedback, sentinels, Mana) and "
        "a disjoint held-out suite (8–10 cases: other name pools, larger magnitudes, empty and boundary inputs, "
        "permutations). Both suites are probe-complete (dropping any single convention fails ≥ 1 case in each).",
        "- Held-out cases run only in read-only evaluation phases; only pass counts are recorded.",
        "- Sol routes blind (`sol.router.BlindContractRouter`); the Mars leakage check runs before any Referee call.",
        "- Sol mounts only gated rules (`mount_scars=False`): Kintsugi scars stay on the cartridge as an audit trail "
        "but are not shown to the worker, so a refused (possibly misrouted) candidate cannot reach memory ungated, and "
        "Sol no longer has the extra memory channel the Phase 4 Referee flagged.",
        "- Same caveat as Phase 4: a prompt-hash cache shares byte-identical answers across conditions within a seed, "
        "charged to the condition that asked first, so calls/tokens are not a like-for-like cost comparison.",
        "- The worker prompt depends only on the task and the mounted memory, so an evaluation whose memory is "
        "byte-identical to an earlier attempt of the same task replays that attempt's cached reply: evaluation is not "
        "an independent draw, and how often it replays differs by condition (Sol and the global strategy usually "
        "re-mount the memory their passing attempt used; the similarity bank re-retrieves its top-k). §5 counts this "
        "from the checkpoints.",
        "- Sol keeps a routing memo keyed by task id: evaluating a task it trained re-uses that training route and does "
        "not call the router again; only unseen tasks are routed (read-only) at evaluation time.", "",
        f"## 3. Summary over {len(agg['seeds_complete'])} complete seed(s) {agg['seeds_complete']} "
        "(mean ± sample SD; held-out unless named)", "",
        "| condition | P | I | F | S | A_heldout | A_diagnostic | overfit_gap | A_heldout (case-level) | live calls |",
        "|:--|--:|--:|--:|--:|--:|--:|--:|--:|--:|"]
    for c in agg["conditions"]:
        s = agg["summary"][c]
        L.append(f"| `{c}` | {_ms(s['P'])} | {_ms(s['I'])} | {_ms(s['F'])} | {_ms(s['S'])} | {_ms(s['A_heldout'])} | "
                 f"{_ms(s['A_diagnostic'])} | {_ms(s['overfit_gap'])} | {_ms(s['A_heldout_case'])} | "
                 f"{_ms(s['live_calls'], 1)} |")
    g = agg.get("sol_governance") or {}
    if g:
        L += ["", "### Sol governance (mean ± SD over complete seeds)", "", "| quantity | value |", "|:--|--:|"]
        L += [f"| {k} | {_ms(g[k], 3 if k == 'routing_accuracy' else 2)} |" for k in GOV_KEYS]
    L += ["", "## 4. Per-seed raw tables", ""]
    for r in per_seed:
        L += [f"### Seed {r['seed']} — {'complete' if r['complete'] else 'PARTIAL'} (blocks {r['completed_blocks']}/"
              f"{r['blocks']}; live calls {r['live_calls']}/{r['max_calls']}; stopped: {r['stopped'] or 'no'}; "
              f"wall {r['wall_s']} s)", "",
              "| condition | P | P_online | I | F | S | A_heldout | A_diag | gap | promotions | HONEST_NULL | live calls "
              "| cache hits | errors | tokens in/out |", "|:--|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|"]
        for c, m in r["metrics"].items():
            fm, st = _flat_metrics(m), r["stats"][c]
            L.append(f"| `{c}` | {_f(fm['P'])} | {_f(fm['P_online'])} | {_f(fm['I'])} | {_f(fm['F'])} | {_f(fm['S'])} "
                     f"| {_f(fm['A_heldout'])} | {_f(fm['A_diagnostic'])} | {_f(fm['overfit_gap'])} | "
                     f"{st['promotions']} | {st['honest_null']} | {st['live_calls']} | {st['cache_hits']} | "
                     f"{st['errors']} | {st['input_tokens']}/{st['output_tokens']} |")
        L += ["", "R_heldout[i][j] (task pass rate on block j's held-out cases after training through block i):", ""]
        for c, R in r["R_heldout"].items():
            L.append(f"- `{c}`: " + "; ".join(f"R[{i}] = {{" + ", ".join(f"{j}: {_f(v)}" for j, v in row.items()) + "}"
                                               for i, row in R.items()))
        gv = r.get("governance") or {}
        if gv:
            rt = gv["routing_train"]
            L += ["", f"Sol: routing (training decisions) {rt['correct']}/{rt['n']} correct "
                  f"(accuracy {_f(rt['accuracy'])}), misroutes {rt['misroutes']}, fragmentation {rt['fragmentation']}, "
                  f"methods {rt['methods']}; all decisions incl. evaluation: n={gv['routing_all']['n']}, accuracy "
                  f"{_f(gv['routing_all']['accuracy'])}, misroutes {gv['routing_all']['misroutes']}. "
                  f"mars_leakage_refused {gv['mars_leakage_refused']}, chorus_dissent {gv['chorus_dissent']}, "
                  f"sentinel_regression_rollback {gv['sentinel_regression_rollback']}, candidate_failed_target "
                  f"{gv['candidate_failed_target']}, distill_refused {gv['distill_refused']}, HONEST_NULL "
                  f"{gv['HONEST_NULL']}, promotions {gv['promotions']}, first-attempt PASS {gv['first_pass']}. "
                  f"Mana peak tier {gv['mana_peak_tier']}, final tier {gv['mana_final_tier']} "
                  f"({gv['mana_final']['name']}), demoting events {gv['mana_final']['demotions']}, tier-drop rows "
                  f"{gv['mana_demotion_rows']}. Ledger head seq {gv['ledger_head_seq']}.", ""]
            traj = [f"{m['task_id']}:{m['tier']}" for m in r["mana_trajectory"] if "tier" in m]
            L.append("Mana tier trajectory: " + ", ".join(traj))
            L += ["", "| cartridge | owner family (eval-only) | tasks | rules |", "|:--|:--|--:|:--|"]
            for ct in gv["cartridges"]:
                rules = "<br>".join(x[len('rule: '):].replace("|", "\\|")[:160] for x in ct["rules"]) or "(none)"
                L.append(f"| `{ct['cartridge_id']}` | {ct['owner_family']} | {len(ct['tasks'])} | {rules} |")
            mis = [x for x in r["routing"] if x["misroute"]]
            if mis:
                L += ["", "Misroutes: " + "; ".join(f"{x['task_id']} ({x['true_family']}) -> {x['predicted_cartridge']}"
                                                    f" owned by {x['predicted_owner']} [{x['phase']}, {x['method']}]"
                                                    for x in mis)]
            for lk in gv["leakage_refusals"]:
                L.append(f"- Mars leakage refusal (seq {lk['seq']}, {lk['task_id']}): {str(lk['summary'])[:240]}")
            for lr in _leak_rows(r):
                L.append(f"  - refused rule ({lr['task_id']}): {lr['rule'][:240]} — reasons {list(lr['reasons'])}")
            for d in gv["chorus_dissents"]:
                txt = str(d["dissent"])
                more = "" if len(txt) <= 240 else (f" … (truncated; full text in seed_{r['seed']}/results.json "
                                                     "governance.chorus_dissents)")
                L.append(f"- Chorus dissent (seq {d['seq']}, {d['task_id']}): {txt[:240]}{more}")
        L.append("")
    L += ["## 5. Honest limitations (stated, partly data-driven)", ""]
    n_done = len(agg["seeds_complete"])
    lim = [
        f"{n_done} complete seed(s) of 16 tasks each are small samples: one task moves a block's pass rate by 0.25 and "
        f"`A_heldout` by 0.0625; mean ± SD over {n_done} seed(s) is descriptive, not a significance test.",
        "The structural cue lexicon (`sol.router.CUE_LEXICON`) and the cue sentences were written by the same author; "
        "phrasing 1 of every cue is deliberately outside the lexicon, but the structural prior is still hand-made.",
        "Routing accuracy uses evaluation-only ground truth: a cartridge's owner is the family of the task that "
        "created it; isolating a task of a family that already has a cartridge counts as an error (fragmentation), "
        "not as a misroute.",
        "Diagnostic expected outputs reach the distiller and Referee prompts and Sol's ledger by design; held-out "
        "cases do not. A worker's solution runs with this user's permissions during held-out evaluation (not an OS "
        "sandbox).",
        "Calls and tokens are confounded by the shared prompt-hash cache (see §2).",
    ]
    done = [r for r in per_seed if r["complete"]]
    audits = {r["seed"]: _checkpoint_audit(out_dir, r["seed"]) for r in per_seed}
    done_audits = [audits[r["seed"]] for r in done if audits.get(r["seed"])]

    def _sum(kind: str, c: str) -> tuple[int, int]:
        return (sum(a[kind].get(c, {}).get("same_memory", 0) for a in done_audits),
                sum(a[kind].get(c, {}).get("total", 0) for a in done_audits))

    for c in agg["conditions"]:
        s = agg["summary"][c]
        if s["I"]["mean"] is not None and s["I"]["sd"] in (None, 0.0) and s["I"]["mean"] == 0.0:
            same, tot = _sum("pre_block_as_seed", c)
            if done_audits and tot and same == tot:
                lim.append(f"`I` for `{c}` is 0 by construction in the complete seeds: all {tot} pre-block evaluations "
                           "mounted the same memory as the seed evaluation of that task, so the cache replayed the seed "
                           "reply; it is not evidence about interference.")
            else:
                floor = bool(done) and all(_f(v) == "0.000" for r in done for row in r["R_heldout"][c].values()
                                           for v in row.values())
                lim.append(f"`I` for `{c}` is 0 in every complete seed" + (
                    " with every R_heldout entry 0 (a floor effect)." if floor else
                    "; pre-block and seed pass rates are equal for every block, which is not by itself evidence of "
                    "no interference."))
    if done_audits:
        for c in agg["conditions"]:
            same, tot = _sum("retention", c)
            if tot and same == tot:
                lim.append(f"F and S for `{c}` are structural in the complete seeds: all {tot} re-evaluations of an "
                           "earlier block's task after a later block mounted byte-identical memory, so the cache "
                           "replayed the same reply; F = 0 and S = 1 here mean 'later training never changed that "
                           "memory' (no overwrite), not retention measured under re-sampling.")
            elif tot:
                lim.append(f"`{c}`: {tot - same} of {tot} re-evaluations of an earlier block's task after a later block "
                           "mounted changed memory and drew a fresh reply (the rest replay the cached reply), so its F "
                           "and S mix the effect of the memory change with sampling variation.")
        rp = {c: _sum("eval_replays_training", c) for c in agg["conditions"]}
        lim.append("Own-block evaluations that mounted memory byte-identical to a training attempt of the same task "
                   "(a cache replay of that attempt) in the complete seeds: " +
                   ", ".join(f"`{c}` {a}/{b}" for c, (a, b) in rp.items()) +
                   "; A_heldout therefore re-scores a reply chosen on diagnostics at different rates per condition.")
    for c in agg["conditions"]:
        fails: dict[tuple[int, str], dict[str, int]] = {}
        for r in per_seed:
            a = audits.get(r["seed"])
            if not a:
                continue
            for role, d in a["calls"].get(c, {}).items():
                if role in LEARNING_ROLES and d["failed"]:
                    fails[(r["seed"], role)] = d
        if fails:
            partial_seeds = {r["seed"] for r in per_seed if not r["complete"]}
            desc = "; ".join(f"seed {k}{' (partial)' if k in partial_seeds else ''} `{role}` {d['failed']}/{d['total']}"
                             f" failed ({d['tool_use']} with stop_reason tool_use)"
                             for (k, role), d in sorted(fails.items()))
            lim.append(f"`{c}` lost learning-role calls to CLI failures that were not retried ({desc}). These are "
                       "infrastructure failures of the structured-output call, not learning outcomes, so its P and "
                       f"A_heldout are lower bounds for the strategy; no ranking of `{SOL}` over `{c}` is claimed.")
    if agg["seeds_partial"]:
        lim.append(f"Partial seeds ({_partial_text(agg['seeds_partial'])}) are excluded from every mean ± SD; the "
                   "3-seed design was not completed within the per-seed live-call ceiling.")
        sol_calls = {r["seed"]: r["stats"].get(SOL, {}).get("live_calls") for r in per_seed}
        lim.append(f"Seed completion depends on call usage: all conditions share one per-seed ceiling and run in the "
                   f"order {list(agg['conditions'])} within each block, so the excluded seed is the one whose run "
                   f"used the most calls (`{SOL}` live calls per seed: {sol_calls}). Excluding it is a selection that "
                   "can bias the means in either direction.")
        part = [r for r in per_seed if not r["complete"] and r.get("governance")]
        for r in part:
            gv = r["governance"]
            ev = {k: gv[k] for k in ("chorus_dissent", "sentinel_regression_rollback", "mars_leakage_refused")}
            lim.append(f"Partial seed {r['seed']} (excluded) recorded Sol governance events {ev} and "
                       f"{gv['mana_final']['demotions']} Mana demoting event(s); they are reported in §4 only.")
    sol_means = {c: agg["summary"][c]["A_heldout"] for c in agg["conditions"]}
    if SOL in sol_means and sol_means[SOL]["mean"] is not None:
        rivals = [c for c in agg["conditions"] if c != SOL and sol_means[c]["mean"] is not None]
        if rivals:
            best = max(rivals, key=lambda c: sol_means[c]["mean"])
            d = sol_means[SOL]["mean"] - sol_means[best]["mean"]
            sds = [x for x in (sol_means[SOL]["sd"], sol_means[best]["sd"]) if x is not None]
            if sds and abs(d) <= max(sds):
                lim.append(f"`A_heldout` of `{SOL}` differs from the best other condition (`{best}`) by {d:+.3f}, "
                           f"which is within one SD (max SD {max(sds):.3f}); no ranking between them is claimed.")
    leaks = [lr for r in per_seed for lr in _leak_rows(r)]
    if leaks:
        fp = [lr for lr in leaks if lr["padded_single_digit_only"]]
        if fp:
            lim.append(f"{len(fp)} of {len(leaks)} live Mars leakage refusal(s) (all seeds) fired only on a zero-padded "
                       "single-digit number (e.g. `00`, normalised to 0, which is not in `GENERIC_NUMBERS`) inside an "
                       "otherwise general rule: detector false positives. The check fails closed, so they cannot admit "
                       "leakage, but each ended its task HONEST_NULL without its candidate being trialled.")
    tiers = [r["governance"]["mana_peak_tier"] for r in per_seed if r.get("governance")]
    if tiers and max(tiers) == 0:
        lim.append("Mana never left tier 0 (SANDBOX_ONLY) in any seed, which allows 1 candidate per failure: a Mars "
                   "refusal or Chorus dissent therefore ended its task HONEST_NULL with no retry, so the "
                   "feed-back-to-distiller path and tiers 1–2 were exercised only by unit tests, not live.")
    if g and (g["fragmentation"]["mean"] or 0) >= 1:
        lim.append(f"The blind router fragmented: on average {_ms(g['fragmentation'], 2)} of 16 training routes per "
                   f"seed isolated a task of an already-seen family in a new cartridge (misroutes {_ms(g['misroutes'], 2)}"
                   "). Sol's held-out accuracy therefore largely reflects small cartridges learned from few tasks' own "
                   "diagnostic feedback, not cross-task transfer inside one contract: the conservative policy traded "
                   "transfer (and routing accuracy) for zero misroutes.")
    for c in agg["conditions"]:
        per = {r["seed"]: r["stats"].get(c, {}).get("errors", 0) for r in per_seed}
        if sum(per.values()):
            lim.append(f"{sum(per.values())} live call(s) of `{c}` failed in total across all seeds incl. partial "
                       f"(per seed {per}; not retried; their tokens are not counted).")
    if g and g["chorus_dissent"]["mean"] == 0:
        lim.append("No live Chorus dissent occurred in the complete seeds (see the partial-seed note); dissent "
                   "handling in the complete seeds is covered by unit tests only.")
    if g and g["mars_leakage_refused"]["mean"] == 0:
        lim.append("No live Mars leakage refusal occurred in the complete seeds; the detector is proven by unit tests.")
    L += [f"{i}. {x}" for i, x in enumerate(lim, start=1)]
    L += ["", "## 6. Reproduce", "", "```text",
          "python -X utf8 -Werror::ResourceWarning -m unittest discover -s tests -t . -p \"test_*.py\" -v",
          "python -X utf8 benchmarks/continual_evolution_v2.py --mock --seeds 0,1,2 --out <scratch>",
          "python -X utf8 benchmarks/continual_evolution_v2.py --live --seeds 0,1,2 --out <dir> [--resume]",
          "python -X utf8 benchmarks/continual_evolution_v2.py --evidence-only --out <dir> --evidence-doc "
          "docs/sol/phase4b-evidence.md", "```", ""]
    return "\n".join(L)


# ============================================================================================ driver
def run_seeds(out_dir: str, seeds: Sequence[int], *, live: bool, log: Callable[[str], None] | None = None,
              brain_factory: Callable[[Sequence[Task]], MockBrain] | None = None, **kw: Any) -> dict[str, Any]:
    """Run every seed in order; a rate limit / lapsed login stops the run and keeps the seeds already written."""
    per_seed: list[dict[str, Any]] = []
    stopped: str | None = None
    for k in seeds:
        brain = brain_factory(build_stream(k)) if brain_factory is not None and not live else None
        h = SeedHarness(out_dir, k, live=live, brain=brain, log=log, **kw)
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
    with open(os.path.join(out_dir, "results.json"), "w", encoding="utf-8", newline="\n") as fh:
        json.dump({"aggregate": agg, "per_seed_files": [os.path.join(out_dir, f"seed_{r['seed']}", "results.json")
                                                        for r in per_seed]}, fh, indent=2, sort_keys=True,
                  ensure_ascii=False, default=repr)
        fh.write("\n")
    return {"aggregate": agg, "per_seed": per_seed}


def load_results(out_dir: str) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    with open(os.path.join(out_dir, "results.json"), encoding="utf-8") as fh:
        top = json.load(fh)
    per_seed = []
    for path in top["per_seed_files"]:
        with open(path, encoding="utf-8") as fh:
            per_seed.append(json.load(fh))
    agg = aggregate_seeds(per_seed)
    agg["stopped"] = top["aggregate"].get("stopped")
    return agg, per_seed


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--live", action="store_true", help="real blind claude -p calls (subscription login)")
    mode.add_argument("--mock", action="store_true", help="deterministic NON-LIVE MockBrain (plumbing only)")
    mode.add_argument("--evidence-only", action="store_true", help="regenerate the evidence doc from results.json")
    ap.add_argument("--seeds", default="0,1,2")
    ap.add_argument("--out", default=DEFAULT_OUT)
    ap.add_argument("--resume", action="store_true")
    ap.add_argument("--max-calls-per-seed", type=int, default=DEFAULT_MAX_CALLS_PER_SEED)
    ap.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT_S)
    ap.add_argument("--model", default="sonnet")
    ap.add_argument("--effort", default="low")
    ap.add_argument("--referee-model", default="opus")
    ap.add_argument("--referee-effort", default="medium")
    ap.add_argument("--router-model", default="sonnet")
    ap.add_argument("--router-effort", default="low")
    ap.add_argument("--conditions", default=",".join(CONDITIONS))
    ap.add_argument("--blocks", type=int, default=4, choices=(1, 2, 3, 4))
    ap.add_argument("--evidence-doc", default=None, help="write the generated evidence markdown here")
    ap.add_argument("--allow-dirty", action="store_true")
    args = ap.parse_args(argv)
    out = os.path.abspath(args.out)
    command = "python -X utf8 benchmarks/continual_evolution_v2.py " + " ".join(argv if argv is not None
                                                                                else sys.argv[1:])
    if args.evidence_only:
        agg, per_seed = load_results(out)
    else:
        sha, dirty = _git_head()
        if args.live and dirty and not args.allow_dirty:
            print("refusing a live run from a dirty working tree (commit first, or pass --allow-dirty)",
                  file=sys.stderr)
            return 2
        seeds = [int(s) for s in args.seeds.split(",") if s.strip()]
        os.makedirs(out, exist_ok=True)
        res = run_seeds(out, seeds, live=args.live, max_calls=args.max_calls_per_seed, timeout_s=args.timeout,
                        model=args.model, effort=args.effort, referee_model=args.referee_model,
                        referee_effort=args.referee_effort, router_model=args.router_model,
                        router_effort=args.router_effort, resume=args.resume,
                        conditions=[c for c in args.conditions.split(",") if c], blocks=args.blocks, git_commit=sha)
        agg, per_seed = res["aggregate"], res["per_seed"]
    doc = render_evidence(agg, per_seed, command=command, out_dir=out)
    if args.evidence_doc:
        with open(args.evidence_doc, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(doc)
    print(doc)
    return 0 if not agg.get("stopped") and not agg["seeds_partial"] else 3


if __name__ == "__main__":
    raise SystemExit(main())
