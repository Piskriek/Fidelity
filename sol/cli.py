"""Sol CLI: ``python -m sol`` — the single Phase 3 orchestrator over a Planet workspace.

why= one entry point, every guard reused.

Subcommands (exit codes: ``0`` OK/PASS/EXPORTED, ``1`` refused/error, ``2`` usage, ``3`` HONEST_NULL, ``4`` DEGRADED):

* ``init``    — scaffold an isolated Planet workspace (``planet.json``, ``cartridges/``, ``pluto/vault/``,
  ``neptune/``, ``reports/``). An existing ``planet.json`` is never overwritten; no external repo is written.
* ``reduce``  — topologically order the targets by ``depends_on`` and run ``venus.reduce.reduce_to_cartridge`` for
  each, reading sources read-only (``git cat-file`` at the pinned commit, or the working files), and fill verified
  ``pointers[]`` (``target_cartridge``, the dependency's ``core_checksum`` read from a ``verify_live``-verified file,
  ``relation="depends_on"``). Binding the sealed core keeps dependents valid across commentary-only changes (Jubilee
  prunes, Kintsugi notes); a handoff bundle still pins every sibling's exact file SHA-256.
* ``expand``  — resolve the target's Indra's Net, mount its read-only context block into Earth's ``Spectrum``,
  pre-register a multi-file Fravashi ``Field``, and route Mercury -> Earth (Ma guard, Mars, gate, ledger) -> Bob
  (Guna telemetry + breaker); an HONEST_NULL appends a permanent ``kintsugi_regression`` note to the target through
  Pluto's compare-and-swap (``core_checksum`` unchanged). ``handoff-export`` writes a bundle; ``handoff-consume``
  verifies the bundle's run id, Ka, bindings and re-rendered prompt SHA-256 before Earth runs; ``ollama`` calls a
  local model.
* ``jubilee`` — ``bob.telemetry.run_jubilee`` over the Planet's ledger, vault and cartridges, plus Indra's Net.
* ``status``  — a strictly read-only audit (zero disk writes; a missing ledger or workspace directory is reported,
  never created).
"""
from __future__ import annotations

import argparse
import contextlib
import json
import os
import shutil
import sys
import tempfile
from collections import Counter
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Final

from benchmarks.golf_manager_roundtrip import BenchError, fidelity_provenance, pick_model, probe_ollama, resolve_commit
from bob.telemetry import observe_expand, run_jubilee
from earth.expand import (
    _TEXTURE_SUFFIXES, TEXTURES, ExpandResult, Field, FravashiCheck, Ka, Ren, Spectrum, StagedOutput, expand,
    mount_ib, record_kintsugi_regression, render_prompt,
)
from mercury.router import (
    DEFAULT_OLLAMA_HOST, Adapter, HandoffAdapter, HandoffBinding, MercuryError, MercuryRequest, OllamaAdapter,
    check_relpath, check_run_id, ka_for_handoff, ka_for_ollama, ka_json, make_ba, read_reply_file, token_counter,
    utc_sast_stamps,
)
from neptune.ledger import LedgerError, LedgerRow, verify_chain
from schemas.primitives import IntegrityError, create_exclusive, sha256_hex, utc_now
from schemas.saturn_cartridge import Cartridge, Pointer
from sol.planet import (
    DEFAULT_WORKSPACE_PATHS, PLANET_FILE, PLANET_SCHEMA, IndraError, IndraNet, Planet, PlanetError, Target,
    assert_real_dir, is_inside, is_link_or_junction, load_planet, load_sources, materialize, mount_verified,
    reject_links, resolve_pointer_graph, topological_order, validate_planet_obj,
)
from venus.reduce import make_isnad, reduce_to_cartridge

__all__ = [
    "EXIT_OK", "EXIT_ERROR", "EXIT_USAGE", "EXIT_HONEST_NULL", "EXIT_DEGRADED", "SolError", "ExpandPlan",
    "build_field", "expand_plan", "execute_expand", "build_parser", "main",
]

EXIT_OK: Final = 0
EXIT_ERROR: Final = 1
EXIT_USAGE: Final = 2
EXIT_HONEST_NULL: Final = 3
EXIT_DEGRADED: Final = 4
INDRA_DIR: Final = "indra"
HANDOFF_DIR: Final = "handoff"


class SolError(IntegrityError):
    """A Sol command was refused (fail-closed)."""


def _say(line: str = "") -> None:
    print(line, flush=True)


def _short(digest: str | None) -> str:
    return "-" if not digest else digest[:16]


def _json_bytes(obj: Any) -> bytes:
    return (json.dumps(obj, indent=2, sort_keys=True, ensure_ascii=False) + "\n").encode("utf-8")


def _workspace_dirs(planet: Planet) -> tuple[tuple[str, str], ...]:
    return (("cartridges_dir", planet.cartridges_dir), ("vault_dir", planet.vault_dir),
            ("reports_dir", planet.reports_dir), ("ledger_path parent", os.path.dirname(planet.ledger_path)))


def _require_workspace(planet: Planet) -> None:
    for where, path in _workspace_dirs(planet):
        assert_real_dir(path, where)


# ======================================================================================================== init
def cmd_init(args: argparse.Namespace) -> int:
    root = os.path.normpath(os.path.abspath(args.dir))
    if os.path.lexists(root) and (is_link_or_junction(root) or not os.path.isdir(root)):
        raise SolError(f"{root} exists and is not a real directory (symlinks and junctions are refused)")
    planet_file = os.path.join(root, PLANET_FILE)
    if os.path.lexists(planet_file):
        raise SolError(f"{planet_file} already exists; refusing to overwrite a Planet")
    source: dict[str, Any] | None = None
    if args.source_repo is not None:
        repo = os.path.normpath(os.path.abspath(args.source_repo))
        if not os.path.isdir(repo) or is_link_or_junction(repo):
            raise SolError(f"--source-repo {repo} is not a real directory")
        if is_inside(root, repo):
            raise SolError(f"--dir {root} is inside the read-only source repo {repo}")
        commit = None
        if args.commit is not None:
            try:
                commit = resolve_commit(repo, args.commit)        # read-only rev-parse
            except BenchError as e:
                raise SolError(str(e)) from e
        source = {"path": repo, "commit": commit}
    elif args.commit is not None:
        raise SolError("--commit needs --source-repo")
    obj: dict[str, Any] = {"schema": PLANET_SCHEMA, "planet_id": args.planet, "domain": args.domain,
                           "workspace_paths": dict(DEFAULT_WORKSPACE_PATHS), "targets": []}
    if source is not None:
        obj["source_repo"] = source
    fields = validate_planet_obj(obj, root)      # every check runs before anything touches the disk
    os.makedirs(root, exist_ok=True)
    reject_links(root, where="--dir")
    created: list[str] = []
    for key in ("cartridges_dir", "vault_dir", "reports_dir"):
        rel = DEFAULT_WORKSPACE_PATHS[key]
        reject_links(root, rel, where=key)
        os.makedirs(fields[key], exist_ok=True)
        assert_real_dir(fields[key], key)
        created.append(rel + "/")
    ledger_dir = os.path.dirname(fields["ledger_path"])
    reject_links(root, os.path.relpath(ledger_dir, root).replace(os.sep, "/"), where="ledger_path parent")
    os.makedirs(ledger_dir, exist_ok=True)
    assert_real_dir(ledger_dir, "ledger_path parent")
    created.append(os.path.relpath(ledger_dir, root).replace(os.sep, "/") + "/")
    create_exclusive(planet_file, _json_bytes(obj))
    _say(f"sol init: Planet {args.planet!r} ({args.domain}) at {root}")
    _say(f"  planet.json  {planet_file}")
    _say(f"  created      {', '.join(sorted(created))}")
    if source is not None:
        _say(f"  source_repo  {source['path']} (read-only; commit {source['commit'] or 'unpinned working tree'})")
    _say("  next         add targets to planet.json, then: python -m sol reduce --planet-file "
         f"\"{planet_file}\" --all")
    return EXIT_OK


# ====================================================================================================== reduce
def _dependency_pointers(planet: Planet, target: Target) -> list[Pointer]:
    pointers: list[Pointer] = []
    for dep in target.depends_on:
        path = planet.cartridge_path(dep)
        try:
            cart, _sha = mount_verified(path, planet.ledger_path)
        except IndraError as e:
            raise SolError(f"{target.cartridge_id} depends_on {dep!r}, which is not a verified live cartridge "
                           f"(reduce it first, or use --all): {e}") from e
        if cart["ren"]["cartridge_id"] != dep:
            raise SolError(f"{path} claims cartridge_id {cart['ren']['cartridge_id']!r}, not {dep!r}")
        # mount_verified just proved the whole file (verify_live); the pointer binds its sealed core, so a
        # commentary-only change to the dependency (Jubilee prune, Kintsugi note) never stales this dependent.
        pointers.append({"target_cartridge": dep, "sha256": cart["core_checksum"], "relation": "depends_on"})
    return pointers


def cmd_reduce(args: argparse.Namespace) -> int:
    planet = load_planet(args.planet_file)
    _require_workspace(planet)
    if not planet.targets:
        raise SolError("planet.json declares no targets")
    order = topological_order(planet.targets) if args.all else (planet.target(args.target).cartridge_id,)
    fid, dirty = fidelity_provenance()
    _say(f"sol reduce: planet {planet.planet_id} ({planet.domain}); source {planet.source_label()}")
    _say(f"  order: {' -> '.join(order)}")
    entries: list[dict[str, Any]] = []
    for cid in order:
        target = planet.target(cid)
        files = load_sources(planet, target.files)
        pointers = _dependency_pointers(planet, target)
        scratch = tempfile.mkdtemp(prefix="sol-reduce-")
        try:
            materialize(files, scratch)
            isnad = make_isnad(
                git_commit=f"{planet.source_label()}; fidelity@{fid}{'+dirty' if dirty else ''}",
                test_run_id=f"sol-reduce:{planet.planet_id}:{cid}", timestamp_utc=utc_now(),
                verified_by="venus.reduce Barzakh validate_cartridge (shape/checksum only, not semantics); "
                            "sol.reduce depends_on pointers bound to the verify_live-verified core_checksum")
            result = reduce_to_cartridge([os.path.join(scratch, *rel.split("/")) for rel in target.files],
                                         cartridge_path=planet.cartridge_path(cid), ledger_path=planet.ledger_path,
                                         archive_dir=planet.vault_dir, cartridge_id=cid, domain=planet.domain,
                                         isnad=isnad, root=scratch, pointers=pointers)
        finally:
            shutil.rmtree(scratch, ignore_errors=True)
        cart = result.cartridge
        _say(f"  [{result.status}] {cid}: long_count {cart['ren']['long_count']} core_checksum "
             f"{cart['core_checksum']} file_sha256 {result.file_sha256} invariants {len(cart['core_invariants'])} "
             f"pointers {len(cart['pointers'])}")
        for p in cart["pointers"]:
            _say(f"      pointer -> {p['target_cartridge']} ({p['relation']}) sha256 {p['sha256']}")
        entries.append({
            "cartridge_id": cid, "status": result.status, "cartridge_path": result.cartridge_path,
            "file_sha256": result.file_sha256, "core_checksum": cart["core_checksum"],
            "long_count": cart["ren"]["long_count"], "core_invariants": len(cart["core_invariants"]),
            "source_sha256": {rel: sha256_hex(data) for rel, data in sorted(files.items())},
            "pointers": [dict(p) for p in cart["pointers"]], "unknown_slots": list(result.albedo.unknown_slots),
            "stripped_counts": dict(result.albedo.stripped_counts), "ledger_seq": result.live.committed_seq,
        })
    stamps = utc_sast_stamps()
    report_path = os.path.join(planet.reports_dir, f"reduce-{utc_now().replace(':', '').replace('.', '-')}.json")
    create_exclusive(report_path, _json_bytes({
        "schema": "sol-reduce-report-v1", "planet_id": planet.planet_id, "source": planet.source_label(),
        "fidelity_commit": fid, "fidelity_dirty": dirty, "order": list(order), "targets": entries,
        "timestamps": stamps}))
    _say(f"  report: {report_path}")
    return EXIT_OK


# ====================================================================================================== expand
def build_field(allowed: Sequence[str], texture: str) -> Field:
    """The pre-registered multi-file Fravashi contract (single-file is the one-path case)."""
    expected = frozenset(allowed)

    def output_set(staged: StagedOutput) -> tuple[bool, str]:
        got = set(staged.files)
        return got == expected, f"staged {sorted(got)}; pre-registered {sorted(expected)}"

    def lf_only(staged: StagedOutput) -> tuple[bool, str]:
        bad = sorted(rel for rel, data in staged.files.items() if b"\r" in data)
        return not bad, ("no CR bytes" if not bad else f"CR bytes in {bad}")

    kill = (f"the staged set is not exactly {sorted(expected)} (output_set)",
            "any CR byte in any output (lf_only)",
            f"any output failing the {texture} texture check",
            "a reply that breaches the Mercury multi-file protocol (traversal, absolute, duplicate, unallowed, "
            "missing or unclosed blocks)",
            "Ka budget overflow or Ma free headroom below 0.30")
    return Field(checks=(FravashiCheck("output_set", output_set), FravashiCheck("lf_only", lf_only)),
                 kill_criteria=kill)


@dataclass(frozen=True)
class ExpandPlan:
    planet: Planet
    target: Target
    ren: Ren
    cartridge_path: str
    cartridge: Cartridge
    cartridge_sha256: str
    net: IndraNet
    spectrum: Spectrum
    texture: str
    allowed: tuple[str, ...]
    field: Field
    request: MercuryRequest
    binding: HandoffBinding
    spectrum_sha256: Mapping[str, str]


def _element(cartridge: Cartridge) -> dict[str, Any]:
    """The Element exactly as ``earth.expand`` builds it (drift is caught by the prompt SHA-256 on consume)."""
    return {"core_invariants": list(cartridge["core_invariants"]), "state_vector": dict(cartridge["state_vector"]),
            "pointers": [dict(p) for p in cartridge["pointers"]]}


def _check_outputs(allowed: Sequence[str], texture: str) -> tuple[str, ...]:
    if texture not in TEXTURES:
        raise SolError(f"--texture must be one of {sorted(TEXTURES)}")
    if isinstance(allowed, str) or not isinstance(allowed, (tuple, list)):
        raise SolError("allowed output paths must be a list of relative paths, not a single string")
    paths = tuple(allowed)
    for p in paths:
        check_relpath(p, "--allow-file")
        suffix = os.path.splitext(p)[1].lower()
        if suffix not in _TEXTURE_SUFFIXES[texture]:     # Earth's own texture table: one source of truth
            raise SolError(f"--allow-file {p!r}: suffix {suffix or '(none)'} cannot pass the {texture} texture check "
                           f"({sorted(_TEXTURE_SUFFIXES[texture])})")
    return paths


@contextlib.contextmanager
def expand_plan(planet: Planet, *, target_id: str, run_id: str, task: str, texture: str, allowed: Sequence[str],
                spectrum_files: Sequence[str] | None, ka: Ka, max_depth: int | None = None) -> Iterator[ExpandPlan]:
    """Mount (read-only), resolve Indra's Net, stage the Spectrum in a scratch dir, render the exact request."""
    target = planet.target(target_id)
    check_run_id(run_id)
    outputs = _check_outputs(allowed, texture)
    pinned = tuple(target.test_files if spectrum_files is None else spectrum_files)
    declared = {f.casefold() for f in target.files}
    indra_rel = f"{INDRA_DIR}/{target.cartridge_id}.indra.json"
    for p in pinned:
        check_relpath(p, "--spectrum-file")
        if p.casefold() not in declared:
            raise SolError(f"--spectrum-file {p!r} is not one of {target.cartridge_id}'s declared source/test files")
        if p.casefold() == indra_rel.casefold():
            raise SolError(f"--spectrum-file {p!r} collides with the Indra's Net context path")
    cartridge_path = planet.cartridge_path(target.cartridge_id)
    ren = Ren(run_id, target.cartridge_id)
    try:
        ib = mount_ib(ren, cartridge_path, planet.ledger_path)
    except IntegrityError as e:
        raise SolError(f"cannot mount {target.cartridge_id}: {e}") from e
    net = resolve_pointer_graph(cartridge_path, ledger_path=planet.ledger_path, cartridges_dir=planet.cartridges_dir,
                                max_depth=max_depth if max_depth is not None else planet.indra_max_depth)
    if net.primary.file_sha256 != ib.file_sha256:
        raise SolError(f"{cartridge_path} changed between the Earth mount and the Indra's Net resolution")
    files = load_sources(planet, pinned)
    files[indra_rel] = net.context_bytes()
    scratch = tempfile.mkdtemp(prefix="sol-spectrum-")
    try:
        materialize(files, scratch)
        description = (
            f"Sol Phase 3 expand: planet {planet.planet_id} ({planet.domain}), target {target.cartridge_id}. "
            f"TASK: {task} OUTPUTS: write exactly {list(outputs)} (texture {texture}). CONTEXT (read-only): "
            f"element is the mounted {target.cartridge_id} cartridge core; spectrum.files[{indra_rel!r}] is its "
            f"verified Indra's Net ({len(net.siblings)} sibling(s): cartridge_id, core_checksum, core_invariants "
            f"only); other spectrum.files are pinned sources from {planet.source_label()}.")
        spectrum = Spectrum(scratch, (indra_rel, *pinned), description)
        fld = build_field(outputs, texture)
        task_prompt = render_prompt(ren, _element(ib.cartridge), spectrum, spectrum.read(), texture, fld, ka)
        request = MercuryRequest(run_id, task_prompt, outputs, ka.max_output_tokens)
        spectrum_sha = {rel: sha256_hex(data) for rel, data in sorted(files.items())}
        binding = HandoffBinding(target.cartridge_id, ib.file_sha256, ib.cartridge["core_checksum"],
                                 net.pointer_hashes(), fld.fingerprint(), texture, spectrum_sha)
        yield ExpandPlan(planet, target, ren, ib.cartridge_path, ib.cartridge, ib.file_sha256, net, spectrum,
                         texture, outputs, fld, request, binding, spectrum_sha)
    finally:
        shutil.rmtree(scratch, ignore_errors=True)


def _guard_promote_dir(planet: Planet, promote_dir: str | None) -> str | None:
    if promote_dir is None:
        return None
    path = os.path.normpath(os.path.abspath(promote_dir))
    if planet.source_repo is not None and is_inside(path, planet.source_repo.path):
        raise SolError(f"--promote-dir {path} is inside the read-only source repo {planet.source_repo.path}")
    if not os.path.isdir(path) or is_link_or_junction(path):
        raise SolError(f"--promote-dir {path} is not an existing real directory")
    return path


def _report_path(planet: Planet, run_id: str) -> str:
    path = os.path.join(planet.reports_dir, f"{check_run_id(run_id)}.json")
    if os.path.lexists(path):
        raise SolError(f"{path} exists: run ids are single-use")
    return path


def execute_expand(plan: ExpandPlan, adapter: Adapter, ka: Ka, *, promote_dir: str | None = None) -> int:
    """Mercury -> Earth (Ma, Mars, gate, ledger) -> Bob; write the run report; print the verdict."""
    planet = plan.planet
    report_path = _report_path(planet, plan.ren.run_id)
    promote = _guard_promote_dir(planet, promote_dir)
    record: dict[str, Any] = {}
    result = expand(plan.ren, plan.cartridge_path, ka, make_ba(adapter, plan.allowed, record), plan.spectrum,
                    plan.texture, plan.field, ledger_path=planet.ledger_path, promote_dir=promote,  # type: ignore[arg-type]
                    token_counter=token_counter(plan.allowed))
    kintsugi = _record_kintsugi(plan, result)
    observation = observe_expand(planet.ledger_path, result)
    reply_text = record.pop("reply_text", None)
    reply_path = None
    if isinstance(reply_text, str):
        reply_path = os.path.join(planet.reports_dir, f"{plan.ren.run_id}.reply.txt")
        create_exclusive(reply_path, reply_text.encode("utf-8", "surrogatepass"))
    reading, decision = observation.reading, observation.decision
    report = {
        "schema": "sol-expand-report-v1", "run_id": plan.ren.run_id, "verdict": result.status,
        "end_stage": result.stage, "failures": list(result.failures),
        "planet_id": planet.planet_id, "target": plan.target.cartridge_id, "texture": plan.texture,
        "allowed_paths": list(plan.allowed), "adapter": {"label": adapter.label, "live": adapter.live, **record},
        "cartridge": {"path": plan.cartridge_path, "file_sha256": plan.cartridge_sha256,
                      "core_checksum": result.core_checksum, "long_count": plan.cartridge["ren"]["long_count"]},
        "indra_net": {"max_depth": plan.net.max_depth, "siblings": [s.cartridge_id for s in plan.net.siblings],
                      "links": [{"source": link.source, "target": link.target, "relation": link.relation,
                                 "sha256": link.live_sha256} for link in plan.net.links],
                      "truncated_beyond_depth": list(plan.net.truncated)},
        "spectrum_sha256": dict(plan.spectrum_sha256), "field_fingerprint": result.field_fingerprint,
        "ka": ka_json(ka), "prompt_tokens_estimate": result.prompt_tokens,
        "free_headroom_ratio": result.free_headroom_ratio, "output_tokens": result.output_tokens,
        "checks": [c.as_json() for c in result.checks], "unchecked_invariants": len(result.unchecked_invariants),
        "artifacts_sha256": {rel: sha256_hex(data) for rel, data in sorted(result.artifacts.items())},
        "promoted": list(result.promoted_paths), "guna": reading.as_json(),
        "breaker": {"tripped": decision.tripped, "reasons": list(decision.reasons),
                    "recommendation": decision.recommendation},
        "ledger": {"path": planet.ledger_path, "expand_event_seq": result.ledger_event["seq"],
                   "expand_event_hash": result.ledger_event["event_hash"],
                   "telemetry_event_seq": observation.telemetry_event["seq"]},
        "kintsugi": kintsugi, "reply_file": reply_path, "timestamps": utc_sast_stamps(),
    }
    create_exclusive(report_path, _json_bytes(report))
    _say(f"sol expand: {result.status} ({result.stage}) run {plan.ren.run_id} target {plan.target.cartridge_id} "
         f"via {adapter.label}")
    for f in result.failures:
        _say(f"  failure: {f}")
    _say(f"  checks {result.checks_passed}/{len(result.checks)} passed; artifacts {len(result.artifacts)}; "
         f"promoted {len(result.promoted_paths)}; Indra's Net siblings {len(plan.net.siblings)}")
    _say(f"  guna: clarity {reading.clarity:.4f} churn {reading.churn} drag {reading.drag:.1f}"
         f"{' (zero_delta)' if reading.zero_delta else ''}; breaker {'TRIPPED' if decision.tripped else 'closed'}")
    if kintsugi is not None:
        if kintsugi["recorded"]:
            _say(f"  kintsugi_regression appended to {plan.target.cartridge_id}: core_checksum unchanged "
                 f"{_short(kintsugi['core_checksum'])}; file sha256 {_short(kintsugi['file_sha256_before'])} -> "
                 f"{_short(kintsugi['file_sha256_after'])}")
        else:
            _say(f"  kintsugi_regression NOT recorded: {kintsugi['error']}"[:600])
    _say(f"  report: {report_path}")
    if kintsugi is not None and not kintsugi["recorded"]:
        return EXIT_ERROR                        # the HONEST_NULL is logged, but its permanent note is missing
    return EXIT_OK if result.status == "PASS" else EXIT_HONEST_NULL


def _record_kintsugi(plan: ExpandPlan, result: ExpandResult) -> dict[str, Any] | None:
    """On HONEST_NULL, append the permanent ``kintsugi_regression`` note via Pluto's CAS; ``None`` on PASS.

    ``record_kintsugi_regression`` re-verifies the live file, refuses a changed core and swaps with
    ``expected_prior_sha256``; the result is re-mounted to prove the note is last and the core is unchanged.
    Dependents stay valid: their pointers bind this cartridge's ``core_checksum``, which the note never changes.
    A failure is reported in the run report (and makes the command exit 1), never swallowed.
    """
    if result.status != "HONEST_NULL":
        return None
    planet = plan.planet
    if result.cartridge_path is None or result.core_checksum is None:
        return {"recorded": False, "error": "the run never mounted a cartridge; nothing to annotate"}
    try:
        receipt = record_kintsugi_regression(result, planet.ledger_path, archive_dir=planet.vault_dir)
        after, after_sha = mount_verified(result.cartridge_path, planet.ledger_path)
        if after["core_checksum"] != result.core_checksum:
            raise SolError("kintsugi changed core_checksum")
        log = after["commentary_log"]
        if not log or log[-1]["type"] != "kintsugi_regression":
            raise SolError("the kintsugi_regression entry is not the last commentary entry")
    except (IntegrityError, OSError) as e:
        return {"recorded": False, "error": f"{type(e).__name__}: {e}"[:500]}
    return {"recorded": True, "core_checksum": after["core_checksum"], "file_sha256_before": plan.cartridge_sha256,
            "file_sha256_after": after_sha, "commentary_entries": len(log), "archive_path": receipt.archive_path,
            "ledger_seq": receipt.transition_event["seq"]}


def _consume_hint(args: argparse.Namespace, run_id: str) -> str:
    parts = ["python -m sol expand", f'--planet-file "{os.path.abspath(args.planet_file)}"',
             f"--target {args.target}", f"--task {json.dumps(args.task)}", f"--texture {args.texture}",
             *[f"--allow-file {p}" for p in args.allow_file],
             *[f"--spectrum-file {p}" for p in (args.spectrum_file or [])],
             "--adapter handoff-consume", f"--run-id {run_id}", "--response-file reply.txt"]
    if args.context_window is not None:
        parts.append(f"--context-window {args.context_window}")
    if args.max_output_tokens is not None:
        parts.append(f"--max-output-tokens {args.max_output_tokens}")
    if args.max_depth is not None:
        parts.append(f"--max-depth {args.max_depth}")
    return " ".join(parts)


def _handoff_ka(args: argparse.Namespace) -> Ka:
    try:
        return ka_for_handoff(args.context_window if args.context_window is not None else 1_048_576,
                              args.max_output_tokens if args.max_output_tokens is not None else 65_536)
    except IntegrityError as e:
        raise SolError(f"invalid handoff Ka: {e}") from e


def cmd_expand(args: argparse.Namespace) -> int:
    planet = load_planet(args.planet_file)
    _require_workspace(planet)
    if args.adapter == "handoff-consume":
        if args.run_id is None or args.response_file is None:
            raise SolError("handoff-consume needs --run-id and --response-file")
        run_id = check_run_id(args.run_id)
        _, manifest_path = HandoffAdapter.bundle_paths(os.path.join(planet.reports_dir, HANDOFF_DIR), run_id)
        manifest = HandoffAdapter.load_manifest(manifest_path)
        ka = _handoff_ka(args)
        with expand_plan(planet, target_id=args.target, run_id=run_id, task=args.task, texture=args.texture,
                         allowed=args.allow_file, spectrum_files=args.spectrum_file, ka=ka,
                         max_depth=args.max_depth) as plan:
            # Drift is a refused input, not a model run: checked before Earth logs anything or consumes the run id.
            HandoffAdapter.preflight(manifest, run_id=run_id, ka=ka, request=plan.request, binding=plan.binding)
            _report_path(planet, run_id)
            text = read_reply_file(args.response_file)
            adapter = HandoffAdapter(text, manifest.prompt_sha256, output_tokens=args.output_tokens,
                                     source=os.path.basename(args.response_file))
            return execute_expand(plan, adapter, ka, promote_dir=args.promote_dir)

    if args.response_file is not None:
        raise SolError("--response-file is only used with --adapter handoff-consume")
    run_id = check_run_id(args.run_id or f"{args.target}-{utc_now().replace(':', '').replace('.', '-')}")
    if args.adapter == "handoff-export":
        ka = _handoff_ka(args)
        _report_path(planet, run_id)
        with expand_plan(planet, target_id=args.target, run_id=run_id, task=args.task, texture=args.texture,
                         allowed=args.allow_file, spectrum_files=args.spectrum_file, ka=ka,
                         max_depth=args.max_depth) as plan:
            context = {"planet_id": planet.planet_id, "target": plan.target.cartridge_id, "task": args.task,
                       "indra_siblings": [s.cartridge_id for s in plan.net.siblings],
                       "source": planet.source_label()}
            out = HandoffAdapter.export_bundle(os.path.join(planet.reports_dir, HANDOFF_DIR), plan.request, ka=ka,
                                               binding=plan.binding, context=context,
                                               kill_criteria=plan.field.kill_criteria,
                                               consume_hint=_consume_hint(args, run_id))
        _say(f"sol expand: EXPORTED handoff bundle for run {run_id} target {args.target}")
        _say(f"  prompt sha256 {out['prompt_sha256']} ({out['prompt_bytes']} bytes, ~{out['prompt_tokens_estimate']} "
             f"tokens); free headroom {out['free_headroom_ratio']:.4f}")
        _say(f"  Indra's Net pointers bound: {len(out['pointer_hashes'])}")
        _say(f"  bundle: {out['bundle_md']}")
        _say(f"  manifest: {out['bundle_json']}")
        return EXIT_OK

    # ollama
    num_ctx = args.num_ctx
    ka = ka_for_ollama(num_ctx, args.max_output_tokens if args.max_output_tokens is not None else 4096,
                       args.timeout_s)
    # Probe first: an unreachable server or a missing model is a refused input (exit 1), not a logged model run.
    try:
        installed = probe_ollama(args.ollama_host)
    except BenchError as e:
        raise SolError(f"Ollama at {args.ollama_host} could not be probed; nothing was run or logged: {e}") from e
    model = pick_model(installed, args.model)
    if model is None:
        raise SolError(f"model {args.model!r} is not installed in Ollama (installed: {installed})" if args.model
                       else "Ollama reports no installed model")
    adapter = OllamaAdapter(model, host=args.ollama_host, num_ctx=num_ctx, timeout_s=args.timeout_s)
    with expand_plan(planet, target_id=args.target, run_id=run_id, task=args.task, texture=args.texture,
                     allowed=args.allow_file, spectrum_files=args.spectrum_file, ka=ka,
                     max_depth=args.max_depth) as plan:
        return execute_expand(plan, adapter, ka, promote_dir=args.promote_dir)


# ===================================================================================================== jubilee
def _indra_lines(planet: Planet, max_depth: int | None = None) -> tuple[list[str], bool]:
    lines: list[str] = []
    ok = True
    for target in planet.targets:
        path = planet.cartridge_path(target.cartridge_id)
        if not os.path.lexists(path):
            lines.append(f"  [--] indra {target.cartridge_id}: not reduced yet")
            ok = False
            continue
        try:
            net = resolve_pointer_graph(path, ledger_path=planet.ledger_path, cartridges_dir=planet.cartridges_dir,
                                        max_depth=max_depth or planet.indra_max_depth)
        except (IntegrityError, OSError) as e:
            lines.append(f"  [FAIL] indra {target.cartridge_id}: {type(e).__name__}: {e}"[:600])
            ok = False
            continue
        declared = set(target.depends_on)
        linked = {link.target for link in net.links if link.source == target.cartridge_id}
        missing = sorted(declared - linked)
        if missing:
            ok = False
        lines.append(f"  [{'ok' if not missing else 'FAIL'}] indra {target.cartridge_id}: {len(net.links)} verified "
                     f"link(s), {len(net.siblings)} sibling(s), depth <= {net.max_depth}"
                     + (f"; declared depends_on without a pointer: {missing} (re-reduce)" if missing else "")
                     + (f"; truncated beyond depth: {list(net.truncated)}" if net.truncated else ""))
        for link in net.links:
            lines.append(f"       {link.source} -> {link.target} ({link.relation}) pointer sha256 "
                         f"{link.pointer_sha256} == core_checksum; live file sha256 {link.live_sha256} verified")
    return lines, ok


def cmd_jubilee(args: argparse.Namespace) -> int:
    planet = load_planet(args.planet_file)
    _require_workspace(planet)
    if not os.path.lexists(planet.ledger_path):
        raise SolError(f"{planet.ledger_path} does not exist: nothing to audit (run sol reduce first); "
                       "the Jubilee never creates a ledger")
    report = run_jubilee(planet.ledger_path, archive_dir=planet.vault_dir, pointer_dir=planet.cartridges_dir)
    counts = report.event["payload"]["counts"]
    _say(f"sol jubilee: {report.status} planet {planet.planet_id}; ledger head before seq "
         f"{report.ledger_head_seq_before}; jubilee_completed seq {report.event['seq']} "
         f"{_short(report.event['event_hash'])}")
    _say(f"  tracked {counts['tracked']} verified {counts['verified']} missing {counts['missing']} failed "
         f"{counts['failed']}; pointers ok {counts['pointers_ok']} flagged {counts['pointers_flagged']}; commentary "
         f"pruned {counts['commentary_pruned']}; duplicate ids {counts['duplicate_cartridge_ids']}")
    for c in report.cartridges:
        _say(f"  [{c.status}] {os.path.basename(c.live_path)} sha256 {_short(c.sha256)} {c.detail}"[:400])
        for p in c.pointers:
            _say(f"       pointer -> {p.target_cartridge} ({p.relation}): {p.status} via {p.match}")
    lines, indra_ok = _indra_lines(planet)
    for line in lines:
        _say(line)
    healthy = report.status == "OK" and indra_ok
    _say(f"  verdict: {'OK' if healthy else 'DEGRADED'}")
    return EXIT_OK if healthy else EXIT_DEGRADED


# ====================================================================================================== status
@dataclass
class _LedgerScan:
    counts: Counter[str]
    telemetry: dict[str, LedgerRow]
    breaker_hashes: set[str]
    last_jubilee: LedgerRow | None = None

    def __call__(self, row: LedgerRow) -> None:
        self.counts[row["event_type"]] += 1
        payload = row["payload"]
        if row["event_type"] == "telemetry_recorded" and isinstance(payload.get("subject"), str):
            self.telemetry[payload["subject"]] = row
        elif row["event_type"] == "circuit_breaker_tripped" and isinstance(payload.get("telemetry_event_hash"), str):
            self.breaker_hashes.add(payload["telemetry_event_hash"])
        elif row["event_type"] == "jubilee_completed":
            self.last_jubilee = row


def cmd_status(args: argparse.Namespace) -> int:
    """Strictly read-only: ``load_planet``, ``lstat`` of the workspace dirs, ``verify_chain``, ``verify_live`` and
    Saturn reads only. A missing, non-directory or linked ``vault_dir`` (or other workspace dir) is DEGRADED."""
    planet = load_planet(args.planet_file)
    problems: list[str] = []
    _say(f"sol status: planet {planet.planet_id} ({planet.domain}) at {planet.planet_file}")
    _say(f"  source: {planet.source_label()}")
    for where, path in _workspace_dirs(planet):  # lstat only: a missing directory is reported, never created
        try:
            assert_real_dir(path, where)
        except PlanetError as e:
            _say(f"  workspace: [FAIL] {e}"[:600])
            problems.append(f"{where} missing or invalid")
    scan = _LedgerScan(Counter(), {}, set())
    if not os.path.lexists(planet.ledger_path):
        _say(f"  ledger: absent ({planet.ledger_path}); nothing reduced yet (status never creates it)")
        problems.append("ledger absent")
        chain_ok = False
    else:
        try:
            head = verify_chain(planet.ledger_path, visit=scan)
            chain_ok = True
            _say(f"  ledger: chain OK, {head.seq} rows, head {_short(head.event_hash)}; "
                 + ", ".join(f"{k} {v}" for k, v in sorted(scan.counts.items())))
        except (LedgerError, OSError) as e:
            chain_ok = False
            problems.append("ledger chain broken")
            _say(f"  ledger: BROKEN: {type(e).__name__}: {e}"[:600])
    try:
        _say(f"  order: {' -> '.join(topological_order(planet.targets)) or '(no targets)'}")
    except PlanetError as e:
        problems.append(str(e))
    if not planet.targets:
        problems.append("no targets")
    for target in planet.targets:
        path = planet.cartridge_path(target.cartridge_id)
        if not os.path.lexists(path):
            _say(f"  [--] {target.cartridge_id}: not reduced ({path})")
            problems.append(f"{target.cartridge_id} not reduced")
            continue
        if not chain_ok:
            _say(f"  [FAIL] {target.cartridge_id}: cannot verify without an intact ledger")
            problems.append(f"{target.cartridge_id} unverifiable")
            continue
        try:
            cart, sha = mount_verified(path, planet.ledger_path)
        except IndraError as e:
            _say(f"  [FAIL] {target.cartridge_id}: {e}"[:600])
            problems.append(f"{target.cartridge_id} failed verify_live")
            continue
        _say(f"  [ok] {target.cartridge_id}: verify_live OK long_count {cart['ren']['long_count']} core_checksum "
             f"{cart['core_checksum']} file_sha256 {sha} invariants {len(cart['core_invariants'])} pointers "
             f"{len(cart['pointers'])} commentary {len(cart['commentary_log'])}")
    if chain_ok:
        lines, indra_ok = _indra_lines(planet)
        for line in lines:
            _say(line)
        if not indra_ok:
            problems.append("Indra's Net not fully valid")
    open_breakers = 0
    if scan.telemetry:
        for subject, row in sorted(scan.telemetry.items()):
            reading = row["payload"].get("reading", {})
            tripped = row["event_hash"] in scan.breaker_hashes
            open_breakers += tripped
            _say(f"  guna {subject}: status {row['payload'].get('status')} clarity {reading.get('clarity')} churn "
                 f"{reading.get('churn')} drag {reading.get('drag')} (seq {row['seq']}); breaker "
                 f"{'TRIPPED' if tripped else 'closed'}")
    else:
        _say("  guna: no telemetry yet (no expand run observed)")
    if open_breakers:
        problems.append(f"{open_breakers} circuit breaker(s) tripped")
    if scan.last_jubilee is not None:
        _say(f"  jubilee: last {scan.last_jubilee['payload'].get('status')} at seq {scan.last_jubilee['seq']} "
             f"({scan.last_jubilee['timestamp_utc']})")
    else:
        _say("  jubilee: never run")
    verdict = "OK" if not problems else "DEGRADED"
    _say(f"  verdict: {verdict}" + (f" ({'; '.join(problems)})" if problems else ""))
    return EXIT_OK if verdict == "OK" else EXIT_DEGRADED


# ====================================================================================================== parser
def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m sol", description="Sol Phase 3 orchestrator (Mercury gateway, "
                                     "Indra's Net multi-cartridge mesh). Exit: 0 OK/PASS, 1 refused, 2 usage, "
                                     "3 HONEST_NULL, 4 DEGRADED.")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("init", help="scaffold an isolated Planet workspace")
    p.add_argument("--dir", required=True)
    p.add_argument("--planet", required=True, help="planet_id")
    p.add_argument("--domain", required=True)
    p.add_argument("--source-repo", help="read-only git repository the targets are reduced from")
    p.add_argument("--commit", help="pin source_repo to this commit (resolved read-only with git rev-parse)")
    p.set_defaults(func=cmd_init)

    p = sub.add_parser("reduce", help="Venus reduce every (or one) target in dependency order")
    p.add_argument("--planet-file", required=True)
    group = p.add_mutually_exclusive_group(required=True)
    group.add_argument("--target", help="one cartridge_id (its dependencies must already be verified live)")
    group.add_argument("--all", action="store_true", help="every target, topologically ordered by depends_on")
    p.set_defaults(func=cmd_reduce)

    p = sub.add_parser("expand", help="Mercury -> Earth -> Mars -> Bob for one target")
    p.add_argument("--planet-file", required=True)
    p.add_argument("--target", required=True)
    p.add_argument("--task", required=True)
    p.add_argument("--texture", required=True, choices=sorted(TEXTURES))
    p.add_argument("--allow-file", action="append", required=True, help="a pre-registered output path (repeat)")
    p.add_argument("--adapter", required=True, choices=["handoff-export", "handoff-consume", "ollama"])
    p.add_argument("--response-file", help="handoff-consume: the saved external reply")
    p.add_argument("--promote-dir", help="promote PASS artifacts here (exclusive create; never the source repo)")
    p.add_argument("--run-id", help="single-use run id (generated for export/ollama; required for consume)")
    p.add_argument("--spectrum-file", action="append",
                   help="a declared source/test file to pin into the Spectrum (repeat; default: the test_files)")
    p.add_argument("--max-depth", type=int, help="Indra's Net hops (default: planet indra_max_depth)")
    p.add_argument("--context-window", type=int, help="handoff: the target session's window (default 1048576)")
    p.add_argument("--max-output-tokens", type=int, help="default 65536 (handoff) / 4096 (ollama)")
    p.add_argument("--output-tokens", type=int, help="handoff-consume: the measured reply token count, if known")
    p.add_argument("--model", help="ollama model (default: probe and pick an installed coder model)")
    p.add_argument("--ollama-host", default=DEFAULT_OLLAMA_HOST)
    p.add_argument("--num-ctx", type=int, default=16384)
    p.add_argument("--timeout-s", type=float, default=900.0)
    p.set_defaults(func=cmd_expand)

    p = sub.add_parser("jubilee", help="Bob's Jubilee across the Planet")
    p.add_argument("--planet-file", required=True)
    p.set_defaults(func=cmd_jubilee)

    p = sub.add_parser("status", help="strictly read-only audit")
    p.add_argument("--planet-file", required=True)
    p.set_defaults(func=cmd_status)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    reconfigure = getattr(sys.stdout, "reconfigure", None)
    if callable(reconfigure):                    # a cp1252 console must never crash on a non-ASCII path
        reconfigure(errors="backslashreplace")
    args = build_parser().parse_args(argv)
    try:
        return int(args.func(args))
    except (IntegrityError, OSError) as e:      # every refusal is fail-closed and named; nothing is swallowed
        print(f"sol {args.cmd}: REFUSED: {type(e).__name__}: {e}", file=sys.stderr, flush=True)
        return EXIT_ERROR
