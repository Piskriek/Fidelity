"""Sol Phase 6: fractal Meta-Cartridge scaling proof, live calibrated-Chorus check and read-only merge pre-flight.

why= prove the hierarchy fits where the flat index cannot.

**Part A — deterministic 60-cartridge scaling proof (offline, no model call).** A fixture of 60 distinct Skill
Cartridges across 6 domains (SQL conventions, stateful APIs, wire protocols, interval schedulers, ledger
reconcilers, parser grammars; 10 skills each, two gated rules each) is created through the real Pluto / Neptune path
in a fresh workspace, under opaque keys (``kNN/main``) assigned by a seeded shuffle. Some skills carry a Kintsugi scar
with diagnostic-looking text, so Cold Archive Separation is exercised. Six depth-1 Meta-Cartridges (opaque names
``mNN``) are built under the Present-State Lock. 120 routing probes (two paraphrases per skill; one paraphrase per
domain carries a deliberate cross-domain word) are routed blind by:

* **Flat routing**: the consolidating ``BlindContractRouter`` decision over all 60 signatures, with the full flat
  signature index mounted (priced with ``sol.meta_cartridge.plan_mount``, no pruning);
* **Hierarchical routing**: ``sol.router.HierarchicalMetaRouter`` (Stage 1 over the 6 compact meta summaries, the
  selected branch priced against the Ma >= 30% guard with auto-prune, Stage 2 within the branch).

Both use one verified ``RoutingSnapshot`` (every meta lock-verified, every skill ``verify_live``-verified, bound to
both index files' bytes). Budget: a 4,096-token routing window with 256 reserved output tokens; token counts are
``earth.expand.estimate_tokens`` (ceil(UTF-8 bytes / 3), a conservative estimate, not a tokenizer). The cue lexicon
(``SCALING_LEXICON``) is hand-written from the fixture's own key phrases: a structural prior, so routing accuracy here
measures the hierarchy's plumbing and budget, not language understanding.

**Part B — one live seed of ``sol_phase6_calibrated``** on the Phase 5 external SQL + API stream
(``benchmarks.external_continual_stream``, fresh uncached draws, zero oracle tags): consolidating router + Mars +
Opus Voice B + blind advisory ``qwen3.5:9b`` Voice C + Friction Velocity Brake + reachable Mana. A single-seed
calibration check, never a significance claim.

**Part C — read-only merge pre-flight.** ``git merge-tree --write-tree origin/main HEAD`` (writes tree objects to the
object store only; no ref, index or working-tree change, which is re-checked before/after), the stacked commit count
and the changed-file count.

``--evidence-only`` regenerates ``docs/sol/phase6-evidence.md`` from ``<out>/results.json`` (Part B re-derived from the
raw per-seed results file; ``results.json`` itself is never rewritten). ``--reuse-part-b DIR`` carries an earlier
run's Part B (and its provenance) into a new run of the deterministic Parts A and C. No number is typed by hand.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import random
import re
import statistics
import subprocess
import sys
import time
from collections.abc import Callable, Mapping, Sequence
from typing import Any, Final

if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from benchmarks.continual_evolution import _git_head, utc_stamps  # noqa: E402
from earth.expand import MIN_FREE_HEADROOM_RATIO, estimate_tokens  # noqa: E402
from pluto.archive import archive_and_replace  # noqa: E402
from schemas.primitives import read_regular_bytes, sha256_hex  # noqa: E402
from schemas.saturn_cartridge import evolve_core, parse_cartridge_bytes, serialize_cartridge  # noqa: E402
from schemas.saturn_cartridge import validate_cartridge  # noqa: E402
from sol import evolve as _evolve  # noqa: E402
from sol.evolve import SkillKey, SkillWorkspace, ensure_skill  # noqa: E402
from sol.meta_cartridge import (  # noqa: E402
    DEFAULT_ROUTING_OUTPUT_TOKENS, DEFAULT_ROUTING_WINDOW_TOKENS, ChildRef, MetaCartridgeError, MetaKey,
    build_meta_cartridge, meta_index_text, plan_mount, read_cold_archive, skill_branch_text, verify_meta_hierarchy,
)
from sol.planet import mount_verified  # noqa: E402
from sol.router import HierarchicalMetaRouter, signature_line  # noqa: E402

__all__ = [
    "DOMAINS", "SCALING_LEXICON", "build_fixture", "probes", "run_part_a", "run_part_b", "run_part_c",
    "merge_tree_preflight", "render_evidence", "main",
]

DEFAULT_OUT: Final = r"E:\ClaudeTemp\sol-phase6-bench"
DEFAULT_DOC: Final = os.path.join("docs", "sol", "phase6-evidence.md")
FIXTURE_SEED: Final = 6
SCHEMA: Final = "sol-phase6-fractal-v1"

# ============================================================================================ the fixture
# domain -> (op category, domain-word regex, phrase A, phrase B (one deliberate cross-domain word), shared rule,
#            [(op, (key phrase 1, key phrase 2, key phrase 3), convention rule)])
DOMAINS: Final[Mapping[str, tuple[str, str, str, str, str, tuple[tuple[str, tuple[str, str, str], str], ...]]]] = {
    "sql": ("sqlop", r"\bsql\b|\bsqlite\b|\bselect\b|\bquer(?:y|ies)\b|\btables?\b|\bledger\b",
            "Write one read-only SQLite SELECT query over the reporting tables",
            "Produce a SQL query against the ledger tables",
            "Return exactly the columns the task names, in that order, and make the row order fully deterministic.", (
                ("window_rank", ("window function", "top three rows per group", "rank within each partition"),
                 "Rank with ROW_NUMBER over the partition ordered by the measure descending, breaking ties by the "
                 "ascending primary key."),
                ("zero_fill", ("zero-filled groups", "groups without rows reported as zero",
                               "left join from the dimension table"),
                 "Start from the dimension table and LEFT JOIN the facts so every group appears, reporting 0 for "
                 "groups without qualifying rows."),
                ("fiscal_quarter", ("fiscal quarter", "financial-year quarter", "quarter starting in April"),
                 "Number fiscal quarters from April 1: April to June is quarter 1 and January to March is quarter 4 of "
                 "the previous fiscal year."),
                ("pivot", ("pivot", "one column per status", "crosstab"),
                 "Pivot with conditional SUM(CASE ...) aggregates, one output column per listed status, in the order "
                 "the statuses are listed."),
                ("dedupe", ("deduplicate", "drop duplicate rows", "keep one row per natural key"),
                 "Keep one row per natural key, choosing the row with the latest update timestamp and then the "
                 "highest id."),
                ("running_total", ("running total", "cumulative sum", "prefix sum by date"),
                 "Compute running totals with SUM() OVER (ORDER BY date, id ROWS UNBOUNDED PRECEDING) so equal dates "
                 "never merge."),
                ("date_bucket", ("monthly buckets", "group by calendar month", "bucket per month"),
                 "Bucket dates by month with strftime('%Y-%m', date) and report every month in the range, including "
                 "empty months."),
                ("null_coalesce", ("missing values", "null amounts", "coalesce"),
                 "Treat NULL amounts as 0 with COALESCE before aggregating, but count rows with NULL amounts "
                 "separately."),
                ("having_filter", ("having clause", "groups above a threshold", "minimum group size"),
                 "Filter whole groups with HAVING on the aggregate, never with WHERE on individual rows, and use an "
                 "inclusive bound."),
                ("anti_join", ("anti-join", "not exists", "rows without any match"),
                 "Find unmatched rows with NOT EXISTS on the correlated key rather than NOT IN, so NULL keys never "
                 "hide a row."),
            )),
    "api": ("apiop", r"\bapi\b|\bendpoints?\b|\bhttp\b|\brest\b|\brequests?\b|\btokens?\b",
            "Call the REST API endpoints in a plan",
            "Drive the HTTP API session, sending one request per step with a fresh token",
            "Never call an endpoint the task does not list, and carry the session state forward between calls.", (
                ("pagination", ("paginate until the cursor is null", "follow next_cursor", "fetch every page"),
                 "Keep requesting pages with the returned cursor until a page arrives whose next cursor is null; "
                 "never stop on a short page."),
                ("token_refresh", ("refresh the access token", "renew credentials before expiry", "token rotation"),
                 "Refresh the access token before its use allowance runs out and use only the newest token "
                 "afterwards."),
                ("idempotent_retry", ("idempotency key", "retry safely after a 503", "replay-safe retries"),
                 "Every retry of a write reuses the original idempotency key; a new key is minted only for a new "
                 "logical record."),
                ("batch_rollback", ("atomic batch", "roll back the batch", "all-or-nothing import"),
                 "If any batch member fails permanently, roll the whole batch back instead of committing the "
                 "successful members."),
                ("rate_limit", ("rate limit", "honour retry-after", "back off on 429"),
                 "When throttled, wait the advertised retry-after interval before retrying, with at most three "
                 "attempts per call."),
                ("etag_cache", ("etag", "conditional get", "if-none-match"),
                 "Send the stored entity tag on revalidation and reuse the cached body on a 304 instead of "
                 "re-downloading."),
                ("webhook_verify", ("webhook signature", "verify the hmac", "signed callback"),
                 "Verify the callback MAC over the raw body bytes with a constant-time comparison before parsing "
                 "the JSON."),
                ("partial_update", ("patch semantics", "partial update", "merge patch"),
                 "Send only changed fields; an explicit null deletes a field and an absent field is left unchanged."),
                ("long_poll", ("poll the job status", "wait for the async job", "long-running operation"),
                 "Check the job status with growing intervals until it reports done or failed, never past the job "
                 "deadline."),
                ("sort_filter", ("server-side filter", "query parameters for sorting", "sort order parameter"),
                 "Push filtering and sorting to the server with the documented parameters and never re-sort the "
                 "returned page locally."),
            )),
    "wire": ("wireop", r"\bwire\b|\bbytes?\b|\bframes?\b|\bpackets?\b|\bprotocol\b|\bpayloads?\b",
             "Encode and decode frames of the binary wire protocol",
             "Parse each packet of the wire protocol",
             "Validate every header field before reading the payload and never trust a declared size blindly.", (
                 ("crc_check", ("crc", "checksum trailer", "verify the frame check sequence"),
                  "Compute CRC-16/CCITT over header and payload, excluding delimiters, and reject a frame whose "
                  "trailer differs."),
                 ("byte_stuffing", ("byte stuffing", "escape delimiter bytes", "escape sequence for flag bytes"),
                  "Escape a delimiter or escape octet inside the payload by prefixing 0x7D and XOR-ing it with "
                  "0x20."),
                 ("length_prefix", ("length prefix", "length-prefixed", "size header"),
                  "Read the big-endian length field first and reject a frame whose declared length exceeds the "
                  "remaining buffer."),
                 ("endianness", ("big-endian integers", "network byte order", "byte order"),
                  "Encode every multi-octet integer field most significant octet first, including sequence and "
                  "length fields."),
                 ("sequence_wrap", ("sequence number wraparound", "modular sequence comparison",
                                    "sequence counter rollover"),
                  "Compare 16-bit sequence numbers modulo 65536 so a wrapped counter is newer, not older."),
                 ("fragmentation", ("fragment reassembly", "reassemble fragments", "split oversized messages"),
                  "Reassemble pieces by message id and offset, and drop the whole message if any piece is missing at "
                  "timeout."),
                 ("varint", ("varint", "variable-length integer", "leb128"),
                  "Decode seven value bits per octet, least significant group first, and reject encodings longer "
                  "than ten octets."),
                 ("version_negotiation", ("version negotiation", "handshake version",
                                          "downgrade to the highest common version"),
                  "Agree on the highest version both peers list and refuse the session when the two sets do not "
                  "intersect."),
                 ("keepalive", ("keepalive", "heartbeat frames", "idle timeout"),
                  "Send a liveness probe after the idle interval and close the link after three missed probes in a "
                  "row."),
                 ("padding", ("pad to block size", "alignment padding", "trailing padding bytes"),
                  "Fill the payload with zero octets up to the 8-octet boundary and record the fill count in the "
                  "header."),
             )),
    "sched": ("schedop", r"\bschedul\w*|\bintervals?\b|\bslots?\b|\bbookings?\b|\bcalendar\b|\bresources?\b",
              "Schedule bookings on shared resources",
              "Allocate booking slots on the shared resources for every query",
              "Evaluate bookings in arrival order and report every rejection with the rule that caused it.", (
                  ("overlap_merge", ("merge overlapping intervals", "join touching ranges",
                                     "union of overlapping ranges"),
                   "Sort by start and merge any pair that overlaps or touches, treating ends as exclusive."),
                  ("half_open", ("half-open intervals", "exclusive end time", "end is exclusive"),
                   "Treat every booking as [start, end): one ending at a given minute does not conflict with one "
                   "starting at that minute."),
                  ("capacity", ("capacity limit", "at most k concurrent bookings", "concurrency cap"),
                   "Accept a booking only if the number of simultaneous bookings never exceeds the resource limit "
                   "at any instant."),
                  ("buffer_time", ("buffer time", "gap between bookings", "turnaround minutes"),
                   "Require the configured cleanup gap after each booking before the next one may start on the same "
                   "resource."),
                  ("recurrence", ("recurring series", "weekly recurrence", "repeat every week"),
                   "Expand a series up to its end date and skip any occurrence that falls on a listed exception "
                   "date."),
                  ("timezone", ("time zone", "daylight saving", "local wall-clock time"),
                   "Store instants in UTC and convert to the resource's zone only for display; never compare local "
                   "times."),
                  ("priority_preempt", ("preemption", "higher priority wins", "bump lower-priority bookings"),
                   "A booking may displace only bookings of strictly lower rank, and the displaced ones are "
                   "re-queued."),
                  ("waitlist", ("waitlist", "queue overflow requests", "first-come waiting list"),
                   "Queue rejected bookings in arrival order and offer a freed opening to the earliest queued one "
                   "that fits."),
                  ("blackout", ("blackout windows", "maintenance closures", "blocked periods"),
                   "Reject any booking that intersects a closure, even partially, before any limit check."),
                  ("earliest_fit", ("earliest available slot", "first fit", "soonest free gap"),
                   "Search forward from the requested start and return the earliest opening long enough for the "
                   "duration plus cleanup gap."),
              )),
    "recon": ("reconop", r"\breconcil\w*|\bstatements?\b|\bsettlements?\b|\bpayouts?\b|\bledger\b|"
                         r"\bmatch(?:es|ing)?\b",
              "Reconcile the bank statement against the internal ledger",
              "Match settlement payouts against the ledger for reconciliation",
              "Leave an item unmatched rather than force a pairing, and never pair one entry twice.", (
                  ("amount_tolerance", ("amount tolerance", "within one cent", "rounding tolerance"),
                   "Pair two entries only when their amounts differ by at most the configured allowance and their "
                   "currencies agree."),
                  ("date_window", ("date window", "posted within three days", "settlement lag"),
                   "Allow the bank posting date to trail the ledger date by up to the configured lag, never to "
                   "precede it."),
                  ("many_to_one", ("many-to-one matches", "split payments", "several entries sum to one"),
                   "Pair a set of ledger entries with one bank line when their amounts add up exactly to the line "
                   "amount."),
                  ("fx_conversion", ("currency conversion", "exchange rate", "fx rate"),
                   "Convert foreign amounts at the rate effective on the value date, not the posting date, before "
                   "comparing."),
                  ("fee_netting", ("net of fees", "processor fees", "gross versus net payout"),
                   "Compare deposits after charges: the gross amount minus charges must equal the deposited amount."),
                  ("duplicate_detect", ("duplicate statement lines", "double-posted entries", "repeated references"),
                   "Flag lines that share reference, amount and date as copies and pair only the first of them."),
                  ("reversal", ("reversals", "chargebacks", "refund offsets"),
                   "Pair a reversing entry with its original by reference and exclude both from the open balance."),
                  ("aging", ("aging buckets", "days outstanding", "unmatched aging"),
                   "Group open items by whole days since the ledger date into 0-30, 31-60 and over-60-day bands."),
                  ("reference_normalize", ("normalize references", "strip whitespace from reference ids",
                                           "case-insensitive reference comparison"),
                   "Clean references by trimming, removing inner spaces and upper-casing before any comparison."),
                  ("partial_settle", ("partial settlement", "remaining open balance", "settled in installments"),
                   "Keep an entry open with its remaining balance until later installments close it completely."),
              )),
    "parser": ("parseop", r"\bpars\w*|\bgrammar\b|\blexer\b|\btokens?\b|\bsyntax\b|\bast\b",
               "Parse the source text with the expression grammar",
               "Build the syntax tree with the parser from the token stream of each request",
               "Report positions for every error and never accept input the grammar does not describe.", (
                   ("precedence", ("operator precedence", "binding power", "precedence climbing"),
                    "Bind multiplication tighter than addition and comparison looser than both."),
                   ("associativity", ("right associativity", "exponent associates to the right",
                                      "associativity rules"),
                    "Group exponentiation from the right and every other binary operator from the left."),
                   ("error_recovery", ("error recovery", "panic mode", "resynchronize after a syntax error"),
                    "On an error skip input until the next statement terminator, record the error and continue."),
                   ("unicode_ident", ("unicode identifiers", "identifier characters", "xid_start"),
                    "Accept names that start with a letter-class character and continue with letters, digits or "
                    "connectors."),
                   ("string_escapes", ("string escapes", "escape sequences in literals", "backslash escapes"),
                    "Decode backslash sequences inside string literals and reject an unknown one instead of keeping "
                    "it verbatim."),
                   ("comments", ("nested comments", "block comments", "comment nesting"),
                    "Allow block remarks to nest and report an unterminated one at the position where it opened."),
                   ("numeric_literals", ("numeric literals", "hex and binary literals", "underscore digit separators"),
                    "Accept underscores only between digits and read 0x and 0b prefixes case-insensitively."),
                   ("indentation", ("significant indentation", "indent and dedent tokens", "offside rule"),
                    "Emit block-open and block-close markers from a stack of column widths and reject a return to an "
                    "unseen width."),
                   ("ast_spans", ("source spans", "line and column positions", "span tracking"),
                    "Attach a byte range to every tree node so errors can quote the exact source range."),
                   ("lookahead", ("lookahead", "ll(1) decision", "peek the next token"),
                    "Decide every production with at most one symbol of lookahead and report a conflict instead of "
                    "backtracking."),
               )),
}


def _phrase_rx(phrases: Sequence[str]) -> str:
    return "|".join(r"(?<![\w-])" + re.escape(p) + r"(?![\w-])" for p in phrases)


def _lexicon() -> dict[str, tuple[str, str]]:
    lex: dict[str, tuple[str, str]] = {}
    for dom, (cat, words, *_rest, ops) in DOMAINS.items():
        lex[f"domain:{dom}"] = ("domain", words)
        for op, keys, _ in ops:
            lex[f"{cat}:{op}"] = (cat, _phrase_rx(keys))
    return lex


SCALING_LEXICON: Final[Mapping[str, tuple[str, str]]] = _lexicon()


def _texts(dom: str, op_index: int) -> tuple[str, str, str]:
    """(creation text, probe A, probe B) for one skill."""
    _, _, a, b, _, ops = DOMAINS[dom]
    keys = ops[op_index][1]
    return f"{a}: {keys[0]}.", f"{a}, using {keys[1]}.", f"{b} with {keys[2]}."


def probes(n_domains: int = 6, n_skills: int = 10) -> list[dict[str, Any]]:
    """Two blind routing probes per skill (ground truth kept evaluation-side only)."""
    out = []
    for dom in list(DOMAINS)[:n_domains]:
        for i in range(n_skills):
            _, pa, pb = _texts(dom, i)
            op = DOMAINS[dom][5][i][0]
            out.append({"text": pa, "domain": dom, "op": op, "variant": "A"})
            out.append({"text": pb, "domain": dom, "op": op, "variant": "B_cross_domain_word"})
    return out


def _seed_rules(ws: SkillWorkspace, key: SkillKey, rules: Sequence[str], scar: str | None) -> None:
    """Fixture only: give a seeded skill its gated rules (and optionally one Kintsugi scar) through Pluto."""
    path = ws.path_for(key.cartridge_id)
    cart, sha = mount_verified(path, ws.ledger_path, lock_timeout=ws.lock_timeout)
    evolved = evolve_core(cart, [*cart["core_invariants"], *[f"rule: {r}" for r in rules]],
                          ws.isnad("fixture:phase6-scaling"))
    if scar is not None:
        evolved["commentary_log"].append({"long_count": evolved["ren"]["long_count"], "type": "kintsugi_regression",
                                          "note": scar})
    validate_cartridge(evolved)
    archive_and_replace(path, serialize_cartridge(evolved), ws.ledger_path, ws.long_count(),
                        {"stage": "fixture.phase6.rules", "cartridge_id": key.cartridge_id},
                        archive_dir=ws.vault_dir, transition_event="cartridge_evolved",
                        validate_new=parse_cartridge_bytes, lock_timeout=ws.lock_timeout, expected_prior_sha256=sha)
    _evolve._rebind_index(ws, key, evolved["core_checksum"])


def build_fixture(ws: SkillWorkspace, *, n_domains: int = 6, n_skills: int = 10, seed: int = FIXTURE_SEED,
                  log: Callable[[str], None] = lambda m: None) -> dict[str, Any]:
    """Create the skills and Meta-Cartridges. Returns the evaluation-only truth maps."""
    from sol.router import BlindContractRouter
    router = BlindContractRouter(ws, consolidation_mode=True, lexicon=SCALING_LEXICON)
    doms = list(DOMAINS)[:n_domains]
    if not 1 <= n_skills <= 10 or not 1 <= n_domains <= 6:
        raise ValueError("n_domains must be 1..6 and n_skills 1..10")
    rng = random.Random(f"phase6-fixture|{seed}")
    numbers = list(range(1, n_domains * n_skills + 1))
    rng.shuffle(numbers)
    meta_numbers = list(range(1, n_domains + 1))
    rng.shuffle(meta_numbers)
    truth_skill: dict[str, dict[str, str]] = {}
    truth_meta: dict[str, str] = {}
    scarred: list[str] = []
    k = 0
    for d, dom in enumerate(doms):
        cat, _, _, _, shared_rule, ops = DOMAINS[dom]
        children = []
        for i in range(n_skills):
            op, _, conv = ops[i]
            create, pa, pb = _texts(dom, i)
            cues = router.cues_of(create)
            beh = router._beh(cues)
            if beh != {f"{cat}:{op}"} or router._domains(cues) != {dom}:
                raise ValueError(f"fixture defect: creation text of {dom}/{op} yields cues {sorted(cues)}")
            for text in (pa, pb, conv, shared_rule):
                extra = router._beh(router.cues_of(text)) - {f"{cat}:{op}"}
                if extra:
                    raise ValueError(f"fixture defect: {dom}/{op} text {text!r} carries foreign cue(s) {extra}")
            for text in (pa, pb):
                if router._domains(router.cues_of(text)) != {dom}:
                    raise ValueError(f"fixture defect: probe {text!r} is not dominated by domain {dom}")
            key = SkillKey(f"k{numbers[k]:02d}", "main")
            k += 1
            ensure_skill(ws, key, signature_line(router._domains(cues), beh))
            scar = None
            if i % 4 == 1:                       # a raw failure narrative that must stay in the cold archive
                scar = (f"kintsugi: t{hashlib.sha256(op.encode()).hexdigest()[:6]} failed 2/3 hidden checks; "
                        "failing_cases: expected: 5760 got: 5761; candidate rule(s) [...] -> HONEST_NULL")
                scarred.append(key.cartridge_id)
            _seed_rules(ws, key, (conv, shared_rule), scar)
            truth_skill[key.cartridge_id] = {"domain": dom, "op": op}
            cart, _ = mount_verified(ws.path_for(key.cartridge_id), ws.ledger_path)
            children.append(ChildRef(key.cartridge_id, cart["core_checksum"]))
        mkey = MetaKey(f"m{meta_numbers[d]:02d}")
        build_meta_cartridge(ws, mkey, children)
        truth_meta[mkey.cartridge_id] = dom
        log(f"  built {mkey.cartridge_id} over {len(children)} skills")
    return {"skills": truth_skill, "metas": truth_meta, "scarred": scarred}


def _stats(values: Sequence[float]) -> dict[str, float | None]:
    if not values:
        return {"mean": None, "min": None, "max": None}
    return {"mean": round(statistics.fmean(values), 4), "min": round(min(values), 4), "max": round(max(values), 4)}


def _state_hash(ws: SkillWorkspace) -> str:
    from neptune.ledger import verify_chain
    from sol.meta_cartridge import META_INDEX_ID
    head = verify_chain(ws.ledger_path)
    mi = ws.path_for(META_INDEX_ID)
    mi_sha = sha256_hex(read_regular_bytes(mi, max_bytes=1 << 22)) if os.path.exists(mi) else ""
    cold = sorted(os.listdir(os.path.join(ws.root, "pluto", "cold"))) if os.path.isdir(
        os.path.join(ws.root, "pluto", "cold")) else []
    return hashlib.sha256(f"{head.seq}|{head.event_hash}|{mi_sha}|{cold}".encode()).hexdigest()


def _lock_probes(ws: SkillWorkspace, some_child: ChildRef) -> list[dict[str, Any]]:
    """Non-destructive Present-State Lock / Cold Archive refusals (each must raise before anything is written)."""
    before = _state_hash(ws)
    cases = [
        ("speculative child (never registered)", [ChildRef("skill.k99.main", "0" * 64)], None),
        ("stale checksum claim", [ChildRef(some_child.cartridge_id, "f" * 64)], None),
        ("empty meta-cluster", [], None),
        ("raw diagnostic dump in the summary", [some_child], "conventions; failing_cases: expected: 5760 got: 5761"),
    ]
    out = []
    for name, children, summary in cases:
        try:
            build_meta_cartridge(ws, MetaKey("lockprobe"), children, summary=summary)
        except MetaCartridgeError as e:
            out.append({"probe": name, "refused": True, "error": type(e).__name__, "detail": str(e)[:200]})
        else:                                    # pragma: no cover - would be a lock defect
            out.append({"probe": name, "refused": False})
    out.append({"probe": "nothing written by the refused builds (no meta.lockprobe cartridge; meta index bytes, "
                         "ledger head and cold store unchanged)", "absent": not os.path.lexists(
                             ws.path_for("meta.lockprobe")) and _state_hash(ws) == before})
    return out


def run_part_a(out_dir: str, *, n_domains: int = 6, n_skills: int = 10,
               window_tokens: int = DEFAULT_ROUTING_WINDOW_TOKENS, output_tokens: int = DEFAULT_ROUTING_OUTPUT_TOKENS,
               log: Callable[[str], None] = lambda m: None) -> dict[str, Any]:
    started = time.monotonic()
    run = time.strftime("run-%Y%m%dT%H%M%SZ", time.gmtime())
    ws = SkillWorkspace(os.path.join(out_dir, "part_a", run), run_id=f"sol-phase6-scaling-{run}",
                        origin_model="fixture:phase6-scaling")
    ws.init()
    log(f"Part A: building {n_domains * n_skills} skills in {n_domains} Meta-Cartridges at {ws.root}")
    truth = build_fixture(ws, n_domains=n_domains, n_skills=n_skills, log=log)
    hierarchy = verify_meta_hierarchy(ws)
    router = HierarchicalMetaRouter(ws, lexicon=SCALING_LEXICON, window_tokens=window_tokens,
                                    output_tokens=output_tokens, auto_prune=True)
    snap = router.snapshot()
    all_sigs = [snap.signatures[c] for c in sorted(snap.signatures)]
    all_views = [snap.views[c] for c in sorted(snap.views)]
    order = {c: i for i, c in enumerate(sorted(snap.signatures))}
    side = router.skill_router._load_sidecar()
    cid_of = {(v["domain"], v["op"]): cid for cid, v in truth["skills"].items()}
    meta_of = {dom: mid for mid, dom in truth["metas"].items()}
    flat_index = skill_branch_text(all_views)
    meta_index = meta_index_text(list(snap.metas.values()))
    rows = []
    for pr in probes(n_domains, n_skills):
        text = pr["text"]
        want = cid_of[(pr["domain"], pr["op"])]
        flat = router.skill_router.decide_consolidating(text, all_sigs, side, order=order)
        t_beh = router.skill_router._beh(router.skill_router.cues_of(text))
        ranked = sorted(all_views, key=lambda v: (-len(t_beh & v.cues), v.cartridge_id))
        flat_plan = plan_mount(text, ranked, window_tokens=window_tokens, output_tokens=output_tokens)
        hd = router.route(text, snapshot=snap)
        rows.append({
            "variant": pr["variant"], "truth_domain": pr["domain"], "truth_cartridge": want,
            "flat": {"predicted": flat.predicted_cartridge, "method": flat.method,
                     "correct": flat.predicted_cartridge == want, "mount_ok": flat_plan.ok,
                     "prompt_tokens": flat_plan.prompt_tokens, "headroom": round(flat_plan.headroom_ratio, 4)},
            "hier": {"predicted": hd.predicted_cartridge, "method": hd.decision.method,
                     "correct": hd.predicted_cartridge == want and hd.mount.ok,
                     "stage1_correct": meta_of[pr["domain"]] in hd.selected_metas,
                     "selected_metas": list(hd.selected_metas), "ambiguous": hd.ambiguous, "mount_ok": hd.mount.ok,
                     "prompt_tokens": hd.mount.prompt_tokens, "headroom": round(hd.mount.headroom_ratio, 4),
                     "mounted_skills": len(hd.mount.mounted_skills), "pruned": len(hd.mount.pruned_skills),
                     "breakdown": dict(hd.mount.breakdown)},
        })
    n = len(rows)

    def summary(mode: str) -> dict[str, Any]:
        rs = [r[mode] for r in rows]
        out = {"probes": n, "accuracy_unconstrained": sum(r["predicted"] == r_t["truth_cartridge"]
                                                         for r, r_t in zip(rs, rows)) / n,
               "accuracy_under_ma_guard": sum(r["correct"] and r["mount_ok"] for r in rs) / n,
               "mounts_within_ma": sum(r["mount_ok"] for r in rs),
               "prompt_tokens": _stats([r["prompt_tokens"] for r in rs]),
               "headroom_ratio": _stats([r["headroom"] for r in rs]),
               "methods": {m: sum(r["method"] == m for r in rs) for m in sorted({r["method"] for r in rs})}}
        if mode == "hier":
            out.update(stage1_accuracy=sum(r["stage1_correct"] for r in rs) / n,
                       ambiguous_stage1=sum(r["ambiguous"] for r in rs),
                       probes_with_pruning=sum(r["pruned"] > 0 for r in rs),
                       mounted_skills=_stats([r["mounted_skills"] for r in rs]))
        return out

    scar_ok = []
    for mid in sorted(snap.metas):
        m = snap.metas[mid]
        for digest in m.cold_archives:
            blob = read_cold_archive(ws, digest)
            scar_ok.append({"meta": mid, "cold_archive": digest, "blob_bytes": len(blob),
                            "summary_has_marker": bool(re.search(r"failing_cases|expected:|got:|kintsugi",
                                                                 m.summary))})
    first_child = next(iter(snap.metas.values())).children[0]
    result = {
        "n_domains": n_domains, "n_skills_per_domain": n_skills, "skills": len(truth["skills"]),
        "metas": len(truth["metas"]), "window_tokens": window_tokens, "output_tokens": output_tokens,
        "min_free_headroom_ratio": MIN_FREE_HEADROOM_RATIO, "workspace": ws.root,
        "static_footprint": {"flat_index_tokens": estimate_tokens(flat_index),
                             "meta_index_tokens": estimate_tokens(meta_index),
                             "largest_branch_tokens": max(estimate_tokens(skill_branch_text(
                                 [snap.views[c] for c in m.skill_children()])) for m in snap.metas.values())},
        "flat": summary("flat"), "hierarchical": summary("hier"),
        "hierarchy": hierarchy, "snapshot": {"skill_index_sha256": snap.skill_index_sha256,
                                             "meta_index_sha256": snap.meta_index_sha256},
        "cold_archive": {"scarred_skills": len(truth["scarred"]), "meta_cold_refs": scar_ok,
                         "summaries_with_markers": sum(s["summary_has_marker"] for s in scar_ok)},
        "lock_probes": _lock_probes(ws, first_child),
        "truth_metas": truth["metas"], "rows": rows, "wall_s": round(time.monotonic() - started, 1),
    }
    return result


# ============================================================================================ Part B (live)
def _load_json(path: str) -> Any:
    if not os.path.isfile(path):
        return None
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def _sql_voice_c_vetoes(seed_result: Mapping[str, Any]) -> dict[str, int] | None:
    """Reference (cross-run): Voice C verdicts on SQL candidates in a Phase 5 / 5B seed result."""
    if not seed_result:
        return None
    dom = {t["task_id"]: t["domain"] for t in seed_result.get("stream", [])}
    out = {"sql_reviews": 0, "sql_voice_c_executed": 0, "sql_voice_c_dissent": 0, "sql_approved": 0}
    for r in seed_result.get("chorus_reviews", []):
        if dom.get(r.get("task_id")) != "sql":
            continue
        out["sql_reviews"] += 1
        out["sql_approved"] += bool(r.get("approved"))
        c = next((v for v in r.get("voices", []) if v.get("voice") == "C"), None)
        if c and c.get("executed"):
            out["sql_voice_c_executed"] += 1
            out["sql_voice_c_dissent"] += not c.get("approve")
    return out


def run_part_b(out_dir: str, *, live: bool, seed: int = 0, max_calls: int = 130, git_commit: str = "0" * 40,
               git_dirty: bool | None = None, ref_sealed: str | None = None, ref_ablation: str | None = None,
               brain_factory: Callable[..., Any] | None = None, blocks: int = 3,
               log: Callable[[str], None] | None = None, **kw: Any) -> dict[str, Any]:
    from benchmarks import external_continual_stream as ecs
    out_b = os.path.join(out_dir, "part_b")
    os.makedirs(out_b, exist_ok=True)
    res = ecs.run_seeds(out_b, [seed], live=live, log=log, brain_factory=brain_factory, max_calls=max_calls,
                        conditions=[ecs.SOL_PHASE6], git_commit=git_commit, git_dirty=git_dirty, blocks=blocks, **kw)
    r = res["per_seed"][0] if res["per_seed"] else {}
    return summarize_part_b(r, out_b=out_b, seed=seed, max_calls=max_calls,
                            refs={"sealed_phase5_chorus": ref_sealed, "phase5b_mars_opus": ref_ablation})


def _reference(path: str, seed: int) -> dict[str, Any] | None:
    """One earlier run's seed result (read-only). Older seed files predate ``sol_variant``: the Sol condition is then
    the one Sol variant present in its metrics."""
    from benchmarks import external_continual_stream as ecs
    ref = _load_json(os.path.join(path, f"seed_{seed}", "results.json"))
    if not ref:
        return None
    metrics = ref.get("metrics") or {}
    cond = ref.get("sol_variant") or next((c for c in ecs.SOL_VARIANTS if c in metrics), None)
    rm = metrics.get(cond) or {}
    rh = rm.get("heldout") or {}
    g = ref.get("governance") or {}
    return {"path": path, "commit": ref.get("git_commit"), "condition": cond, "A_heldout": rm.get("A_heldout"),
            "T_fwd": rm.get("T_fwd"), "P": rh.get("P"), "F": rh.get("F"), "S": rh.get("S"),
            "mana_peak_tier": g.get("mana_peak_tier"), "voice_c": _sql_voice_c_vetoes(ref)}


def summarize_part_b(r: Mapping[str, Any], *, out_b: str, seed: int, max_calls: int,
                     refs: Mapping[str, str | None]) -> dict[str, Any]:
    """Part B summary derived from the raw per-seed results (also used by ``--evidence-only``)."""
    from benchmarks import external_continual_stream as ecs
    m = (r.get("metrics") or {}).get(ecs.SOL_PHASE6) or {}
    g = r.get("governance") or {}
    p6 = g.get("phase6") or {}
    h = m.get("heldout") or {}
    st = (r.get("stats") or {}).get(ecs.SOL_PHASE6, {})
    shared = (r.get("stats") or {}).get(ecs.SHARED, {})
    references = {name: ref for name, path in refs.items() if path and (ref := _reference(path, seed))}
    brakes = ((p6.get("mana_final") or {}).get("friction_brake_events")) or []
    return {
        "seed": seed, "live": bool(r.get("live")), "complete": bool(r.get("complete")), "stopped": r.get("stopped"),
        "completed_blocks": r.get("completed_blocks"), "condition": ecs.SOL_PHASE6, "max_calls": max_calls,
        "live_calls_total": r.get("live_calls"), "condition_calls": st.get("live_calls"),
        "shared_r0_calls": shared.get("live_calls"), "fresh_eval_draws": st.get("fresh_eval_draws"),
        "eval_worker_calls": st.get("eval_worker_calls"), "resume_replays": st.get("resume_replays"),
        "ollama_calls": st.get("ollama_calls"), "tool_use_failures": st.get("tool_use_failures"),
        "A_heldout": m.get("A_heldout"), "A_diagnostic": m.get("A_diagnostic"), "overfit_gap": m.get("overfit_gap"),
        "T_fwd": m.get("T_fwd"), "P": h.get("P"), "I": h.get("I"), "F": h.get("F"), "S": h.get("S"),
        "R_heldout": (r.get("R_heldout") or {}).get(ecs.SOL_PHASE6), "routing_accuracy":
            (g.get("routing_train") or {}).get("accuracy"), "misroutes": (g.get("routing_train") or {}).get("misroutes"),
        "routing_train_n": (g.get("routing_train") or {}).get("n"),
        "routing_all": g.get("routing_all"),
        "cartridges_created": g.get("cartridges_created"), "promotions": g.get("promotions"),
        "honest_null": g.get("HONEST_NULL"), "first_pass": g.get("first_pass"),
        "voice_b_dissents": g.get("voice_b_dissents"), "sentinel_rollbacks": g.get("sentinel_rollbacks"),
        "mars_leakage_refused": g.get("mars_leakage_refused"), "chorus_reviews": g.get("chorus_reviews"),
        "mana_peak_tier": g.get("mana_peak_tier"), "mana_final_tier": g.get("mana_final_tier"),
        "tier1_multi_candidate_steps": g.get("tier1_multi_candidate_steps"),
        "brakes_above_tier0": sum(1 for b in brakes if b.get("tier_before", 0) > 0),
        "brakes_total": len(brakes),
        "phase6": p6, "mana_trajectory": r.get("mana_trajectory"), "cartridges": g.get("cartridges"),
        "seed_results": os.path.join(out_b, f"seed_{seed}", "results.json"), "references": references,
        "finished": r.get("finished"), "wall_s": r.get("wall_s"),
    }


# ============================================================================================ Part C (read-only)
def _git(repo: str, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["git", "-c", "safe.directory=*", *args], cwd=repo, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", check=False)


def _ref_state(repo: str) -> str:
    refs = _git(repo, "for-each-ref", "--format=%(refname) %(objectname)").stdout
    head = _git(repo, "rev-parse", "HEAD").stdout.strip()
    status = _git(repo, "status", "--porcelain=v1", "--untracked-files=no").stdout
    return hashlib.sha256(f"{refs}\n{head}\n{status}".encode()).hexdigest()


def merge_tree_preflight(repo: str, base: str = "origin/main", head: str = "HEAD") -> dict[str, Any]:
    """``git merge-tree --write-tree base head`` plus stack metrics; asserts no ref / index / tree change."""
    before = _ref_state(repo)
    base_sha = _git(repo, "rev-parse", base).stdout.strip()
    head_sha = _git(repo, "rev-parse", head).stdout.strip()
    mb = _git(repo, "merge-base", base, head)
    mt = _git(repo, "merge-tree", "--write-tree", "--name-only", "--no-messages", base, head)
    lines = mt.stdout.splitlines()
    count = _git(repo, "rev-list", "--count", f"{base}..{head}").stdout.strip()
    behind = _git(repo, "rev-list", "--count", f"{head}..{base}").stdout.strip()
    files = [f for f in _git(repo, "diff", "--name-only", f"{base}...{head}").stdout.splitlines() if f]
    after = _ref_state(repo)
    return {
        "command": f"git merge-tree --write-tree --name-only --no-messages {base} {head}",
        "base": base, "base_sha": base_sha, "head_sha": head_sha, "merge_base": mb.stdout.strip() or None,
        "exit_status": mt.returncode, "clean": mt.returncode == 0, "tree_oid": lines[0] if lines else None,
        "conflicted_files": lines[1:] if mt.returncode == 1 else [],
        "stderr": mt.stderr.strip()[:400], "commits_ahead": int(count) if count.isdigit() else None,
        "commits_behind": int(behind) if behind.isdigit() else None, "changed_files": len(files),
        "git_version": _git(repo, "--version").stdout.strip(),
        "refs_index_worktree_unchanged": before == after,
    }


def run_part_c(repo: str, base: str = "origin/main") -> dict[str, Any]:
    return merge_tree_preflight(repo, base, "HEAD")


# ============================================================================================ evidence
def _f(v: Any, nd: int = 3) -> str:
    if v is None:
        return "n/a"
    if isinstance(v, bool):
        return str(v)
    if isinstance(v, float):
        return f"{v:.{nd}f}"
    return str(v)


def _st(d: Mapping[str, Any] | None, nd: int = 3) -> str:
    if not d or d.get("mean") is None:
        return "n/a"
    return f"{_f(d['mean'], nd)} (min {_f(d['min'], nd)}, max {_f(d['max'], nd)})"


def render_evidence(res: Mapping[str, Any]) -> str:
    prov = res.get("provenance", {})
    A, B, C = res.get("part_a"), res.get("part_b"), res.get("part_c")
    L = ["# Sol Phase 6 — Fractal Meta-Cartridges, calibrated friction Chorus, merge pre-flight", "",
         "> Generated programmatically by `benchmarks/fractal_scaling_benchmark.py` from "
         f"`{prov.get('out_dir', '?')}\\results.json`. No number is typed by hand.", "",
         "## Provenance", "", "| Item | Value |", "| :--- | :--- |"]
    for k in ("commit_sha", "git_dirty", "argv", "python_version", "claude_version", "worker_model", "referee_model",
              "router_model", "ollama_model", "ollama_digest", "ollama_version", "out_dir", "started_utc",
              "finished_utc", "finished_sast", "doc_commit", "doc_git_dirty", "doc_generated_utc", "doc_generated_sast"):
        if k in prov:
            L.append(f"| `{k}` | `{prov[k]}` |")
    L += ["", "## Claim strength (Check 15)", "",
          "| Part | Claim strength | What it does NOT show |", "| :--- | :--- | :--- |",
          "| A — 60-cartridge scaling | **Deterministic, offline, reproducible** (fixture + hand-written cue lexicon; "
          "no model call) | Language-understanding routing quality: the lexicon is built from the fixture's own key "
          "phrases (a structural prior). Token counts are `estimate_tokens` = ceil(bytes/3) estimates, not a "
          "tokenizer. |",
          "| B — live calibrated Chorus | **Single-seed live calibration check (n = 1)** | Any multi-seed or "
          "significance claim; any comparison is cross-run (different live draws), not paired. |",
          "| C — merge pre-flight | **Read-only pre-flight at the recorded commit** | That a merge was performed (none "
          "was); conflicts that appear after later `origin/main` movement. |", ""]
    if A:
        fl, hi, sf = A["flat"], A["hierarchical"], A["static_footprint"]
        L += ["## Part A — deterministic scaling proof (Claim strength: deterministic)", "",
              f"{A['skills']} Skill Cartridges in {A['metas']} Meta-Cartridges; routing window "
              f"{A['window_tokens']} tokens with {A['output_tokens']} reserved output tokens; the Ma guard requires "
              f"free headroom >= {A['min_free_headroom_ratio']:.2f} (`earth.expand.check_ma_headroom`, exact integer "
              f"form). {fl['probes']} blind probes (2 per skill; variant B carries one deliberate cross-domain word).",
              "", "| Mode | Mounted prompt tokens mean (min, max) | Free headroom mean (min, max) | Mounts within Ma "
              "| Accuracy under Ma guard | Accuracy if budget ignored | Stage-1 accuracy | Ambiguous Stage 1 "
              "(top-2) | Probes with auto-prune |",
              "| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
              f"| Flat (all {A['skills']} signatures mounted) | {_st(fl['prompt_tokens'], 1)} | "
              f"{_st(fl['headroom_ratio'])} | {fl['mounts_within_ma']}/{fl['probes']} | "
              f"{_f(fl['accuracy_under_ma_guard'])} | {_f(fl['accuracy_unconstrained'])} | n/a | n/a | n/a |",
              f"| Hierarchical (meta index + selected branch) | {_st(hi['prompt_tokens'], 1)} | "
              f"{_st(hi['headroom_ratio'])} | {hi['mounts_within_ma']}/{hi['probes']} | "
              f"{_f(hi['accuracy_under_ma_guard'])} | {_f(hi['accuracy_unconstrained'])} | "
              f"{_f(hi['stage1_accuracy'])} | {hi['ambiguous_stage1']} | {hi['probes_with_pruning']} |", "",
              f"Static footprint: flat signature index {sf['flat_index_tokens']} tokens; Stage-1 meta index "
              f"{sf['meta_index_tokens']} tokens; largest single branch {sf['largest_branch_tokens']} tokens. "
              f"Decision methods — flat: {fl['methods']}; hierarchical: {hi['methods']}. Mounted skills per "
              f"hierarchical route: {_st(hi['mounted_skills'], 1)}.", "",
              "**Integrity (Claim strength: deterministic).**", "",
              "| Check | Result |", "| :--- | :--- |",
              f"| Meta-Cartridges lock-verified (`verify_meta_hierarchy`) | {A['hierarchy']['metas']} metas, "
              f"{A['hierarchy']['skill_children']} skill children, max depth {A['hierarchy']['max_depth']}, "
              f"verified={A['hierarchy']['verified']} |",
              f"| Routing snapshot bound to index bytes | skill index `{A['snapshot']['skill_index_sha256'][:16]}…`, "
              f"meta index `{A['snapshot']['meta_index_sha256'][:16]}…` |",
              f"| Cold Archive Separation | {A['cold_archive']['scarred_skills']} scarred skills -> "
              f"{len(A['cold_archive']['meta_cold_refs'])} cold archive hash reference(s) in metas; "
              f"active summaries carrying a diagnostic marker: {A['cold_archive']['summaries_with_markers']} |"]
        for p in A["lock_probes"]:
            if "absent" in p:
                L.append(f"| Present-State Lock probe: {p['probe']} | absent={p['absent']} |")
            else:
                L.append(f"| Present-State Lock probe: {p['probe']} | refused={p['refused']}"
                         + (f" (`{p['error']}`)" if p.get("error") else "") + " |")
        L += ["", "Meta-Cartridge core checksums (each seals its children's exact `core_checksum`s):", ""]
        for mid, cs in sorted(A["hierarchy"]["core_checksums"].items()):
            L.append(f"- `{mid}` (`{A['truth_metas'].get(mid, '?')}`, evaluation-side label): `{cs}`")
        misses = [r for r in A["rows"] if not r["hier"]["correct"]]
        L += ["", f"Hierarchical misses: {len(misses)}."]
        for r in misses[:12]:
            L.append(f"- {r['truth_domain']} `{r['variant']}` -> `{r['hier']['predicted']}` via "
                     f"`{r['hier']['method']}` (stage 1 {r['hier']['selected_metas']})")
        L.append("")
    if B:
        p6 = B.get("phase6") or {}
        pb = prov.get("part_b_provenance")
        if pb:
            L += ["**Part B was run earlier and carried into this results file** (`--reuse-part-b`):", "",
                  "| Item | Value |", "| :--- | :--- |"]
            for k in ("commit_sha", "git_dirty", "argv", "claude_version", "ollama_model", "ollama_digest",
                      "started_utc", "finished_utc", "finished_sast", "source"):
                if k in pb:
                    L.append(f"| `{k}` | `{pb[k]}` |")
            L.append("")
        L += ["## Part B — live calibrated 3-voice Chorus (Claim strength: single-seed live calibration check, n = 1)",
              "", f"Seed {B['seed']}, condition `{B['condition']}`, live={B['live']}, complete={B['complete']} "
              f"(blocks {B['completed_blocks']}; stopped: {B['stopped']}). Claude calls: {B['live_calls_total']} of "
              f"the {B['max_calls']} ceiling ({B['condition_calls']} for the condition + {B['shared_r0_calls']} shared "
              f"R[0]); fresh evaluation draws {B['fresh_eval_draws']} of {B['eval_worker_calls']} evaluation worker "
              f"calls; resume replays {B['resume_replays']}; local Voice C calls {B['ollama_calls']}; tool_use "
              f"failures {B['tool_use_failures']}.", "",
              "| A_heldout | A_diagnostic | overfit_gap | T_fwd | P | I | F | S | train routing acc. | train misroutes | "
              "promotions | HONEST_NULL | first-pass | Voice B dissents | sentinel rollbacks | Mars leakage refusals |",
              "| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: "
              "| ---: |",
              f"| {_f(B['A_heldout'])} | {_f(B['A_diagnostic'])} | {_f(B['overfit_gap'])} | {_f(B['T_fwd'])} | "
              f"{_f(B['P'])} | {_f(B['I'])} | {_f(B['F'])} | {_f(B['S'])} | {_f(B['routing_accuracy'])} | "
              f"{_f(B['misroutes'])} | {_f(B['promotions'])} | {_f(B['honest_null'])} | {_f(B['first_pass'])} | "
              f"{_f(B['voice_b_dissents'])} | {_f(B['sentinel_rollbacks'])} | {_f(B['mars_leakage_refused'])} |", "",
              f"Routing: train routes n = {_f(B.get('routing_train_n'))} (the table's columns); all routes "
              f"including evaluation-time routes of not-yet-trained tasks: accuracy "
              f"{_f((B.get('routing_all') or {}).get('accuracy'))}, misroutes "
              f"{_f((B.get('routing_all') or {}).get('misroutes'))}, n = {_f((B.get('routing_all') or {}).get('n'))}.",
              "",
              f"R_heldout (block pass rates after each block): `{json.dumps(B.get('R_heldout'), sort_keys=True)}`", "",
              "**Blind advisory Voice C (`qwen3.5:9b`).**", "",
              "| Reviews | clear | friction_warning | unavailable | SQL reviews approved | prompts audited | prompts "
              "with a leaked diagnostic literal | prompts with a `failing_cases` key |",
              "| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
              f"| {_f(p6.get('voice_c_reviews'))} | {_f(p6.get('voice_c_clear'))} | "
              f"{_f(p6.get('voice_c_friction_warning'))} | {_f(p6.get('voice_c_unavailable'))} | "
              f"{_f(p6.get('sql_reviews_approved'))} | {_f(p6.get('advisory_prompts_audited'))} | "
              f"{_f(p6.get('advisory_prompts_with_leaked_literals'))} | "
              f"{_f(p6.get('advisory_prompts_with_failing_cases_key'))} |", "",
              f"By domain: `{json.dumps(p6.get('voice_c_by_domain'), sort_keys=True)}`.", "",
              "**Friction Velocity Brake and Mana.**", "",
              f"- Friction signals on Neptune: `{json.dumps(p6.get('friction_kinds'), sort_keys=True)}`; "
              f"`friction_brake_engaged` rows {_f(p6.get('friction_brake_engaged_rows'))}; brake engagements in the "
              f"final Mana replay {_f(p6.get('friction_brake_events'))}; SLOWDOWN at the end: "
              f"{_f(p6.get('slowdown_final'))}.",
              f"- Verified generalizations counted by Mana: {_f(p6.get('verified_generalizations'))}; held-out "
              f"verification draws: {len(p6.get('heldout_checks') or [])} "
              f"(passed {sum(1 for h in p6.get('heldout_checks') or [] if h.get('passed'))}).",
              f"- Mana peak tier {_f(B['mana_peak_tier'])}, final tier {_f(B['mana_final_tier'])}; Tier-1 "
              f"multi-candidate steps {_f(B.get('tier1_multi_candidate_steps'))}; tier transitions: "
              f"`{json.dumps(p6.get('mana_tier_transitions'))}` (a transition whose `step_friction` is empty is a "
              "streak/run change, not the brake).",
              f"- Brake engagements while the effective tier was above Tier 0 (a friction-triggered clamp to a lower "
              f"tier): {_f(B.get('brakes_above_tier0'))} of {_f(B.get('brakes_total'))}; the others engaged at Tier 0 "
              "(SLOWDOWN state recorded, no lower tier exists). Friction clamps are not `Mana.demotions` (those are "
              "fail-closed demotions).",
              f"- SQL rules learned (in cartridges created by SQL tasks): {_f(p6.get('sql_rules_learned'))}.", ""]
        for rule in p6.get("sql_rules") or []:
            L.append(f"  - {rule}")
        if B.get("references"):
            L += ["", "**Cross-run reference (seed "
                  f"{B['seed']} of earlier runs; different live draws; NOT a paired comparison).**", "",
                  "| Run | Condition | commit | A_heldout | T_fwd | P | F | S | Mana peak | SQL reviews | SQL Voice C "
                  "dissents | SQL approved |", "| :--- | :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: "
                  "| ---: | ---: |"]
            for name, ref in B["references"].items():
                vc = ref.get("voice_c") or {}
                L.append(f"| {name} | `{ref['condition']}` | `{str(ref['commit'])[:12]}` | {_f(ref['A_heldout'])} | "
                         f"{_f(ref['T_fwd'])} | {_f(ref['P'])} | {_f(ref['F'])} | {_f(ref['S'])} | "
                         f"{_f(ref['mana_peak_tier'])} | {_f(vc.get('sql_reviews'))} | "
                         f"{_f(vc.get('sql_voice_c_dissent'))} | {_f(vc.get('sql_approved'))} |")
        L.append("")
    if C:
        L += ["## Part C — read-only merge pre-flight (Claim strength: read-only pre-flight)", "",
              "| Item | Value |", "| :--- | :--- |",
              f"| Command | `{C['command']}` |", f"| `{C['base']}` | `{C['base_sha']}` |",
              f"| HEAD | `{C['head_sha']}` |", f"| merge-base | `{C['merge_base']}` |",
              f"| exit status | `{C['exit_status']}` ({'clean, no conflicts' if C['clean'] else 'CONFLICTS'}) |",
              f"| merged tree oid | `{C['tree_oid']}` |",
              f"| conflicted files | {C['conflicted_files'] or 'none'} |",
              f"| commits ahead of `{C['base']}` (stacked) | {C['commits_ahead']} |",
              f"| commits behind | {C['commits_behind']} |",
              f"| changed files (`{C['base']}...HEAD`) | {C['changed_files']} |",
              f"| refs / index / work tree unchanged | {C['refs_index_worktree_unchanged']} |",
              f"| git | `{C['git_version']}` |", "",
              "`merge-tree --write-tree` writes the merged tree's objects into the object store (unreferenced); it "
              "touches no ref, index or work tree, which the before/after hash of refs, HEAD and `status` confirms.",
              ""]
    L += ["## Not checked / stated limitations", "",
          "- Part A routing uses a hand-written lexicon derived from the fixture's key phrases; it shows that the "
          "hierarchy routes correctly and fits the budget, not that cue matching generalises to free prose.",
          "- Token counts are byte-based estimates; a real tokenizer usually yields fewer tokens (both modes are "
          "priced the same way, so the comparison is like-for-like).",
          "- Part B is one live seed: stochastic worker, distiller, router, Referee and Voice C draws. No variance, "
          "confidence interval or significance is claimed.",
          "- Part B held-out verification for Mana re-runs the worker once on the task's held-out scenarios during "
          "training (pass/fail bit for Mana only; never shown to a distiller, Referee or Voice C). It shares the "
          "held-out case pool with the final evaluation, so Mana's tier can be influenced by that pool.",
          "- The routing snapshot is verified once and then guarded by the two index files' bytes; a cartridge file "
          "edited outside Pluto without an index change is caught by the next full verification "
          "(`verify_meta_hierarchy` / a non-snapshot route), not by the snapshot route itself.",
          "- Part C is valid for the recorded `origin/main` sha and HEAD only; `origin/main` was not fetched by the "
          "benchmark.",
          "- Part A's six clusters are assigned by the fixture author (one Meta-Cartridge per true domain); Stage-1 "
          "accuracy measures routing INTO author-assigned clusters, not cluster discovery.",
          "- The flat baseline mounts all signatures with no pruning; a flat mount pruned by the same cue ranking was "
          "not evaluated (it would be a hierarchy-free top-k, a different design).",
          "- Meta-Cartridges resolve each child through one index pointer (no whole-index Indra walk), so the registry "
          "size is not bounded by `sol.planet.MAX_INDRA_NODES`; the pre-existing `sol.evolve.route_skill_cartridge` "
          "still walks the whole skill index (a Phase 4 limit, unchanged here).",
          "- `--evidence-only` re-derives Part B from the raw per-seed file in memory and never rewrites "
          "`results.json`.",
          ""]
    return "\n".join(L)


# ============================================================================================ CLI
def _claude_and_ollama(args: argparse.Namespace, live: bool) -> dict[str, Any]:
    from benchmarks import external_continual_stream as ecs
    return {"claude_version": ecs._claude_version(live), **ecs._ollama_info(args.ollama_model, args.ollama_host, live)}


def write_results(out: str, res: Mapping[str, Any]) -> str:
    path = os.path.join(out, "results.json")
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(dict(res), fh, indent=2, sort_keys=True, ensure_ascii=False, default=repr)
        fh.write("\n")
    os.replace(tmp, path)
    return path


def main(argv: Sequence[str] | None = None) -> int:
    from mercury.ollama_adapter import DEFAULT_OLLAMA_MODEL
    from mercury.router import DEFAULT_OLLAMA_HOST
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--live", action="store_true", help="Part B makes real claude -p + local Ollama calls")
    mode.add_argument("--mock", action="store_true", help="Part B uses the NON-LIVE MockBrain (plumbing only)")
    mode.add_argument("--evidence-only", action="store_true", help="regenerate the doc from <out>/results.json")
    ap.add_argument("--out", default=DEFAULT_OUT)
    ap.add_argument("--doc", default=DEFAULT_DOC)
    ap.add_argument("--parts", default="A,B,C")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--max-calls-per-seed", type=int, default=130)
    ap.add_argument("--blocks", type=int, default=3, choices=(1, 2, 3))
    ap.add_argument("--n-domains", type=int, default=6)
    ap.add_argument("--n-skills", type=int, default=10)
    ap.add_argument("--window-tokens", type=int, default=DEFAULT_ROUTING_WINDOW_TOKENS)
    ap.add_argument("--output-tokens", type=int, default=DEFAULT_ROUTING_OUTPUT_TOKENS)
    ap.add_argument("--timeout", type=float, default=240.0)
    ap.add_argument("--model", default="claude-sonnet-5-5")
    ap.add_argument("--referee-model", default="opus")
    ap.add_argument("--router-model", default="claude-sonnet-5-5")
    ap.add_argument("--ollama-model", default=DEFAULT_OLLAMA_MODEL)
    ap.add_argument("--ollama-host", default=DEFAULT_OLLAMA_HOST)
    ap.add_argument("--ref-sealed", default=r"E:\ClaudeTemp\sol-phase5-bench")
    ap.add_argument("--ref-ablation", default=r"E:\ClaudeTemp\sol-phase5b-ablation")
    ap.add_argument("--merge-base-ref", default="origin/main")
    ap.add_argument("--allow-dirty", action="store_true")
    ap.add_argument("--reuse-part-b", default=None, help="carry Part B (and its provenance) from DIR/results.json")
    args = ap.parse_args(argv)
    raw = list(argv if argv is not None else sys.argv[1:])
    out = os.path.abspath(args.out)
    repo = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    sha, dirty = _git_head()
    stamp = utc_stamps()
    if args.evidence_only:
        res = _load_json(os.path.join(out, "results.json"))
        if not res:
            print(f"no {out}\\results.json", file=sys.stderr)
            return 2
        res["provenance"].update(doc_commit=sha, doc_git_dirty=dirty, doc_generated_utc=stamp["utc"],
                                 doc_generated_sast=stamp["sast"])
        b = res.get("part_b")
        if b and os.path.isfile(str(b.get("seed_results"))):
            raw = _load_json(b["seed_results"])
            refs = {name: ref.get("path") for name, ref in (b.get("references") or {}).items()}
            refs = refs or {"sealed_phase5_chorus": args.ref_sealed, "phase5b_mars_opus": args.ref_ablation}
            refs.setdefault("sealed_phase5_chorus", args.ref_sealed)
            refs.setdefault("phase5b_mars_opus", args.ref_ablation)
            res["part_b"] = summarize_part_b(raw, out_b=os.path.dirname(os.path.dirname(b["seed_results"])),
                                             seed=int(b["seed"]), max_calls=int(b["max_calls"]), refs=refs)
    else:
        if args.live and dirty and not args.allow_dirty:
            print("refusing a live run from a dirty working tree (commit first, or pass --allow-dirty)",
                  file=sys.stderr)
            return 2
        os.makedirs(out, exist_ok=True)
        parts = {p.strip().upper() for p in args.parts.split(",") if p.strip()}
        res = {"schema": SCHEMA, "provenance": {
            "commit_sha": sha, "git_dirty": dirty, "argv": "python -X utf8 benchmarks/fractal_scaling_benchmark.py "
            + " ".join(raw), "python_version": sys.version.split()[0], "worker_model": args.model,
            "referee_model": args.referee_model, "router_model": args.router_model, "out_dir": out,
            "started_utc": stamp["utc"], **_claude_and_ollama(args, args.live and "B" in parts)}}
        log = lambda m: print(m, flush=True)  # noqa: E731
        if "A" in parts:
            res["part_a"] = run_part_a(out, n_domains=args.n_domains, n_skills=args.n_skills,
                                       window_tokens=args.window_tokens, output_tokens=args.output_tokens, log=log)
            write_results(out, res)
        if "C" in parts:
            res["part_c"] = run_part_c(repo, args.merge_base_ref)
            write_results(out, res)
        if args.reuse_part_b and "B" not in parts:
            old = _load_json(os.path.join(os.path.abspath(args.reuse_part_b), "results.json"))
            if not old or not old.get("part_b"):
                print(f"--reuse-part-b: no part_b in {args.reuse_part_b}", file=sys.stderr)
                return 2
            res["part_b"] = old["part_b"]
            res["provenance"]["part_b_provenance"] = {
                **{k: v for k, v in (old.get("provenance") or {}).items() if not k.startswith("doc_")},
                "source": os.path.join(os.path.abspath(args.reuse_part_b), "results.json")}
            write_results(out, res)
        if "B" in parts:
            from benchmarks import external_continual_stream as ecs
            res["part_b"] = run_part_b(
                out, live=args.live, seed=args.seed, max_calls=args.max_calls_per_seed, git_commit=sha,
                git_dirty=dirty, ref_sealed=args.ref_sealed, ref_ablation=args.ref_ablation, blocks=args.blocks,
                brain_factory=None if args.live else ecs.MockBrain, log=log, timeout_s=args.timeout,
                model=args.model, referee_model=args.referee_model, router_model=args.router_model,
                ollama_model=args.ollama_model, ollama_host=args.ollama_host)
        done = utc_stamps()
        res["provenance"].update(finished_utc=done["utc"], finished_sast=done["sast"])
        write_results(out, res)
    doc = render_evidence(res)
    if args.doc:
        with open(args.doc, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(doc)
    print(doc)
    b = res.get("part_b")
    return 0 if (b is None or b.get("complete")) else 3


if __name__ == "__main__":
    raise SystemExit(main())
