"""Sol Phase 6: recursive Meta-Cartridges, hierarchical routing, blind advisory Voice C, friction brake, Mana.

Hermetic: no model call, no network. The 60-cartridge scaling class builds the full Part A fixture once (~1 min).
"""
from __future__ import annotations

import contextlib
import copy
import inspect
import io
import json
import os
import subprocess
import tempfile
import unittest
from collections.abc import Sequence
from dataclasses import dataclass, fields
from typing import Any

from benchmarks import external_continual_stream as ecs
from benchmarks import fractal_scaling_benchmark as fsb
from neptune.ledger import LedgerRow, append_event, verify_chain
from schemas.primitives import read_regular_bytes
from schemas.saturn_cartridge import parse_cartridge_bytes, serialize_cartridge
from sol.council import (
    ADVISORY_SCHEMA, AdvisoryContext, CouncilError, ReviewContext, VoiceVerdict, advisory_context_from,
    advisory_prompt, diagnostic_leak_audit, parse_advisory, run_chorus_review,
)
from sol.evolve import Attempt, Phase6Options, SkillKey, SkillWorkspace, StepResult, ensure_skill, record_outcome
from sol.evolve import evolve_from_failure, train_step
from sol.mana import (
    CHORUS_EVOLVE, LOCAL_EVOLVE, SANDBOX_ONLY, SLOWDOWN, Mana, ManaError, evaluate_mana, record_friction_brake,
    record_friction_event,
)
from sol.meta_cartridge import (
    ChildRef, ColdArchiveError, MetaCartridgeError, MetaKey, build_meta_cartridge, check_cold_separation,
    cold_archive_path, load_meta, plan_mount, read_cold_archive, refresh_meta_cartridge, registered_metas, skill_view,
    verify_meta_hierarchy,
)
from sol.planet import mount_verified
from sol.router import MA_REFUSED, BlindRouteError, HierarchicalMetaRouter, signature_line
from tests.janus_support import TempDirCase

LEX = fsb.SCALING_LEXICON


# ============================================================================================== helpers
def make_skill(ws: SkillWorkspace, n: int, dom: str = "sql", op_index: int = 0, *, rules: Sequence[str] | None = None,
               scar: str | None = None) -> ChildRef:
    """A fixture skill (domain/op cues from the Part A lexicon) with gated rules; returns its live ChildRef."""
    cat, _, _, _, shared, ops = fsb.DOMAINS[dom]
    op, _, conv = ops[op_index]
    key = SkillKey(f"k{n:02d}", "main")
    ensure_skill(ws, key, signature_line(frozenset({dom}), frozenset({f"{cat}:{op}"})))
    if rules is None:
        rules = (conv, shared)
    if rules:
        fsb._seed_rules(ws, key, rules, scar)
    cart, _ = mount_verified(ws.path_for(key.cartridge_id), ws.ledger_path)
    return ChildRef(key.cartridge_id, cart["core_checksum"])


def live_ref(ws: SkillWorkspace, cid: str) -> ChildRef:
    cart, _ = mount_verified(ws.path_for(cid), ws.ledger_path)
    return ChildRef(cid, cart["core_checksum"])


def rows(ws: SkillWorkspace) -> list[LedgerRow]:
    out: list[LedgerRow] = []
    verify_chain(ws.ledger_path, visit=out.append)
    return out


def kinds(ws: SkillWorkspace) -> list[str]:
    return [r["payload"].get("kind") for r in rows(ws) if r["event_type"] == "honest_null"]


class WsCase(TempDirCase):
    def setUp(self) -> None:
        super().setUp()
        self.ws = SkillWorkspace(self.path("ws"), run_id="phase6-test")
        self.ws.init()


# ============================================================================================== Meta-Cartridges
class MetaCartridgeTests(WsCase):
    def test_build_round_trip_index_and_checksums(self) -> None:
        a, b = make_skill(self.ws, 1, "sql", 0), make_skill(self.ws, 2, "sql", 1)
        view = build_meta_cartridge(self.ws, MetaKey("m01"), [b, a])
        self.assertEqual(view.depth, 1)
        self.assertEqual([c.cartridge_id for c in view.children], [a.cartridge_id, b.cartridge_id])
        self.assertEqual({c.core_checksum for c in view.children}, {a.core_checksum, b.core_checksum})
        self.assertIn("domain:sql", view.cues)
        self.assertIn("sqlop:window_rank", view.cues)
        self.assertEqual(registered_metas(self.ws), (MetaKey("m01"),))
        data = read_regular_bytes(self.ws.path_for("meta.m01"), max_bytes=1 << 20)
        cart = parse_cartridge_bytes(data)              # Saturn membrane: core_checksum recomputed and matched
        self.assertEqual(cart, view.cartridge)
        self.assertTrue(any(i == f"meta:child={a.cartridge_id}@{a.core_checksum}" for i in cart["core_invariants"]))
        self.assertEqual(sorted(p["sha256"] for p in cart["pointers"]), sorted([a.core_checksum, b.core_checksum]))
        again = load_meta(self.ws, MetaKey("m01"))
        self.assertEqual(again.core_checksum, view.core_checksum)
        self.assertTrue(verify_meta_hierarchy(self.ws)["verified"])
        # canonical: the same children in another order re-seal to the identical core (refresh is a no-op)
        self.assertEqual(refresh_meta_cartridge(self.ws, MetaKey("m01"), [a, b]).core_checksum, view.core_checksum)
        with self.assertRaises(MetaCartridgeError):
            build_meta_cartridge(self.ws, MetaKey("m01"), [a])      # already exists

    def test_depth_two_recursion_and_depth_cap(self) -> None:
        a, b = make_skill(self.ws, 1, "sql", 0), make_skill(self.ws, 2, "api", 0)
        m1 = build_meta_cartridge(self.ws, MetaKey("m01"), [a])
        m2 = build_meta_cartridge(self.ws, MetaKey("m02"), [b])
        root = build_meta_cartridge(self.ws, MetaKey("root"), [ChildRef("meta.m01", m1.core_checksum),
                                                              ChildRef("meta.m02", m2.core_checksum)])
        self.assertEqual(root.depth, 2)
        self.assertEqual(root.meta_children(), ("meta.m01", "meta.m02"))
        self.assertEqual(verify_meta_hierarchy(self.ws)["max_depth"], 2)
        with self.assertRaisesRegex(MetaCartridgeError, "recursion cap"):
            build_meta_cartridge(self.ws, MetaKey("over"), [ChildRef("meta.root", root.core_checksum)], max_depth=2)
        self.assertFalse(os.path.lexists(self.ws.path_for("meta.over")))

    def test_tampered_meta_and_tampered_child_are_refused(self) -> None:
        a = make_skill(self.ws, 1)
        build_meta_cartridge(self.ws, MetaKey("m01"), [a])
        path = self.ws.path_for("meta.m01")
        os.chmod(path, 0o666)
        original = read_regular_bytes(path, max_bytes=1 << 20)
        # 1) core edited, checksum left stale -> Barzakh refuses
        cart = json.loads(original)
        cart["core_invariants"][4] = "meta:summary=tampered summary"
        with open(path, "wb") as fh:
            fh.write(json.dumps(cart).encode())
        with self.assertRaises(MetaCartridgeError):
            load_meta(self.ws, MetaKey("m01"))
        # 2) a VALID re-sealed cartridge written outside Pluto -> verify_live refuses (hash != ledger)
        cart = parse_cartridge_bytes(original)
        cart2 = copy.deepcopy(cart)
        from schemas.saturn_cartridge import compute_core_checksum
        cart2["core_invariants"][4] = "meta:summary=tampered but resealed"
        cart2["core_checksum"] = compute_core_checksum(cart2["core_invariants"])
        with open(path, "wb") as fh:
            fh.write(serialize_cartridge(cart2))
        with self.assertRaises(MetaCartridgeError):
            load_meta(self.ws, MetaKey("m01"))
        with open(path, "wb") as fh:
            fh.write(original)
        self.assertEqual(load_meta(self.ws, MetaKey("m01")).core_checksum, cart["core_checksum"])
        # 3) a tampered CHILD skill file -> the meta mount refuses
        child = self.ws.path_for(a.cartridge_id)
        os.chmod(child, 0o666)
        raw = read_regular_bytes(child, max_bytes=1 << 20)
        with open(child, "wb") as fh:
            fh.write(raw.replace(b"ROW_NUMBER", b"RANK()"))
        with self.assertRaises(MetaCartridgeError):
            load_meta(self.ws, MetaKey("m01"))

    def test_present_state_lock_refusals(self) -> None:
        a = make_skill(self.ws, 1)
        seedling = make_skill(self.ws, 2, "sql", 1, rules=())          # registered, but no verified invariants
        cases = {
            "speculative": [ChildRef("skill.k77.main", "0" * 64)],
            "mismatched": [ChildRef(a.cartridge_id, "e" * 64)],
            "no verified invariants": [seedling],
            "duplicate": [a, a],
            "empty": [],
            "not a cartridge kind": [ChildRef("planet.x", a.core_checksum)],
            "no checksum claim": [ChildRef(a.cartridge_id, "")],
            "speculative meta": [ChildRef("meta.ghost", "1" * 64)],
        }
        for name, children in cases.items():
            with self.subTest(name), self.assertRaises(MetaCartridgeError):
                build_meta_cartridge(self.ws, MetaKey("m09"), children)
        self.assertFalse(os.path.lexists(self.ws.path_for("meta.m09")))
        # dangling: a skill file that exists but is not bound in the index
        os.makedirs(self.path("other"), exist_ok=True)
        other = SkillWorkspace(self.path("other"))
        other.init()
        ghost = make_skill(other, 5)
        with self.assertRaises(MetaCartridgeError):
            build_meta_cartridge(self.ws, MetaKey("m09"), [ghost])
        # self / cyclic reference
        m1 = build_meta_cartridge(self.ws, MetaKey("m01"), [a])
        with self.assertRaisesRegex(MetaCartridgeError, "self-referential|cyclic"):
            refresh_meta_cartridge(self.ws, MetaKey("m01"), [ChildRef("meta.m01", m1.core_checksum)])

    def test_registry_size_is_not_bounded_by_the_indra_walk(self) -> None:
        import sol.planet as planet
        refs = [make_skill(self.ws, n, "sql", n - 1) for n in range(1, 7)]
        old = planet.MAX_INDRA_NODES
        planet.MAX_INDRA_NODES = 4                       # a whole-index walk of 6 skills + index would now raise
        try:
            view = build_meta_cartridge(self.ws, MetaKey("m01"), refs[:3])
            self.assertEqual(load_meta(self.ws, MetaKey("m01")).core_checksum, view.core_checksum)
            snap = HierarchicalMetaRouter(self.ws, lexicon=LEX).snapshot()
            self.assertEqual(len(snap.views), 3)
        finally:
            planet.MAX_INDRA_NODES = old

    def test_refused_first_build_writes_nothing(self) -> None:
        a = make_skill(self.ws, 1)
        before = read_regular_bytes(self.ws.ledger_path, max_bytes=1 << 24)
        for children in ([ChildRef("skill.k77.main", "0" * 64)], [], [a, a], [("skill.k01.main", "x")]):
            with self.subTest(children), self.assertRaises(MetaCartridgeError):
                build_meta_cartridge(self.ws, MetaKey("m01"), children)          # type: ignore[arg-type]
        with self.assertRaises(ColdArchiveError):
            build_meta_cartridge(self.ws, MetaKey("m01"), [a], summary="cluster; expected: 1")
        self.assertEqual(read_regular_bytes(self.ws.ledger_path, max_bytes=1 << 24), before)
        self.assertFalse(os.path.lexists(self.ws.path_for("sol.meta-index")))
        self.assertFalse(os.path.isdir(self.path("ws", "pluto", "cold")))

    def test_child_evolution_makes_meta_stale_until_refresh(self) -> None:
        a = make_skill(self.ws, 1)
        m1 = build_meta_cartridge(self.ws, MetaKey("m01"), [a])
        fsb._seed_rules(self.ws, SkillKey("k01", "main"), ("Also report the grand total as a final row.",), None)
        with self.assertRaisesRegex(MetaCartridgeError, "stale|speculative"):
            load_meta(self.ws, MetaKey("m01"))
        fresh = refresh_meta_cartridge(self.ws, MetaKey("m01"), [live_ref(self.ws, a.cartridge_id)])
        self.assertNotEqual(fresh.core_checksum, m1.core_checksum)
        self.assertEqual(load_meta(self.ws, MetaKey("m01")).core_checksum, fresh.core_checksum)
        archived = os.listdir(self.ws.vault_dir)
        self.assertTrue(any("meta.m01" in n for n in archived))       # prior meta bytes archived by Pluto

    def test_cold_archive_separation(self) -> None:
        scar = "kintsugi: t123456 failed 2/3 hidden checks; failing_cases: expected: 5760 got: 5761"
        a = make_skill(self.ws, 1, scar=scar)
        view = build_meta_cartridge(self.ws, MetaKey("m01"), [a])
        self.assertEqual(len(view.cold_archives), 1)
        self.assertNotIn("5760", view.summary)
        self.assertNotIn("failing_cases", json.dumps(view.cartridge["core_invariants"]))
        blob = read_cold_archive(self.ws, view.cold_archives[0])
        self.assertIn(b"5760", blob)
        for text in ("conventions | failing_cases: [1]", "rule; expected: 3 got: 4", "Traceback (most recent call)",
                     'SCAR: x', 'quote {"input": 1}', "kintsugi: note"):
            with self.subTest(text), self.assertRaises(ColdArchiveError):
                check_cold_separation(text)
        with self.assertRaises(ColdArchiveError):
            build_meta_cartridge(self.ws, MetaKey("m02"), [a], summary="cluster; got= 5761")
        path = cold_archive_path(self.ws, view.cold_archives[0])
        os.chmod(path, 0o666)
        with open(path, "ab") as fh:
            fh.write(b"x")
        with self.assertRaises(ColdArchiveError):
            read_cold_archive(self.ws, view.cold_archives[0])


# ============================================================================================== Ma headroom
class MaHeadroomTests(unittest.TestCase):
    def test_exact_boundary_ma_equals_thirty_percent(self) -> None:
        ok = plan_mount("a" * 1800, (), window_tokens=1000, output_tokens=100)     # 600 + 100 = 700 -> free 0.30
        self.assertTrue(ok.ok)
        self.assertAlmostEqual(ok.headroom_ratio, 0.30)
        bad = plan_mount("a" * 1801, (), window_tokens=1000, output_tokens=100)    # 601 + 100 -> free 0.299
        self.assertFalse(bad.ok)
        self.assertTrue(any("ma_headroom" in f for f in bad.failures))
        over = plan_mount("a" * 3300, (), window_tokens=1000, output_tokens=100)   # beyond the window itself
        self.assertTrue(any("ka_budget_overflow" in f for f in over.failures))

    def test_auto_prune_drops_lowest_ranked_and_refuses_when_one_skill_cannot_fit(self) -> None:
        from sol.meta_cartridge import SkillView
        views = [SkillView(f"skill.k{i:02d}.main", SkillKey(f"k{i:02d}", "main"), "0" * 64, frozenset({"sql"}),
                           frozenset({"domain:sql"}), ("x" * 300,)) for i in range(1, 9)]
        full = plan_mount("task", views, window_tokens=1000, output_tokens=100)
        self.assertFalse(full.ok)
        pruned = plan_mount("task", views, window_tokens=1000, output_tokens=100, auto_prune=True)
        self.assertTrue(pruned.ok)
        self.assertGreater(len(pruned.pruned_skills), 0)
        self.assertEqual(pruned.mounted_skills[0], "skill.k01.main")               # best-ranked kept
        self.assertEqual(pruned.pruned_skills[0], "skill.k08.main")                # lowest-ranked dropped first
        huge = [SkillView("skill.k01.main", SkillKey("k01", "main"), "0" * 64, frozenset(), frozenset(),
                          ("y" * 3000,))]
        refused = plan_mount("task", huge, window_tokens=1000, output_tokens=100, auto_prune=True)
        self.assertFalse(refused.ok)


# ============================================================================================== routing
class HierarchicalRouterTests(WsCase):
    def build(self) -> dict[str, str]:
        refs: dict[str, list[ChildRef]] = {"sql": [], "api": [], "parser": []}
        n = 0
        for dom in refs:
            for i in range(3):
                n += 1
                refs[dom].append(make_skill(self.ws, n, dom, i))
        names = {}
        for j, (dom, children) in enumerate(refs.items(), start=1):
            build_meta_cartridge(self.ws, MetaKey(f"m{j:02d}"), children)
            names[dom] = f"meta.m{j:02d}"
        return names

    def test_two_stage_routes_raw_text_with_zero_oracle_tags(self) -> None:
        names = self.build()
        router = HierarchicalMetaRouter(self.ws, lexicon=LEX)
        self.assertEqual(list(inspect.signature(router.route).parameters), ["task_text", "snapshot"])
        seen: list[str] = []
        real = router.skill_router.cues_of
        router.skill_router.cues_of = lambda text: (seen.append(text), real(text))[1]   # type: ignore[method-assign]
        text = "Parse the source text with the expression grammar, using exponent associates to the right."
        hd = router.route(text)
        # the only external input is the raw text; every other string read is verified cartridge rule text
        rule_texts = {" ".join(skill_view(self.ws, c)[0].rules) for m in router.metas().values()
                      for c in m.skill_children()}
        self.assertIn(text, seen)
        self.assertTrue(set(seen) <= {text} | rule_texts, set(seen) - {text} - rule_texts)
        self.assertEqual(hd.selected_metas, (names["parser"],))
        self.assertEqual(hd.decision.method, "structural")
        cid = hd.predicted_cartridge
        self.assertEqual(skill_view(self.ws, cid)[0].cues, frozenset({"domain:parser", "parseop:associativity"}))
        self.assertTrue(hd.mount.ok)
        self.assertNotIn("parser", "".join(k.name for k in registered_metas(self.ws)))   # opaque meta names
        snap = router.snapshot()
        self.assertEqual(router.route(text, snapshot=snap).predicted_cartridge, cid)

    def test_ambiguous_stage1_takes_top_two_and_no_cue_is_new(self) -> None:
        names = self.build()
        router = HierarchicalMetaRouter(self.ws, lexicon=LEX)
        tie = "Write a SQLite query for the API endpoint."                      # sql 2 vs api 2 domain cues
        hd = router.route(tie)
        self.assertTrue(hd.ambiguous)
        self.assertEqual(set(hd.selected_metas), {names["sql"], names["api"]})
        self.assertEqual(len(hd.mount.mounted_skills), 6)
        self.assertTrue(hd.decision.is_new)                  # 6 compatible skills tie, no classifier: isolate
        three = router.route("Write a SQLite query for the API endpoint and parse it with the grammar.")
        self.assertEqual(len(three.selected_metas), 2)                          # sql 2, api 2, parser 2
        self.assertEqual(len(three.stage1_dropped_ties), 1)
        self.assertEqual(set(three.selected_metas) | set(three.stage1_dropped_ties), set(names.values()))
        none = router.route("Bake a sourdough loaf at a high oven temperature.")
        self.assertTrue(none.decision.is_new)
        self.assertEqual(none.selected_metas, ())

    def test_ma_refusal_and_stale_snapshot(self) -> None:
        self.build()
        tiny = HierarchicalMetaRouter(self.ws, lexicon=LEX, window_tokens=300, output_tokens=50)
        hd = tiny.route("Write one read-only SQLite SELECT query over the reporting tables, using pivot.")
        self.assertEqual(hd.decision.method, "ma_refused")
        self.assertEqual(hd.predicted_cartridge, MA_REFUSED)
        self.assertFalse(hd.decision.is_new)                 # a budget refusal never reads as "create a cartridge"
        self.assertIsNone(hd.decision.key)
        self.assertFalse(hd.mount.ok)
        router = HierarchicalMetaRouter(self.ws, lexicon=LEX)
        snap = router.snapshot()
        text = "Encode frames of the binary wire protocol: crc."
        router.skill_router.note_routed("skill.k01.main", "pivot and crc")         # rewrites only the sidecar
        with self.assertRaisesRegex(BlindRouteError, "stale routing snapshot"):
            router.route(text, snapshot=snap)
        snap = router.snapshot()
        router.route(text, snapshot=snap)
        make_skill(self.ws, 30, "wire", 0)                                        # re-binds the skill index
        with self.assertRaisesRegex(BlindRouteError, "stale routing snapshot"):
            router.route(text, snapshot=snap)
        with self.assertRaises(BlindRouteError):
            HierarchicalMetaRouter(self.ws, lexicon=LEX, ambiguity_margin=-1)


class SixtyCartridgeScalingTests(unittest.TestCase):
    """Part A at full scale: 60 skills in 6 Meta-Cartridges, 120 blind probes, a 4,096-token window."""

    @classmethod
    def setUpClass(cls) -> None:
        cls._tmp = tempfile.TemporaryDirectory(prefix="p6-scale-")
        cls.res = fsb.run_part_a(cls._tmp.name)

    @classmethod
    def tearDownClass(cls) -> None:
        cls._tmp.cleanup()

    def test_flat_blows_the_ma_budget_hierarchical_holds_it(self) -> None:
        r = self.res
        self.assertEqual((r["skills"], r["metas"], r["window_tokens"]), (60, 6, 4096))
        self.assertEqual(r["flat"]["mounts_within_ma"], 0)
        self.assertLess(r["flat"]["headroom_ratio"]["max"], 0.30)
        self.assertGreater(r["static_footprint"]["flat_index_tokens"], 4096)
        self.assertEqual(r["hierarchical"]["mounts_within_ma"], 120)
        self.assertGreaterEqual(r["hierarchical"]["headroom_ratio"]["min"], 0.30)
        self.assertGreaterEqual(r["hierarchical"]["accuracy_under_ma_guard"], 0.95)
        self.assertGreaterEqual(r["hierarchical"]["stage1_accuracy"], 0.95)
        self.assertEqual(r["flat"]["accuracy_under_ma_guard"], 0.0)

    def test_integrity_cold_archive_and_lock_probes(self) -> None:
        r = self.res
        self.assertEqual((r["hierarchy"]["metas"], r["hierarchy"]["skill_children"]), (6, 60))
        self.assertTrue(r["hierarchy"]["verified"])
        self.assertEqual(len(r["hierarchy"]["core_checksums"]), 6)
        self.assertGreater(len(r["cold_archive"]["meta_cold_refs"]), 0)
        self.assertEqual(r["cold_archive"]["summaries_with_markers"], 0)
        self.assertTrue(all(p.get("refused", p.get("absent")) for p in r["lock_probes"]))


# ============================================================================================== blind advisory Voice C
SECRET_NUM, SECRET_NAME = "987654", "ZEBRA_ACCOUNT_77"


@dataclass(frozen=True)
class FTask:
    task_id: str
    contract_family: str
    workflow_id: str
    needs: tuple[str, ...] = ()


class FakeWorld:
    """Deterministic Mars / distiller / Voice B / Voice C (advisory) fakes with spies."""

    def __init__(self, *, b_approve: bool = True, c_status: str = "clear", rules: Sequence[Sequence[str]] = (),
                 heldout_pass: bool = True, near_miss: bool = False) -> None:
        self.b_approve, self.c_status = b_approve, c_status
        self.rules = [list(r) for r in rules] or [["Truncate the final group total toward zero."]]
        self.heldout_pass, self.near_miss = heldout_pass, near_miss
        self.c_seen: list[Any] = []
        self.c_prompts: list[str] = []
        self.heldout_calls: list[tuple[str, tuple[str, ...]]] = []
        self.tasks: dict[str, FTask] = {}

    def trial(self, t: FTask, memory: tuple[str, ...]) -> Attempt:
        text = "\n".join(memory)
        ok = all(n in text for n in t.needs)
        if ok:
            return Attempt(True, 3, 3, (), "SELECT 1", 10)
        passed = 2 if self.near_miss else 0
        return Attempt(False, passed, 3, ({"case": 1, "input": {"account": SECRET_NAME}, "expected": int(SECRET_NUM),
                                            "got": int(SECRET_NUM) + 1},), "SELECT 1", 10)

    def distill(self, t: FTask, rules: tuple[str, ...], failed: Attempt, refused: tuple[str, ...]) -> list[str]:
        return self.rules.pop(0) if self.rules else ["Truncate the final group total toward zero."]

    def referee(self, ctx: ReviewContext) -> VoiceVerdict:
        return VoiceVerdict("B", True, self.b_approve, "none" if self.b_approve else "overfit",
                            "general" if self.b_approve else "narrow", {"model": "fake-opus"})

    def voice_c(self, ctx: Any) -> VoiceVerdict:
        self.c_seen.append(ctx)
        self.c_prompts.append(advisory_prompt(ctx))
        concern = "none" if self.c_status == "clear" else "over_specific"
        return parse_advisory({"status": self.c_status, "concern": concern, "rationale": "fake advisory"})

    def heldout(self, t: FTask, memory: tuple[str, ...]) -> Attempt:
        self.heldout_calls.append((t.task_id, memory))
        return Attempt(self.heldout_pass, 4 if self.heldout_pass else 2, 4, (), "", 0, "heldout")


SPEC = "Write one SELECT that reports group totals in integer cents using the house cent conversion."


def p6opts(world: FakeWorld, **kw: Any) -> Phase6Options:
    base = dict(voice_c_mode="blind_advisory", task_spec=lambda t: SPEC, friction_brake_mode=True,
                count_verified_generalizations=True, heldout_verify=world.heldout)
    base.update(kw)
    return Phase6Options(**base)


class BlindAdvisoryTests(WsCase):
    def step(self, world: FakeWorld, tid: str = "t1", key: SkillKey = SkillKey("fam", "main"), **kw: Any
             ) -> StepResult:
        t = FTask(tid, key.contract_family, key.workflow_id, ("Truncate",))
        world.tasks[tid] = t
        return train_step(self.ws, t, preconditions="p", trial=world.trial, distill=world.distill,
                          referee=world.referee, task_lookup=world.tasks.__getitem__, voice_c=world.voice_c,
                          phase6=kw.pop("phase6", p6opts(world)), **kw)

    def test_voice_c_sees_zero_diagnostic_values(self) -> None:
        world = FakeWorld()
        step = self.step(world)
        self.assertEqual(step.status, "PROMOTED")
        self.assertEqual(len(world.c_seen), 1)
        ctx = world.c_seen[0]
        self.assertIsInstance(ctx, AdvisoryContext)
        self.assertNotIn("failure", " ".join(f.name for f in fields(AdvisoryContext)))
        prompt = world.c_prompts[0]
        for secret in (SECRET_NUM, SECRET_NAME, str(int(SECRET_NUM) + 1), "failing_cases", "expected", "got"):
            self.assertNotIn(secret, prompt)
        failures = [{"case": 1, "input": {"account": SECRET_NAME}, "expected": int(SECRET_NUM)}]
        self.assertEqual(diagnostic_leak_audit(prompt, failures, allowed_text=SPEC), ())
        self.assertEqual(diagnostic_leak_audit(prompt + f" {SECRET_NAME}", failures), (SECRET_NAME,))
        self.assertEqual(ctx.task_specification, SPEC)
        self.assertEqual(ctx.candidate_rules, ("Truncate the final group total toward zero.",))

    def test_friction_warning_logs_and_brakes_without_deadlock(self) -> None:
        world = FakeWorld(c_status="friction_warning")
        step = self.step(world)
        self.assertEqual(step.status, "PROMOTED")                     # Mars PASS + Voice B approve -> promoted
        k = kinds(self.ws)
        self.assertIn("chorus_friction_warning", k)
        self.assertNotIn("chorus_dissent", k)
        self.assertIn("friction_brake_engaged", k)
        self.assertEqual(step.phase6["friction_signals"], ["chorus_friction_warning"])
        self.assertIs(step.phase6["verified_generalization"], False)  # friction: not a clean pass, no held-out draw
        self.assertEqual(world.heldout_calls, [])
        chorus = step.candidates[0]["chorus"]
        self.assertTrue(chorus["approved"])
        self.assertEqual(chorus["advisory"]["status"], "friction_warning")
        self.assertIsNotNone(chorus["friction_event_hash"])
        m = evaluate_mana(self.ws.ledger_path, count_verified_generalizations=True, friction_brake_mode=True)
        self.assertTrue(m.slowdown)
        self.assertEqual(m.state, SLOWDOWN)
        self.assertEqual(len(m.friction_brake_events), 1)

    def test_voice_b_dissent_or_mars_failure_still_blocks(self) -> None:
        world = FakeWorld(b_approve=False, c_status="friction_warning")
        step = self.step(world)
        self.assertEqual(step.status, "HONEST_NULL")
        k = kinds(self.ws)
        self.assertIn("chorus_dissent", k)
        self.assertIn("chorus_friction_warning", k)
        dissent = next(r for r in rows(self.ws) if r["payload"].get("kind") == "chorus_dissent")
        self.assertEqual([v["voice_id"] for v in dissent["payload"]["dissent_voices"]], ["B"])
        # Mars failure: candidate never flips the target -> Voice B and C are never called
        world2 = FakeWorld(rules=[["Unrelated advice about naming."]])
        step2 = self.step(world2, "t2", SkillKey("fam2", "main"))
        self.assertEqual(step2.status, "HONEST_NULL")
        self.assertEqual(world2.c_seen, [])

    def test_chorus_contract_guards_and_veto_default_bytes(self) -> None:
        ctx = ReviewContext("t", "f", "w", ("r0",), ("r1",), ({"got": 1},))
        adv = advisory_context_from(ctx, SPEC)
        ok = lambda c: VoiceVerdict("B", True, True, "none", "ok")  # noqa: E731
        with self.assertRaises(CouncilError):
            run_chorus_review(ctx, mars_passed=True, sentinel_regressions=0, referee=ok, voice_c=lambda c: None,
                              voice_c_mode="blind_advisory")                    # no AdvisoryContext
        with self.assertRaises(CouncilError):
            run_chorus_review(ctx, mars_passed=True, sentinel_regressions=0, referee=ok, voice_c=lambda c: None,
                              voice_c_mode="blind_advisory", advisory_context=adv, require_voice_c=True)
        with self.assertRaises(CouncilError):
            run_chorus_review(ctx, mars_passed=True, sentinel_regressions=0, referee=ok, voice_c_mode="nope")
        bad = AdvisoryContext("t", "f/w", SPEC, ("r0",), ("other",))
        with self.assertRaises(CouncilError):
            run_chorus_review(ctx, mars_passed=True, sentinel_regressions=0, referee=ok, voice_c=lambda c: None,
                              voice_c_mode="blind_advisory", advisory_context=bad)
        veto = run_chorus_review(ctx, mars_passed=True, sentinel_regressions=0, referee=ok)
        self.assertNotIn("advisory", veto.as_json())                            # Phase 5 bytes unchanged
        self.assertFalse(veto.friction_warning)
        with self.assertRaises(CouncilError):
            advisory_prompt(ctx)  # type: ignore[arg-type]
        self.assertEqual(set(ADVISORY_SCHEMA["required"]), {"status", "concern", "rationale"})
        v = parse_advisory({"status": "clear", "concern": "contradiction", "rationale": "x"})
        self.assertFalse(v.approve)                                             # self-contradictory -> friction
        with self.assertRaises(CouncilError):
            parse_advisory({"status": "veto", "concern": "none", "rationale": "x"})

    def test_unavailable_advisory_is_friction_not_veto(self) -> None:
        ctx = ReviewContext("t", "f", "w", (), ("r1",), ())
        adv = advisory_context_from(ctx, SPEC)
        down = lambda c: VoiceVerdict("C", True, False, "none", "down", {"error": True})  # noqa: E731
        out = run_chorus_review(ctx, mars_passed=True, sentinel_regressions=0,
                                referee=lambda c: VoiceVerdict("B", True, True, "none", "ok"), voice_c=down,
                                ledger_path=self.ws.ledger_path, voice_c_mode="blind_advisory",
                                advisory_context=adv)
        self.assertTrue(out.approved)
        self.assertEqual(out.advisory["status"], "unavailable")
        self.assertTrue(out.friction_warning)
        self.assertIn("chorus_friction_warning", kinds(self.ws))

    def test_train_step_refuses_veto_plus_advisory(self) -> None:
        world = FakeWorld()
        from sol.evolve import EvolveError
        with self.assertRaises(EvolveError):
            self.step(world, require_voice_c=True)
        with self.assertRaises(EvolveError):
            Phase6Options(voice_c_mode="blind")
        with self.assertRaises(EvolveError):
            Phase6Options(friction_brake_mode=1)  # type: ignore[arg-type]


# ============================================================================================== Mana
class ManaProgressionTests(WsCase):
    def outcome(self, tid: str, fam: str, status: bool, *, phase: str, verified: bool | None = None,
                friction: int = 0, regressions: int = 0) -> None:
        t = FTask(tid, fam, "main")
        extra: dict[str, Any] = {"friction_warnings": friction}
        if verified is not None:
            extra["verified_generalization"] = verified
        record_outcome(self.ws, t, Attempt(status, 3 if status else 1, 3), phase=phase,
                       sentinel_regressions=regressions, extra=extra)

    def fail_then_heal(self, tid: str, fam: str = "fa", *, verified: bool = True, friction: int = 0) -> None:
        self.outcome(tid, fam, False, phase="live")
        self.outcome(tid, fam, True, phase="healed", verified=verified, friction=friction)

    def mana(self, **kw: bool) -> Mana:
        return evaluate_mana(self.ws.ledger_path, count_verified_generalizations=kw.get("cvg", True),
                             friction_brake_mode=kw.get("brake", True))

    def jubilee_ok(self) -> None:
        append_event(self.ws.ledger_path, "jubilee_completed", {"status": "OK"}, long_count=0)

    def test_tier0_to_tier1_to_tier2_with_verified_generalizations(self) -> None:
        for i in range(3):
            self.fail_then_heal(f"t{i}")
        self.assertEqual(evaluate_mana(self.ws.ledger_path).tier, SANDBOX_ONLY)   # Phase 4 default: unreachable
        m = self.mana()
        self.assertEqual((m.tier, m.streak, m.verified_generalizations), (LOCAL_EVOLVE, 3, 3))
        for i in range(3, 6):
            self.fail_then_heal(f"t{i}", "fb")
        self.assertEqual(self.mana().tier, LOCAL_EVOLVE)                          # Tier 2 needs Jubilee OK
        self.jubilee_ok()
        m = self.mana()
        self.assertEqual((m.tier, m.passes_since_demotion, len(m.families_since_demotion)), (CHORUS_EVOLVE, 6, 2))
        self.assertIn("modes", m.as_json())
        self.assertNotIn("modes", evaluate_mana(self.ws.ledger_path).as_json())   # default bytes unchanged

    def test_friction_slowdown_one_step_then_clean_pass_lifts_it(self) -> None:
        for i in range(3):
            self.fail_then_heal(f"t{i}")
        self.assertEqual(self.mana().tier, LOCAL_EVOLVE)
        record_friction_event(self.ws.ledger_path, "mars_near_miss", task_id="t3", summary="one check short")
        m = self.mana()
        self.assertEqual((m.tier, m.earned_tier, m.state), (SANDBOX_ONLY, LOCAL_EVOLVE, SLOWDOWN))
        self.assertEqual(m.friction_brake_events[0].as_json()["tier_cap"], 0)
        self.assertEqual(self.mana(brake=False).tier, LOCAL_EVOLVE)             # brake is opt-in
        self.outcome("t3", "fa", True, phase="live", friction=1)                # first-pass PASS + friction: neutral
        m = self.mana()
        self.assertEqual((m.tier, m.streak, m.slowdown), (SANDBOX_ONLY, 3, True))
        self.fail_then_heal("t4", friction=1)            # friction heal: NOT verified, so the live failure stands
        m = self.mana()
        self.assertEqual((m.tier, m.streak, m.slowdown), (SANDBOX_ONLY, 0, True))
        self.fail_then_heal("t5")                                               # clean verified heal lifts the brake
        m = self.mana()
        self.assertEqual((m.tier, m.streak, m.slowdown), (SANDBOX_ONLY, 1, False))
        self.fail_then_heal("t6")
        self.fail_then_heal("t7")
        before = self.mana()
        self.assertEqual((before.tier, before.streak), (LOCAL_EVOLVE, 3))
        record_friction_event(self.ws.ledger_path, "adapter_clamp_warning", task_id="t8", summary="clamped")
        after = self.mana()
        self.assertEqual((after.tier, after.earned_tier, after.streak), (SANDBOX_ONLY, LOCAL_EVOLVE, 3))   # one step
        row = record_friction_brake(self.ws.ledger_path, before, after, context="t8", signals=("adapter_clamp_warning",))
        self.assertIsNotNone(row)
        self.assertIsNone(record_friction_brake(self.ws.ledger_path, after, after, context="t8"))
        self.assertEqual(self.mana().tier, SANDBOX_ONLY)                        # audit rows are ignored

    def test_friction_heal_never_forgives_without_the_brake_either(self) -> None:
        for i in range(2):
            self.fail_then_heal(f"t{i}")
        self.fail_then_heal("t2", friction=1)                                   # cvg on, brake off
        self.fail_then_heal("t3")
        m = self.mana(brake=False)
        self.assertEqual((m.tier, m.streak), (SANDBOX_ONLY, 1))                 # t2's live failure reset the run
        self.outcome("t4", "fa", True, phase="live", friction=-1)               # negative friction: malformed
        self.assertTrue(any("malformed" in d.reason for d in self.mana().demotions))
        with self.assertRaises(ManaError):
            record_friction_event(self.ws.ledger_path, "made_up", task_id="t", summary="x")

    def test_unverified_heal_resets_and_unhealed_failure_resets(self) -> None:
        for i in range(2):
            self.fail_then_heal(f"t{i}")
        self.fail_then_heal("t2", verified=False)                               # held-out verification failed
        self.assertEqual(self.mana().streak, 0)
        for i in range(3, 5):
            self.fail_then_heal(f"t{i}")
        self.outcome("t5", "fa", False, phase="live")                           # head: unhealed failure
        self.assertEqual(self.mana().streak, 0)                                 # fail closed at end of chain
        self.fail_then_heal("t6")
        self.assertEqual(self.mana().streak, 1)                                 # t5 never healed -> reset applied

    def test_tier2_friction_clamps_to_tier1_and_demotion_supersedes(self) -> None:
        for i in range(6):
            self.fail_then_heal(f"t{i}", "fa" if i < 3 else "fb")
        self.jubilee_ok()
        self.assertEqual(self.mana().tier, CHORUS_EVOLVE)
        record_friction_event(self.ws.ledger_path, "distiller_retry", task_id="t6", summary="2 unusable outputs")
        self.assertEqual(self.mana().tier, LOCAL_EVOLVE)
        self.outcome("t7", "fa", True, phase="live", regressions=1)              # fail-closed demotion
        m = self.mana()
        self.assertEqual((m.tier, m.slowdown, m.streak), (SANDBOX_ONLY, False, 0))
        self.outcome("t8", "fa", True, phase="live", friction=None)  # type: ignore[arg-type]
        self.assertTrue(any("malformed" in d.reason for d in self.mana().demotions))


class EvolveFrictionTests(WsCase):
    def test_near_miss_distiller_retry_and_heldout_verification(self) -> None:
        # near miss: candidate fails its target by one check -> mars_near_miss friction row
        world = FakeWorld(rules=[["Unrelated advice about naming."]], near_miss=True)
        t = FTask("t1", "fam", "main", ("Truncate",))
        world.tasks["t1"] = t
        step = train_step(self.ws, t, preconditions="p", trial=world.trial, distill=world.distill,
                          referee=world.referee, task_lookup=world.tasks.__getitem__, voice_c=world.voice_c,
                          phase6=p6opts(world))
        self.assertEqual(step.status, "HONEST_NULL")
        self.assertIn("mars_near_miss", kinds(self.ws))
        # distiller retry: two unusable distiller outputs for one failure (Tier 1 gives two candidates)
        tier1 = Mana(LOCAL_EVOLVE, 3, 3, ("x",), False, True, 0)
        world2 = FakeWorld(rules=[[""], [""]])
        t2 = FTask("t2", "fam", "main", ("Truncate",))
        world2.tasks["t2"] = t2
        failed = world2.trial(t2, ())
        res = evolve_from_failure(self.ws, t2, failed, trial=world2.trial, distill=world2.distill,
                                  referee=world2.referee, task_lookup=world2.tasks.__getitem__, mana=tier1,
                                  voice_c=world2.voice_c, phase6=p6opts(world2))
        self.assertEqual(len(res.candidates), 2)
        self.assertIn("distiller_retry", kinds(self.ws))
        # a clean heal is re-verified on held-out cases with the healed memory, and recorded for Mana
        world3 = FakeWorld()
        t3 = FTask("t3", "fam3", "main", ("Truncate",))
        world3.tasks["t3"] = t3
        step3 = train_step(self.ws, t3, preconditions="p", trial=world3.trial, distill=world3.distill,
                           referee=world3.referee, task_lookup=world3.tasks.__getitem__, voice_c=world3.voice_c,
                           phase6=p6opts(world3))
        self.assertEqual(step3.status, "PROMOTED")
        self.assertEqual(len(world3.heldout_calls), 1)
        self.assertTrue(any("Truncate" in line for line in world3.heldout_calls[0][1]))
        healed = [r for r in rows(self.ws) if r["event_type"] == "telemetry_recorded"
                  and r["payload"]["extra"].get("phase") == "healed"]
        self.assertIs(healed[-1]["payload"]["extra"]["verified_generalization"], True)
        self.assertEqual(healed[-1]["payload"]["extra"]["friction_warnings"], 0)

    def test_adapter_friction_poll_and_default_step_bytes(self) -> None:
        world = FakeWorld()
        polls = iter([[("adapter_clamp_warning", "1 clamp")], [], [], []])
        t = FTask("t1", "fam", "main", ("Truncate",))
        world.tasks["t1"] = t
        step = train_step(self.ws, t, preconditions="p", trial=world.trial, distill=world.distill,
                          referee=world.referee, task_lookup=world.tasks.__getitem__, voice_c=world.voice_c,
                          phase6=p6opts(world, friction_poll=lambda: next(polls, [])))
        self.assertEqual(step.phase6["friction_signals"], ["adapter_clamp_warning"])
        self.assertIn("adapter_clamp_warning", kinds(self.ws))
        # defaults: no phase6 key, no friction rows, Phase 4 outcome extras only
        ws2 = SkillWorkspace(self.path("ws2"))
        ws2.init()
        w2 = FakeWorld()
        w2.tasks["t9"] = FTask("t9", "fam", "main", ("Truncate",))
        s2 = train_step(ws2, w2.tasks["t9"], preconditions="p", trial=w2.trial, distill=w2.distill,
                        referee=w2.referee, task_lookup=w2.tasks.__getitem__)
        self.assertNotIn("phase6", s2.as_json())
        r2: list[LedgerRow] = []
        verify_chain(ws2.ledger_path, visit=r2.append)
        extras = [r["payload"]["extra"] for r in r2 if r["event_type"] == "telemetry_recorded"]
        self.assertTrue(all("friction_warnings" not in e for e in extras))


# ============================================================================================== harness + evidence
class HarnessAndEvidenceTests(TempDirCase):
    def test_mock_phase6_seed_harness(self) -> None:
        self.assertNotIn(ecs.SOL_PHASE6, ecs.CONDITIONS)
        h = ecs.SeedHarness(self.path("b"), 0, live=False, conditions=(ecs.SOL_PHASE6,), blocks=2,
                            brain=ecs.MockBrain(ecs.build_stream(0), c_dissent_every=2), log=lambda m: None)
        r = h.run()
        self.assertTrue(r["complete"])
        self.assertEqual((r["voice_c_mode"], r["voice_c_required"]), ("blind_advisory", False))
        p6 = r["governance"]["phase6"]
        self.assertGreater(p6["advisory_prompts_audited"], 0)
        self.assertEqual(p6["advisory_prompts_with_leaked_literals"], 0)
        self.assertEqual(p6["advisory_prompts_with_failing_cases_key"], 0)
        self.assertGreater(p6["voice_c_friction_warning"], 0)
        self.assertGreater(p6["friction_kinds"]["chorus_friction_warning"], 0)
        self.assertGreaterEqual(p6["mana_peak_tier"], 1)
        self.assertEqual(r["stats"][ecs.SOL_PHASE6]["fresh_eval_draws"], r["stats"][ecs.SOL_PHASE6]["eval_worker_calls"])

    def test_default_conditions_keep_the_phase5b_result_keys(self) -> None:
        h = ecs.SeedHarness(self.path("d"), 0, live=False, conditions=(ecs.SOL_MARS_OPUS,), blocks=1,
                            brain=ecs.MockBrain(ecs.build_stream(0)), log=lambda m: None)
        r = h.run()
        self.assertNotIn("voice_c_mode", r)
        self.assertNotIn("phase6", r["governance"])
        self.assertTrue(all("phase6" not in s for s in r["sol_steps"]))

    def test_merge_tree_helper_clean_and_conflict(self) -> None:
        repo = self.path("repo")
        os.makedirs(repo)

        def git(*a: str) -> str:
            return subprocess.run(["git", "-c", "safe.directory=*", "-c", "user.email=t@example.invalid", "-c",
                                   "user.name=t", "-c", "core.autocrlf=false", *a], cwd=repo, capture_output=True,
                                  text=True, check=True).stdout

        git("init", "-q", "-b", "main")
        with open(os.path.join(repo, "a.txt"), "w", encoding="utf-8", newline="\n") as fh:
            fh.write("one\n")
        git("add", "a.txt")
        git("commit", "-q", "-m", "base")
        git("checkout", "-q", "-b", "feature")
        with open(os.path.join(repo, "b.txt"), "w", encoding="utf-8", newline="\n") as fh:
            fh.write("two\n")
        git("add", "b.txt")
        git("commit", "-q", "-m", "feature")
        clean = fsb.merge_tree_preflight(repo, "main", "HEAD")
        self.assertEqual((clean["exit_status"], clean["clean"], clean["commits_ahead"], clean["changed_files"]),
                         (0, True, 1, 1))
        self.assertTrue(clean["refs_index_worktree_unchanged"])
        self.assertRegex(clean["tree_oid"], r"^[0-9a-f]{40}$")
        git("checkout", "-q", "main")
        with open(os.path.join(repo, "b.txt"), "w", encoding="utf-8", newline="\n") as fh:
            fh.write("conflict\n")
        git("add", "b.txt")
        git("commit", "-q", "-m", "main side")
        git("checkout", "-q", "feature")
        clash = fsb.merge_tree_preflight(repo, "main", "HEAD")
        self.assertEqual((clash["exit_status"], clash["clean"]), (1, False))
        self.assertIn("b.txt", clash["conflicted_files"])
        self.assertTrue(clash["refs_index_worktree_unchanged"])

    def test_evidence_generator_from_results_json(self) -> None:
        out = self.path("bench")
        os.makedirs(out)
        res = {"schema": fsb.SCHEMA, "provenance": {"commit_sha": "c" * 40, "git_dirty": False, "out_dir": out,
                                                    "argv": "python -X utf8 benchmarks/fractal_scaling_benchmark.py"},
               "part_a": fsb.run_part_a(out, n_domains=2, n_skills=2, window_tokens=800, output_tokens=64),
               "part_b": fsb.run_part_b(out, live=False, seed=0, blocks=1, brain_factory=ecs.MockBrain,
                                        log=lambda m: None)}
        repo = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        res["part_c"] = {"command": "git merge-tree --write-tree main HEAD", "base": "main", "base_sha": "b" * 40,
                         "head_sha": "h" * 40, "merge_base": "m" * 40, "exit_status": 0, "clean": True,
                         "tree_oid": "t" * 40, "conflicted_files": [], "stderr": "", "commits_ahead": 3,
                         "commits_behind": 0, "changed_files": 5, "git_version": "git", "repo": repo,
                         "refs_index_worktree_unchanged": True}
        results_path = fsb.write_results(out, res)
        results_before = read_regular_bytes(results_path, max_bytes=1 << 26)
        self.assertTrue(res["part_a"]["lock_probes"][-1]["absent"])
        doc_path = self.path("phase6-evidence.md")
        with contextlib.redirect_stdout(io.StringIO()):
            code = fsb.main(["--evidence-only", "--out", out, "--doc", doc_path])
        self.assertEqual(code, 0)
        self.assertEqual(read_regular_bytes(results_path, max_bytes=1 << 26), results_before)
        doc = read_regular_bytes(doc_path, max_bytes=1 << 22)
        self.assertNotIn(b"\r", doc)
        text = doc.decode("utf-8")
        for needle in ("Claim strength (Check 15)", "Deterministic, offline, reproducible",
                       "Single-seed live calibration check (n = 1)", "Read-only pre-flight",
                       "## Part A", "## Part B", "## Part C", "Not checked", "Present-State Lock probe"):
            self.assertIn(needle, text)
        a = res["part_a"]
        self.assertIn(f"{a['hierarchical']['mounts_within_ma']}/{a['hierarchical']['probes']}", text)
        self.assertIn(ecs.SOL_PHASE6, text)
        self.assertEqual(res["part_b"]["condition"], ecs.SOL_PHASE6)
        self.assertEqual(res["part_b"]["phase6"]["advisory_prompts_with_leaked_literals"], 0)


if __name__ == "__main__":
    unittest.main()
