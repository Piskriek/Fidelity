"""Phase 3: sol/planet.py (planet.json + Indra's Net) and sol/cli.py (``python -m sol``) end to end.

Hermetic: local Planet workspaces under TEMP, a throwaway git repository for the pinned-commit path, and mocked
Ollama openers. Junction cases run only on Windows (``mklink /J``, no admin rights needed).
"""
from __future__ import annotations

import contextlib
import hashlib
import io
import json
import os
import subprocess
import sys
import shutil
import tempfile
import unittest
import unittest.mock
from typing import Any

from mercury.router import FixtureAdapter, OllamaAdapter, ka_for_handoff, ka_for_ollama
from pluto.archive import archive_and_replace, create_live
from schemas.primitives import sha256_hex
from schemas.saturn_cartridge import append_commentary, compute_core_checksum, evolve_core, parse_cartridge_bytes, \
    read_verified_cartridge, serialize_cartridge
import sol.cli
from sol.cli import EXIT_DEGRADED, EXIT_ERROR, EXIT_HONEST_NULL, EXIT_OK, SolError, execute_expand, expand_plan, main
from bob.telemetry import DEFAULT_RETENTION_CAP
from sol.planet import (
    IndraError, PlanetError, Target, load_planet, load_sources, resolve_pointer_graph, topological_order,
    validate_planet_obj,
)
from tests.janus2_support import JanusCase
from tests.janus_support import TempDirCase, make_cartridge
from tests.test_mercury_router import FakeOpener, ollama_body

WINDOWS = os.name == "nt"
BASE_TS = """// Base par model.
// invariant: every par is within 3..5
export const MAX_PAR = 5;
export function par(hole: number): number {
  return 3 + (hole % 3);
}
"""
SCORE_TS = """import { par } from './base';
// invariant: toPar is strokes minus par
export function toPar(hole: number, strokes: number): number {
  return strokes - par(hole);
}
"""
ROUND_TS = """import { toPar } from './score';
export interface Card { strokes: number[] }
export function total(c: Card): number {
  return c.strokes.reduce((s, n, i) => s + toPar(i, n), 0);
}
"""
SCORE_TEST_TS = """import { test } from 'node:test';
import { toPar } from '../src/score';
test('toPar', () => { if (toPar(0, 4) !== 1) throw new Error('x'); });
"""
TS_REPLY = ("=== FILE: out/a.ts ===\nexport const A: number = 1;\n=== END FILE ===\n"
            "=== FILE: out/b.ts ===\n```ts\nexport function b(): number {\n  return 2;\n}\n```\n=== END FILE ===\n")
PY_BAD_REPLY = ("=== FILE: pkg/a.py ===\nVALUE = 1\n=== END FILE ===\n"
                "=== FILE: pkg/b.py ===\ndef broken(:\n    pass\n=== END FILE ===\n")


def git(repo: str, *args: str) -> str:
    proc = subprocess.run(["git", "-c", "safe.directory=*", "-c", "core.autocrlf=false", "-c", "user.name=sol",
                           "-c", "user.email=sol@example.invalid", "-c", "commit.gpgsign=false", "-C", repo, *args],
                          capture_output=True, stdin=subprocess.DEVNULL, check=True)
    return proc.stdout.decode("utf-8").strip()


def make_junction(link: str, target: str) -> None:
    proc = subprocess.run(["cmd", "/c", "mklink", "/J", link, target], capture_output=True, text=True,
                          errors="replace", check=False)
    if proc.returncode != 0:
        raise OSError(f"mklink /J failed ({proc.returncode}): {proc.stdout.strip()} {proc.stderr.strip()}")


def run_sol(*argv: str) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = main(list(argv))
        except SystemExit as e:                  # argparse usage errors
            code = int(e.code or 0)
    return code, out.getvalue(), err.getvalue()


def tree_snapshot(root: str) -> dict[str, Any]:
    snap: dict[str, Any] = {}
    for folder, dirs, files in os.walk(root):
        for d in dirs:
            snap[os.path.relpath(os.path.join(folder, d), root)] = "dir"
        for f in files:
            p = os.path.join(folder, f)
            st = os.stat(p)
            with open(p, "rb") as fh:
                snap[os.path.relpath(p, root)] = (st.st_size, st.st_mtime_ns, hashlib.sha256(fh.read()).hexdigest())
    return snap


def sol_temp_entries() -> set[str]:
    return {n for n in os.listdir(tempfile.gettempdir()) if n.startswith(("sol-", "janus-mars-"))}


# ============================================================================================ planet schema
def planet_obj(**overrides: Any) -> dict[str, Any]:
    obj: dict[str, Any] = {
        "schema": "sol-planet-v1", "planet_id": "demo", "domain": "demo_domain",
        "workspace_paths": {"cartridges_dir": "cartridges", "ledger_path": "neptune/ledger.jsonl",
                            "vault_dir": "pluto/vault", "reports_dir": "reports"},
        "targets": [{"cartridge_id": "base", "source_files": ["src/base.ts"]},
                    {"cartridge_id": "score", "source_files": ["src/score.ts"], "depends_on": ["base"]}],
    }
    obj.update(overrides)
    return obj


class PlanetSchemaTest(TempDirCase):
    def test_valid_planet_resolves_paths_and_order(self) -> None:
        fields = validate_planet_obj(planet_obj(indra_max_depth=2), self.dir)
        self.assertEqual(fields["indra_max_depth"], 2)
        self.assertEqual(fields["ledger_path"], os.path.join(os.path.abspath(self.dir), "neptune", "ledger.jsonl"))
        self.assertEqual(topological_order(fields["targets"]), ("base", "score"))

    def test_refusals(self) -> None:
        def target(**kw: Any) -> dict[str, Any]:
            return planet_obj(targets=[{"cartridge_id": "base", "source_files": ["src/base.ts"], **kw}])
        ws = planet_obj()["workspace_paths"]
        cases: dict[str, dict[str, Any]] = {
            "unknown_top_key": planet_obj(extra=1),
            "missing_key": {k: v for k, v in planet_obj().items() if k != "domain"},
            "bad_schema": planet_obj(schema="sol-planet-v0"),
            "bool_depth": planet_obj(indra_max_depth=True),
            "zero_depth": planet_obj(indra_max_depth=0),
            "float_depth": planet_obj(indra_max_depth=2.0),
            "bad_planet_id": planet_obj(planet_id="../x"),
            "device_id": planet_obj(planet_id="NUL"),
            "trailing_dot_id": planet_obj(planet_id="demo."),
            "ws_unknown_key": planet_obj(workspace_paths={**ws, "extra": "x"}),
            "ws_traversal": planet_obj(workspace_paths={**ws, "vault_dir": "../vault"}),
            "ws_absolute": planet_obj(workspace_paths={**ws, "reports_dir": "C:/reports"}),
            "ws_overlap": planet_obj(workspace_paths={**ws, "vault_dir": "cartridges/vault"}),
            "ledger_in_vault": planet_obj(workspace_paths={**ws, "ledger_path": "pluto/vault/l.jsonl"}),
            "src_traversal": target(source_files=["../outside.ts"]),
            "src_backslash": target(source_files=["src\\base.ts"]),
            "src_unsupported": target(source_files=["README.md"]),
            "src_empty": target(source_files=[]),
            "test_dup": target(test_files=["src/base.ts"]),
            "target_unknown_key": target(name="x"),
            "dep_unknown": target(depends_on=["ghost"]),
            "dep_self": target(depends_on=["base"]),
            "dep_bool": target(depends_on=[True]),
            "dup_id_case": planet_obj(targets=[{"cartridge_id": "base", "source_files": ["a.ts"]},
                                               {"cartridge_id": "BASE", "source_files": ["b.ts"]}]),
            "cycle": planet_obj(targets=[{"cartridge_id": "a", "source_files": ["a.ts"], "depends_on": ["c"]},
                                         {"cartridge_id": "b", "source_files": ["b.ts"], "depends_on": ["a"]},
                                         {"cartridge_id": "c", "source_files": ["c.ts"], "depends_on": ["b"]}]),
            "src_repo_relative": planet_obj(source_repo={"path": "relative/repo"}),
            "src_repo_short_commit": planet_obj(source_repo={"path": os.path.abspath(self.path("r")),
                                                             "commit": "abbf4ce7"}),
            "src_repo_unknown": planet_obj(source_repo={"path": os.path.abspath(self.path("r")), "branch": "x"}),
            "ws_inside_source": planet_obj(source_repo={"path": os.path.dirname(os.path.abspath(self.dir))}),
            "source_is_ws": planet_obj(source_repo={"path": os.path.abspath(self.dir)}),
            "source_is_cartridges_dir": planet_obj(source_repo={"path": os.path.join(os.path.abspath(self.dir),
                                                                                     "cartridges")}),
            "source_inside_vault": planet_obj(source_repo={"path": os.path.join(os.path.abspath(self.dir), "pluto",
                                                                                "vault", "repo")}),
            "source_is_ledger_dir": planet_obj(source_repo={"path": os.path.join(os.path.abspath(self.dir),
                                                                                 "neptune")}),
            "source_inside_ws_root": planet_obj(source_repo={"path": os.path.join(os.path.abspath(self.dir), "src")}),
        }
        why = {"ws_inside_source": "inside (or is) the read-only source repo",
               "source_is_ws": "inside (or is) the read-only source repo",
               "source_is_cartridges_dir": "inside (or is) the read-only source repo",
               "source_inside_vault": "the read-only source repo",
               "source_inside_ws_root": "is inside the Planet workspace"}
        for name, obj in cases.items():
            with self.subTest(name), self.assertRaises(PlanetError) as cm:
                validate_planet_obj(obj, self.dir)
            if name == "cycle":
                self.assertIn("a -> c -> b -> a", str(cm.exception))
            if name in why:
                self.assertIn(why[name], str(cm.exception))
        sibling = os.path.join(os.path.dirname(os.path.abspath(self.dir)), "sibling-repo")   # disjoint: accepted
        self.assertEqual(validate_planet_obj(planet_obj(source_repo={"path": sibling}), self.dir)["source_repo"].path,
                         os.path.normpath(sibling))

    def test_topological_order_is_deterministic(self) -> None:
        targets = [Target("c", ("c.ts",), (), ("a", "b")), Target("a", ("a.ts",), (), ()),
                   Target("b", ("b.ts",), (), ("a",)), Target("d", ("d.ts",), (), ())]
        self.assertEqual(topological_order(targets), ("a", "b", "c", "d"))

    def test_load_planet_refuses_strict_json_breaches(self) -> None:
        for name, raw in {"dup_key": b'{"schema": 1, "schema": 2}', "nan": b'{"x": NaN}', "bom": b"\xef\xbb\xbf{}",
                          "not_object": b"[]"}.items():
            p = self.write(f"{name}.json", raw)
            with self.subTest(name), self.assertRaises(PlanetError):
                load_planet(p)
        with self.assertRaises(PlanetError):
            load_planet(self.path("missing", "planet.json"))

    @unittest.skipUnless(WINDOWS, "NTFS junctions exist only on Windows")
    def test_junctioned_workspace_and_source_dirs_are_refused(self) -> None:
        ws = self.path("ws")
        os.makedirs(os.path.join(ws, "neptune"))
        outside = self.path("outside")
        os.makedirs(outside)
        for d in ("pluto/vault", "reports"):
            os.makedirs(os.path.join(ws, *d.split("/")))
        make_junction(os.path.join(ws, "cartridges"), outside)
        planet_file = os.path.join(ws, "planet.json")
        with open(planet_file, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(planet_obj(), fh)
        with self.assertRaises(PlanetError) as cm:
            load_planet(planet_file)
        self.assertIn("junction", str(cm.exception))
        os.rmdir(os.path.join(ws, "cartridges"))                  # removes the junction, never its target
        os.makedirs(os.path.join(ws, "cartridges"))
        os.makedirs(os.path.join(outside, "src"))
        with open(os.path.join(outside, "src", "base.ts"), "w", encoding="utf-8") as fh:
            fh.write(BASE_TS)
        make_junction(os.path.join(ws, "src"), os.path.join(outside, "src"))
        planet = load_planet(planet_file)
        with self.assertRaises(PlanetError) as cm:
            load_sources(planet, ["src/base.ts"])
        self.assertIn("junction", str(cm.exception))


# ============================================================================================== Indra's Net
class IndraNetTest(JanusCase):
    def setUp(self) -> None:
        super().setUp()
        self.cdir = self.path("cartridges")
        os.mkdir(self.cdir)

    def track(self, cid: str, pointers: list[dict[str, str]] = (), claimed: str | None = None) -> tuple[str, str]:
        """Commit ``<cid>.saturn.json``; return ``(path, core_checksum)`` (what a dependent's pointer binds)."""
        cart = make_cartridge(ren={"cartridge_id": claimed or cid, "domain": "d", "schema_version": "1.0",
                                   "long_count": 0},
                              core_invariants=[f"{cid}: invariant one", f"{cid}: invariant two"],
                              pointers=list(pointers))
        data = serialize_cartridge(cart)
        path = os.path.join(self.cdir, f"{cid}.saturn.json")
        create_live(path, data, self.ledger, 0, {"stage": "test"})
        return path, cart["core_checksum"]

    def replace(self, path: str, change: Any, event: str = "commentary_appended") -> tuple[str, str]:
        """CAS-replace a live cartridge with ``change(cartridge)``; return ``(old file sha256, new file sha256)``."""
        vc = read_verified_cartridge(path)
        new = change(vc.cartridge)
        data = serialize_cartridge(new)
        archive_and_replace(path, data, self.ledger, new["ren"]["long_count"], {"stage": "test"},
                            archive_dir=self.vault, transition_event=event, validate_new=parse_cartridge_bytes,
                            expected_prior_sha256=vc.file_sha256)
        return vc.file_sha256, sha256_hex(data)

    @staticmethod
    def ptr(target: str, sha: str, relation: str = "depends_on") -> dict[str, str]:
        return {"target_cartridge": target, "sha256": sha, "relation": relation}

    def resolve(self, path: str, depth: int = 3) -> Any:
        return resolve_pointer_graph(path, ledger_path=self.ledger, cartridges_dir=self.cdir, max_depth=depth)

    def chain(self) -> tuple[str, str, str]:
        c, c_core = self.track("c")
        b, b_core = self.track("b", [self.ptr("c", c_core)])
        a, _ = self.track("a", [self.ptr("b", b_core)])
        return a, b, c

    def test_multi_hop_chain_resolves_and_block_is_compact(self) -> None:
        a, _, _ = self.chain()
        net = self.resolve(a)
        self.assertEqual([(n.cartridge_id, n.depth) for n in net.siblings], [("b", 1), ("c", 2)])
        self.assertEqual([(link.source, link.target) for link in net.links], [("a", "b"), ("b", "c")])
        for link, node in zip(net.links, net.siblings):           # pointer == core; live == the verified file
            self.assertEqual(link.pointer_sha256, node.core_checksum)
            with open(node.path, "rb") as fh:
                self.assertEqual(link.live_sha256, sha256_hex(fh.read()))
        self.assertEqual(net.pointer_hashes(), tuple(sorted((link.source, link.target, link.live_sha256)
                                                            for link in net.links)))
        block = json.loads(net.context_bytes())
        self.assertEqual(block["primary_cartridge_id"], "a")
        for sibling in block["siblings"]:
            self.assertEqual(set(sibling), {"cartridge_id", "core_checksum", "core_invariants"})
        self.assertEqual(net.context_bytes(), self.resolve(a).context_bytes())     # deterministic
        self.assertTrue(net.context_bytes().endswith(b"\n") and b"\r" not in net.context_bytes())

    def test_max_depth_truncates_honestly(self) -> None:
        a, _, _ = self.chain()
        net = self.resolve(a, depth=1)
        self.assertEqual([n.cartridge_id for n in net.siblings], ["b"])
        self.assertEqual(net.truncated, ("c",))
        for bad in (0, -1, True, 1.5):
            with self.subTest(bad=bad), self.assertRaises(IndraError):
                self.resolve(a, depth=bad)  # type: ignore[arg-type]

    def test_diamond_is_not_a_cycle(self) -> None:
        d, d_core = self.track("d")
        b, b_core = self.track("b", [self.ptr("d", d_core)])
        c, c_core = self.track("c", [self.ptr("d", d_core)])
        a, _ = self.track("a", [self.ptr("b", b_core), self.ptr("c", c_core)])
        net = self.resolve(a)
        self.assertEqual([n.cartridge_id for n in net.siblings], ["b", "c", "d"])
        self.assertEqual(len(net.links), 4)

    def test_cycles_fail_closed(self) -> None:
        a, _ = self.track("a", [self.ptr("b", "0" * 64)])
        self.track("b", [self.ptr("a", "1" * 64)])
        with self.assertRaises(IndraError) as cm:
            self.resolve(a)
        self.assertIn("pointer cycle: a -> b -> a", str(cm.exception))
        selfloop, _ = self.track("s", [self.ptr("s", "2" * 64)])
        with self.assertRaises(IndraError) as cm:
            self.resolve(selfloop)
        self.assertIn("points at itself", str(cm.exception))

    def test_cycle_with_matching_core_checksums_is_still_a_cycle(self) -> None:
        # core_checksum seals only core_invariants, so mutual pointers CAN carry each other's true checksums.
        invariants = {cid: [f"{cid}: invariant one", f"{cid}: invariant two"] for cid in ("x", "y")}
        cores = {cid: compute_core_checksum(inv) for cid, inv in invariants.items()}
        x, _ = self.track("x", [self.ptr("y", cores["y"])])
        _, y_core = self.track("y", [self.ptr("x", cores["x"])])
        self.assertEqual(y_core, cores["y"])                       # the hashes genuinely match
        with self.assertRaises(IndraError) as cm:
            self.resolve(x)
        self.assertIn("pointer cycle: x -> y -> x", str(cm.exception))

    def test_tampered_sibling_is_refused(self) -> None:
        a, b, _ = self.chain()
        with open(b, "ab") as fh:
            fh.write(b" ")
        with self.assertRaises(IndraError) as cm:
            self.resolve(a)
        self.assertIn("verify_live refused", str(cm.exception))

    def test_commentary_change_keeps_the_pointer_valid(self) -> None:
        a, b, _ = self.chain()
        old_sha, new_sha = self.replace(
            b, lambda c: append_commentary(c, {"long_count": 0, "type": "audit", "note": "commentary only"}))
        self.assertNotEqual(old_sha, new_sha)
        net = self.resolve(a)                                      # the core is unchanged: still resolves
        link = net.links[0]
        self.assertEqual((link.source, link.target), ("a", "b"))
        self.assertEqual(link.live_sha256, new_sha)                # the new file was verified (verify_live)
        self.assertEqual(link.pointer_sha256, net.siblings[0].core_checksum)

    def test_evolved_sibling_core_makes_the_pointer_stale(self) -> None:
        a, b, _ = self.chain()
        isnad = read_verified_cartridge(b).cartridge["isnad"]
        self.replace(b, lambda c: evolve_core(c, [*c["core_invariants"], "b: a new invariant"], isnad),
                     "cartridge_evolved")
        with self.assertRaises(IndraError) as cm:
            self.resolve(a)
        self.assertIn("is not the target's verified core_checksum", str(cm.exception))

    def test_cartridge_id_mismatch_is_refused(self) -> None:
        b, b_core = self.track("b", claimed="impostor")
        a, _ = self.track("a", [self.ptr("b", b_core)])
        with self.assertRaises(IndraError) as cm:
            self.resolve(a)
        self.assertIn("claims cartridge_id 'impostor'", str(cm.exception))

    def test_untracked_missing_and_invalid_targets_are_refused(self) -> None:
        stray = serialize_cartridge(make_cartridge(ren={"cartridge_id": "u", "domain": "d", "schema_version": "1.0",
                                                        "long_count": 0}, pointers=[]))
        with open(os.path.join(self.cdir, "u.saturn.json"), "wb") as fh:
            fh.write(stray)                                        # on disk but never committed to the ledger
        for target, why in (("u", "untracked"), ("ghost", "does not exist"), ("../evil", "broken pointer")):
            a, _ = self.track(f"a-{target.strip('./')}", [self.ptr(target, sha256_hex(stray))])
            with self.subTest(target), self.assertRaises(IndraError) as cm:
                self.resolve(a)
            self.assertIn(why, str(cm.exception))

    def test_primary_itself_must_verify(self) -> None:
        a, _, _ = self.chain()
        with open(a, "ab") as fh:
            fh.write(b"\n")
        with self.assertRaises(IndraError):
            self.resolve(a)


# ================================================================================================= CLI cases
class PlanetCase(TempDirCase):
    """A fresh ``sol init`` workspace with local (unpinned) sources: base <- score <- round."""

    def setUp(self) -> None:
        super().setUp()
        self.ws = self.path("planet")
        code, out, err = run_sol("init", "--dir", self.ws, "--planet", "demo", "--domain", "demo_domain")
        self.assertEqual(code, EXIT_OK, err)
        self.planet_file = os.path.join(self.ws, "planet.json")
        self.put("src/base.ts", BASE_TS)
        self.put("src/score.ts", SCORE_TS)
        self.put("src/round.ts", ROUND_TS)
        self.put("tests/score.test.ts", SCORE_TEST_TS)
        self.set_targets([   # declared out of order on purpose: reduce --all must sort them
            {"cartridge_id": "round", "source_files": ["src/round.ts"], "depends_on": ["score"]},
            {"cartridge_id": "score", "source_files": ["src/score.ts"], "test_files": ["tests/score.test.ts"],
             "depends_on": ["base"]},
            {"cartridge_id": "base", "source_files": ["src/base.ts"]},
        ])
        self.ledger = os.path.join(self.ws, "neptune", "ledger.jsonl")
        self.reports = os.path.join(self.ws, "reports")

    def put(self, rel: str, text: str) -> str:
        p = os.path.join(self.ws, *rel.split("/"))
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
        return p

    def set_targets(self, targets: list[dict[str, Any]], **extra: Any) -> None:
        with open(self.planet_file, encoding="utf-8") as fh:
            obj = json.load(fh)
        obj["targets"] = targets
        obj.update(extra)
        with open(self.planet_file, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(obj, fh, indent=2)

    def sol(self, *argv: str) -> tuple[int, str, str]:
        return run_sol(*argv)

    def ledger_rows(self) -> list[dict[str, Any]]:
        if not os.path.exists(self.ledger):
            return []
        with open(self.ledger, "rb") as fh:
            return [json.loads(line) for line in fh.read().split(b"\n")[:-1]]

    def cart(self, cid: str) -> tuple[dict[str, Any], str]:
        vc = read_verified_cartridge(os.path.join(self.ws, "cartridges", f"{cid}.saturn.json"))
        return vc.cartridge, vc.file_sha256  # type: ignore[return-value]

    def expand_args(self, run_id: str, adapter: str, texture: str = "typescript_code",
                    files: tuple[str, ...] = ("out/a.ts", "out/b.ts"), target: str = "score", *extra: str
                    ) -> list[str]:
        args = ["expand", "--planet-file", self.planet_file, "--target", target, "--task",
                "Write two helper modules for the scorer.", "--texture", texture, "--adapter", adapter,
                "--run-id", run_id]
        for f in files:
            args += ["--allow-file", f]
        return args + list(extra)

    def reply(self, name: str, text: str) -> str:
        p = self.path(name)
        with open(p, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
        return p


class SolInitTest(PlanetCase):
    def test_init_scaffolds_and_never_overwrites(self) -> None:
        for d in ("cartridges", "pluto/vault", "neptune", "reports"):
            self.assertTrue(os.path.isdir(os.path.join(self.ws, *d.split("/"))), d)
        self.assertFalse(os.path.exists(self.ledger))
        code, _, err = run_sol("init", "--dir", self.ws, "--planet", "demo", "--domain", "x")
        self.assertEqual(code, EXIT_ERROR)
        self.assertIn("refusing to overwrite", err)
        code, _, err = run_sol("init", "--dir", self.path("other"), "--planet", "../bad", "--domain", "x")
        self.assertEqual(code, EXIT_ERROR)
        self.assertFalse(os.path.exists(self.path("other")))       # validated before anything was created
        code, _, err = run_sol("init", "--dir", self.path("x"), "--planet", "p", "--domain", "d", "--commit", "abc")
        self.assertEqual(code, EXIT_ERROR)
        self.assertIn("--commit needs --source-repo", err)
        inner = os.path.join(self.ws, "inner")
        code, _, err = run_sol("init", "--dir", inner, "--planet", "p", "--domain", "d", "--source-repo", self.ws)
        self.assertEqual(code, EXIT_ERROR)
        self.assertIn("inside the read-only source repo", err)

    def test_usage_errors_exit_2(self) -> None:
        self.assertEqual(run_sol("reduce", "--planet-file", self.planet_file)[0], 2)      # --target/--all needed
        self.assertEqual(run_sol("expand", "--planet-file", self.planet_file)[0], 2)

    def test_status_on_a_fresh_planet_is_degraded_and_writes_nothing(self) -> None:
        before, temp_before = tree_snapshot(self.ws), sol_temp_entries()
        code, out, _ = self.sol("status", "--planet-file", self.planet_file)
        self.assertEqual(code, EXIT_DEGRADED)
        self.assertIn("ledger: absent", out)
        self.assertEqual(tree_snapshot(self.ws), before)
        self.assertEqual(sol_temp_entries(), temp_before)
        self.assertFalse(os.path.exists(self.ledger))

    def test_jubilee_never_creates_a_ledger(self) -> None:
        code, _, err = self.sol("jubilee", "--planet-file", self.planet_file)
        self.assertEqual(code, EXIT_ERROR)
        self.assertIn("never creates a ledger", err)
        self.assertFalse(os.path.exists(self.ledger))


class SolReduceTest(PlanetCase):
    def test_reduce_all_orders_topologically_and_binds_pointers(self) -> None:
        code, out, err = self.sol("reduce", "--planet-file", self.planet_file, "--all")
        self.assertEqual(code, EXIT_OK, err)
        self.assertIn("order: base -> score -> round", out)
        base, base_sha = self.cart("base")
        score, score_sha = self.cart("score")
        rnd, _ = self.cart("round")
        self.assertEqual(base["pointers"], [])
        # Pointers bind the dependency's verified core_checksum (Seam #1), never its file SHA-256.
        self.assertEqual(score["pointers"], [{"target_cartridge": "base", "sha256": base["core_checksum"],
                                              "relation": "depends_on"}])
        self.assertEqual(rnd["pointers"], [{"target_cartridge": "score", "sha256": score["core_checksum"],
                                            "relation": "depends_on"}])
        self.assertNotIn(score["pointers"][0]["sha256"], (base_sha, score_sha))
        created = [r["payload"]["live_path"] for r in self.ledger_rows() if r["event_type"] == "cartridge_created"]
        self.assertEqual([os.path.basename(p) for p in created],
                         ["base.saturn.json", "score.saturn.json", "round.saturn.json"])
        self.assertTrue(any(inv.startswith("tests/score.test.ts :: ") for inv in score["core_invariants"]))
        code, out, _ = self.sol("reduce", "--planet-file", self.planet_file, "--all")       # idempotent re-reduce
        self.assertEqual(code, EXIT_OK)
        self.assertEqual(out.count("[unchanged]"), 3)

    def test_changed_dependency_re_points_its_dependents(self) -> None:
        self.assertEqual(self.sol("reduce", "--planet-file", self.planet_file, "--all")[0], EXIT_OK)
        self.put("src/base.ts", BASE_TS + "export const MIN_PAR = 3;\n")
        round_before = self.cart("round")
        code, out, _ = self.sol("reduce", "--planet-file", self.planet_file, "--all")
        self.assertEqual(code, EXIT_OK)
        # base's core changed, so score re-points (score evolves; its own core_invariants do not change). round's
        # pointer binds score's unchanged core_checksum, so round stays [unchanged]; Indra still verifies every hop.
        self.assertIn("[evolved] base", out)
        self.assertIn("[evolved] score", out)
        self.assertIn("[unchanged] round", out)
        base, _ = self.cart("base")
        self.assertEqual(self.cart("score")[0]["pointers"][0]["sha256"], base["core_checksum"])
        self.assertEqual(self.cart("round"), round_before)
        self.assertEqual(self.sol("status", "--planet-file", self.planet_file)[0], EXIT_OK)

    def test_single_target_needs_live_dependencies(self) -> None:
        code, _, err = self.sol("reduce", "--planet-file", self.planet_file, "--target", "score")
        self.assertEqual(code, EXIT_ERROR)
        self.assertIn("reduce it first", err)
        self.assertEqual(self.sol("reduce", "--planet-file", self.planet_file, "--target", "base")[0], EXIT_OK)
        self.assertEqual(self.sol("reduce", "--planet-file", self.planet_file, "--target", "score")[0], EXIT_OK)
        self.assertEqual(self.sol("reduce", "--planet-file", self.planet_file, "--target", "nope")[0], EXIT_ERROR)

    def test_dependency_cycle_fails_closed_before_any_write(self) -> None:
        self.set_targets([{"cartridge_id": "a", "source_files": ["src/base.ts"], "depends_on": ["b"]},
                          {"cartridge_id": "b", "source_files": ["src/score.ts"], "depends_on": ["a"]}])
        code, _, err = self.sol("reduce", "--planet-file", self.planet_file, "--all")
        self.assertEqual(code, EXIT_ERROR)
        self.assertIn("depends_on cycle", err)
        self.assertFalse(os.path.exists(self.ledger))

    def test_status_after_tampering_is_degraded(self) -> None:
        self.assertEqual(self.sol("reduce", "--planet-file", self.planet_file, "--all")[0], EXIT_OK)
        with open(os.path.join(self.ws, "cartridges", "base.saturn.json"), "ab") as fh:
            fh.write(b" ")
        code, out, _ = self.sol("status", "--planet-file", self.planet_file)
        self.assertEqual(code, EXIT_DEGRADED)
        self.assertIn("[FAIL] base", out)
        self.assertIn("[FAIL] indra score", out)
        self.assertEqual(self.sol("jubilee", "--planet-file", self.planet_file)[0], EXIT_DEGRADED)


class SolPinnedGitTest(TempDirCase):
    """Sources come from ``git cat-file`` at the pinned commit: a dirty working tree never leaks in."""

    def test_reduce_reads_the_committed_blob_and_never_writes_the_repo(self) -> None:
        repo = self.path("repo")
        os.makedirs(os.path.join(repo, "src"))
        for rel, text in (("src/base.ts", BASE_TS), ("src/score.ts", SCORE_TS)):
            with open(os.path.join(repo, *rel.split("/")), "w", encoding="utf-8", newline="\n") as fh:
                fh.write(text)
        git(repo, "init", "-q")
        git(repo, "add", "-A")
        git(repo, "commit", "-q", "-m", "fixture")
        commit = git(repo, "rev-parse", "HEAD")
        with open(os.path.join(repo, "src", "base.ts"), "a", encoding="utf-8", newline="\n") as fh:
            fh.write("export const DIRTY_WORKTREE_ONLY = 1;\n")
        # The test's own status probe must not refresh .git/index either (git does that on a racily clean entry).
        status_before = git(repo, "--no-optional-locks", "status", "--porcelain")
        tree_before = tree_snapshot(repo)
        ws = self.path("ws")
        code, _, err = run_sol("init", "--dir", ws, "--planet", "pinned", "--domain", "d", "--source-repo", repo,
                               "--commit", "HEAD")
        self.assertEqual(code, EXIT_OK, err)
        planet_file = os.path.join(ws, "planet.json")
        with open(planet_file, encoding="utf-8") as fh:
            obj = json.load(fh)
        self.assertEqual(obj["source_repo"]["commit"], commit)
        obj["targets"] = [{"cartridge_id": "score", "source_files": ["src/score.ts"], "depends_on": ["base"]},
                          {"cartridge_id": "base", "source_files": ["src/base.ts"]}]
        with open(planet_file, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(obj, fh)
        code, out, err = run_sol("reduce", "--planet-file", planet_file, "--all")
        self.assertEqual(code, EXIT_OK, err)
        self.assertIn(f"repo@{commit}", out)
        base = read_verified_cartridge(os.path.join(ws, "cartridges", "base.saturn.json")).cartridge
        self.assertFalse(any("DIRTY_WORKTREE_ONLY" in inv for inv in base["core_invariants"]))
        self.assertIn(f"repo@{commit}", base["isnad"]["git_commit"])
        report = [n for n in os.listdir(os.path.join(ws, "reports")) if n.startswith("reduce-")]
        with open(os.path.join(ws, "reports", report[0]), encoding="utf-8") as fh:
            entries = {e["cartridge_id"]: e for e in json.load(fh)["targets"]}
        self.assertEqual(entries["base"]["source_sha256"]["src/base.ts"],
                         hashlib.sha256(BASE_TS.encode("utf-8")).hexdigest())
        self.assertEqual(tree_snapshot(repo), tree_before)        # byte- and mtime-identical, .git included
        self.assertEqual(git(repo, "--no-optional-locks", "status", "--porcelain"), status_before)
        code, out, _ = run_sol("expand", "--planet-file", planet_file, "--target", "score", "--task", "t",
                               "--texture", "typescript_code", "--allow-file", "out/a.ts", "--adapter",
                               "handoff-export", "--run-id", "p1", "--promote-dir", repo)
        self.assertEqual(code, EXIT_OK)                         # export ignores promotion; consume would refuse
        code, _, err = run_sol("expand", "--planet-file", planet_file, "--target", "score", "--task", "t",
                               "--texture", "typescript_code", "--allow-file", "out/a.ts", "--adapter",
                               "handoff-consume", "--run-id", "p1", "--response-file",
                               self.write("r.txt", b"=== FILE: out/a.ts ===\nexport const A = 1;\n=== END FILE ===\n"),
                               "--promote-dir", repo)
        self.assertEqual(code, EXIT_ERROR)
        self.assertIn("inside the read-only source repo", err)
        self.assertEqual(tree_snapshot(repo), tree_before)


class SolLifecycleTest(PlanetCase):
    """init -> reduce --all -> status (zero writes) -> expand (export + consume, PASS and HONEST_NULL) -> jubilee."""

    def test_full_lifecycle(self) -> None:
        code, _, err = self.sol("reduce", "--planet-file", self.planet_file, "--all")
        self.assertEqual(code, EXIT_OK, err)

        before, temp_before = tree_snapshot(self.ws), sol_temp_entries()
        code, out, _ = self.sol("status", "--planet-file", self.planet_file)
        self.assertEqual(code, EXIT_OK, out)
        self.assertEqual(tree_snapshot(self.ws), before, "status must never write")
        self.assertEqual(sol_temp_entries(), temp_before)
        self.assertIn("verdict: OK", out)
        self.assertIn("[ok] indra round: 2 verified link(s), 2 sibling(s)", out)

        # ---- multi-file PASS through a handoff bundle
        code, out, err = self.sol(*self.expand_args("pass1", "handoff-export"))
        self.assertEqual(code, EXIT_OK, err)
        self.assertIn("EXPORTED", out)
        manifest_path = os.path.join(self.reports, "handoff", "pass1.handoff.json")
        with open(manifest_path, encoding="utf-8") as fh:
            manifest = json.load(fh)
        _, base_sha = self.cart("base")
        self.assertEqual(manifest["pointer_hashes"], [{"source": "score", "target": "base", "sha256": base_sha}])
        self.assertEqual(manifest["allowed_paths"], ["out/a.ts", "out/b.ts"])
        self.assertEqual(set(manifest["spectrum_sha256"]), {"indra/score.indra.json", "tests/score.test.ts"})
        rows_before = len(self.ledger_rows())
        self.assertEqual(rows_before, len([r for r in self.ledger_rows()]))
        promote = self.path("promoted")
        os.mkdir(promote)
        code, out, err = self.sol(*self.expand_args("pass1", "handoff-consume"), "--response-file",
                                  self.reply("pass1.txt", TS_REPLY), "--promote-dir", promote)
        self.assertEqual(code, EXIT_OK, out + err)
        self.assertIn("sol expand: PASS (ase)", out)
        self.assertIn("guna: clarity 1.0000 churn 0", out)
        with open(os.path.join(promote, "out", "b.ts"), "rb") as fh:
            self.assertEqual(fh.read(), b"export function b(): number {\n  return 2;\n}\n")
        with open(os.path.join(self.reports, "pass1.json"), encoding="utf-8") as fh:
            report = json.load(fh)
        self.assertEqual(report["verdict"], "PASS")
        self.assertEqual(report["indra_net"]["siblings"], ["base"])
        self.assertEqual([c["name"] for c in report["checks"]], ["texture:typescript_code", "output_set", "lf_only"])
        self.assertEqual(report["adapter"]["prompt_sha256"], manifest["prompt_sha256"])
        events = [r["event_type"] for r in self.ledger_rows()[rows_before:]]
        self.assertEqual(events, ["expand_passed", "telemetry_recorded"])
        code, _, err = self.sol(*self.expand_args("pass1", "handoff-consume"), "--response-file",
                                self.path("pass1.txt"))
        self.assertEqual(code, EXIT_ERROR)                       # run ids are single-use
        self.assertIn("single-use", err)

        # ---- multi-file HONEST_NULL (one file fails the python texture check)
        py = ("pkg/a.py", "pkg/b.py")
        code, _, err = self.sol(*self.expand_args("null1", "handoff-export", "python_code", py))
        self.assertEqual(code, EXIT_OK, err)
        code, out, err = self.sol(*self.expand_args("null1", "handoff-consume", "python_code", py),
                                  "--response-file", self.reply("null1.txt", PY_BAD_REPLY))
        self.assertEqual(code, EXIT_HONEST_NULL, out + err)
        self.assertIn("HONEST_NULL (gate)", out)
        self.assertIn("pkg/b.py: SyntaxError", out)
        self.assertIn("kintsugi_regression appended to score: core_checksum unchanged", out)
        events = [r["event_type"] for r in self.ledger_rows()]
        self.assertEqual(events[events.index("honest_null"):][-2:], ["commentary_appended", "telemetry_recorded"])
        self.assertEqual(self.cart("score")[0]["commentary_log"][-1]["type"], "kintsugi_regression")

        # ---- jubilee + a status that now carries Bob's readings
        code, out, err = self.sol("jubilee", "--planet-file", self.planet_file)
        self.assertEqual(code, EXIT_OK, out + err)
        self.assertIn("sol jubilee: OK", out)
        self.assertIn("pointers ok 2 flagged 0", out)
        code, out, _ = self.sol("status", "--planet-file", self.planet_file)
        self.assertEqual(code, EXIT_OK, out)
        self.assertIn("guna score:typescript_code:", out)
        self.assertIn("status HONEST_NULL clarity", out)
        self.assertIn("jubilee: last OK", out)

    def test_consume_drift_is_refused_before_anything_is_logged(self) -> None:
        self.assertEqual(self.sol("reduce", "--planet-file", self.planet_file, "--all")[0], EXIT_OK)
        self.assertEqual(self.sol(*self.expand_args("d1", "handoff-export"))[0], EXIT_OK)
        reply = self.reply("d1.txt", TS_REPLY)
        rows = len(self.ledger_rows())
        cases = {
            "ka": (["--max-output-tokens", "1000"], "Ka drift"),
            "allowed": (["--allow-file", "out/c.ts"], "allowed_paths drift"),
        }
        for name, (extra, why) in cases.items():
            code, _, err = self.sol(*self.expand_args("d1", "handoff-consume"), *extra, "--response-file", reply)
            with self.subTest(name):
                self.assertEqual(code, EXIT_ERROR)
                self.assertIn(why, err)
        args = self.expand_args("d1", "handoff-consume")
        args[args.index("--task") + 1] = "A different task."
        code, _, err = self.sol(*args, "--response-file", reply)
        self.assertEqual(code, EXIT_ERROR)
        self.assertIn("prompt drift", err)
        self.put("src/base.ts", BASE_TS + "export const MIN_PAR = 3;\n")          # a sibling evolves
        self.assertEqual(self.sol("reduce", "--planet-file", self.planet_file, "--all")[0], EXIT_OK)
        rows = len(self.ledger_rows())
        code, _, err = self.sol(*self.expand_args("d1", "handoff-consume"), "--response-file", reply)
        self.assertEqual(code, EXIT_ERROR)
        self.assertIn("binding drift", err)
        self.assertEqual(len(self.ledger_rows()), rows, "a refused consume must not log anything")
        self.assertFalse(os.path.exists(os.path.join(self.reports, "d1.json")))
        code, _, err = self.sol(*self.expand_args("nobundle", "handoff-consume"), "--response-file", reply)
        self.assertEqual(code, EXIT_ERROR)
        self.assertIn("manifest", err)

    def test_expand_refuses_bad_outputs_and_spectrum_files(self) -> None:
        self.assertEqual(self.sol("reduce", "--planet-file", self.planet_file, "--all")[0], EXIT_OK)
        cases = {
            "suffix": (self.expand_args("x1", "handoff-export", "typescript_code", ("out/a.py",)), "texture check"),
            "traversal": (self.expand_args("x2", "handoff-export", "typescript_code", ("../a.ts",)), "traversal"),
            "spectrum": (self.expand_args("x3", "handoff-export") + ["--spectrum-file", "src/base.ts"],
                         "not one of score's declared"),
            "run_id": (self.expand_args("../x4", "handoff-export"), "run_id"),
            "target": (self.expand_args("x5", "handoff-export", target="ghost"), "no target"),
        }
        for name, (args, why) in cases.items():
            code, _, err = self.sol(*args)
            with self.subTest(name):
                self.assertEqual(code, EXIT_ERROR)
                self.assertIn(why, err)

    def test_ollama_route_with_a_mocked_server(self) -> None:
        self.assertEqual(self.sol("reduce", "--planet-file", self.planet_file, "--all")[0], EXIT_OK)
        planet = load_planet(self.planet_file)
        ka = ka_for_ollama(16384, 1000, 30.0)
        allowed = ("out/a.ts", "out/b.ts")
        opener = FakeOpener(ollama_body(TS_REPLY, prompt_count=2000, eval_count=60))
        with expand_plan(planet, target_id="round", run_id="oll1", task="t", texture="typescript_code",
                         allowed=allowed, spectrum_files=None, ka=ka) as plan:
            self.assertEqual([s.cartridge_id for s in plan.net.siblings], ["score", "base"])
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = execute_expand(plan, OllamaAdapter("m", timeout_s=30.0, opener=opener), ka)
        self.assertEqual(code, EXIT_OK, out.getvalue())
        payload = json.loads(opener.calls[0][0].data)  # type: ignore[arg-type]
        self.assertIn('indra/round.indra.json', payload["prompt"])
        self.assertNotIn("reduce((s, n, i)", payload["prompt"])  # raw sibling/primary sources are never dumped
        with open(os.path.join(self.reports, "oll1.json"), encoding="utf-8") as fh:
            report = json.load(fh)
        self.assertEqual(report["output_tokens"], 60)
        self.assertTrue(report["adapter"]["live"])
        with expand_plan(planet, target_id="score", run_id="fix1", task="t", texture="typescript_code",
                         allowed=allowed, spectrum_files=[], ka=ka_for_handoff()) as plan:
            with contextlib.redirect_stdout(io.StringIO()):
                code = execute_expand(plan, FixtureAdapter("no blocks here"), ka_for_handoff())
        self.assertEqual(code, EXIT_HONEST_NULL)

    def test_unreachable_ollama_is_refused_before_anything_is_logged(self) -> None:
        self.assertEqual(self.sol("reduce", "--planet-file", self.planet_file, "--all")[0], EXIT_OK)
        rows = len(self.ledger_rows())
        code, _, err = self.sol(*self.expand_args("o-down", "ollama"), "--ollama-host", "http://127.0.0.1:9",
                                "--model", "m")
        self.assertEqual(code, EXIT_ERROR)
        self.assertIn("nothing was run or logged", err)
        self.assertEqual(len(self.ledger_rows()), rows)
        self.assertFalse(os.path.exists(os.path.join(self.reports, "o-down.json")))

    def test_python_dash_m_sol_entry_point(self) -> None:
        env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        proc = subprocess.run([sys.executable, "-X", "utf8", "-m", "sol", "status", "--planet-file",
                               self.planet_file], cwd=root, env=env, capture_output=True, stdin=subprocess.DEVNULL,
                              check=False)
        self.assertEqual(proc.returncode, EXIT_DEGRADED, proc.stderr)
        self.assertIn(b"sol status: planet demo", proc.stdout)


# ================================================================== Seam #1: pointers bind core_checksum
class SeamOneTest(PlanetCase):
    """A commentary-only change to a dependency (Jubilee prune, Kintsugi note) never stales its dependents."""

    def setUp(self) -> None:
        super().setUp()
        code, _, err = self.sol("reduce", "--planet-file", self.planet_file, "--all")
        self.assertEqual(code, EXIT_OK, err)
        self.base_path = os.path.join(self.ws, "cartridges", "base.saturn.json")

    def score_net(self) -> Any:
        return resolve_pointer_graph(os.path.join(self.ws, "cartridges", "score.saturn.json"), ledger_path=self.ledger,
                                     cartridges_dir=os.path.join(self.ws, "cartridges"))

    def test_jubilee_prune_of_a_dependency_keeps_dependents_valid(self) -> None:
        base, base_sha = self.cart("base")
        updated = base
        for n in range(DEFAULT_RETENTION_CAP + 1):                  # > cap entries
            updated = append_commentary(updated, {"long_count": 0, "type": "audit", "note": f"entry {n}"})
        archive_and_replace(self.base_path, serialize_cartridge(updated), self.ledger, 0, {"stage": "test"},
                            archive_dir=os.path.join(self.ws, "pluto", "vault"), transition_event="commentary_appended",
                            validate_new=parse_cartridge_bytes, expected_prior_sha256=base_sha)
        crowded, crowded_sha = self.cart("base")
        self.assertEqual(len(crowded["commentary_log"]), DEFAULT_RETENTION_CAP + 1)

        code, out, err = self.sol("jubilee", "--planet-file", self.planet_file)
        self.assertEqual(code, EXIT_OK, out + err)
        self.assertIn("sol jubilee: OK", out)
        pruned_n = DEFAULT_RETENTION_CAP + 1 - (DEFAULT_RETENTION_CAP - 1)    # one slot is Bob's own audit note
        self.assertIn(f"commentary pruned {pruned_n}", out)
        self.assertIn(f"pruned {pruned_n} commentary entries", out)
        self.assertIn("pointers ok 2 flagged 0", out)
        self.assertIn("pointer -> base (depends_on): ok via core_checksum", out)
        self.assertIn("[ok] indra score:", out)
        self.assertIn("verdict: OK", out)
        pruned, pruned_sha = self.cart("base")
        self.assertEqual(len(pruned["commentary_log"]), DEFAULT_RETENTION_CAP)
        self.assertEqual(pruned["core_checksum"], base["core_checksum"])
        self.assertNotEqual(pruned_sha, crowded_sha)                # the file changed; the core did not
        jubilee = [r for r in self.ledger_rows() if r["event_type"] == "jubilee_completed"][-1]
        self.assertEqual(jubilee["payload"]["status"], "OK")

        self.assertEqual(self.sol("status", "--planet-file", self.planet_file)[0], EXIT_OK)
        net = self.score_net()
        self.assertEqual([(link.target, link.pointer_sha256, link.live_sha256) for link in net.links],
                         [("base", base["core_checksum"], pruned_sha)])
        code, _, err = self.sol(*self.expand_args("after-prune", "handoff-export"))
        self.assertEqual(code, EXIT_OK, err)
        with open(os.path.join(self.reports, "handoff", "after-prune.handoff.json"), encoding="utf-8") as fh:
            manifest = json.load(fh)
        self.assertEqual(manifest["pointer_hashes"], [{"source": "score", "target": "base", "sha256": pruned_sha}])

    def test_kintsugi_on_honest_null_keeps_dependents_valid(self) -> None:
        base, base_sha = self.cart("base")
        py = ("pkg/a.py", "pkg/b.py")
        code, _, err = self.sol(*self.expand_args("k-null", "handoff-export", "python_code", py, "base"))
        self.assertEqual(code, EXIT_OK, err)
        code, out, err = self.sol(*self.expand_args("k-null", "handoff-consume", "python_code", py, "base"),
                                  "--response-file", self.reply("k-null.txt", PY_BAD_REPLY))
        self.assertEqual(code, EXIT_HONEST_NULL, out + err)
        self.assertIn("kintsugi_regression appended to base: core_checksum unchanged", out)
        after, after_sha = self.cart("base")
        self.assertEqual(after["core_checksum"], base["core_checksum"])
        self.assertNotEqual(after_sha, base_sha)
        self.assertEqual(len(after["commentary_log"]), len(base["commentary_log"]) + 1)
        entry = after["commentary_log"][-1]
        self.assertEqual(entry["type"], "kintsugi_regression")
        self.assertIn("k-null", entry["note"])
        with open(os.path.join(self.reports, "k-null.json"), encoding="utf-8") as fh:
            report = json.load(fh)
        self.assertEqual((report["verdict"], report["kintsugi"]["recorded"]), ("HONEST_NULL", True))
        self.assertEqual((report["kintsugi"]["file_sha256_before"], report["kintsugi"]["file_sha256_after"]),
                         (base_sha, after_sha))
        events = [r["event_type"] for r in self.ledger_rows()]
        self.assertEqual(events[-4:], ["honest_null", "archive_created", "commentary_appended", "telemetry_recorded"])

        self.assertEqual(self.sol("status", "--planet-file", self.planet_file)[0], EXIT_OK)
        net = self.score_net()                                      # the dependent still resolves its dependency
        self.assertEqual([(n.cartridge_id, n.core_checksum) for n in net.siblings], [("base", base["core_checksum"])])
        self.assertEqual(net.links[0].live_sha256, after_sha)
        self.assertEqual(self.sol("jubilee", "--planet-file", self.planet_file)[0], EXIT_OK)

    def test_a_failed_kintsugi_is_reported_and_exits_1(self) -> None:
        planet = load_planet(self.planet_file)
        with expand_plan(planet, target_id="score", run_id="k-fail", task="t", texture="typescript_code",
                         allowed=("out/a.ts",), spectrum_files=[], ka=ka_for_handoff()) as plan, \
                unittest.mock.patch.object(sol.cli, "record_kintsugi_regression",
                                           side_effect=SolError("simulated CAS conflict")):
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = execute_expand(plan, FixtureAdapter("no blocks here"), ka_for_handoff())
        self.assertEqual(code, EXIT_ERROR, out.getvalue())
        self.assertIn("kintsugi_regression NOT recorded: SolError: simulated CAS conflict", out.getvalue())
        with open(os.path.join(self.reports, "k-fail.json"), encoding="utf-8") as fh:
            report = json.load(fh)
        self.assertEqual((report["verdict"], report["kintsugi"]["recorded"]), ("HONEST_NULL", False))


# ========================================================= #4: a change between Earth mount and Indra resolve
class MountRaceTest(PlanetCase):
    def test_cartridge_change_between_mount_and_indra_fails_closed(self) -> None:
        self.assertEqual(self.sol("reduce", "--planet-file", self.planet_file, "--all")[0], EXIT_OK)
        planet = load_planet(self.planet_file)
        score_path = planet.cartridge_path("score")
        real = sol.cli.resolve_pointer_graph
        swapped: list[str] = []

        def change_then_resolve(*args: Any, **kwargs: Any) -> Any:
            # Runs after mount_ib proved the old bytes: a legitimate (verify_live-valid) new version lands, so the
            # resolver itself succeeds and only Sol's mount-vs-Indra comparison can refuse it.
            vc = read_verified_cartridge(score_path)
            new = append_commentary(vc.cartridge, {"long_count": 0, "type": "audit", "note": "raced in"})
            archive_and_replace(score_path, serialize_cartridge(new), planet.ledger_path, 0, {"stage": "test"},
                                archive_dir=planet.vault_dir, transition_event="commentary_appended",
                                validate_new=parse_cartridge_bytes, expected_prior_sha256=vc.file_sha256)
            swapped.append(vc.file_sha256)
            return real(*args, **kwargs)

        rows = len(self.ledger_rows())
        with unittest.mock.patch.object(sol.cli, "resolve_pointer_graph", side_effect=change_then_resolve), \
                self.assertRaises(SolError) as cm:
            with expand_plan(planet, target_id="score", run_id="race1", task="t", texture="typescript_code",
                             allowed=("out/a.ts",), spectrum_files=None, ka=ka_for_handoff()):
                self.fail("the plan must not be yielded")
        self.assertEqual(len(swapped), 1)
        self.assertIn("changed between the Earth mount and the Indra's Net resolution", str(cm.exception))
        new_rows = self.ledger_rows()[rows:]
        self.assertNotIn("expand_passed", [r["event_type"] for r in new_rows])
        self.assertNotIn("honest_null", [r["event_type"] for r in new_rows])
        self.assertFalse(os.path.exists(os.path.join(self.reports, "race1.json")))
        with self.assertRaises(SolError):                          # #5 at the Sol layer: a bare str is refused
            with expand_plan(planet, target_id="score", run_id="race2", task="t", texture="typescript_code",
                             allowed="o.ts", spectrum_files=None, ka=ka_for_handoff()):  # type: ignore[arg-type]
                pass


# ======================================================================== #7: status checks the workspace dirs
class StatusWorkspaceTest(PlanetCase):
    def test_missing_or_non_directory_vault_is_degraded_and_nothing_is_written(self) -> None:
        self.assertEqual(self.sol("reduce", "--planet-file", self.planet_file, "--all")[0], EXIT_OK)
        self.assertEqual(self.sol("status", "--planet-file", self.planet_file)[0], EXIT_OK)
        vault = os.path.join(self.ws, "pluto", "vault")
        shutil.rmtree(vault)
        before, temp_before = tree_snapshot(self.ws), sol_temp_entries()
        code, out, _ = self.sol("status", "--planet-file", self.planet_file)
        self.assertEqual(code, EXIT_DEGRADED, out)
        self.assertIn("vault_dir", out)
        self.assertIn("does not exist", out)
        self.assertIn("vault_dir missing or invalid", out)
        self.assertFalse(os.path.lexists(vault), "status must never create the vault")
        self.assertEqual(tree_snapshot(self.ws), before)
        self.assertEqual(sol_temp_entries(), temp_before)
        with open(vault, "wb") as fh:                              # a regular file where the vault should be
            fh.write(b"not a directory")
        before = tree_snapshot(self.ws)
        code, out, _ = self.sol("status", "--planet-file", self.planet_file)
        self.assertEqual(code, EXIT_DEGRADED, out)
        self.assertIn("is not a real directory", out)
        self.assertEqual(tree_snapshot(self.ws), before)

    @unittest.skipUnless(WINDOWS, "NTFS junctions exist only on Windows")
    def test_junctioned_vault_is_refused_and_nothing_is_written(self) -> None:
        self.assertEqual(self.sol("reduce", "--planet-file", self.planet_file, "--all")[0], EXIT_OK)
        vault = os.path.join(self.ws, "pluto", "vault")
        outside = self.path("outside-vault")
        os.makedirs(outside)
        shutil.rmtree(vault)
        make_junction(vault, outside)
        try:
            before = tree_snapshot(self.ws)
            code, _, err = self.sol("status", "--planet-file", self.planet_file)
            self.assertEqual(code, EXIT_ERROR)                     # load_planet refuses a junction before status runs
            self.assertIn("junction", err)
            self.assertEqual(tree_snapshot(self.ws), before)
            self.assertEqual(os.listdir(outside), [])
        finally:
            os.rmdir(vault)                                         # removes the junction, never its target


if __name__ == "__main__":
    unittest.main()
