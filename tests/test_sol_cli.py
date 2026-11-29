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
import tempfile
import unittest
from typing import Any

from mercury.router import FixtureAdapter, OllamaAdapter, ka_for_handoff, ka_for_ollama
from pluto.archive import archive_and_replace, create_live
from schemas.primitives import sha256_hex
from schemas.saturn_cartridge import append_commentary, parse_cartridge_bytes, read_verified_cartridge, \
    serialize_cartridge
from sol.cli import EXIT_DEGRADED, EXIT_ERROR, EXIT_HONEST_NULL, EXIT_OK, execute_expand, expand_plan, main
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
        }
        for name, obj in cases.items():
            with self.subTest(name), self.assertRaises(PlanetError) as cm:
                validate_planet_obj(obj, self.dir)
            if name == "cycle":
                self.assertIn("a -> c -> b -> a", str(cm.exception))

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
        cart = make_cartridge(ren={"cartridge_id": claimed or cid, "domain": "d", "schema_version": "1.0",
                                   "long_count": 0},
                              core_invariants=[f"{cid}: invariant one", f"{cid}: invariant two"],
                              pointers=list(pointers))
        data = serialize_cartridge(cart)
        path = os.path.join(self.cdir, f"{cid}.saturn.json")
        create_live(path, data, self.ledger, 0, {"stage": "test"})
        return path, sha256_hex(data)

    @staticmethod
    def ptr(target: str, sha: str, relation: str = "depends_on") -> dict[str, str]:
        return {"target_cartridge": target, "sha256": sha, "relation": relation}

    def resolve(self, path: str, depth: int = 3) -> Any:
        return resolve_pointer_graph(path, ledger_path=self.ledger, cartridges_dir=self.cdir, max_depth=depth)

    def chain(self) -> tuple[str, str, str]:
        c, c_sha = self.track("c")
        b, b_sha = self.track("b", [self.ptr("c", c_sha)])
        a, _ = self.track("a", [self.ptr("b", b_sha)])
        return a, b, c

    def test_multi_hop_chain_resolves_and_block_is_compact(self) -> None:
        a, _, _ = self.chain()
        net = self.resolve(a)
        self.assertEqual([(n.cartridge_id, n.depth) for n in net.siblings], [("b", 1), ("c", 2)])
        self.assertEqual([(link.source, link.target) for link in net.links], [("a", "b"), ("b", "c")])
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
        d, d_sha = self.track("d")
        b, b_sha = self.track("b", [self.ptr("d", d_sha)])
        c, c_sha = self.track("c", [self.ptr("d", d_sha)])
        a, _ = self.track("a", [self.ptr("b", b_sha), self.ptr("c", c_sha)])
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

    def test_tampered_sibling_is_refused(self) -> None:
        a, b, _ = self.chain()
        with open(b, "ab") as fh:
            fh.write(b" ")
        with self.assertRaises(IndraError) as cm:
            self.resolve(a)
        self.assertIn("verify_live refused", str(cm.exception))

    def test_evolved_sibling_makes_the_pointer_stale(self) -> None:
        a, b, _ = self.chain()
        vc = read_verified_cartridge(b)
        updated = append_commentary(vc.cartridge, {"long_count": 0, "type": "audit", "note": "evolve"})
        archive_and_replace(b, serialize_cartridge(updated), self.ledger, 0, {"stage": "test"}, archive_dir=self.vault,
                            transition_event="commentary_appended", validate_new=parse_cartridge_bytes,
                            expected_prior_sha256=vc.file_sha256)
        with self.assertRaises(IndraError) as cm:
            self.resolve(a)
        self.assertIn("is not the live file sha256", str(cm.exception))

    def test_cartridge_id_mismatch_is_refused(self) -> None:
        b, b_sha = self.track("b", claimed="impostor")
        a, _ = self.track("a", [self.ptr("b", b_sha)])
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
        self.assertEqual(score["pointers"], [{"target_cartridge": "base", "sha256": base_sha, "relation": "depends_on"}])
        self.assertEqual(rnd["pointers"], [{"target_cartridge": "score", "sha256": score_sha, "relation": "depends_on"}])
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
        code, out, _ = self.sol("reduce", "--planet-file", self.planet_file, "--all")
        self.assertEqual(code, EXIT_OK)
        self.assertEqual(out.count("[evolved]"), 3)              # base changed; score and round re-point
        _, base_sha = self.cart("base")
        self.assertEqual(self.cart("score")[0]["pointers"][0]["sha256"], base_sha)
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
        self.assertEqual([r["event_type"] for r in self.ledger_rows()[-2:]], ["honest_null", "telemetry_recorded"])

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


if __name__ == "__main__":
    unittest.main()
