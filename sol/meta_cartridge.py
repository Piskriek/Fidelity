"""Sol Meta-Cartridges: a checksum-bound fractal hierarchy over Skill Cartridges (Sol Phase 6).

why= organise many skills without mounting them all.

A **Meta-Cartridge** is an ordinary Saturn cartridge (domain ``sol.meta``) created and replaced only through Pluto
(``create_live`` / ``archive_and_replace`` with a compare-and-swap) on the workspace's Neptune ledger. It organises a
cluster of children: Skill Cartridges (``skill.<family>.<workflow>``, depth 0) and/or lower-depth Meta-Cartridges.
Its ``core_invariants`` are, in this order:

* ``meta:name=<name>`` and ``meta:depth=<k>`` (``k = 1 + max(child depth)``, capped by ``max_depth``);
* ``meta:domain=<a+b>`` and ``meta:cues=<cue ids>``: the compact structural summary Stage 1 routes on (the union of
  the children's verified signature cues);
* ``meta:summary=<one line>``: a short human summary built from the children's *gated rules* only;
* one ``meta:child=<child id>@<child core_checksum>`` per child (sorted), so the Meta-Cartridge's own
  ``core_checksum`` seals the exact child versions (a Saturn checksum never covers ``pointers``);
* one ``meta:cold_archive=<sha256>`` per child that has failure narratives (see below).

Its ``pointers`` hold one edge per child (``relation == "meta-child"``, ``sha256`` = the child's ``core_checksum``), so
``sol.planet.resolve_pointer_graph`` re-verifies every edge with ``verify_live`` + checksum. A meta index cartridge
(``sol.meta-index``) binds each Meta-Cartridge by ``relation == "meta:<name>"``.

**Present-State Lock (anti-speculation).** ``build_meta_cartridge`` / ``refresh_meta_cartridge`` accept a child only
if it exists in the live registry *now*: a skill child must resolve through the verified skill index
(``sol.evolve.route_skill_cartridge``), a meta child through the verified meta index; the caller-claimed
``core_checksum`` must equal the live one; the child must carry non-empty verified invariants (at least one gated
``rule:`` for a skill, at least one child for a meta). Any speculative (unregistered), dangling, stale, duplicate,
self-referential, too-deep or empty reference raises ``MetaCartridgeError`` and nothing is written (fail closed).
``verify_meta_hierarchy`` re-applies the lock at mount time: a child that evolved since the Meta-Cartridge was built
makes the hierarchy *stale* and refuses the mount until it is refreshed. Every check runs before anything is written:
a refused build or refresh writes no cartridge, no index and no ledger row.

**Cold Archive Separation.** Consolidation never mounts a raw failure narrative. A child's failure narratives (its
``commentary_log`` entries of type ``kintsugi_regression`` and ``empirical_override``; routine ``audit`` notes are not
narratives and are not copied) are written, canonically and content-addressed, to an exclusive-create cold archive
file (``<workspace>/pluto/cold/<sha256>.json``, never overwritten, re-hashed when it already exists) once every check
has passed and just before the cartridge is created; the Meta-Cartridge records only that hash (a blob orphaned by a
later I/O failure is harmless: it is content-addressed and unreferenced). ``check_cold_separation`` refuses any summary (built or caller-supplied) that carries a
diagnostic dump marker (``failing_cases``, ``expected:``, ``got=``, ``Traceback``, ``SCAR:``, ``kintsugi``, a JSON
object, ...).

**Ma headroom & chaos-horizon budget.** ``plan_mount`` prices a mount (task text + Stage-1 meta index + the selected
Skill Cartridge branch) with ``earth.expand.estimate_tokens`` and the exact-integer ``earth.expand.check_ma_headroom``
(free headroom >= 30% of the routing window, the window itself never exceeded). With ``auto_prune`` it drops the
lowest-ranked skills of the branch until the mount fits; a mount that cannot fit even with one skill is refused.
Recursion depth is capped (``DEFAULT_MAX_DEPTH``) and the hierarchy is walked one level at a time. Children are resolved
one pointer at a time against the verified index bytes (``skill_index``: ``verify_live`` on the index, exactly one
pointer per relation, ``verify_live`` on the child, child ``core_checksum`` == pointer), never by walking the whole skill
or meta index, so the registry size is not bounded by ``sol.planet.MAX_INDRA_NODES`` (a Meta-Cartridge's own children
are capped at ``MAX_META_CHILDREN`` = 32, below that bound).

Standard library only.
"""
from __future__ import annotations

import copy
import os
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, Final

from earth.expand import Ka, check_ma_headroom, estimate_tokens
from pluto.archive import archive_and_replace, create_live
from schemas.primitives import IntegrityError, canonical_json_bytes, create_exclusive, read_regular_bytes, sha256_hex
from schemas.saturn_cartridge import (
    Cartridge, Pointer, create_cartridge, evolve_core, parse_cartridge_bytes, serialize_cartridge, validate_cartridge,
)
from sol.evolve import INDEX_ID, EvolveError, MountedSkill, SkillKey, SkillWorkspace, parse_route_header
from sol.planet import IndraError, mount_verified, resolve_pointer_graph

__all__ = [
    "META_DOMAIN", "META_INDEX_ID", "META_CHILD_RELATION", "DEFAULT_MAX_DEPTH", "MAX_META_CHILDREN",
    "MAX_SUMMARY_CHARS", "DEFAULT_ROUTING_WINDOW_TOKENS", "DEFAULT_ROUTING_OUTPUT_TOKENS", "MetaCartridgeError",
    "ColdArchiveError", "ChildRef", "MetaKey", "MetaView", "SkillView", "MountPlan", "check_cold_separation",
    "skill_view", "meta_relation", "build_meta_cartridge", "refresh_meta_cartridge", "load_meta",
    "verify_meta_hierarchy", "registered_metas", "meta_index_text", "skill_branch_text", "plan_mount", "routing_ka",
    "cold_archive_path", "read_cold_archive", "skill_index", "RegistryIndex",
]

META_DOMAIN: Final = "sol.meta"
META_INDEX_ID: Final = "sol.meta-index"
META_CHILD_RELATION: Final = "meta-child"
DEFAULT_MAX_DEPTH: Final = 4
MAX_META_CHILDREN: Final = 32
MAX_SUMMARY_CHARS: Final = 480
MAX_RULE_SUMMARY_CHARS: Final = 72
DEFAULT_ROUTING_WINDOW_TOKENS: Final = 4096
DEFAULT_ROUTING_OUTPUT_TOKENS: Final = 256
_NAME_RE: Final = re.compile(r"[a-z][a-z0-9_]{0,47}", re.ASCII)
_SIG_RE: Final = re.compile(r"^blind-signature v1; domain=([a-z+]+); cues=([a-z_:,]+|none)$")
_CHILD_RE: Final = re.compile(r"^meta:child=([A-Za-z0-9][A-Za-z0-9_.-]{0,127})@([0-9a-f]{64})$")
_COLD_RE: Final = re.compile(r"^meta:cold_archive=([0-9a-f]{64})$")
# Diagnostic dump markers: none of these may appear in an active (mounted) Meta-Cartridge summary.
_DIAGNOSTIC_MARKERS: Final = re.compile(
    r"(?i)\bfailing[_ ]cases?\b|\bexpected\s*[:=]|\bgot\s*[:=]|\binput\s*[:=]|\boutput\s*[:=]|\btraceback\b|"
    r"\bassertionerror\b|\bstderr\b|\bstdout\b|\bSCAR:|\bkintsugi\b|\bhidden checks?\b|\bdiagnostic\b|"
    r"\{\s*\"|\[\s*\{|\bfailed\s+\d+/\d+\b")
_HEADER_KEYS: Final = ("name", "depth", "domain", "cues", "summary")


class MetaCartridgeError(EvolveError):
    """A Meta-Cartridge build, update or mount was refused (fail closed)."""


class ColdArchiveError(MetaCartridgeError):
    """A raw failure narrative tried to enter an active summary, or a cold archive file failed its hash."""


# ============================================================================================== keys and refs
@dataclass(frozen=True)
class MetaKey:
    name: str

    def __post_init__(self) -> None:
        if not isinstance(self.name, str) or _NAME_RE.fullmatch(self.name) is None:
            raise MetaCartridgeError(f"meta name must match [a-z][a-z0-9_]{{0,47}}, got {self.name!r}")

    @property
    def cartridge_id(self) -> str:
        return f"meta.{self.name}"

    @property
    def relation(self) -> str:
        return meta_relation(self.name)


def meta_relation(name: str) -> str:
    return f"meta:{name}"


@dataclass(frozen=True)
class ChildRef:
    """A builder's claim about one child: its id and the ``core_checksum`` it believes is live."""
    cartridge_id: str
    core_checksum: str


@dataclass(frozen=True)
class SkillView:
    """What routing may know about one verified Skill Cartridge."""
    cartridge_id: str
    key: SkillKey
    core_checksum: str
    domains: frozenset[str]
    cues: frozenset[str]
    rules: tuple[str, ...]


@dataclass(frozen=True)
class MetaView:
    """A verified Meta-Cartridge (its children were re-verified against the live registry at load time)."""
    key: MetaKey
    cartridge: Cartridge
    file_sha256: str
    depth: int
    domains: frozenset[str]
    cues: frozenset[str]
    summary: str
    children: tuple[ChildRef, ...]
    cold_archives: tuple[str, ...]

    @property
    def core_checksum(self) -> str:
        return self.cartridge["core_checksum"]

    def skill_children(self) -> tuple[str, ...]:
        return tuple(c.cartridge_id for c in self.children if c.cartridge_id.startswith("skill."))

    def meta_children(self) -> tuple[str, ...]:
        return tuple(c.cartridge_id for c in self.children if c.cartridge_id.startswith("meta."))


# ============================================================================================== cold archive
def check_cold_separation(text: str, where: str = "summary") -> str:
    """Refuse ``text`` if it carries a raw diagnostic / failure-transcript marker; return it unchanged otherwise."""
    if not isinstance(text, str):
        raise ColdArchiveError(f"{where} must be text")
    m = _DIAGNOSTIC_MARKERS.search(text)
    if m is not None:
        raise ColdArchiveError(f"{where} carries a raw diagnostic marker {m.group(0)!r}: failure narratives belong "
                               "in the cold Pluto archive, never in an active Meta-Cartridge summary")
    return text


def _cold_dir(ws: SkillWorkspace) -> str:
    return os.path.join(ws.root, "pluto", "cold")


def cold_archive_path(ws: SkillWorkspace, digest: str) -> str:
    if not re.fullmatch(r"[0-9a-f]{64}", digest or ""):
        raise ColdArchiveError(f"not a sha256 digest: {digest!r}")
    return os.path.join(_cold_dir(ws), f"{digest}.json")


def _cold_blob(child_id: str, cart: Cartridge) -> tuple[str, bytes] | None:
    """The child's failure narratives as one canonical cold-archive blob (nothing is written here)."""
    notes = [dict(e) for e in cart["commentary_log"] if e["type"] in ("kintsugi_regression", "empirical_override")]
    if not notes:
        return None
    blob = canonical_json_bytes({"schema": "sol-cold-archive-v1", "cartridge_id": child_id,
                                 "core_checksum": cart["core_checksum"], "commentary": notes}) + b"\n"
    return sha256_hex(blob), blob


def _write_cold(ws: SkillWorkspace, digest: str, blob: bytes) -> str:
    """Exclusive-create one content-addressed cold blob (an existing one must hash to ``digest``)."""
    path = cold_archive_path(ws, digest)
    os.makedirs(_cold_dir(ws), exist_ok=True)
    try:
        create_exclusive(path, blob)
    except FileExistsError:
        if sha256_hex(read_regular_bytes(path, max_bytes=1 << 22)) != digest:
            raise ColdArchiveError(f"cold archive {path} exists with different bytes (tampered)") from None
    return digest


def read_cold_archive(ws: SkillWorkspace, digest: str) -> bytes:
    """Forensic read of one cold archive blob (hash re-verified)."""
    data = read_regular_bytes(cold_archive_path(ws, digest), max_bytes=1 << 22)
    if sha256_hex(data) != digest:
        raise ColdArchiveError(f"cold archive {digest} failed its hash (tampered)")
    return data


# ============================================================================================== registry reads
def _signature(mounted: MountedSkill) -> tuple[frozenset[str], frozenset[str]]:
    header = parse_route_header(mounted.cartridge["core_invariants"])
    m = _SIG_RE.fullmatch(header["preconditions"])
    if m is None:
        return frozenset({"unknown"}), frozenset()
    cues = frozenset() if m.group(2) == "none" else frozenset(m.group(2).split(","))
    domains = frozenset(m.group(1).split("+"))
    return domains, cues | frozenset(f"domain:{d}" for d in domains if d != "unknown")


def _skill_key_of(cartridge_id: str) -> SkillKey:
    parts = cartridge_id.split(".")
    if len(parts) != 3 or parts[0] != "skill":
        raise MetaCartridgeError(f"{cartridge_id!r} is not a skill cartridge id (skill.<family>.<workflow>)")
    try:
        return SkillKey(parts[1], parts[2])
    except EvolveError as e:
        raise MetaCartridgeError(str(e)) from e


@dataclass(frozen=True)
class RegistryIndex:
    """One ``verify_live``-verified read of an index cartridge (skill or meta index)."""
    cartridge: Cartridge
    file_sha256: str


def _read_index(ws: SkillWorkspace, path: str, index_id: str) -> RegistryIndex:
    try:
        cart, sha = mount_verified(path, ws.ledger_path, lock_timeout=ws.lock_timeout)
    except (IndraError, IntegrityError, OSError) as e:
        raise MetaCartridgeError(f"{index_id} failed verification: {type(e).__name__}: {e}") from e
    if cart["ren"]["cartridge_id"] != index_id:
        raise MetaCartridgeError(f"{path} claims id {cart['ren']['cartridge_id']!r}, not {index_id!r}")
    return RegistryIndex(cart, sha)


def _resolve_pointer(ws: SkillWorkspace, index: RegistryIndex, relation: str, cartridge_id: str
                     ) -> tuple[Cartridge, str]:
    """Exactly one pointer with ``relation`` -> ``cartridge_id``; the child verifies live and its core == pointer."""
    hits = [p for p in index.cartridge["pointers"] if p["relation"] == relation]
    if len(hits) != 1 or hits[0]["target_cartridge"] != cartridge_id:
        raise MetaCartridgeError(f"speculative or dangling child {cartridge_id!r}: {len(hits)} "
                                 f"{index.cartridge['ren']['cartridge_id']} pointer(s) carry relation {relation!r} "
                                 "(not in the live registry)")
    try:
        cart, sha = mount_verified(ws.path_for(cartridge_id), ws.ledger_path, lock_timeout=ws.lock_timeout)
    except IndraError as e:
        raise MetaCartridgeError(str(e)) from e
    if cart["ren"]["cartridge_id"] != cartridge_id:
        raise MetaCartridgeError(f"{ws.path_for(cartridge_id)} claims id {cart['ren']['cartridge_id']!r}")
    if cart["core_checksum"] != hits[0]["sha256"]:
        raise MetaCartridgeError(f"{cartridge_id}: the index pointer {hits[0]['sha256'][:12]}… is not the live core "
                                 f"{cart['core_checksum'][:12]}… (evolved or swapped since it was bound)")
    return cart, sha


def skill_index(ws: SkillWorkspace) -> RegistryIndex:
    """The verified skill index (one ``verify_live``); children are then resolved pointer by pointer."""
    return _read_index(ws, ws.index_path, INDEX_ID)


def _mount_skill_in(ws: SkillWorkspace, index: RegistryIndex, key: SkillKey) -> MountedSkill:
    """``sol.evolve.route_skill_cartridge`` guarantees for one key, without walking the whole index."""
    cart, sha = _resolve_pointer(ws, index, key.relation, key.cartridge_id)
    try:
        header = parse_route_header(cart["core_invariants"])
    except EvolveError as e:
        raise MetaCartridgeError(str(e)) from e
    if header["contract_family"] != key.contract_family or header["workflow_id"] != key.workflow_id:
        raise MetaCartridgeError(f"{key.cartridge_id} routing header names another key")
    return MountedSkill(key, cart, sha, ws.path_for(key.cartridge_id), index.file_sha256)


def skill_view(ws: SkillWorkspace, cartridge_id: str, index: RegistryIndex | None = None
               ) -> tuple[SkillView, MountedSkill]:
    """Present-state read of one skill child: index-bound, ``verify_live`` + checksum verified.

    ``index`` reuses one verified skill-index read for several children; ``None`` reads it here."""
    key = _skill_key_of(cartridge_id)
    mounted = _mount_skill_in(ws, index if index is not None else skill_index(ws), key)
    domains, cues = _signature(mounted)
    return SkillView(cartridge_id, key, mounted.cartridge["core_checksum"], domains, cues, mounted.rules), mounted


def _meta_index_path(ws: SkillWorkspace) -> str:
    return ws.path_for(META_INDEX_ID)


def _ensure_meta_index(ws: SkillWorkspace) -> None:
    path = _meta_index_path(ws)
    if os.path.lexists(path):
        mount_verified(path, ws.ledger_path, lock_timeout=ws.lock_timeout)
        return
    index = create_cartridge(
        ren={"cartridge_id": META_INDEX_ID, "domain": META_DOMAIN, "schema_version": "1.0", "long_count": 0},
        isnad=ws.isnad("sol.meta.init"),
        core_invariants=["route:index=sol.meta-index",
                         "a Meta-Cartridge is mounted only by its exact meta:<name> pointer relation"],
        state_vector={"flags_8bit": 0, "unknown_slots": []})
    create_live(path, serialize_cartridge(index), ws.ledger_path, ws.long_count(),
                {"stage": "sol.meta.init", "cartridge_id": META_INDEX_ID}, validate_new=parse_cartridge_bytes,
                lock_timeout=ws.lock_timeout)


def registered_metas(ws: SkillWorkspace) -> tuple[MetaKey, ...]:
    path = _meta_index_path(ws)
    if not os.path.lexists(path):
        return ()
    index, _ = mount_verified(path, ws.ledger_path, lock_timeout=ws.lock_timeout)
    out = [MetaKey(p["relation"][len("meta:"):]) for p in index["pointers"] if p["relation"].startswith("meta:")]
    return tuple(sorted(out, key=lambda k: k.name))


def _rebind_meta_index(ws: SkillWorkspace, key: MetaKey, core_checksum: str) -> None:
    index, sha = mount_verified(_meta_index_path(ws), ws.ledger_path, lock_timeout=ws.lock_timeout)
    pointers: list[Pointer] = [dict(p) for p in index["pointers"] if p["relation"] != key.relation]  # type: ignore[misc]
    pointers.append({"target_cartridge": key.cartridge_id, "sha256": core_checksum, "relation": key.relation})
    pointers.sort(key=lambda p: p["relation"])
    updated = copy.deepcopy(index)
    updated["pointers"] = pointers
    updated["ren"]["long_count"] = index["ren"]["long_count"] + 1
    updated["commentary_log"].append({"long_count": updated["ren"]["long_count"], "type": "audit",
                                      "note": f"meta index: {key.relation} -> {key.cartridge_id} core {core_checksum}"})
    validate_cartridge(updated)
    archive_and_replace(_meta_index_path(ws), serialize_cartridge(updated), ws.ledger_path, ws.long_count(),
                        {"stage": "sol.meta.index", "relation": key.relation, "core_checksum": core_checksum},
                        archive_dir=ws.vault_dir, transition_event="cartridge_evolved",
                        validate_new=parse_cartridge_bytes, lock_timeout=ws.lock_timeout, expected_prior_sha256=sha)


def _parse_meta(cart: Cartridge, key: MetaKey) -> dict[str, Any]:
    inv = cart["core_invariants"]
    if len(inv) < len(_HEADER_KEYS) + 1:
        raise MetaCartridgeError(f"{key.cartridge_id} has no complete meta header")
    head: dict[str, str] = {}
    for i, name in enumerate(_HEADER_KEYS):
        prefix = f"meta:{name}="
        if not inv[i].startswith(prefix):
            raise MetaCartridgeError(f"{key.cartridge_id}.core_invariants[{i}] must start with {prefix!r}")
        head[name] = inv[i][len(prefix):]
    if head["name"] != key.name:
        raise MetaCartridgeError(f"{key.cartridge_id} names itself {head['name']!r}")
    if not head["depth"].isdigit() or int(head["depth"]) < 1:
        raise MetaCartridgeError(f"{key.cartridge_id} has an invalid depth {head['depth']!r}")
    children, cold = [], []
    for line in inv[len(_HEADER_KEYS):]:
        if (m := _CHILD_RE.fullmatch(line)) is not None:
            children.append(ChildRef(m.group(1), m.group(2)))
        elif (m := _COLD_RE.fullmatch(line)) is not None:
            cold.append(m.group(1))
        else:
            raise MetaCartridgeError(f"{key.cartridge_id} has an unknown invariant {line[:80]!r}")
    if not children:
        raise MetaCartridgeError(f"{key.cartridge_id} is an empty meta-cluster")
    check_cold_separation(head["summary"], f"{key.cartridge_id} summary")
    return {"depth": int(head["depth"]), "domains": frozenset(d for d in head["domain"].split("+") if d),
            "cues": frozenset(c for c in head["cues"].split(",") if c), "summary": head["summary"],
            "children": tuple(children), "cold": tuple(cold)}


def _mount_meta_raw(ws: SkillWorkspace, key: MetaKey) -> tuple[Cartridge, str]:
    """Index-bound mount of one Meta-Cartridge (exactly one pointer, live core == the index-bound core)."""
    if not os.path.lexists(_meta_index_path(ws)):
        raise MetaCartridgeError(f"speculative or dangling child {key.cartridge_id!r}: no meta index exists")
    index = _read_index(ws, _meta_index_path(ws), META_INDEX_ID)
    cart, sha = _resolve_pointer(ws, index, key.relation, key.cartridge_id)
    if cart["ren"]["domain"] != META_DOMAIN:
        raise MetaCartridgeError(f"{key.cartridge_id} is not a {META_DOMAIN} cartridge")
    return cart, sha


# ============================================================================================== present-state lock
def _verify_children(ws: SkillWorkspace, owner: str, children: Sequence[ChildRef], *, max_depth: int,
                     seen_path: tuple[str, ...]) -> list[tuple[ChildRef, int, frozenset[str], frozenset[str], tuple[str, ...], Cartridge]]:
    """Present-State Lock: every child is live NOW, checksum-exact and carries verified invariants."""
    if not children:
        raise MetaCartridgeError(f"{owner}: an empty meta-cluster is refused (no children)")
    if len(children) > MAX_META_CHILDREN:
        raise MetaCartridgeError(f"{owner}: {len(children)} children exceed the {MAX_META_CHILDREN} cap")
    bad = [c for c in children if not isinstance(c, ChildRef)]
    if bad:
        raise MetaCartridgeError(f"{owner}: child reference {bad[0]!r} is not a ChildRef")
    ids = [c.cartridge_id for c in children]
    if len(set(ids)) != len(ids):
        raise MetaCartridgeError(f"{owner}: duplicate child reference(s)")
    out = []
    index: RegistryIndex | None = None
    for ref in children:
        if not isinstance(ref, ChildRef) or not re.fullmatch(r"[0-9a-f]{64}", str(ref.core_checksum)):
            raise MetaCartridgeError(f"{owner}: child reference {ref!r} has no claimed core_checksum")
        if ref.cartridge_id == owner or ref.cartridge_id in seen_path:
            raise MetaCartridgeError(f"{owner}: self-referential or cyclic child {ref.cartridge_id!r}")
        if ref.cartridge_id.startswith("skill."):
            if index is None:
                index = skill_index(ws)
            view, mounted = skill_view(ws, ref.cartridge_id, index)
            if view.core_checksum != ref.core_checksum:
                raise MetaCartridgeError(f"{owner}: child {ref.cartridge_id} claims core {ref.core_checksum[:12]}… "
                                         f"but the live core is {view.core_checksum[:12]}… (stale or speculative)")
            if not view.rules:
                raise MetaCartridgeError(f"{owner}: child {ref.cartridge_id} has no verified invariants (no gated "
                                         "rule yet): an unproven skill cannot be consolidated")
            out.append((ref, 0, view.domains, view.cues, view.rules, mounted.cartridge))
        elif ref.cartridge_id.startswith("meta."):
            mkey = MetaKey(ref.cartridge_id[len("meta."):])
            cart, _ = _mount_meta_raw(ws, mkey)
            if cart["core_checksum"] != ref.core_checksum:
                raise MetaCartridgeError(f"{owner}: child {ref.cartridge_id} claims core {ref.core_checksum[:12]}… "
                                         f"but the live core is {cart['core_checksum'][:12]}… (stale or speculative)")
            parsed = _parse_meta(cart, mkey)
            if parsed["depth"] >= max_depth:
                raise MetaCartridgeError(f"{owner}: child {ref.cartridge_id} has depth {parsed['depth']}; the parent "
                                         f"would exceed the recursion cap {max_depth}")
            _verify_children(ws, ref.cartridge_id, parsed["children"], max_depth=max_depth,
                             seen_path=(*seen_path, owner))
            out.append((ref, parsed["depth"], parsed["domains"], parsed["cues"], (parsed["summary"],), cart))
        else:
            raise MetaCartridgeError(f"{owner}: child {ref.cartridge_id!r} is neither a skill nor a meta cartridge")
    return out


def _clip_rule(rule: str) -> str:
    text = " ".join(rule.split())
    return text if len(text) <= MAX_RULE_SUMMARY_CHARS else text[:MAX_RULE_SUMMARY_CHARS - 1].rstrip() + "…"


def _auto_summary(verified: Sequence[tuple[ChildRef, int, frozenset[str], frozenset[str], tuple[str, ...], Cartridge]]
                  ) -> str:
    parts = []
    for ref, depth, _, _, texts, _ in sorted(verified, key=lambda v: v[0].cartridge_id):   # canonical order
        if depth == 0 and texts:
            parts.append(_clip_rule(texts[0]))
        elif depth > 0:
            parts.append(f"{ref.cartridge_id} (depth {depth})")
    text = f"{len(verified)} verified children; " + " | ".join(parts) if parts else f"{len(verified)} verified children"
    text = " ".join(text.split())
    return text if len(text) <= MAX_SUMMARY_CHARS else text[:MAX_SUMMARY_CHARS - 1].rstrip() + "…"


def _meta_invariants(key: MetaKey, verified: Sequence[Any], summary: str | None,
                     max_depth: int) -> tuple[list[str], int, dict[str, bytes]]:
    depth = 1 + max(v[1] for v in verified)
    if depth > max_depth:
        raise MetaCartridgeError(f"{key.cartridge_id}: depth {depth} exceeds the recursion cap {max_depth}")
    domains = sorted({d for v in verified for d in v[2] if d != "unknown"}) or ["unknown"]
    cues = sorted({c for v in verified for c in v[3]})
    text = _auto_summary(verified) if summary is None else " ".join(str(summary).split())
    if not text or len(text) > MAX_SUMMARY_CHARS:
        raise MetaCartridgeError(f"{key.cartridge_id}: summary must be 1..{MAX_SUMMARY_CHARS} chars")
    check_cold_separation(text, f"{key.cartridge_id} summary")
    cold: dict[str, bytes] = {}
    for ref, _, _, _, _, cart in verified:
        found = _cold_blob(ref.cartridge_id, cart)
        if found is not None:
            cold[found[0]] = found[1]
    inv = [f"meta:name={key.name}", f"meta:depth={depth}", f"meta:domain={'+'.join(domains)}",
           f"meta:cues={','.join(cues)}", f"meta:summary={text}"]
    inv += [f"meta:child={ref.cartridge_id}@{ref.core_checksum}"
            for ref in sorted((v[0] for v in verified), key=lambda r: r.cartridge_id)]
    inv += [f"meta:cold_archive={d}" for d in sorted(cold)]
    return inv, depth, cold


def _pointers(verified: Sequence[Any]) -> list[Pointer]:
    return sorted(({"target_cartridge": v[0].cartridge_id, "sha256": v[0].core_checksum,
                    "relation": META_CHILD_RELATION} for v in verified), key=lambda p: p["target_cartridge"])


def build_meta_cartridge(ws: SkillWorkspace, key: MetaKey, children: Sequence[ChildRef], *,
                         summary: str | None = None, max_depth: int = DEFAULT_MAX_DEPTH) -> MetaView:
    """Create one Meta-Cartridge under the Present-State Lock and bind it in the meta index."""
    if type(max_depth) is not int or not 1 <= max_depth <= 16:
        raise MetaCartridgeError("max_depth must be an int in [1, 16]")
    path = ws.path_for(key.cartridge_id)
    if os.path.lexists(path):
        raise MetaCartridgeError(f"{key.cartridge_id} already exists (use refresh_meta_cartridge)")
    # every check first: nothing (index, cold blob, cartridge, ledger row) is written for a refused build
    verified = _verify_children(ws, key.cartridge_id, list(children), max_depth=max_depth, seen_path=())
    inv, depth, cold = _meta_invariants(key, verified, summary, max_depth)
    cart = create_cartridge(
        ren={"cartridge_id": key.cartridge_id, "domain": META_DOMAIN, "schema_version": "1.0", "long_count": 0},
        isnad=ws.isnad("sol.meta.present-state-lock"), core_invariants=inv,
        state_vector={"flags_8bit": 0, "unknown_slots": []}, pointers=_pointers(verified))
    for digest, blob in sorted(cold.items()):
        _write_cold(ws, digest, blob)
    _ensure_meta_index(ws)
    create_live(path, serialize_cartridge(cart), ws.ledger_path, ws.long_count(),
                {"stage": "sol.meta.build", "cartridge_id": key.cartridge_id, "depth": depth,
                 "children": len(verified), "cold_archive_hashes": sorted(cold)},
                validate_new=parse_cartridge_bytes, lock_timeout=ws.lock_timeout)
    _rebind_meta_index(ws, key, cart["core_checksum"])
    return load_meta(ws, key, max_depth=max_depth)


def refresh_meta_cartridge(ws: SkillWorkspace, key: MetaKey, children: Sequence[ChildRef], *,
                           summary: str | None = None, max_depth: int = DEFAULT_MAX_DEPTH) -> MetaView:
    """Re-bind a Meta-Cartridge to the children's CURRENT live cores (archive-before-replace, compare-and-swap)."""
    cart, sha = _mount_meta_raw(ws, key)
    verified = _verify_children(ws, key.cartridge_id, list(children), max_depth=max_depth, seen_path=())
    inv, depth, cold = _meta_invariants(key, verified, summary, max_depth)
    if inv == cart["core_invariants"] and _pointers(verified) == cart["pointers"]:
        return load_meta(ws, key, max_depth=max_depth)
    evolved = evolve_core(cart, inv, ws.isnad("sol.meta.present-state-lock"))
    evolved["pointers"] = _pointers(verified)
    validate_cartridge(evolved)
    for digest, blob in sorted(cold.items()):
        _write_cold(ws, digest, blob)
    archive_and_replace(ws.path_for(key.cartridge_id), serialize_cartridge(evolved), ws.ledger_path, ws.long_count(),
                        {"stage": "sol.meta.refresh", "cartridge_id": key.cartridge_id, "depth": depth,
                         "children": len(verified), "cold_archive_hashes": sorted(cold)},
                        archive_dir=ws.vault_dir, transition_event="cartridge_evolved",
                        validate_new=parse_cartridge_bytes, lock_timeout=ws.lock_timeout, expected_prior_sha256=sha)
    _rebind_meta_index(ws, key, evolved["core_checksum"])
    return load_meta(ws, key, max_depth=max_depth)


def load_meta(ws: SkillWorkspace, key: MetaKey, *, max_depth: int = DEFAULT_MAX_DEPTH) -> MetaView:
    """Mount one Meta-Cartridge and re-apply the Present-State Lock to every child (stale -> refused)."""
    cart, sha = _mount_meta_raw(ws, key)
    parsed = _parse_meta(cart, key)
    if parsed["depth"] > max_depth:
        raise MetaCartridgeError(f"{key.cartridge_id} depth {parsed['depth']} exceeds the cap {max_depth}")
    try:
        net = resolve_pointer_graph(ws.path_for(key.cartridge_id), ledger_path=ws.ledger_path,
                                    cartridges_dir=ws.cartridges_dir, max_depth=1, lock_timeout=ws.lock_timeout)
    except (IndraError, IntegrityError, OSError) as e:
        raise MetaCartridgeError(f"{key.cartridge_id} is stale or tampered: a child pointer failed verification "
                                 f"against the live child ({type(e).__name__}: {e}); refresh it under the "
                                 "Present-State Lock") from e
    edges = {(lk.target, lk.pointer_sha256) for lk in net.links if lk.relation == META_CHILD_RELATION}
    sealed = {(c.cartridge_id, c.core_checksum) for c in parsed["children"]}
    if edges != sealed or len(net.links) != len(sealed):
        raise MetaCartridgeError(f"{key.cartridge_id}: pointers do not match the sealed meta:child invariants")
    verified = _verify_children(ws, key.cartridge_id, parsed["children"], max_depth=max_depth, seen_path=())
    expect_depth = 1 + max(v[1] for v in verified)
    if expect_depth != parsed["depth"]:
        raise MetaCartridgeError(f"{key.cartridge_id} records depth {parsed['depth']}, children imply {expect_depth}")
    return MetaView(key, cart, sha, parsed["depth"], parsed["domains"], parsed["cues"], parsed["summary"],
                    parsed["children"], parsed["cold"])


def verify_meta_hierarchy(ws: SkillWorkspace, *, max_depth: int = DEFAULT_MAX_DEPTH) -> dict[str, Any]:
    """Load (and so lock-verify) every registered Meta-Cartridge; report the verified hierarchy."""
    metas = [load_meta(ws, k, max_depth=max_depth) for k in registered_metas(ws)]
    skills = sorted({c for m in metas for c in m.skill_children()})
    return {"metas": len(metas), "skill_children": len(skills), "max_depth": max((m.depth for m in metas), default=0),
            "core_checksums": {m.key.cartridge_id: m.core_checksum for m in metas},
            "cold_archives": sorted({d for m in metas for d in m.cold_archives}), "verified": True}


# ============================================================================================== mount pricing
def meta_index_text(metas: Sequence[MetaView]) -> str:
    """The Stage-1 routing view: one compact line per Meta-Cartridge (opaque id, domains, cues, child count)."""
    lines = [f"{m.key.cartridge_id}: domain={'+'.join(sorted(m.domains))}; cues={','.join(sorted(m.cues))}; "
             f"children={len(m.children)}" for m in metas]
    return "\n".join(lines)


def skill_branch_text(skills: Sequence[SkillView]) -> str:
    """The Stage-2 view (and the flat view): each skill's id, cues and gated rules."""
    lines = []
    for s in skills:
        lines.append(f"{s.cartridge_id}: cues={','.join(sorted(s.cues))}")
        lines.extend(f"  RULE: {r}" for r in s.rules)
    return "\n".join(lines)


def routing_ka(window_tokens: int = DEFAULT_ROUTING_WINDOW_TOKENS,
               output_tokens: int = DEFAULT_ROUTING_OUTPUT_TOKENS) -> Ka:
    return Ka(max_tokens=window_tokens, context_window_tokens=window_tokens, max_output_tokens=output_tokens,
              max_cost=1.0, timeout_s=1.0)


@dataclass(frozen=True)
class MountPlan:
    ok: bool
    prompt_tokens: int
    window_tokens: int
    output_tokens: int
    headroom_ratio: float
    mounted_skills: tuple[str, ...]
    pruned_skills: tuple[str, ...] = ()
    failures: tuple[str, ...] = ()
    breakdown: Mapping[str, int] = field(default_factory=dict)

    def as_json(self) -> dict[str, Any]:
        return {"ok": self.ok, "prompt_tokens": self.prompt_tokens, "window_tokens": self.window_tokens,
                "output_tokens": self.output_tokens, "headroom_ratio": round(self.headroom_ratio, 4),
                "mounted_skills": list(self.mounted_skills), "pruned_skills": list(self.pruned_skills),
                "failures": list(self.failures), "breakdown": dict(self.breakdown)}


def plan_mount(task_text: str, skills: Sequence[SkillView], *, meta_index: str = "",
               window_tokens: int = DEFAULT_ROUTING_WINDOW_TOKENS,
               output_tokens: int = DEFAULT_ROUTING_OUTPUT_TOKENS, auto_prune: bool = False) -> MountPlan:
    """Price a mount against the Ma >= 30% headroom guard; ``skills`` must be ranked best-first for pruning."""
    ka = routing_ka(window_tokens, output_tokens)
    task_t = estimate_tokens(task_text)
    meta_t = estimate_tokens(meta_index) if meta_index else 0
    keep = list(skills)
    pruned: list[str] = []
    while True:
        branch_t = estimate_tokens(skill_branch_text(keep)) if keep else 0
        total = task_t + meta_t + branch_t
        failures, ratio = check_ma_headroom(total, ka)
        breakdown = {"task": task_t, "meta_index": meta_t, "skill_branch": branch_t}
        if not failures:
            return MountPlan(True, total, window_tokens, output_tokens, ratio, tuple(s.cartridge_id for s in keep),
                             tuple(pruned), (), breakdown)
        if not auto_prune or len(keep) <= 1:
            return MountPlan(False, total, window_tokens, output_tokens, ratio, tuple(s.cartridge_id for s in keep),
                             tuple(pruned), tuple(failures), breakdown)
        pruned.append(keep.pop().cartridge_id)
