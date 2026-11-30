"""Sol Living Workshop: the Un-veiled Architect <-> Veiled Worker <-> Clean Release session lifecycle (Sol Phase 7).

why= wake every session clean, learn only what was verified, never let a session rewrite its own orientation.

Run as ``python -m sol.workshop <command>``. The commands share one workspace directory, which is an ordinary Sol
``SkillWorkspace`` (``cartridges/``, the Neptune ledger ``neptune/ledger.jsonl``, the Pluto vault ``pluto/vault`` and
the Pluto cold archive ``pluto/cold``) plus a ``workshop/`` folder (orientation proposals and approvals, boot records,
debrief records, default session output). ``sol/cli.py`` is not touched; this module is additive.

**Orientation Card** (``orientation init | show | propose | approve``). A Saturn cartridge ``workshop.orientation``
(domain ``sol.workshop``) written only through Pluto (``create_live`` / ``archive_and_replace`` with a compare-and-swap
on the prior file hash), so every version is kept in the vault and its ``core_checksum`` is the card's hash. It holds
the active domain focus, priorities, non-destructive guardrails, stop rules and fork rules (one line each, no raw
failure markers). *Anti-Meta-Ego safeguard*: a proposal (from a human or from an automated debrief) is an immutable,
content-addressed file with ``status: "pending_human_approval"``; only ``approve --proposal-id <id> --human-confirm``
replaces the live card, and only when the proposal's ``base_core_checksum`` is still the live core (a stale proposal
is refused). ``orientation show`` and ``approve`` print the line-level change a proposal makes, and the debrief report
lists it, so a human sees what is approved. ``debrief`` can only ever *propose*. ``boot --proposal-id <id>`` fails closed unless that proposal was
approved and its approved core is the live card. ``init`` itself also needs ``--human-confirm``.

**Veiled boot** (``boot``). Mounts ONLY: (a) the live, Pluto-verified Orientation Card; (b) the gated rules of the one
Skill Cartridge chosen by ``sol.router.HierarchicalMetaRouter`` (Stage 1 over Present-State-Lock-verified
Meta-Cartridges, Stage 2 consolidating skill routing, the routing mount priced against Ma), read again through
``sol.evolve.route_skill_cartridge`` and required to match the routing snapshot's core checksum; (c) repository
references that exist NOW (*Present-State Lock*: every ``--ref path[::symbol]`` and every back-quoted
``path.ext[::symbol]`` (the extensions in ``_REF_IN_TEXT_RE``) in the task must resolve to a regular file inside
``--repo``, and the symbol must be defined in it (Python: a ``def`` / ``class`` / top-level assignment; other files: a
whole-word mention); anything else refuses the boot. Other path-like prose in the task is not checked). The rendered Markdown prompt is then priced with ``earth.expand.estimate_tokens``
against the target's window and must keep free headroom >= 30% (``earth.expand.check_ma_headroom``, exact integer
form). *Cold Archive Separation* is checked deterministically before anything is written: the prompt and every string
in the packet must carry no raw-diagnostic marker (``sol.meta_cartridge.check_cold_separation``), and no window of
``COLD_WINDOW_CHARS`` (48) consecutive characters (whitespace-normalised) of any cold-archived failure transcript may
occur in the prompt or packet. Output: ``boot_packet.json`` + ``boot_prompt.md`` (a plain Markdown prompt designed to
be usable by any chat model; exercised live with Claude and a local ``qwen3.5:9b`` only), a boot record under
``workshop/boots/`` and a ``workshop_boot`` ledger row.
Boot never writes a cartridge.

**Debrief** (``debrief --session-log <json>``). Lifted-veil consolidation, in this order:

1. every failed attempt's raw transcript (and any ``failure_transcripts`` entry) goes into the Pluto cold archive as
   an exclusive-create, content-addressed blob ``pluto/cold/<sha256>.json``; only the hashes travel further;
2. candidate invariants must cite an attempt that passed ALL its checks; each rule then passes
   ``sol.evolve.validate_rules`` (caps), the deterministic Mars leakage check
   (``sol.council.check_invariant_leakage`` against the session's own failures and transcripts), the cold-separation
   marker check and the 48-character transcript-window check; then the optional Chorus: Voice B
   (``sol.council.ClaudeReferee``, hardened) must approve if configured, and blind advisory Voice C
   (``sol.council.OllamaAdvisor``; it sees only the task text, the current rules and the candidate rules) can raise a
   ``chorus_friction_warning`` but never veto. A promoted rule evolves the routed Skill Cartridge through Pluto (a new
   one is created when boot found no matching skill), re-binds the skill index and refreshes every parent
   Meta-Cartridge (deepest first) under the Present-State Lock, or builds ``meta.wNN`` when the skill has no parent;
3. friction signals from the session log are recorded on Neptune (``friction_warning`` ->
   ``chorus_friction_warning``, ``warnings`` -> ``adapter_clamp_warning``, ``retries`` -> ``distiller_retry``;
   ``[reading]`` of the brief's three counters), every attempt is recorded as a task outcome, and Earned Mana is
   re-read with the Friction Velocity Brake on (``friction_brake_engaged`` / ``mana_demotion`` audit rows on change);
4. an ``orientation_suggestion`` in the log becomes a *pending* proposal (never applied); ``debrief_report.md`` and
   ``debrief.json`` summarise promotions, refusals, cold hashes, Mana and the pending proposal. Both are checked to
   share no 48-character window with any transcript. A boot packet is debriefed at most once.

**Status** (``status``): Orientation Card hash and Pluto verification, Meta-/Skill-Cartridge counts, the meta hierarchy
verification, ledger chain head, Mana tier and SLOWDOWN state, cold archive counts, pending proposals.

Stated limits: the cue lexicon (``WORKSHOP_CUE_LEXICON``) is hand-written (a structural prior, like every earlier
phase's lexicon); token counts are ``ceil(bytes / 3)`` estimates; the transcript-window check cannot see a leak shorter
than 48 characters (the marker check and the Mars literal check cover short literals); debrief trusts the
session log's own record of which attempt passed (the dogfood harness produces that record by running the checks);
``--human-confirm`` is an unauthenticated flag: it keeps every automated code path (debrief, propose) from changing the
card, not an actor with shell access to the workspace. The module calls three private helpers of earlier modules
(``sol.evolve._rebind_index``, ``sol.meta_cartridge._mount_meta_raw`` / ``_parse_meta``), on the same verified,
Pluto-mediated paths their own modules use; it modifies no earlier module. Standard library only.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Final

from earth.expand import Ka, check_ma_headroom, estimate_tokens
from neptune.ledger import DEFAULT_LOCK_TIMEOUT_S, open_ledger, verify_chain
from pluto.archive import archive_and_replace, create_live
from schemas.primitives import (
    IntegrityError, canonical_json_bytes, create_exclusive, read_regular_bytes, sha256_hex, strict_json_loads, utc_now,
)
from schemas.saturn_cartridge import (
    compute_core_checksum, create_cartridge, evolve_core, parse_cartridge_bytes, serialize_cartridge,
    validate_cartridge,
)
from sol import evolve as _evolve
from sol import meta_cartridge as mc
from sol.council import (
    AdvisoryContext, ReviewContext, VoiceVerdict, advisory_context_from, check_invariant_leakage,
)
from sol.evolve import Attempt, EvolveError, SkillKey, SkillWorkspace, record_outcome, route_skill_cartridge
from sol.mana import Mana, evaluate_mana, record_demotion, record_friction_brake, record_friction_event
from sol.planet import IndraError, mount_verified
from sol.router import MA_REFUSED, NEW_CARTRIDGE, BlindContractRouter, BlindRouteError, HierarchicalMetaRouter

__all__ = [
    "ORIENTATION_ID", "WORKSHOP_DOMAIN", "WORKSHOP_STAGE", "PENDING", "APPROVED", "STALE", "TARGETS",
    "COLD_WINDOW_CHARS", "WORKSHOP_CUE_LEXICON", "WorkshopError", "OrientationGateError", "PresentStateError",
    "MaBudgetError", "ColdLeakError", "workspace", "validate_card", "card_invariants", "orientation_init",
    "load_orientation", "propose_orientation", "proposal_status", "list_proposals", "approve_orientation",
    "resolve_refs", "shared_windows", "cold_transcripts", "boot", "debrief", "status", "main",
]

ORIENTATION_ID: Final = "workshop.orientation"
WORKSHOP_DOMAIN: Final = "sol.workshop"
WORKSHOP_STAGE: Final = "sol.workshop"
CARD_SCHEMA: Final = "sol-orientation-v1"
PROPOSAL_SCHEMA: Final = "sol-orientation-proposal-v1"
APPROVAL_SCHEMA: Final = "sol-orientation-approval-v1"
BOOT_SCHEMA: Final = "sol-workshop-boot-v1"
SESSION_SCHEMA: Final = "sol-workshop-session-v1"
DEBRIEF_SCHEMA: Final = "sol-workshop-debrief-v1"
COLD_SCHEMA: Final = "sol-workshop-cold-v1"
PENDING: Final = "pending_human_approval"
APPROVED: Final = "approved"
STALE: Final = "stale"
COLD_WINDOW_CHARS: Final = 48
MAX_CARD_LINE: Final = 300
CARD_LIMITS: Final[Mapping[str, tuple[int, int]]] = {"priorities": (1, 8), "guardrails": (1, 12),
                                                    "stop_rules": (1, 6), "fork_rules": (0, 6)}
_CARD_PREFIX: Final[Mapping[str, str]] = {"priorities": "priority", "guardrails": "guardrail",
                                          "stop_rules": "stop_rule", "fork_rules": "fork_rule"}
MAX_TASK_CHARS: Final = 20_000
MAX_SESSION_LOG_BYTES: Final = 4 << 20
MAX_ATTEMPTS: Final = 16
MAX_CANDIDATE_GROUPS: Final = 4
MAX_FRICTION_PER_KIND: Final = 16
MAX_REFS: Final = 32
MAX_TRANSCRIPT_BYTES: Final = 1 << 20           # a cold blob must stay readable (read cap 4 MiB) by every later boot
# Phase 8: the cap is measured in UTF-8 encoded BYTES (a 4-byte character counts 4), so multi-byte text cannot slip
# past it. The Phase 7 name is kept as an alias of the same number for backward compatibility.
MAX_TRANSCRIPT_CHARS: Final = MAX_TRANSCRIPT_BYTES
# target -> (context window tokens, reserved output tokens). claude: the Phase 4 worker Ka (48k window, 16k output;
# docs/sol/phase4-evidence.md §2). qwen: mercury.ollama_adapter.OllamaAdapter's default num_ctx 8192 with 1024
# reserved for the reply. generic: the same conservative 8192 / 1024. These are the workshop's budgets, not model maxima.
TARGETS: Final[Mapping[str, tuple[int, int]]] = {"claude": (48_000, 16_000), "qwen": (8_192, 1_024),
                                                 "generic": (8_192, 1_024)}
FRICTION_MAP: Final[Mapping[str, str]] = {"friction_warning": "chorus_friction_warning",
                                          "warnings": "adapter_clamp_warning", "retries": "distiller_retry"}

# Hand-written cue predicates for Sol's own engineering work (structural prior; stated limitation). One shared domain
# for Sol internals keeps hashing / canonical-JSON / ledger tasks in one contract family; behavioural categories can
# contradict. "category:value" ids, as ``BlindContractRouter`` requires in consolidation mode.
WORKSHOP_CUE_LEXICON: Final[Mapping[str, tuple[str, str]]] = {
    "encoding:utf8": ("encoding", r"\bnon-?ascii\b|\bunicode\b|\butf-?8\b|\baccented\b"),
    "encoding:ascii_escaped": ("encoding", r"\bascii[- ]escap\w*|\bensure_ascii=true\b"),
    "refusal:strict": ("refusal", r"\bvalueerror\b|\brefus\w*|\breject\w*|\bnan\b|\binfinity\b|\bnon-finite\b"),
    "refusal:lenient": ("refusal", r"\bcoerce\w*|\bbest[- ]effort\b|\bsilently (?:drop|skip)\w*"),
    "ordering:sorted": ("ordering", r"\bkey order\b|\bsorted keys\b|\bsort\w* (?:the |every )?keys?\b"),
    "domain:solcore": ("domain", r"\bjson\b|\bcanonical\b|\bsha-?256\b|\bhash\w*|\bchecksums?\b|\bdigest\b|"
                                  r"\bledger\b|\bcartridges?\b|\bneptune\b|\bpluto\b"),
    "domain:paper": ("domain", r"\bpreprint\b|\blatex\b|\bbibliograph\w*|\bcitations?\b|\barxiv\b"),
}

_HEX64_RE: Final = re.compile(r"[0-9a-f]{64}")
_PID_RE: Final = re.compile(r"[0-9a-f]{24}")
_SESSION_RE: Final = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}")
_REF_IN_TEXT_RE: Final = re.compile(
    r"`([A-Za-z0-9_][A-Za-z0-9_./\\-]*\.(?:py|md|json|tex|txt|toml|cfg|ini|yaml|yml|mjs|ts|lua))"
    r"(?:::([A-Za-z_][A-Za-z0-9_]*))?`")
_SYMBOL_RE: Final = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


class WorkshopError(IntegrityError):
    """A workshop command was refused (fail closed)."""


class OrientationGateError(WorkshopError):
    """The human-approval gate on the Orientation Card refused an action."""


class PresentStateError(WorkshopError):
    """A referenced file, symbol or cartridge does not exist / verify NOW."""


class MaBudgetError(WorkshopError):
    """The boot packet would leave less than 30% free headroom in the target window."""


class ColdLeakError(WorkshopError):
    """Raw failure text (a marker or a cold-archived transcript window) reached an active output."""


# ============================================================================================== workspace basics
def workspace(root: str, *, git_commit: str = "0" * 40, lock_timeout: float = DEFAULT_LOCK_TIMEOUT_S
              ) -> SkillWorkspace:
    return SkillWorkspace(os.path.abspath(root), git_commit=git_commit, origin_model="sol-workshop",
                          run_id="sol-workshop", lock_timeout=lock_timeout)


def _wdir(ws: SkillWorkspace, *parts: str) -> str:
    return os.path.join(ws.root, "workshop", *parts)


def _append(ws: SkillWorkspace, kind: str, payload: Mapping[str, Any]) -> int:
    with open_ledger(ws.ledger_path, lock_timeout=ws.lock_timeout) as writer:
        row = writer.append("honest_null", {"stage": WORKSHOP_STAGE, "kind": kind, "status": "RECORDED",
                                            **dict(payload)}, long_count=writer.head.long_count)
    return int(row["seq"])


def _write_json_exclusive(path: str, obj: Mapping[str, Any]) -> bytes:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    data = json.dumps(obj, indent=1, sort_keys=True, ensure_ascii=False, allow_nan=False).encode("utf-8") + b"\n"
    create_exclusive(path, data)
    return data


def _write_text(path: str, text: str) -> None:
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)
    os.replace(tmp, path)


def _read_json(path: str, *, max_bytes: int = 1 << 22, where: str = "file") -> Any:
    try:
        data = read_regular_bytes(path, max_bytes=max_bytes)
    except (OSError, IntegrityError) as e:
        raise WorkshopError(f"cannot read {where} {path}: {type(e).__name__}: {e}") from e
    try:
        return strict_json_loads(data, where)
    except IntegrityError as e:
        raise WorkshopError(f"{where} {path} is not strict JSON: {e}") from e


def _repo_head(repo: str) -> str | None:
    try:
        cp = subprocess.run(["git", "-c", "safe.directory=*", "rev-parse", "HEAD"], cwd=repo, capture_output=True,
                            text=True, timeout=20, check=False)
    except (OSError, subprocess.SubprocessError):
        return None
    head = cp.stdout.strip()
    return head if cp.returncode == 0 and re.fullmatch(r"[0-9a-f]{40}", head) else None


# ============================================================================================== orientation card
def _clean_line(value: object, where: str) -> str:
    if not isinstance(value, str):
        raise WorkshopError(f"{where} must be text")
    text = " ".join(value.split())
    if not text or len(text) > MAX_CARD_LINE:
        raise WorkshopError(f"{where} must be 1..{MAX_CARD_LINE} characters on one line")
    try:
        mc.check_cold_separation(text, where)
    except mc.ColdArchiveError as e:
        raise ColdLeakError(str(e)) from e
    return text


def validate_card(card: object) -> dict[str, Any]:
    """Normalise an Orientation Card ``{focus, priorities, guardrails, stop_rules, fork_rules}`` (fail closed)."""
    if not isinstance(card, Mapping):
        raise WorkshopError("an orientation card must be a JSON object")
    allowed = {"focus", *CARD_LIMITS}
    extra = set(card) - allowed
    if extra:
        raise WorkshopError(f"unknown orientation card field(s) {sorted(extra)}")
    out: dict[str, Any] = {"focus": _clean_line(card.get("focus"), "focus")}
    for name, (lo, hi) in CARD_LIMITS.items():
        items = card.get(name, [])
        if isinstance(items, str) or not isinstance(items, Sequence):
            raise WorkshopError(f"{name} must be a list of one-line strings")
        lines = [_clean_line(v, f"{name}[{i}]") for i, v in enumerate(items)]
        if not lo <= len(lines) <= hi:
            raise WorkshopError(f"{name} needs {lo}..{hi} entries, got {len(lines)}")
        if len(set(lines)) != len(lines):
            raise WorkshopError(f"{name} has duplicate entries")
        out[name] = lines
    return out


def card_invariants(card: Mapping[str, Any]) -> list[str]:
    c = validate_card(card)
    inv = [f"orientation:schema={CARD_SCHEMA}", f"orientation:focus={c['focus']}"]
    for name, prefix in _CARD_PREFIX.items():
        inv += [f"orientation:{prefix}={v}" for v in c[name]]
    return inv


def _parse_card(invariants: Sequence[str]) -> dict[str, Any]:
    if not invariants or invariants[0] != f"orientation:schema={CARD_SCHEMA}":
        raise WorkshopError(f"{ORIENTATION_ID} has no {CARD_SCHEMA} header")
    card: dict[str, Any] = {"focus": None, **{k: [] for k in CARD_LIMITS}}
    by_prefix = {v: k for k, v in _CARD_PREFIX.items()}
    for line in invariants[1:]:
        m = re.fullmatch(r"orientation:([a-z_]+)=(.*)", line, re.DOTALL)
        if m is None:
            raise WorkshopError(f"{ORIENTATION_ID} has an unknown invariant {line[:80]!r}")
        key, value = m.group(1), m.group(2)
        if key == "focus" and card["focus"] is None:
            card["focus"] = value
        elif key in by_prefix:
            card[by_prefix[key]].append(value)
        else:
            raise WorkshopError(f"{ORIENTATION_ID} has an unknown or repeated field {key!r}")
    return validate_card(card)


def orientation_init(ws: SkillWorkspace, card: Mapping[str, Any], *, human_confirm: bool,
                     approver: str = "human") -> dict[str, Any]:
    """Create the first live Orientation Card. Needs an explicit human confirmation, like every later change."""
    if human_confirm is not True:
        raise OrientationGateError("orientation init writes the live card: it needs --human-confirm")
    inv = card_invariants(card)
    ws.init()
    path = ws.path_for(ORIENTATION_ID)
    if os.path.lexists(path):
        raise OrientationGateError(f"{ORIENTATION_ID} already exists: change it with propose + approve")
    cart = create_cartridge(
        ren={"cartridge_id": ORIENTATION_ID, "domain": WORKSHOP_DOMAIN, "schema_version": "1.0", "long_count": 0},
        isnad=ws.isnad(f"human-approved orientation ({_clean_line(approver, 'approver')})"), core_invariants=inv,
        state_vector={"flags_8bit": 0, "unknown_slots": []})
    create_live(path, serialize_cartridge(cart), ws.ledger_path, ws.long_count(),
                {"stage": "sol.workshop.orientation", "cartridge_id": ORIENTATION_ID, "approval": "human_confirm"},
                validate_new=parse_cartridge_bytes, lock_timeout=ws.lock_timeout)
    _append(ws, "workshop_orientation_init", {"core_checksum": cart["core_checksum"], "approver": approver})
    return load_orientation(ws)


def load_orientation(ws: SkillWorkspace) -> dict[str, Any]:
    """The live card, Pluto-verified (``verify_live`` + Saturn checksum on the same bytes)."""
    path = ws.path_for(ORIENTATION_ID)
    if not os.path.lexists(path):
        raise OrientationGateError("no Orientation Card: run `orientation init ... --human-confirm` first")
    try:
        cart, sha = mount_verified(path, ws.ledger_path, lock_timeout=ws.lock_timeout)
    except (IndraError, IntegrityError, OSError) as e:
        raise OrientationGateError(f"the Orientation Card failed verification: {type(e).__name__}: {e}") from e
    if cart["ren"]["cartridge_id"] != ORIENTATION_ID or cart["ren"]["domain"] != WORKSHOP_DOMAIN:
        raise OrientationGateError(f"{path} is not the {ORIENTATION_ID} cartridge")
    return {"cartridge_id": ORIENTATION_ID, "core_checksum": cart["core_checksum"], "file_sha256": sha,
            "long_count": cart["ren"]["long_count"], "card": _parse_card(cart["core_invariants"])}


def _proposal_path(ws: SkillWorkspace, pid: str) -> str:
    if not isinstance(pid, str) or _PID_RE.fullmatch(pid) is None:
        raise OrientationGateError(f"not a proposal id (24 lowercase hex): {pid!r}")
    return _wdir(ws, "proposals", f"{pid}.json")


def _approval_path(ws: SkillWorkspace, pid: str) -> str:
    _proposal_path(ws, pid)
    return _wdir(ws, "approvals", f"{pid}.json")


def _utf8_len(text: str, where: str = "text") -> int:
    """UTF-8 encoded length in bytes. Text that is not strictly UTF-8 encodable (a lone surrogate) is refused here,
    during validation, because every later write (``canonical_json_bytes``) would refuse it after the start marker."""
    try:
        return len(text.encode("utf-8"))
    except UnicodeEncodeError as e:
        raise WorkshopError(f"{where} is not valid UTF-8 text ({e.reason})") from None


def card_diff(old: Mapping[str, Any], new: Mapping[str, Any]) -> list[str]:
    """Line-level change between two cards: ``- field: line`` removed, ``+ field: line`` added (in card order), and
    ``~ field: line (order i -> j among kept lines)`` for every kept line whose rank among the lines present in both
    cards changed (Phase 8: a proposal that only reorders lines changes the card's checksum, so it must not render as
    "no change"; the rank is counted among kept lines, so a marked line never shows ``n -> n``)."""
    out: list[str] = []
    for name in ("focus", *CARD_LIMITS):
        a = [old[name]] if name == "focus" else list(old[name])
        b = [new[name]] if name == "focus" else list(new[name])
        out += [f"- {name}: {v}" for v in a if v not in b] + [f"+ {name}: {v}" for v in b if v not in a]
        kept_a = [v for v in a if v in b]
        kept_b = [v for v in b if v in a]
        if kept_a != kept_b:                     # card lines are unique per field (validate_card), so index() is exact
            out += [f"~ {name}: {v} (order {kept_a.index(v) + 1} -> {i + 1} among kept lines)"
                    for i, v in enumerate(kept_b) if kept_a[i] != v]
    return out


def propose_orientation(ws: SkillWorkspace, card: Mapping[str, Any], *, source: str, reason: str) -> dict[str, Any]:
    """Write an immutable proposal with status ``pending_human_approval``. It never touches the live card."""
    if source not in ("human", "debrief"):
        raise WorkshopError("source must be 'human' or 'debrief'")
    live = load_orientation(ws)
    inv = card_invariants(card)
    _separation_audit_windows(ws, [*inv, reason], "orientation proposal")
    body = {"schema": PROPOSAL_SCHEMA, "status": PENDING, "source": source, "reason": _clean_line(reason, "reason"),
            "base_core_checksum": live["core_checksum"], "proposed_card": validate_card(card),
            "proposed_core_checksum": compute_core_checksum(inv), "created_utc": utc_now()}
    pid = sha256_hex(canonical_json_bytes(body))[:24]
    _write_json_exclusive(_proposal_path(ws, pid), {"proposal_id": pid, **body})
    _append(ws, "workshop_orientation_proposed", {"proposal_id": pid, "source": source,
                                                  "base_core_checksum": live["core_checksum"],
                                                  "proposed_core_checksum": body["proposed_core_checksum"]})
    return {"proposal_id": pid, **body}


def _load_proposal(ws: SkillWorkspace, pid: str) -> dict[str, Any]:
    path = _proposal_path(ws, pid)
    if not os.path.lexists(path):
        raise OrientationGateError(f"unknown orientation proposal {pid}")
    obj = _read_json(path, where="orientation proposal")
    if not isinstance(obj, dict) or obj.get("proposal_id") != pid or obj.get("schema") != PROPOSAL_SCHEMA:
        raise OrientationGateError(f"proposal {pid} is malformed")
    body = {k: v for k, v in obj.items() if k != "proposal_id"}
    if sha256_hex(canonical_json_bytes(body))[:24] != pid or body.get("status") != PENDING:
        raise OrientationGateError(f"proposal {pid} does not hash to its id (edited after it was written)")
    return obj


def proposal_status(ws: SkillWorkspace, pid: str) -> dict[str, Any]:
    """``pending_human_approval`` | ``approved`` | ``stale`` (its base core is no longer the live card)."""
    prop = _load_proposal(ws, pid)
    apath = _approval_path(ws, pid)
    if os.path.lexists(apath):
        rec = _read_json(apath, where="orientation approval")
        if not isinstance(rec, dict) or rec.get("proposal_id") != pid or rec.get("schema") != APPROVAL_SCHEMA:
            raise OrientationGateError(f"approval record for {pid} is malformed")
        if (rec.get("new_core_checksum") != prop["proposed_core_checksum"]
                or rec.get("prior_core_checksum") != prop["base_core_checksum"]
                or not _approval_on_ledger(ws, pid, str(rec.get("new_core_checksum")))):
            raise OrientationGateError(f"approval record for {pid} does not match its proposal and the ledger")
        return {"proposal_id": pid, "status": APPROVED, "approval": rec, "proposal": prop}
    live = load_orientation(ws)
    st = PENDING if prop["base_core_checksum"] == live["core_checksum"] else STALE
    return {"proposal_id": pid, "status": st, "approval": None, "proposal": prop}


def _approval_on_ledger(ws: SkillWorkspace, pid: str, new_core: str) -> bool:
    found: list[bool] = []

    def visit(row: Any) -> None:
        p = row["payload"]
        if (row["event_type"] == "honest_null" and p.get("stage") == WORKSHOP_STAGE
                and p.get("kind") == "workshop_orientation_approved" and p.get("proposal_id") == pid
                and p.get("new_core_checksum") == new_core):
            found.append(True)

    verify_chain(ws.ledger_path, lock_timeout=ws.lock_timeout, visit=visit)
    return bool(found)


def list_proposals(ws: SkillWorkspace) -> list[dict[str, Any]]:
    d = _wdir(ws, "proposals")
    if not os.path.isdir(d):
        return []
    out = []
    for name in sorted(os.listdir(d)):
        if name.endswith(".json") and _PID_RE.fullmatch(name[:-5]):
            st = proposal_status(ws, name[:-5])
            prop = st["proposal"]
            entry = {"proposal_id": st["proposal_id"], "status": st["status"], "source": prop["source"],
                     "reason": prop["reason"], "base_core_checksum": prop["base_core_checksum"],
                     "proposed_core_checksum": prop["proposed_core_checksum"]}
            if st["status"] == PENDING:
                entry["changes"] = card_diff(load_orientation(ws)["card"], prop["proposed_card"])
            out.append(entry)
    return out


def approve_orientation(ws: SkillWorkspace, pid: str, *, human_confirm: bool, approver: str = "human"
                        ) -> dict[str, Any]:
    """Apply a pending proposal to the live card. Refused without ``human_confirm=True`` or when stale."""
    if human_confirm is not True:
        raise OrientationGateError("approving an orientation change needs an explicit --human-confirm")
    st = proposal_status(ws, pid)
    if st["status"] != PENDING:
        raise OrientationGateError(f"proposal {pid} is {st['status']}, not {PENDING}")
    prop = st["proposal"]
    path = ws.path_for(ORIENTATION_ID)
    cart, sha = mount_verified(path, ws.ledger_path, lock_timeout=ws.lock_timeout)
    if cart["core_checksum"] != prop["base_core_checksum"]:
        raise OrientationGateError(f"proposal {pid} is stale: the live card changed since it was proposed")
    inv = card_invariants(prop["proposed_card"])
    if compute_core_checksum(inv) != prop["proposed_core_checksum"]:
        raise OrientationGateError(f"proposal {pid}: the proposed card does not reproduce its recorded checksum")
    changes = card_diff(_parse_card(cart["core_invariants"]), prop["proposed_card"])
    evolved = evolve_core(cart, inv, ws.isnad(f"human-approved orientation ({_clean_line(approver, 'approver')})"))
    evolved["commentary_log"].append({"long_count": evolved["ren"]["long_count"], "type": "audit",
                                      "note": f"orientation proposal {pid} approved by {approver} (--human-confirm)"})
    validate_cartridge(evolved)
    archive_and_replace(path, serialize_cartridge(evolved), ws.ledger_path, ws.long_count(),
                        {"stage": "sol.workshop.orientation", "proposal_id": pid, "approval": "human_confirm"},
                        archive_dir=ws.vault_dir, transition_event="cartridge_evolved",
                        validate_new=parse_cartridge_bytes, lock_timeout=ws.lock_timeout, expected_prior_sha256=sha)
    rec = {"schema": APPROVAL_SCHEMA, "proposal_id": pid, "approver": approver, "approved_utc": utc_now(),
           "prior_core_checksum": cart["core_checksum"], "new_core_checksum": evolved["core_checksum"]}
    _append(ws, "workshop_orientation_approved", {k: v for k, v in rec.items() if k != "schema"})
    _write_json_exclusive(_approval_path(ws, pid), rec)        # after the ledger row it is cross-checked against
    return {"approval": rec, "changes": changes, "orientation": load_orientation(ws)}


# ============================================================================================== present-state lock
def _symbol_line(text: str, symbol: str, python: bool) -> int | None:
    if python:
        rx = re.compile(rf"^[ \t]*(?:async[ \t]+def|def|class)[ \t]+{re.escape(symbol)}\b|"
                        rf"^{re.escape(symbol)}[ \t]*(?::[^=\n]*)?=", re.MULTILINE)
    else:
        rx = re.compile(rf"(?<![\w]){re.escape(symbol)}(?![\w])")
    m = rx.search(text)
    return None if m is None else text.count("\n", 0, m.start()) + 1


def resolve_refs(repo: str, refs: Sequence[str]) -> list[dict[str, Any]]:
    """Present-State Lock for repository references ``path`` or ``path::symbol`` (all must exist NOW)."""
    root = os.path.realpath(repo)
    if not os.path.isdir(root):
        raise PresentStateError(f"repository root {repo!r} is not a directory")
    if len(refs) > MAX_REFS:
        raise PresentStateError(f"{len(refs)} references exceed the {MAX_REFS} cap")
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    for raw in refs:
        if not isinstance(raw, str) or not raw.strip():
            raise PresentStateError("an empty repository reference")
        path, _, symbol = raw.strip().partition("::")
        rel = path.replace("\\", "/")
        if os.path.splitdrive(path)[0] or os.path.isabs(path) or rel.startswith("../") or "/../" in f"/{rel}":
            raise PresentStateError(f"reference {raw!r} must be a path inside the repository")
        full = os.path.realpath(os.path.join(root, rel))
        try:
            inside = os.path.commonpath([root, full]) == root
        except ValueError:                       # e.g. a different drive on Windows
            inside = False
        if not inside:
            raise PresentStateError(f"reference {raw!r} resolves outside the repository")
        if not os.path.isfile(full):
            raise PresentStateError(f"reference {raw!r}: no such file in the present repository state")
        try:
            data = read_regular_bytes(full, max_bytes=8 << 20)
        except (OSError, IntegrityError) as e:
            raise PresentStateError(f"reference {raw!r}: unreadable ({type(e).__name__}: {e})") from e
        entry: dict[str, Any] = {"path": os.path.relpath(full, root).replace("\\", "/"), "sha256": sha256_hex(data)}
        if symbol:
            if _SYMBOL_RE.fullmatch(symbol) is None:
                raise PresentStateError(f"reference {raw!r}: {symbol!r} is not an identifier")
            line = _symbol_line(data.decode("utf-8", "replace"), symbol, full.endswith(".py"))
            if line is None:
                raise PresentStateError(f"reference {raw!r}: symbol {symbol!r} is not defined in {entry['path']}")
            entry.update(symbol=symbol, line=line)
        key = f"{entry['path']}::{symbol}"
        if key not in seen:
            seen.add(key)
            out.append(entry)
    return out


def refs_in_text(text: str) -> list[str]:
    return [m.group(1) + (f"::{m.group(2)}" if m.group(2) else "") for m in _REF_IN_TEXT_RE.finditer(text)]


# ============================================================================================== cold archive
def _norm(text: str) -> str:
    return " ".join(text.split())


def shared_windows(haystack: str, transcript: str, width: int = COLD_WINDOW_CHARS) -> int:
    """How many ``width``-character windows of ``transcript`` (whitespace-normalised) occur in ``haystack``."""
    h, t = _norm(haystack), _norm(transcript)
    if len(h) < width or len(t) < width:
        return 0
    windows = {h[i:i + width] for i in range(len(h) - width + 1)}
    return sum(1 for i in range(len(t) - width + 1) if t[i:i + width] in windows)


def _archive_transcript(ws: SkillWorkspace, *, session_id: str, task_id: str, source: str, text: str
                        ) -> dict[str, Any]:
    blob = canonical_json_bytes({"schema": COLD_SCHEMA, "session_id": session_id, "task_id": task_id,
                                 "source": source, "text": text}) + b"\n"
    digest = sha256_hex(blob)
    path = mc.cold_archive_path(ws, digest)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    try:
        create_exclusive(path, blob)
    except FileExistsError:
        if sha256_hex(read_regular_bytes(path, max_bytes=1 << 22)) != digest:
            raise ColdLeakError(f"cold archive {path} exists with different bytes (tampered)") from None
    return {"sha256": digest, "bytes": len(blob), "source": source}


def cold_transcripts(ws: SkillWorkspace) -> list[tuple[str, str]]:
    """``(sha256, text)`` of every workshop failure transcript in the cold archive (hash re-verified on read)."""
    d = os.path.join(ws.root, "pluto", "cold")
    if not os.path.isdir(d):
        return []
    out = []
    for name in sorted(os.listdir(d)):
        if not (name.endswith(".json") and _HEX64_RE.fullmatch(name[:-5])):
            continue
        data = mc.read_cold_archive(ws, name[:-5])
        try:
            obj = strict_json_loads(data, "cold archive")
        except IntegrityError:
            continue
        if isinstance(obj, dict) and obj.get("schema") == COLD_SCHEMA and isinstance(obj.get("text"), str):
            out.append((name[:-5], obj["text"]))
    return out


def _string_leaves(obj: object) -> list[str]:
    out: list[str] = []

    def walk(v: object) -> None:
        if isinstance(v, str):
            out.append(v)
        elif isinstance(v, Mapping):
            for x in v.values():
                walk(x)
        elif isinstance(v, (list, tuple)):
            for x in v:
                walk(x)

    walk(obj)
    return out


def _separation_audit(ws: SkillWorkspace, texts: Sequence[str], where: str) -> dict[str, Any]:
    """Raise ``ColdLeakError`` unless ``texts`` carry no diagnostic marker and no cold transcript window."""
    for i, t in enumerate(texts):
        try:
            mc.check_cold_separation(t, f"{where}[{i}]")
        except mc.ColdArchiveError as e:
            raise ColdLeakError(str(e)) from e
    joined = "\n".join(texts)
    cold = cold_transcripts(ws)
    hits = {digest[:12]: n for digest, text in cold if (n := shared_windows(joined, text))}
    if hits:
        raise ColdLeakError(f"{where}: cold-archived failure transcript text reached the output "
                            f"({sum(hits.values())} shared {COLD_WINDOW_CHARS}-char windows from {sorted(hits)})")
    return {"diagnostic_markers": 0, "cold_transcripts_scanned": len(cold), "shared_windows": 0,
            "window_chars": COLD_WINDOW_CHARS}


# ============================================================================================== boot
def _hier_router(ws: SkillWorkspace) -> HierarchicalMetaRouter:
    return HierarchicalMetaRouter(ws, lexicon=WORKSHOP_CUE_LEXICON)


def _render_prompt(orient: Mapping[str, Any], skill: Mapping[str, Any] | None, refs: Sequence[Mapping[str, Any]],
                   head: str | None, task: str) -> str:
    c = orient["card"]
    lines = ["# Sol Living Workshop - boot packet", "",
             "You are a stateless worker. Use only what is written below; nothing from any earlier session is "
             "available to you, and nothing here is a record of earlier mistakes.", "",
             f"## Orientation (human-approved, card {orient['core_checksum'][:12]})", "", f"Focus: {c['focus']}", ""]
    for title, name in (("Priorities", "priorities"), ("Guardrails", "guardrails"), ("Stop rules", "stop_rules"),
                        ("Fork rules", "fork_rules")):
        if c[name]:
            lines += [f"{title}:"] + [f"- {v}" for v in c[name]] + [""]
    if skill is not None and skill["rules"]:
        lines += [f"## Verified skill memory ({skill['cartridge_id']}, core {skill['core_checksum'][:12]})", ""]
        lines += [f"- RULE: {r}" for r in skill["rules"]] + [""]
    else:
        lines += ["## Verified skill memory", "", "No verified skill memory matches this task yet.", ""]
    if refs:
        lines += [f"## Verified repository references (present state{f' at {head[:12]}' if head else ''})", ""]
        for r in refs:
            sym = f", `{r['symbol']}` defined at line {r['line']}" if "symbol" in r else ""
            lines.append(f"- `{r['path']}` (sha256 {r['sha256'][:12]}{sym})")
        lines.append("")
    lines += ["## Task", "", task.strip(), ""]
    return "\n".join(lines)


def boot(ws: SkillWorkspace, task: str, *, target: str = "claude", repo: str = ".", refs: Sequence[str] = (),
         session_id: str | None = None, proposal_id: str | None = None, out_dir: str | None = None,
         window_tokens: int | None = None, output_tokens: int | None = None) -> dict[str, Any]:
    """Veiled session boot. Returns ``{packet, prompt, packet_path, prompt_path, packet_sha256}``."""
    if target not in TARGETS:
        raise WorkshopError(f"target must be one of {sorted(TARGETS)}")
    if not isinstance(task, str) or not task.strip() or len(task) > MAX_TASK_CHARS:
        raise WorkshopError(f"task must be 1..{MAX_TASK_CHARS} characters")
    task = task.strip()
    if proposal_id is not None:
        st = proposal_status(ws, proposal_id)
        if st["status"] != APPROVED:
            raise OrientationGateError(f"boot refused: orientation proposal {proposal_id} is {st['status']}; only a "
                                       "human-approved proposal (approve --human-confirm) may be booted")
    orient = load_orientation(ws)
    if proposal_id is not None and orient["core_checksum"] != st["approval"]["new_core_checksum"]:
        raise OrientationGateError(f"boot refused: approved proposal {proposal_id} is not the live card any more")
    try:
        mc.check_cold_separation(task, "task")
    except mc.ColdArchiveError as e:
        raise ColdLeakError(f"{e}; put raw failure text into a session log for debrief, not into a boot task") from e
    verified_refs = resolve_refs(repo, [*refs, *refs_in_text(task)])
    head = _repo_head(repo)
    window, out_t = TARGETS[target]
    window = window_tokens if window_tokens is not None else window
    out_t = output_tokens if output_tokens is not None else out_t
    ka = Ka(max_tokens=window, context_window_tokens=window, max_output_tokens=out_t, max_cost=1.0, timeout_s=1.0)

    ws.init()
    router = _hier_router(ws)
    try:
        snap = router.snapshot()
        hd = router.route(task, snapshot=snap)
    except (mc.MetaCartridgeError, BlindRouteError, EvolveError, IndraError, OSError) as e:
        raise PresentStateError(f"the skill hierarchy failed its Present-State Lock: {type(e).__name__}: {e}") from e
    if hd.predicted_cartridge == MA_REFUSED:
        raise MaBudgetError(f"routing mount refused by the Ma guard: {hd.decision.reason}")
    skill: dict[str, Any] | None = None
    if hd.decision.key is not None:
        mounted = route_skill_cartridge(ws, hd.decision.key)
        view = snap.views.get(mounted.key.cartridge_id)
        if view is None or view.core_checksum != mounted.cartridge["core_checksum"]:
            raise PresentStateError(f"{mounted.key.cartridge_id} changed between the routing snapshot and the mount")
        skill = {"cartridge_id": mounted.key.cartridge_id, "key": mounted.key.label(),
                 "core_checksum": mounted.cartridge["core_checksum"], "rules": list(mounted.rules)}
    prompt = _render_prompt(orient, skill, verified_refs, head, task)
    tokens = estimate_tokens(prompt)
    failures, ratio = check_ma_headroom(tokens, ka)
    if failures:
        raise MaBudgetError(f"boot packet refused by the Ma guard ({target}): " + "; ".join(failures))
    sid = session_id if session_id is not None else "s" + sha256_hex(f"{task}\n{utc_now()}".encode())[:12]
    if _SESSION_RE.fullmatch(sid) is None:
        raise WorkshopError(f"session id {sid!r} must match {_SESSION_RE.pattern}")
    metas = {m: snap.metas[m] for m in hd.selected_metas}
    packet: dict[str, Any] = {
        "schema": BOOT_SCHEMA, "session_id": sid, "created_utc": utc_now(), "target": target,
        "task": {"text": task, "sha256": sha256_hex(task.encode("utf-8"))},
        "orientation": {"cartridge_id": ORIENTATION_ID, "core_checksum": orient["core_checksum"],
                        "file_sha256": orient["file_sha256"], **orient["card"]},
        "route": {"method": hd.decision.method, "predicted_cartridge": hd.predicted_cartridge,
                  "reason": hd.decision.reason, "task_cues": list(hd.decision.task_cues),
                  "selected_metas": [{"cartridge_id": k, "core_checksum": v.core_checksum} for k, v in metas.items()],
                  "meta_scores": dict(hd.meta_scores), "ambiguous": hd.ambiguous,
                  "routing_mount": hd.mount.as_json(), "registered_metas": len(snap.metas),
                  "verified_skill_children": len(snap.views),
                  "skill_index_sha256": snap.skill_index_sha256, "meta_index_sha256": snap.meta_index_sha256},
        "mounted_skill": skill,
        "present_state": {"repo_head": head, "refs": verified_refs},
        "budget": {"target": target, "window_tokens": window, "max_output_tokens": out_t, "prompt_tokens": tokens,
                   "free_headroom_ratio": round(ratio, 4), "min_free_headroom_ratio": 0.30, "ok": True,
                   "estimator": "earth.expand.estimate_tokens = ceil(utf8 bytes / 3)"},
        "prompt_sha256": sha256_hex(prompt.encode("utf-8")),
    }
    packet["cold_archive_separation"] = _separation_audit(ws, [prompt, *_string_leaves(packet)], "boot packet")
    data = canonical_json_bytes(packet)
    psha = sha256_hex(data)
    record = _wdir(ws, "boots", f"{psha}.json")
    if not os.path.lexists(record):
        _write_json_exclusive(record, packet)
    out = out_dir or _wdir(ws, "sessions", sid)
    os.makedirs(out, exist_ok=True)
    ppath, mpath = os.path.join(out, "boot_packet.json"), os.path.join(out, "boot_prompt.md")
    _write_text(ppath, json.dumps(packet, indent=1, sort_keys=True, ensure_ascii=False) + "\n")
    _write_text(mpath, prompt)
    _append(ws, "workshop_boot", {"session_id": sid, "packet_sha256": psha, "target": target,
                                  "route_method": hd.decision.method, "predicted_cartridge": hd.predicted_cartridge,
                                  "prompt_tokens": tokens, "free_headroom_ratio": round(ratio, 4),
                                  "orientation_core_checksum": orient["core_checksum"]})
    return {"packet": packet, "prompt": prompt, "packet_sha256": psha, "packet_path": ppath, "prompt_path": mpath}


def _load_boot(ws: SkillWorkspace, psha: str) -> dict[str, Any]:
    if not isinstance(psha, str) or _HEX64_RE.fullmatch(psha) is None:
        raise WorkshopError("boot_packet_sha256 must be 64 lowercase hex")
    path = _wdir(ws, "boots", f"{psha}.json")
    if not os.path.lexists(path):
        raise PresentStateError(f"no boot record {psha[:12]}… in this workspace")
    obj = _read_json(path, where="boot record")
    if not isinstance(obj, dict) or sha256_hex(canonical_json_bytes(obj)) != psha:
        raise PresentStateError(f"boot record {psha[:12]}… does not hash to its name (tampered)")
    return obj


# ============================================================================================== debrief
@dataclass(frozen=True)
class _Task:
    task_id: str
    contract_family: str
    workflow_id: str


Referee = Callable[[ReviewContext], VoiceVerdict]
Advisor = Callable[[AdvisoryContext], VoiceVerdict]


def _int(v: object, where: str, lo: int = 0, hi: int = 1 << 30) -> int:
    if type(v) is not int or not lo <= v <= hi:
        raise WorkshopError(f"{where} must be an int in [{lo}, {hi}]")
    return v


def _validate_session(log: object) -> dict[str, Any]:
    if not isinstance(log, dict) or log.get("schema") != SESSION_SCHEMA:
        raise WorkshopError(f"session log must be a JSON object with schema {SESSION_SCHEMA!r}")
    allowed = {"schema", "boot_packet_sha256", "attempts", "candidate_invariants", "failure_transcripts",
               "friction", "orientation_suggestion", "worker", "notes"}
    extra = set(log) - allowed
    if extra:
        raise WorkshopError(f"unknown session log field(s) {sorted(extra)}")
    attempts = log.get("attempts")
    if not isinstance(attempts, list) or not 1 <= len(attempts) <= MAX_ATTEMPTS:
        raise WorkshopError(f"attempts must be a list of 1..{MAX_ATTEMPTS}")
    seen = set()
    for i, a in enumerate(attempts):
        if not isinstance(a, dict) or type(a.get("passed")) is not bool:
            raise WorkshopError(f"attempts[{i}] needs a bool 'passed'")
        n = _int(a.get("n"), f"attempts[{i}].n", 1, MAX_ATTEMPTS)
        if n in seen:
            raise WorkshopError(f"attempts[{i}].n repeats {n}")
        seen.add(n)
        total = _int(a.get("checks_total"), f"attempts[{i}].checks_total", 0, 1 << 20)
        _int(a.get("checks_passed"), f"attempts[{i}].checks_passed", 0, total)
        if not isinstance(a.get("transcript", ""), str) or not isinstance(a.get("failures", []), list):
            raise WorkshopError(f"attempts[{i}]: transcript must be text and failures a list")
        if _utf8_len(a.get("transcript", ""), f"attempts[{i}].transcript") > MAX_TRANSCRIPT_BYTES:
            raise WorkshopError(f"attempts[{i}].transcript is longer than {MAX_TRANSCRIPT_BYTES} UTF-8 bytes")
    groups = log.get("candidate_invariants", [])
    if not isinstance(groups, list) or len(groups) > MAX_CANDIDATE_GROUPS:
        raise WorkshopError(f"candidate_invariants must be a list of at most {MAX_CANDIDATE_GROUPS}")
    for i, g in enumerate(groups):
        if not isinstance(g, dict) or not isinstance(g.get("rules"), list):
            raise WorkshopError(f"candidate_invariants[{i}] needs a 'rules' list")
        _int(g.get("evidence_attempt"), f"candidate_invariants[{i}].evidence_attempt", 1, MAX_ATTEMPTS)
    ft = log.get("failure_transcripts", [])
    if not isinstance(ft, list) or not all(isinstance(t, str) and _utf8_len(t, "failure_transcripts[]")
                                           <= MAX_TRANSCRIPT_BYTES for t in ft):
        raise WorkshopError(f"failure_transcripts must be a list of text of at most {MAX_TRANSCRIPT_BYTES} UTF-8 bytes")
    sug = log.get("orientation_suggestion")
    if sug is not None:
        if not isinstance(sug, dict) or not isinstance(sug.get("card"), dict) or set(sug) - {"card", "reason"}:
            raise WorkshopError("orientation_suggestion must be {card: {...}, reason: text}")
        validate_card(sug["card"])
        if sug.get("reason") is not None:
            _clean_line(sug["reason"], "orientation_suggestion.reason")
    fr = log.get("friction", {})
    if not isinstance(fr, dict) or set(fr) - set(FRICTION_MAP):
        raise WorkshopError(f"friction must be an object with keys from {sorted(FRICTION_MAP)}")
    for k, v in fr.items():
        _int(v, f"friction.{k}", 0, 1 << 20)
    return log


def _promote(ws: SkillWorkspace, key: SkillKey, rules: Sequence[str], note: str) -> tuple[str, str]:
    mounted = route_skill_cartridge(ws, key)
    evolved = evolve_core(mounted.cartridge, [*mounted.cartridge["core_invariants"], *[f"rule: {r}" for r in rules]],
                          ws.isnad("sol.workshop.debrief (verified pass + mars + chorus)"))
    evolved["commentary_log"].append({"long_count": evolved["ren"]["long_count"], "type": "kintsugi_regression",
                                      "note": note})
    validate_cartridge(evolved)
    archive_and_replace(mounted.path, serialize_cartridge(evolved), ws.ledger_path, ws.long_count(),
                        {"stage": "sol.workshop.promote", "cartridge_id": key.cartridge_id, "rules": list(rules)},
                        archive_dir=ws.vault_dir, transition_event="cartridge_evolved",
                        validate_new=parse_cartridge_bytes, lock_timeout=ws.lock_timeout,
                        expected_prior_sha256=mounted.file_sha256)
    _evolve._rebind_index(ws, key, evolved["core_checksum"])     # same re-bind the Phase 4 promotion path uses
    return mounted.cartridge["core_checksum"], evolved["core_checksum"]


def _live_core(ws: SkillWorkspace, cid: str, index: mc.RegistryIndex) -> str:
    if cid.startswith("skill."):
        return mc.skill_view(ws, cid, index)[0].core_checksum
    return mc._mount_meta_raw(ws, mc.MetaKey(cid[len("meta."):]))[0]["core_checksum"]


def _refresh_parents(ws: SkillWorkspace, skill_id: str) -> list[dict[str, Any]]:
    """Refresh every Meta-Cartridge above ``skill_id`` (deepest first); build ``meta.wNN`` when it has no parent."""
    parsed = []
    for k in mc.registered_metas(ws):
        cart, _ = mc._mount_meta_raw(ws, k)
        p = mc._parse_meta(cart, k)
        parsed.append((p["depth"], k, [c.cartridge_id for c in p["children"]]))
    changed = {skill_id}
    out: list[dict[str, Any]] = []
    for _, k, kids in sorted(parsed, key=lambda t: (t[0], t[1].name)):
        if not changed & set(kids):
            continue
        index = mc.skill_index(ws)
        view = mc.refresh_meta_cartridge(ws, k, [mc.ChildRef(c, _live_core(ws, c, index)) for c in kids])
        changed.add(k.cartridge_id)
        out.append({"meta": k.cartridge_id, "action": "refreshed", "core_checksum": view.core_checksum})
    if not out:
        names = {k.name for k in mc.registered_metas(ws)}
        n = 1
        while f"w{n:02d}" in names:
            n += 1
        index = mc.skill_index(ws)
        view = mc.build_meta_cartridge(ws, mc.MetaKey(f"w{n:02d}"),
                                       [mc.ChildRef(skill_id, _live_core(ws, skill_id, index))])
        out.append({"meta": view.key.cartridge_id, "action": "built", "core_checksum": view.core_checksum})
    return out


def _mana(ws: SkillWorkspace) -> Mana:
    return evaluate_mana(ws.ledger_path, lock_timeout=ws.lock_timeout, friction_brake_mode=True)


def _mana_json(m: Mana) -> dict[str, Any]:
    return {"tier": m.tier, "name": m.name, "state": m.state, "slowdown": m.slowdown, "streak": m.streak,
            "earned_tier": m.earned_tier, "head_seq": m.head_seq, "rationale": m.rationale}


def debrief(ws: SkillWorkspace, session_log: Mapping[str, Any], *, referee: Referee | None = None,
            advisor: Advisor | None = None, out_dir: str | None = None) -> dict[str, Any]:
    """Lifted-veil consolidation of one booted session (see the module docstring). Debriefs a packet at most once."""
    log = _validate_session(dict(session_log))           # the whole log is validated before anything is written
    psha = log.get("boot_packet_sha256")
    packet = _load_boot(ws, str(psha))
    started = _wdir(ws, "debriefs", f"{psha}.started")
    try:
        _write_json_exclusive(started, {"boot_packet_sha256": psha, "started_utc": utc_now()})
    except FileExistsError:
        raise WorkshopError(f"boot packet {psha[:12]}… was already debriefed (or a debrief was interrupted: see "
                            f"workshop/debriefs/{psha[:12]}…failed.json if present, and inspect by hand)") from None
    try:
        return _debrief_run(ws, log, packet, str(psha), referee=referee, advisor=advisor, out_dir=out_dir)
    except BaseException as e:
        try:                                     # leave a record of how far it got; the error still propagates
            _write_json_exclusive(_wdir(ws, "debriefs", f"{psha}.failed.json"),
                                  {"boot_packet_sha256": psha, "failed_utc": utc_now(), "error": type(e).__name__,
                                   "detail": str(e)[:500]})
        except OSError:
            pass
        raise


def _debrief_run(ws: SkillWorkspace, log: Mapping[str, Any], packet: Mapping[str, Any], psha: str, *,
                 referee: Referee | None, advisor: Advisor | None, out_dir: str | None) -> dict[str, Any]:
    sid, task_text = packet["session_id"], packet["task"]["text"]
    task_id = "w" + packet["task"]["sha256"][:10]
    attempts = sorted(log["attempts"], key=lambda a: a["n"])
    by_n = {a["n"]: a for a in attempts}
    mana_before = _mana(ws)                      # read before this debrief writes any friction or outcome row

    # 1. cold archive: raw failure transcripts leave the active path; only hashes travel further
    transcripts: list[tuple[str, str]] = []
    for a in attempts:
        if not a["passed"] and a.get("transcript", "").strip():
            transcripts.append((f"attempt {a['n']}", a["transcript"]))
    transcripts += [(f"failure_transcripts[{i}]", t) for i, t in enumerate(log.get("failure_transcripts", []))
                    if t.strip()]
    cold = [_archive_transcript(ws, session_id=sid, task_id=task_id, source=src, text=t) for src, t in transcripts]
    if cold:
        _append(ws, "workshop_cold_archived", {"session_id": sid, "task_id": task_id,
                                               "cold_archive": [{"sha256": c["sha256"], "bytes": c["bytes"]}
                                                                for c in cold]})
    raw_texts = [t for _, t in transcripts]
    failures = [f for a in attempts if not a["passed"] for f in a.get("failures", [])]
    failures_text = json.dumps(failures, ensure_ascii=False, sort_keys=True, default=str) if failures else ""
    window_sources = [t for _, t in cold_transcripts(ws)] + ([failures_text] if failures_text else [])

    # 2. route target: the skill boot mounted, or a new opaque one if boot found none
    key: SkillKey | None = None
    if packet["mounted_skill"] is not None:
        fam, wf = packet["mounted_skill"]["key"].split("/", 1)
        key = SkillKey(fam, wf)
    existing = list(route_skill_cartridge(ws, key).rules) if key is not None else []
    friction_signals: list[str] = []
    results: list[dict[str, Any]] = []
    promoted: list[dict[str, Any]] = []
    metas: list[dict[str, Any]] = []
    for gi, group in enumerate(log.get("candidate_invariants", [])):
        res: dict[str, Any] = {"group": gi, "evidence_attempt": group["evidence_attempt"]}
        results.append(res)
        ev = by_n.get(group["evidence_attempt"])
        if ev is None or not ev["passed"] or ev["checks_total"] <= 0 or ev["checks_passed"] != ev["checks_total"]:
            res.update(outcome="refused_unverified", rules=["[redacted: the cited attempt did not pass all of its checks]"],
                       detail="the cited attempt did not pass all of its checks")
            _append(ws, "workshop_candidate_refused", {"session_id": sid, "reason": "unverified", "group": gi})
            continue
        try:
            rules = _evolve.validate_rules(group["rules"], existing)
        except EvolveError as e:
            res.update(outcome="refused_caps", detail=str(e)[:300])
            _append(ws, "workshop_candidate_refused", {"session_id": sid, "reason": "caps", "group": gi})
            continue
        reasons: list[str] = []
        for r in rules:
            reasons += list(check_invariant_leakage(r, [failures, raw_texts], allowed_text=task_text).reasons)
            try:
                mc.check_cold_separation(r, "candidate rule")
            except mc.ColdArchiveError as e:
                reasons.append(f"cold separation: {e}"[:200])
            if any(shared_windows(r, t) for t in window_sources):
                reasons.append(f"shares a {COLD_WINDOW_CHARS}-character window with a cold transcript or a failure "
                               "record")
        if reasons:
            res.update(outcome="mars_leakage_refused", rules=["[redacted: refused by the Mars leakage check]"],
                       reasons=len(reasons))
            _append(ws, "workshop_candidate_refused", {"session_id": sid, "reason": "mars_leakage", "group": gi,
                                                       "reasons": len(reasons)})
            continue
        res["rules"] = rules
        fam_wf = key.label().split("/", 1) if key is not None else ("unrouted", "new")
        context = ReviewContext(task_id=task_id, contract_family=fam_wf[0], workflow_id=fam_wf[1],
                                current_rules=tuple(existing), candidate_rules=tuple(rules),
                                failure_summary=tuple(dict(f) for f in failures[:4] if isinstance(f, Mapping)))
        chorus: dict[str, Any] = {"voice_b": "UNEXECUTED (not configured)", "voice_c": "UNEXECUTED (not configured)"}
        if referee is not None:
            vb = referee(context)
            chorus["voice_b"] = vb.as_json()
            if not (vb.executed and vb.approve):
                res.update(outcome="chorus_dissent", chorus=chorus)
                with open_ledger(ws.ledger_path, lock_timeout=ws.lock_timeout) as w:
                    w.append("honest_null", {"stage": "sol.evolve", "kind": "chorus_dissent", "status": "HONEST_NULL",
                                             "task_id": task_id, "workflow": f"{fam_wf[0]}/{fam_wf[1]}",
                                             "candidate_rules": rules, "dissent": [f"voice B ({vb.risk}): "
                                                                                   f"{vb.rationale}"[:600]],
                                             "summary": f"workshop debrief: voice B ({vb.risk})"[:500]},
                             long_count=w.head.long_count)
                continue
        if advisor is not None:
            vc = advisor(advisory_context_from(context, task_text))
            chorus["voice_c"] = vc.as_json()
            if not vc.approve:
                record_friction_event(ws.ledger_path, "chorus_friction_warning", task_id=task_id,
                                      summary=f"blind advisory Voice C ({vc.risk}): {vc.rationale}"[:500],
                                      lock_timeout=ws.lock_timeout)
                friction_signals.append("chorus_friction_warning")
        res["chorus"] = chorus
        if key is None:
            key, _ = BlindContractRouter(ws, consolidation_mode=True, lexicon=WORKSHOP_CUE_LEXICON
                                         ).create_cartridge(task_text)
            res["created_cartridge"] = key.cartridge_id
        note = (f"kintsugi: workshop session {sid} promoted {len(rules)} rule(s) from verified attempt "
                f"{group['evidence_attempt']}; cold archive " + (", ".join(c['sha256'][:12] for c in cold) or "none"))
        before, after = _promote(ws, key, rules, note)
        existing += rules
        res.update(outcome="promoted", cartridge_id=key.cartridge_id, core_before=before, core_after=after)
        promoted.append({"cartridge_id": key.cartridge_id, "rules": rules, "core_checksum": after})
        _append(ws, "workshop_promoted", {"session_id": sid, "cartridge_id": key.cartridge_id, "rules": rules,
                                          "core_checksum": after})
    if promoted and key is not None:
        metas = _refresh_parents(ws, key.cartridge_id)
        hierarchy = mc.verify_meta_hierarchy(ws)
    else:
        hierarchy = mc.verify_meta_hierarchy(ws) if mc.registered_metas(ws) else {"metas": 0, "verified": True}
    if key is not None and any(a["passed"] for a in attempts):
        BlindContractRouter(ws, consolidation_mode=True, lexicon=WORKSHOP_CUE_LEXICON).note_routed(
            key.cartridge_id, task_text)

    # 3. friction + Mana (Friction Velocity Brake on)
    for name, kind in FRICTION_MAP.items():
        for _ in range(min(int(log.get("friction", {}).get(name, 0)), MAX_FRICTION_PER_KIND)):
            record_friction_event(ws.ledger_path, kind, task_id=task_id, summary=f"session {sid}: {name}",
                                  lock_timeout=ws.lock_timeout)
            friction_signals.append(kind)
    tref = _Task(task_id, *(key.label().split("/", 1) if key is not None else ("workshop_unrouted", "none")))
    for a in attempts:
        att = Attempt(a["passed"], a["checks_passed"], a["checks_total"], stage="verifier")
        phase = "live" if a is attempts[0] else ("healed" if a["passed"] else "retry")
        extra = {"friction_warnings": len(friction_signals)} if a is attempts[-1] else {"friction_warnings": 0}
        record_outcome(ws, tref, att, phase=phase, extra={"workshop_session": sid, **extra})
    mana_after = _mana(ws)
    record_friction_brake(ws.ledger_path, mana_before, mana_after, context=f"workshop {sid}",
                          signals=tuple(friction_signals), lock_timeout=ws.lock_timeout)
    record_demotion(ws.ledger_path, mana_before, mana_after, context=f"workshop {sid}", lock_timeout=ws.lock_timeout)

    # 4. pending orientation proposal (never applied here)
    proposal = None
    sug = log.get("orientation_suggestion")
    if sug is not None:                          # shape and card already validated before the start marker
        proposal = propose_orientation(ws, sug["card"], source="debrief",
                                       reason=str(sug.get("reason") or f"debrief of session {sid}"))
        proposal["changes"] = card_diff(load_orientation(ws)["card"], proposal["proposed_card"])
    orient = load_orientation(ws)
    record = {"schema": DEBRIEF_SCHEMA, "session_id": sid, "boot_packet_sha256": psha, "task_id": task_id,
              "finished_utc": utc_now(),
              "attempts": [{"n": a["n"], "passed": a["passed"], "checks_passed": a["checks_passed"],
                            "checks_total": a["checks_total"]} for a in attempts],
              "cold_archive": cold, "candidates": results, "promoted": promoted, "meta_cartridges": metas,
              "hierarchy": {k: v for k, v in hierarchy.items() if k in ("metas", "skill_children", "max_depth",
                                                                         "core_checksums", "verified")},
              "friction_signals": friction_signals, "mana_before": _mana_json(mana_before),
              "mana_after": _mana_json(mana_after),
              "orientation": {"core_checksum": orient["core_checksum"], "unchanged_by_debrief": True},
              "pending_proposal": None if proposal is None else {"proposal_id": proposal["proposal_id"],
                                                                 "status": proposal["status"],
                                                                 "proposed_core_checksum":
                                                                     proposal["proposed_core_checksum"],
                                                                 "changes": proposal["changes"]}}
    report = _render_report(record, ws)
    _separation_audit_windows(ws, [report, *_string_leaves(record)], "debrief output",
                              extra=[failures_text] if failures_text else ())
    _write_json_exclusive(_wdir(ws, "debriefs", f"{psha}.json"), record)
    out = out_dir or _wdir(ws, "sessions", sid)
    os.makedirs(out, exist_ok=True)
    _write_text(os.path.join(out, "debrief_report.md"), report)
    _write_text(os.path.join(out, "debrief.json"), json.dumps(record, indent=1, sort_keys=True,
                                                              ensure_ascii=False) + "\n")
    _append(ws, "workshop_debrief", {"session_id": sid, "boot_packet_sha256": psha, "promoted": len(promoted),
                                     "cold_archived": len(cold), "proposal_id": None if proposal is None
                                     else proposal["proposal_id"]})
    return {"record": record, "report": report, "report_path": os.path.join(out, "debrief_report.md")}


def _separation_audit_windows(ws: SkillWorkspace, texts: Sequence[str], where: str,
                              extra: Sequence[str] = ()) -> None:
    """Debrief outputs may name markers like 'kintsugi' in prose; they must still carry no window of a cold transcript
    (or of ``extra`` texts such as this session's structured failure records)."""
    joined = "\n".join(texts)
    for digest, text in [*cold_transcripts(ws), *(("failure records", t) for t in extra)]:
        if shared_windows(joined, text):
            raise ColdLeakError(f"{where}: text of {digest[:16]} reached the output")


def _render_report(rec: Mapping[str, Any], ws: SkillWorkspace) -> str:
    L = [f"# Workshop debrief - session {rec['session_id']}", "",
         f"- Boot packet: `{rec['boot_packet_sha256']}`", f"- Task id: `{rec['task_id']}`",
         f"- Finished (UTC): {rec['finished_utc']}", "",
         "## Attempts", "", "| n | passed | checks |", "|--:|:--|--:|"]
    L += [f"| {a['n']} | {a['passed']} | {a['checks_passed']}/{a['checks_total']} |" for a in rec["attempts"]]
    L += ["", "## Cold archive (raw failure transcripts moved out of the active path)", ""]
    L += ([f"- `{c['sha256']}` ({c['bytes']} bytes, {c['source']})" for c in rec["cold_archive"]]
          or ["- none"])
    L += ["", "## Candidate invariants", ""]
    for c in rec["candidates"]:
        L.append(f"- group {c['group']} (evidence attempt {c['evidence_attempt']}): **{c['outcome']}**")
        for r in c.get("rules", []):
            L.append(f"  - {r}")
    if not rec["candidates"]:
        L.append("- none proposed")
    L += ["", "## Verified promotions and Meta-Cartridges", ""]
    L += [f"- `{p['cartridge_id']}` core `{p['core_checksum']}` (+{len(p['rules'])} rule(s))" for p in rec["promoted"]]
    L += [f"- `{m['meta']}` {m['action']}, core `{m['core_checksum']}`" for m in rec["meta_cartridges"]]
    h = rec["hierarchy"]
    L += [f"- hierarchy verified: {h.get('verified')} ({h.get('metas', 0)} Meta-Cartridge(s))"]
    if not rec["promoted"]:
        L.append("- no promotion this session")
    mb, ma = rec["mana_before"], rec["mana_after"]
    L += ["", "## Mana and friction", "",
          f"- friction signals recorded: {len(rec['friction_signals'])} {sorted(set(rec['friction_signals']))}",
          f"- Mana: tier {mb['tier']} ({mb['state']}) -> tier {ma['tier']} ({ma['state']}); "
          f"SLOWDOWN {ma['slowdown']}", "", "## Orientation", "",
          f"- live card `{rec['orientation']['core_checksum']}` (unchanged by this debrief)"]
    p = rec["pending_proposal"]
    if p is None:
        L.append("- no orientation proposal")
    else:
        L += [f"- proposal `{p['proposal_id']}`: **{p['status']}** (never applied by a debrief)",
              "  - what it would change (`-` removed, `+` added, `~` reordered):"]
        L += [f"    - `{c}`" for c in p.get("changes", [])] or ["    - (no change)"]
        L += [
              f"  - a human applies it with `python -m sol.workshop orientation approve --workspace {ws.root} "
              f"--proposal-id {p['proposal_id']} --human-confirm`"]
    return "\n".join(L) + "\n"


# ============================================================================================== status
def status(ws: SkillWorkspace) -> dict[str, Any]:
    out: dict[str, Any] = {"workspace": ws.root}
    try:
        head = verify_chain(ws.ledger_path, lock_timeout=ws.lock_timeout)
        out["ledger"] = {"verified": True, "head_seq": head.seq}
    except (IntegrityError, OSError) as e:
        out["ledger"] = {"verified": False, "error": f"{type(e).__name__}: {e}"[:300]}
    try:
        o = load_orientation(ws)
        out["orientation"] = {"core_checksum": o["core_checksum"], "file_sha256": o["file_sha256"], "verified": True,
                              "focus": o["card"]["focus"]}
    except WorkshopError as e:
        out["orientation"] = {"verified": False, "error": str(e)[:300]}
    try:
        props = list_proposals(ws)
    except WorkshopError as e:
        props = []
        out["proposals_error"] = str(e)[:300]
    out["proposals"] = {s: sum(1 for p in props if p["status"] == s) for s in (PENDING, APPROVED, STALE)}
    router = BlindContractRouter(ws, consolidation_mode=True, lexicon=WORKSHOP_CUE_LEXICON)
    try:
        keys = router.registered_keys() if os.path.lexists(ws.index_path) else ()
        with_rules = sum(1 for k in keys if route_skill_cartridge(ws, k).rules)
        hier = mc.verify_meta_hierarchy(ws)
        out["cartridges"] = {"skill_cartridges": len(keys), "skills_with_rules": with_rules,
                             "meta_cartridges": hier["metas"], "meta_skill_children": hier["skill_children"]}
        out["integrity"] = {"meta_hierarchy_verified": True, "core_checksums": hier["core_checksums"]}
    except (IntegrityError, OSError) as e:
        out["integrity"] = {"meta_hierarchy_verified": False, "error": f"{type(e).__name__}: {e}"[:300]}
    m = _mana(ws)
    out["mana"] = _mana_json(m)
    d = os.path.join(ws.root, "pluto", "cold")
    blobs = [n for n in os.listdir(d) if n.endswith(".json")] if os.path.isdir(d) else []
    try:
        transcripts = len(cold_transcripts(ws))
    except IntegrityError as e:
        transcripts = -1
        out["cold_error"] = str(e)[:300]
    out["cold_archive"] = {"blobs": len(blobs), "workshop_failure_transcripts": transcripts}
    for name in ("boots", "debriefs"):
        dd = _wdir(ws, name)
        out[name] = sum(1 for n in os.listdir(dd) if n.endswith(".json")) if os.path.isdir(dd) else 0
    out["healthy"] = bool(out["ledger"].get("verified") and out["orientation"].get("verified")
                          and out.get("integrity", {}).get("meta_hierarchy_verified"))
    return out


# ============================================================================================== CLI
EXIT_CODES: Final[Mapping[type, int]] = {OrientationGateError: 6, PresentStateError: 3, MaBudgetError: 4,
                                         ColdLeakError: 5}


def _card_from_args(a: argparse.Namespace) -> dict[str, Any]:
    if a.card_file:
        return validate_card(_read_json(a.card_file, where="card file"))
    return validate_card({"focus": a.focus or "", "priorities": a.priority or [], "guardrails": a.guardrail or [],
                          "stop_rules": a.stop_rule or [], "fork_rules": a.fork_rule or []})


def _card_args(p: argparse.ArgumentParser) -> None:
    p.add_argument("--card-file", help="JSON {focus, priorities, guardrails, stop_rules, fork_rules}")
    p.add_argument("--focus")
    p.add_argument("--priority", action="append")
    p.add_argument("--guardrail", action="append")
    p.add_argument("--stop-rule", action="append")
    p.add_argument("--fork-rule", action="append")


def _voices(a: argparse.Namespace) -> tuple[Referee | None, Advisor | None]:
    referee: Referee | None = None
    advisor: Advisor | None = None
    if a.voice_b == "opus":
        from sol.council import ClaudeReferee
        referee = ClaudeReferee(model="opus", effort="medium", hardened=True)
    if a.voice_c == "qwen":
        from mercury.ollama_adapter import OllamaAdapter
        from sol.council import OllamaAdvisor
        advisor = OllamaAdvisor(OllamaAdapter("qwen3.5:9b"))
    return referee, advisor


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="python -m sol.workshop", description="Sol Living Workshop session lifecycle")
    sub = ap.add_subparsers(dest="cmd", required=True)
    o = sub.add_parser("orientation", help="the human-approved Orientation Card")
    osub = o.add_subparsers(dest="ocmd", required=True)
    for name in ("init", "show", "propose", "approve"):
        p = osub.add_parser(name)
        p.add_argument("--workspace", required=True)
        if name in ("init", "propose"):
            _card_args(p)
        if name == "propose":
            p.add_argument("--reason", required=True)
        if name == "approve":
            p.add_argument("--proposal-id", required=True)
        if name in ("init", "approve"):
            p.add_argument("--human-confirm", action="store_true")
            p.add_argument("--approver", default="human")
    b = sub.add_parser("boot", help="veiled session boot")
    b.add_argument("--workspace", required=True)
    g = b.add_mutually_exclusive_group(required=True)
    g.add_argument("--task")
    g.add_argument("--task-file")
    b.add_argument("--target", choices=sorted(TARGETS), default="claude")
    b.add_argument("--repo", default=".")
    b.add_argument("--ref", action="append", default=[])
    b.add_argument("--session-id")
    b.add_argument("--proposal-id")
    b.add_argument("--out-dir")
    b.add_argument("--window-tokens", type=int)
    b.add_argument("--output-tokens", type=int)
    d = sub.add_parser("debrief", help="lifted-veil consolidation of one session")
    d.add_argument("--workspace", required=True)
    d.add_argument("--session-log", required=True)
    d.add_argument("--voice-b", choices=("none", "opus"), default="none")
    d.add_argument("--voice-c", choices=("none", "qwen"), default="none")
    d.add_argument("--out-dir")
    s = sub.add_parser("status", help="verified health snapshot")
    s.add_argument("--workspace", required=True)
    return ap


def _run(a: argparse.Namespace) -> dict[str, Any]:
    ws = workspace(a.workspace)
    if a.cmd == "orientation":
        if a.ocmd == "init":
            return orientation_init(ws, _card_from_args(a), human_confirm=a.human_confirm, approver=a.approver)
        if a.ocmd == "show":
            return {"orientation": load_orientation(ws), "proposals": list_proposals(ws)}
        if a.ocmd == "propose":
            return propose_orientation(ws, _card_from_args(a), source="human", reason=a.reason)
        return approve_orientation(ws, a.proposal_id, human_confirm=a.human_confirm, approver=a.approver)
    if a.cmd == "boot":
        task = a.task if a.task is not None else read_regular_bytes(a.task_file, max_bytes=1 << 20).decode("utf-8")
        res = boot(ws, task, target=a.target, repo=a.repo, refs=a.ref, session_id=a.session_id,
                   proposal_id=a.proposal_id, out_dir=a.out_dir, window_tokens=a.window_tokens,
                   output_tokens=a.output_tokens)
        p = res["packet"]
        return {"packet_sha256": res["packet_sha256"], "packet_path": res["packet_path"],
                "prompt_path": res["prompt_path"], "session_id": p["session_id"], "route": p["route"]["method"],
                "predicted_cartridge": p["route"]["predicted_cartridge"],
                "mounted_rules": len(p["mounted_skill"]["rules"]) if p["mounted_skill"] else 0,
                "budget": p["budget"], "cold_archive_separation": p["cold_archive_separation"]}
    if a.cmd == "debrief":
        log = _read_json(a.session_log, max_bytes=MAX_SESSION_LOG_BYTES, where="session log")
        referee, advisor = _voices(a)
        res = debrief(ws, log, referee=referee, advisor=advisor, out_dir=a.out_dir)
        r = res["record"]
        return {"report_path": res["report_path"], "promoted": r["promoted"], "cold_archive": r["cold_archive"],
                "pending_proposal": r["pending_proposal"], "mana_after": r["mana_after"]}
    return status(ws)


def main(argv: Sequence[str] | None = None) -> int:
    a = build_parser().parse_args(argv)
    try:
        out = _run(a)
    except WorkshopError as e:
        print(f"REFUSED ({type(e).__name__}): {e}", file=sys.stderr)
        return next((code for cls, code in EXIT_CODES.items() if isinstance(e, cls)), 2)
    except (IntegrityError, OSError) as e:
        print(f"REFUSED ({type(e).__name__}): {e}", file=sys.stderr)
        return 2
    sys.stdout.write(json.dumps(out, indent=1, sort_keys=True, ensure_ascii=False, default=str) + "\n")
    if a.cmd == "status" and not out.get("healthy"):
        return 1
    return 0


if __name__ == "__main__":                       # pragma: no cover
    raise SystemExit(main())
