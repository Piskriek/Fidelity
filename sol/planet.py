"""Sol planet: the ``planet.json`` orbit config and the Indra's Net multi-cartridge pointer resolver.

why= one strict config, one verified sibling graph.

``planet.json`` (schema ``sol-planet-v1``) describes one isolated Planet workspace: its id and domain, an optional
**read-only** source git repository (optionally pinned to a full commit SHA, in which case every source byte comes
from ``git cat-file blob <commit>:<path>`` and a dirty working tree never leaks in), the four workspace paths
(``cartridges_dir``, ``ledger_path``, ``vault_dir``, ``reports_dir``, all relative to the directory holding
``planet.json``) and its targets (``cartridge_id``, ``source_files``, optional ``test_files``, optional
``depends_on`` naming sibling targets). ``load_planet`` fails closed on unknown or missing keys, ``bool`` where an
``int`` is required, invalid ids, unsafe or traversing paths, symlinks and NTFS junctions, overlapping workspace
paths, a source repository that equals, contains or sits inside the workspace or any write directory, unknown or
self dependencies and dependency cycles.

``resolve_pointer_graph`` (Indra's Net) starts from a primary cartridge that passes ``pluto.archive.verify_live``
and ``read_verified_cartridge`` on the same bytes, walks ``pointers[]`` breadth-first up to ``max_depth`` hops, and
fails closed on a cycle, a broken or untracked target, a ``verify_live`` failure at any hop (full-file integrity is
re-proven for every node), a pointer whose ``sha256`` is not the target's verified ``core_checksum``, or a target whose
own ``ren.cartridge_id`` is not the pointer's ``target_cartridge``. Pointers bind the sealed core, not the file bytes,
so a commentary-only change to a sibling (a Jubilee prune, a Kintsugi note) never stales its dependents; the exact
file SHA-256 of every node is still recorded (``IndraLink.live_sha256``) and is what a handoff manifest pins.
Its ``context_block`` is a compact, deterministic, read-only JSON block holding only each linked sibling's
``cartridge_id``, ``core_checksum`` and ``core_invariants`` (never raw sibling sources); Sol mounts it as one Earth
``Spectrum`` file, so ``earth.expand``'s Ma guard (``>= 30%`` free headroom) counts it like any other input.

Stated limit: cycle detection covers the resolved horizon (every edge between resolved nodes, including edges from
depth-``max_depth`` nodes back into it); a cycle that only closes through a node beyond ``max_depth`` is reported as a
truncated reference, not a cycle. Planet-level ``depends_on`` cycles are always refused at load time.
"""
from __future__ import annotations

import os
import re
import stat
from collections import deque
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Final

from benchmarks.golf_manager_roundtrip import BenchError, read_blob, resolve_commit
from mercury.router import MercuryError, check_relpath
from pluto.archive import DEFAULT_LOCK_TIMEOUT_S, canonical_live_path, verify_live
from schemas.primitives import (
    IntegrityError, canonical_json_bytes, create_exclusive, read_regular_bytes, require_int, require_text,
    strict_json_loads,
)
from schemas.saturn_cartridge import Cartridge, read_verified_cartridge
from venus.reduce import JS_SUFFIXES, MAX_SOURCE_BYTES, MAX_SOURCE_FILES, PY_SUFFIXES

__all__ = [
    "PLANET_SCHEMA", "PLANET_FILE", "DEFAULT_WORKSPACE_PATHS", "DEFAULT_MAX_DEPTH", "MAX_TARGETS", "MAX_INDRA_NODES",
    "INDRA_SCHEMA", "PlanetError", "IndraError", "SourceRepo", "Target", "Planet", "check_id", "is_link_or_junction",
    "reject_links", "validate_planet_obj", "load_planet", "topological_order", "load_sources", "materialize",
    "cartridge_file_name", "mount_verified", "assert_real_dir", "is_inside", "IndraNode", "IndraLink", "IndraNet",
    "resolve_pointer_graph",
]

PLANET_SCHEMA: Final = "sol-planet-v1"
PLANET_FILE: Final = "planet.json"
INDRA_SCHEMA: Final = "sol-indra-net-v1"
DEFAULT_MAX_DEPTH: Final = 3
MAX_DEPTH_CAP: Final = 32
MAX_TARGETS: Final = 64
MAX_INDRA_NODES: Final = 64
MAX_PLANET_BYTES: Final = 1 << 20
DEFAULT_WORKSPACE_PATHS: Final[Mapping[str, str]] = {
    "cartridges_dir": "cartridges", "ledger_path": "neptune/ledger.jsonl", "vault_dir": "pluto/vault",
    "reports_dir": "reports",
}
_TOP_REQUIRED: Final = frozenset({"schema", "planet_id", "domain", "workspace_paths", "targets"})
_TOP_OPTIONAL: Final = frozenset({"source_repo", "indra_max_depth"})
_WS_KEYS: Final = frozenset(DEFAULT_WORKSPACE_PATHS)
_SOURCE_REQUIRED: Final = frozenset({"path"})
_SOURCE_OPTIONAL: Final = frozenset({"commit"})
_TARGET_REQUIRED: Final = frozenset({"cartridge_id", "source_files"})
_TARGET_OPTIONAL: Final = frozenset({"test_files", "depends_on"})
_ID_RE: Final = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}", re.ASCII)
_COMMIT_RE: Final = re.compile(r"[0-9a-f]{40}", re.ASCII)
_SUPPORTED: Final = PY_SUFFIXES | JS_SUFFIXES


class PlanetError(IntegrityError):
    """``planet.json`` or a Planet workspace was refused (fail-closed)."""


class IndraError(IntegrityError):
    """The Indra's Net pointer graph failed verification (fail-closed)."""


# ============================================================================================== small guards
def check_id(value: object, where: str) -> str:
    """A planet/cartridge id: ASCII ``[A-Za-z0-9][A-Za-z0-9_.-]{0,127}``, no trailing dot, no Windows device name."""
    if not isinstance(value, str) or _ID_RE.fullmatch(value) is None:
        raise PlanetError(f"{where}: {value!r} must match [A-Za-z0-9][A-Za-z0-9_.-]{{0,127}}")
    try:
        check_relpath(value, where)              # trailing dot, device names (``nul``), ``..``
    except MercuryError as e:
        raise PlanetError(str(e)) from e
    return value


def is_link_or_junction(path: str | os.PathLike[str]) -> bool:
    """True for a symlink or a Windows NTFS junction (``os.path.islink`` is False for junctions)."""
    return os.path.islink(path) or getattr(os.path, "isjunction", lambda _p: False)(path)


def reject_links(root: str, rel: str | None = None, *, where: str) -> None:
    """Refuse ``root`` or any existing component of ``root/rel`` that is a symlink or junction (missing is fine)."""
    if is_link_or_junction(root):
        raise PlanetError(f"{where}: {root} is a symlink or NTFS junction")
    if rel is None:
        return
    current = root
    for part in rel.split("/"):
        current = os.path.join(current, part)
        if not os.path.lexists(current):
            return
        if is_link_or_junction(current):
            raise PlanetError(f"{where}: {current} is a symlink or NTFS junction (never followed)")


def is_inside(child: str, parent: str) -> bool:
    c, p = os.path.normcase(os.path.normpath(child)), os.path.normcase(os.path.normpath(parent))
    try:
        return os.path.commonpath([c, p]) == p
    except ValueError:                           # different drives
        return False


def _exact(obj: object, where: str, required: frozenset[str], optional: frozenset[str] = frozenset()
           ) -> Mapping[str, Any]:
    if not isinstance(obj, dict):
        raise PlanetError(f"{where}: expected an object, got {type(obj).__name__}")
    missing, unknown = required - obj.keys(), obj.keys() - required - optional
    if missing or unknown:
        raise PlanetError(f"{where}: missing keys {sorted(missing)}, unknown keys {sorted(map(repr, unknown))}")
    return obj


def _relpaths(value: object, where: str, *, allow_empty: bool, suffixes: frozenset[str] | None) -> tuple[str, ...]:
    if not isinstance(value, list):
        raise PlanetError(f"{where}: expected a list of relative paths")
    if not value and not allow_empty:
        raise PlanetError(f"{where}: at least one path is required")
    out: list[str] = []
    for i, p in enumerate(value):
        try:
            check_relpath(p, f"{where}[{i}]")
        except MercuryError as e:
            raise PlanetError(str(e)) from e
        if suffixes is not None and os.path.splitext(p)[1].lower() not in suffixes:
            raise PlanetError(f"{where}[{i}]: {p!r} is not a {sorted(suffixes)} file Venus can reduce")
        out.append(p)
    return tuple(out)


# ================================================================================================ the config
@dataclass(frozen=True)
class SourceRepo:
    path: str                                    # absolute, normalized
    commit: str | None                           # full 40-hex SHA, or None (read the working tree, unpinned)


@dataclass(frozen=True)
class Target:
    cartridge_id: str
    source_files: tuple[str, ...]
    test_files: tuple[str, ...]
    depends_on: tuple[str, ...]

    @property
    def files(self) -> tuple[str, ...]:
        return (*self.source_files, *self.test_files)


@dataclass(frozen=True)
class Planet:
    planet_file: str
    root: str
    planet_id: str
    domain: str
    source_repo: SourceRepo | None
    cartridges_dir: str
    ledger_path: str
    vault_dir: str
    reports_dir: str
    targets: tuple[Target, ...]
    indra_max_depth: int

    def target(self, cartridge_id: str) -> Target:
        for t in self.targets:
            if t.cartridge_id == cartridge_id:
                return t
        raise PlanetError(f"planet {self.planet_id!r} has no target {cartridge_id!r} "
                          f"(targets: {[t.cartridge_id for t in self.targets]})")

    def cartridge_path(self, cartridge_id: str) -> str:
        return os.path.join(self.cartridges_dir, cartridge_file_name(check_id(cartridge_id, "cartridge_id")))

    @property
    def source_root(self) -> str:
        return self.source_repo.path if self.source_repo is not None else self.root

    def source_label(self) -> str:
        if self.source_repo is None:
            return f"planet-local:{self.planet_id} (unpinned working files)"
        name = os.path.basename(self.source_repo.path.rstrip("\\/")) or self.source_repo.path
        return f"{name}@{self.source_repo.commit}" if self.source_repo.commit else f"{name}@worktree (unpinned)"


def cartridge_file_name(cartridge_id: str) -> str:
    """``<cartridge_id>.saturn.json``: the same convention Bob's Jubilee ``pointer_dir`` lookup uses."""
    return f"{cartridge_id}.saturn.json"


def topological_order(targets: Sequence[Target]) -> tuple[str, ...]:
    """Kahn order by ``depends_on`` (dependencies first; ties keep declaration order); a cycle raises."""
    ids = [t.cartridge_id for t in targets]
    deps = {t.cartridge_id: list(t.depends_on) for t in targets}
    done: list[str] = []
    placed: set[str] = set()
    while len(done) < len(ids):
        ready = [cid for cid in ids if cid not in placed and all(d in placed for d in deps[cid])]
        if not ready:
            remaining = [c for c in ids if c not in placed]
            cycle = _find_cycle(deps, remaining) or remaining
            raise PlanetError(f"depends_on cycle: {' -> '.join(cycle)}")
        done.append(ready[0])
        placed.add(ready[0])
    return tuple(done)


def _find_cycle(deps: Mapping[str, Sequence[str]], remaining: Sequence[str]) -> list[str] | None:
    """A cycle as ``[a, b, ..., a]`` (three-colour DFS), or ``None`` if the graph is acyclic."""
    color: dict[str, int] = {}
    stack: list[str] = []

    def dfs(node: str) -> list[str] | None:
        color[node] = 1
        stack.append(node)
        for nxt in deps.get(node, ()):
            if color.get(nxt) == 1:
                return stack[stack.index(nxt):] + [nxt]
            if color.get(nxt) is None:
                found = dfs(nxt)
                if found:
                    return found
        stack.pop()
        color[node] = 2
        return None

    for start in remaining:
        if color.get(start) is None:
            found = dfs(start)
            if found:
                return found
    return None


def validate_planet_obj(obj: object, root: str) -> dict[str, Any]:
    """Validate a parsed ``planet.json`` object for a workspace rooted at ``root``; return the resolved fields."""
    top = _exact(obj, "planet", _TOP_REQUIRED, _TOP_OPTIONAL)
    if top["schema"] != PLANET_SCHEMA:
        raise PlanetError(f"planet.schema: expected {PLANET_SCHEMA!r}, got {top['schema']!r}")
    planet_id = check_id(top["planet_id"], "planet.planet_id")
    try:
        domain = require_text(top["domain"], "planet.domain")
        depth = require_int(top.get("indra_max_depth", DEFAULT_MAX_DEPTH), "planet.indra_max_depth", minimum=1,
                            maximum=MAX_DEPTH_CAP)
    except PlanetError:
        raise
    except IntegrityError as e:
        raise PlanetError(str(e)) from e

    root = os.path.normpath(os.path.abspath(root))
    source: SourceRepo | None = None
    if "source_repo" in top and top["source_repo"] is not None:
        src = _exact(top["source_repo"], "planet.source_repo", _SOURCE_REQUIRED, _SOURCE_OPTIONAL)
        path = src["path"]
        if not isinstance(path, str) or not path or not os.path.isabs(path):
            raise PlanetError(f"planet.source_repo.path: expected an absolute directory path, got {path!r}")
        path = os.path.normpath(path)
        commit = src.get("commit")
        if commit is not None and (not isinstance(commit, str) or _COMMIT_RE.fullmatch(commit) is None):
            raise PlanetError("planet.source_repo.commit: expected a full 40-character lowercase commit SHA or null")
        source = SourceRepo(path, commit)

    ws = _exact(top["workspace_paths"], "planet.workspace_paths", _WS_KEYS)
    resolved: dict[str, str] = {}
    for key in sorted(_WS_KEYS):
        rel = ws[key]
        try:
            check_relpath(rel, f"planet.workspace_paths.{key}")
        except MercuryError as e:
            raise PlanetError(str(e)) from e
        resolved[key] = os.path.join(root, *rel.split("/"))
    dirs = [("cartridges_dir", resolved["cartridges_dir"]), ("vault_dir", resolved["vault_dir"]),
            ("reports_dir", resolved["reports_dir"])]
    for i, (ka, a) in enumerate(dirs):
        for kb, b in dirs[i + 1:]:
            if is_inside(a, b) or is_inside(b, a):
                raise PlanetError(f"planet.workspace_paths: {ka} and {kb} overlap ({a} / {b})")
        if is_inside(resolved["ledger_path"], a):
            raise PlanetError(f"planet.workspace_paths: ledger_path is inside {ka}")
    if source is not None:
        # Both directions, against the root and every directory Sol writes into: the read-only source repo may
        # neither contain (or equal) a write location nor sit inside one, or a write could land in the repo.
        writes = [("cartridges_dir", resolved["cartridges_dir"]), ("vault_dir", resolved["vault_dir"]),
                  ("reports_dir", resolved["reports_dir"]),
                  ("ledger_path parent", os.path.dirname(resolved["ledger_path"])),
                  ("the Planet workspace", root)]          # most specific first, for the clearest refusal
        for label, w in writes:
            if is_inside(w, source.path):
                raise PlanetError(f"{label} {w} is inside (or is) the read-only source repo {source.path}")
            if is_inside(source.path, w):
                raise PlanetError(f"the read-only source repo {source.path} is inside {label} {w}")

    raw_targets = top["targets"]
    if not isinstance(raw_targets, list):
        raise PlanetError("planet.targets: expected a list")
    if len(raw_targets) > MAX_TARGETS:
        raise PlanetError(f"planet.targets: {len(raw_targets)} targets, above the {MAX_TARGETS} cap")
    targets: list[Target] = []
    folded_ids: set[str] = set()
    for i, raw in enumerate(raw_targets):
        where = f"planet.targets[{i}]"
        t = _exact(raw, where, _TARGET_REQUIRED, _TARGET_OPTIONAL)
        cid = check_id(t["cartridge_id"], f"{where}.cartridge_id")
        if cid.casefold() in folded_ids:     # <id>.saturn.json would collide on NTFS
            raise PlanetError(f"{where}.cartridge_id: {cid!r} duplicates an earlier target (case-insensitively)")
        folded_ids.add(cid.casefold())
        sources = _relpaths(t["source_files"], f"{where}.source_files", allow_empty=False, suffixes=_SUPPORTED)
        tests = _relpaths(t.get("test_files", []), f"{where}.test_files", allow_empty=True, suffixes=_SUPPORTED)
        files = [*sources, *tests]
        if len({f.casefold() for f in files}) != len(files):
            raise PlanetError(f"{where}: a file is listed twice across source_files/test_files")
        if len(files) > MAX_SOURCE_FILES:
            raise PlanetError(f"{where}: {len(files)} files, above Venus's {MAX_SOURCE_FILES} cap")
        deps_raw = t.get("depends_on", [])
        if not isinstance(deps_raw, list):
            raise PlanetError(f"{where}.depends_on: expected a list of cartridge ids")
        deps = tuple(check_id(d, f"{where}.depends_on[{j}]") for j, d in enumerate(deps_raw))
        if len(set(deps)) != len(deps):
            raise PlanetError(f"{where}.depends_on: a dependency is listed twice")
        if cid in deps:
            raise PlanetError(f"{where}.depends_on: {cid!r} depends on itself")
        targets.append(Target(cid, sources, tests, deps))
    known = {t.cartridge_id for t in targets}
    for t in targets:
        for d in t.depends_on:
            if d not in known:
                raise PlanetError(f"target {t.cartridge_id!r} depends_on {d!r}, which is not a target of this planet")
    topological_order(targets)                   # refuses a dependency cycle
    return {"planet_id": planet_id, "domain": domain, "source_repo": source, "indra_max_depth": depth,
            "targets": tuple(targets), **resolved}


def load_planet(planet_file: str | os.PathLike[str]) -> Planet:
    """Read ``planet.json`` once through the regular-file guard and validate it. Read-only: writes nothing."""
    path = os.path.normpath(os.path.abspath(os.fspath(planet_file)))
    root = os.path.dirname(path)
    reject_links(root, where="planet workspace")
    try:
        data = read_regular_bytes(path, max_bytes=MAX_PLANET_BYTES)
        obj = strict_json_loads(data, path)
    except FileNotFoundError as e:
        raise PlanetError(f"{path} does not exist") from e
    except (IntegrityError, OSError) as e:
        raise PlanetError(f"{path}: {type(e).__name__}: {e}") from e
    fields = validate_planet_obj(obj, root)
    for key in ("cartridges_dir", "ledger_path", "vault_dir", "reports_dir"):
        rel = os.path.relpath(fields[key], root).replace(os.sep, "/")
        reject_links(root, rel, where=f"planet.workspace_paths.{key}")
    source = fields["source_repo"]
    if source is not None:
        if not os.path.isdir(source.path):
            raise PlanetError(f"planet.source_repo.path {source.path} is not an existing directory")
        reject_links(source.path, where="planet.source_repo.path")
    return Planet(path, root, fields["planet_id"], fields["domain"], source, fields["cartridges_dir"],
                  fields["ledger_path"], fields["vault_dir"], fields["reports_dir"], fields["targets"],
                  fields["indra_max_depth"])


# ============================================================================================== source bytes
def load_sources(planet: Planet, rels: Iterable[str]) -> dict[str, bytes]:
    """The exact bytes of each relative source path, read-only.

    Pinned (``source_repo.commit``): ``git cat-file blob <commit>:<path>`` through the Phase 2B read-only git query
    (``--no-optional-locks``, ``core.autocrlf=false``); the commit must resolve to itself. Otherwise the working file
    under the source root, through the regular-file guard, refusing any symlinked or junctioned component.
    """
    out: dict[str, bytes] = {}
    repo = planet.source_repo
    if repo is not None and repo.commit is not None:
        try:
            if resolve_commit(repo.path, repo.commit) != repo.commit:
                raise PlanetError(f"{repo.path}: pinned commit {repo.commit} does not resolve to itself")
        except BenchError as e:
            raise PlanetError(str(e)) from e
    for rel in rels:
        check_relpath(rel, "source path")
        if repo is not None and repo.commit is not None:
            try:
                data = read_blob(repo.path, repo.commit, rel)
            except BenchError as e:
                raise PlanetError(f"{rel} is not readable at {repo.commit}: {e}") from e
            if len(data) > MAX_SOURCE_BYTES:
                raise PlanetError(f"{rel} at {repo.commit} is larger than the {MAX_SOURCE_BYTES}-byte cap")
        else:
            root = planet.source_root
            reject_links(root, rel, where="source file")
            full = os.path.join(root, *rel.split("/"))
            try:
                data = read_regular_bytes(full, max_bytes=MAX_SOURCE_BYTES)
            except FileNotFoundError as e:
                raise PlanetError(f"source file {full} does not exist") from e
            except (IntegrityError, OSError) as e:
                raise PlanetError(f"source file {full}: {type(e).__name__}: {e}") from e
        out[rel] = data
    return out


def materialize(files: Mapping[str, bytes], dest_root: str) -> list[str]:
    """Write ``files`` under a fresh scratch ``dest_root`` (exclusive create); returns the absolute paths."""
    root = os.path.normpath(os.path.abspath(dest_root))
    written: list[str] = []
    for rel, data in sorted(files.items()):
        check_relpath(rel, "materialized path")
        dest = os.path.normpath(os.path.join(root, *rel.split("/")))
        if not is_inside(dest, root):
            raise PlanetError(f"{rel!r} escapes the scratch root")
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        create_exclusive(dest, data)
        written.append(dest)
    return written


# ============================================================================================== Indra's Net
def mount_verified(path: str, ledger_path: str, *, lock_timeout: float = DEFAULT_LOCK_TIMEOUT_S
                   ) -> tuple[Cartridge, str]:
    """``(cartridge, file_sha256)`` only if ``verify_live`` and the Saturn read agree on the same bytes."""
    live_path = canonical_live_path(path)
    if is_link_or_junction(live_path):
        raise IndraError(f"{live_path} is a symlink or junction")
    try:
        live = verify_live(live_path, ledger_path, lock_timeout=lock_timeout)
        verified = read_verified_cartridge(live_path)
    except FileNotFoundError as e:
        raise IndraError(f"{live_path} does not exist (broken pointer target or not reduced yet)") from e
    except (IntegrityError, OSError) as e:
        raise IndraError(f"verify_live refused {live_path}: {type(e).__name__}: {e}") from e
    if verified.file_sha256 != live.sha256:
        raise IndraError(f"{live_path} changed between Pluto verification and the Saturn read")
    return verified.cartridge, verified.file_sha256


@dataclass(frozen=True)
class IndraNode:
    cartridge_id: str
    core_checksum: str
    core_invariants: tuple[str, ...]
    file_sha256: str
    path: str
    depth: int


@dataclass(frozen=True)
class IndraLink:
    source: str
    target: str
    relation: str
    pointer_sha256: str                          # what the pointer holds: the target's core_checksum
    live_sha256: str                             # the target's verify_live file SHA-256 (pinned by handoff bindings)


@dataclass(frozen=True)
class IndraNet:
    primary: IndraNode
    siblings: tuple[IndraNode, ...]              # sorted by (depth, cartridge_id); the primary is not included
    links: tuple[IndraLink, ...]                 # every verified pointer edge, in traversal order
    max_depth: int
    truncated: tuple[str, ...]                   # ids referenced from depth max_depth, deliberately not resolved

    def context_block(self) -> dict[str, Any]:
        """The read-only holographic block: only each sibling's id, core_checksum and core_invariants."""
        return {
            "schema": INDRA_SCHEMA, "primary_cartridge_id": self.primary.cartridge_id, "max_depth": self.max_depth,
            "siblings": [{"cartridge_id": n.cartridge_id, "core_checksum": n.core_checksum,
                          "core_invariants": list(n.core_invariants)} for n in self.siblings],
            "truncated_beyond_depth": list(self.truncated),
        }

    def context_bytes(self) -> bytes:
        return canonical_json_bytes(self.context_block()) + b"\n"

    def pointer_hashes(self) -> tuple[tuple[str, str, str], ...]:
        """``(source, target, target file SHA-256)`` per link: the exact bytes one handoff run is bound to."""
        return tuple(sorted({(link.source, link.target, link.live_sha256) for link in self.links}))


def _pointer_target_path(cartridges_dir: str, target: object) -> tuple[str, str]:
    try:
        cid = check_id(target, "pointer.target_cartridge")
    except PlanetError as e:
        raise IndraError(f"broken pointer: {e}") from e
    return cid, os.path.join(cartridges_dir, cartridge_file_name(cid))


def resolve_pointer_graph(primary_path: str | os.PathLike[str], *, ledger_path: str | os.PathLike[str],
                          cartridges_dir: str | os.PathLike[str], max_depth: int = DEFAULT_MAX_DEPTH,
                          lock_timeout: float = DEFAULT_LOCK_TIMEOUT_S) -> IndraNet:
    """Breadth-first, fail-closed resolution of the verified pointer graph rooted at ``primary_path``. Read-only."""
    if type(max_depth) is not int or max_depth < 1:
        raise IndraError(f"max_depth must be an int >= 1 (bool is not accepted), got {max_depth!r}")
    ledger = os.fspath(ledger_path)
    folder = os.path.normpath(os.path.abspath(os.fspath(cartridges_dir)))
    primary_cart, primary_sha = mount_verified(os.fspath(primary_path), ledger, lock_timeout=lock_timeout)
    root = IndraNode(primary_cart["ren"]["cartridge_id"], primary_cart["core_checksum"],
                     tuple(primary_cart["core_invariants"]), primary_sha, canonical_live_path(primary_path), 0)
    nodes: dict[str, IndraNode] = {root.cartridge_id: root}
    carts: dict[str, Cartridge] = {root.cartridge_id: primary_cart}
    edges: dict[str, list[str]] = {root.cartridge_id: []}
    pending: list[tuple[str, int, str, str, str]] = []   # (source, index, target, pointer sha256, relation)
    truncated: set[str] = set()
    queue: deque[str] = deque([root.cartridge_id])
    while queue:
        cid = queue.popleft()
        node = nodes[cid]
        for i, pointer in enumerate(carts[cid]["pointers"]):
            target, target_path = _pointer_target_path(folder, pointer["target_cartridge"])
            if target == cid:
                raise IndraError(f"pointer cycle: {cid} -> {cid} (a cartridge points at itself)")
            if target not in nodes:
                if node.depth >= max_depth:
                    truncated.add(target)
                    continue
                if len(nodes) >= MAX_INDRA_NODES:
                    raise IndraError(f"Indra's Net exceeds {MAX_INDRA_NODES} cartridges; narrow max_depth")
                cart, sha = mount_verified(target_path, ledger, lock_timeout=lock_timeout)
                claimed = cart["ren"]["cartridge_id"]
                if claimed != target:
                    raise IndraError(f"{cid}.pointers[{i}]: {target_path} claims cartridge_id {claimed!r}, not "
                                     f"{target!r}")
                nodes[target] = IndraNode(target, cart["core_checksum"], tuple(cart["core_invariants"]), sha,
                                          canonical_live_path(target_path), node.depth + 1)
                carts[target] = cart
                edges[target] = []
                queue.append(target)
            edges[cid].append(target)
            pending.append((cid, i, target, pointer["sha256"], pointer["relation"]))
    # Structure first. A core_checksum seals only core_invariants (never pointers), so two cartridges CAN point at
    # each other with matching hashes: the hash check below would pass such a cycle. Checking the graph shape
    # before any hash refuses every cycle as a cycle, whatever its pointers hold.
    cycle = _find_cycle(edges, list(edges))
    if cycle is not None:
        raise IndraError(f"pointer cycle: {' -> '.join(cycle)}")
    links: list[IndraLink] = []
    for cid, i, target, pointer_sha, relation in pending:
        core = nodes[target].core_checksum       # from a node that already passed verify_live (full file)
        if pointer_sha != core:
            raise IndraError(f"{cid}.pointers[{i}] -> {target}: pointer sha256 {pointer_sha} is not the target's "
                             f"verified core_checksum {core} (sibling core evolved or swapped; re-reduce {cid})")
        links.append(IndraLink(cid, target, relation, pointer_sha, nodes[target].file_sha256))
    siblings = tuple(sorted((n for n in nodes.values() if n.depth > 0), key=lambda n: (n.depth, n.cartridge_id)))
    return IndraNet(root, siblings, tuple(links), max_depth, tuple(sorted(truncated - set(nodes))))


def assert_real_dir(path: str, where: str) -> None:
    """Fail closed unless ``path`` exists and is a real directory (not a symlink or NTFS junction)."""
    try:
        st = os.lstat(path)
    except FileNotFoundError as e:
        raise PlanetError(f"{where}: {path} does not exist (run `python -m sol init` first)") from e
    if not stat.S_ISDIR(st.st_mode) or is_link_or_junction(path):
        raise PlanetError(f"{where}: {path} is not a real directory (symlinks and junctions are refused)")
