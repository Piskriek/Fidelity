"""Sol Phase 7: the Living Workshop CLI, the dogfooding harness (mock) and the preprint table verifier.

Hermetic: no model call, no network. The mock 2-cycle dogfood class runs the real ``python -m sol.workshop`` CLI in
subprocesses once (~1 min) and reuses its evidence doc for the ``reproduce_tables`` tests.
"""
from __future__ import annotations

import contextlib
import copy
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
from collections.abc import Mapping, Sequence
from typing import Any

from benchmarks import workshop_dogfood_proof as dog
from neptune.ledger import LedgerRow, verify_chain
from schemas.primitives import read_regular_bytes, sha256_hex
from schemas.saturn_cartridge import evolve_core, parse_cartridge_bytes, serialize_cartridge
from sol import workshop as W
from sol import meta_cartridge as mc
from sol.council import AdvisoryContext, ReviewContext, VoiceVerdict, advisory_prompt, diagnostic_leak_audit
from sol.evolve import SkillKey, route_skill_cartridge
from sol.planet import mount_verified
from tests.janus_support import TempDirCase

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "docs", "paper"))
import reproduce_tables as R  # noqa: E402

CARD: dict[str, Any] = {"focus": "Sol canonical hashing invariants",
                        "priorities": ["promote only verified invariants"],
                        "guardrails": ["never mutate main", "never delete ledger rows"],
                        "stop_rules": ["stop on an unreadable check result"],
                        "fork_rules": ["fork a new skill when contracts contradict"]}
TASK1 = ("Implement `sol_canonical_json(value)` returning the canonical JSON bytes Sol hashes for every ledger row "
         "(see `schemas/primitives.py::canonical_json_bytes`). Refusals raise ValueError.")
TASK2 = ("Implement `ledger_event_hash(row)`: the SHA-256 hex digest of Sol's canonical JSON bytes of the row without "
         "its event_hash key (see `neptune/ledger.py::compute_event_hash`).")
TRANSCRIPT = ("Traceback (most recent call last):\n  File \"C:\\tmp\\sol-verify-q81\\solution.py\", line 4, in "
              "sol_canonical_json\nAssertionError: case latin_text mismatch: expected 7b226b223a22636166c3a9227d got "
              "7b226b223a226361665c7530306539227d (zebra-quokka-marker)")
RULE = ("Canonical JSON bytes sort every object's keys, use compact separators, write text outside ASCII as raw UTF-8 "
        "rather than escapes, and refuse non-finite floats, non-string keys and non-JSON types with ValueError.")


def ledger_rows(ws: W.SkillWorkspace) -> list[LedgerRow]:
    rows: list[LedgerRow] = []
    verify_chain(ws.ledger_path, visit=rows.append)
    return rows


def kinds(ws: W.SkillWorkspace) -> list[str]:
    return [r["payload"].get("kind", "") for r in ledger_rows(ws) if r["event_type"] == "honest_null"]


def session_log(psha: str, *, rules: Sequence[str] = (RULE,), evidence: int = 2, transcript: str = TRANSCRIPT,
                failures: Sequence[Mapping[str, Any]] | None = None, **extra: Any) -> dict[str, Any]:
    fails = list(failures) if failures is not None else [
        {"case": "latin_text", "expected": {"hex": "7b226b223a22636166c3a9227d"}, "got": {"hex": "5c7530306539"},
         "value": "zebra-quokka"}]
    log = {"schema": W.SESSION_SCHEMA, "boot_packet_sha256": psha,
           "attempts": [{"n": 1, "passed": False, "checks_passed": 7, "checks_total": 10, "failures": fails,
                         "transcript": transcript},
                        {"n": 2, "passed": True, "checks_passed": 10, "checks_total": 10}],
           "candidate_invariants": [{"rules": list(rules), "evidence_attempt": evidence}] if rules else []}
    log.update(extra)
    return log


class SpyReferee:
    def __init__(self, approve: bool = True, risk: str = "none") -> None:
        self.approve, self.risk, self.contexts = approve, risk, []

    def __call__(self, context: ReviewContext) -> VoiceVerdict:
        self.contexts.append(context)
        return VoiceVerdict("B", True, self.approve, self.risk, "spy referee", {"models": ["spy-opus"]})


class SpyAdvisor:
    def __init__(self, clear: bool = True) -> None:
        self.clear, self.prompts = clear, []

    def __call__(self, context: AdvisoryContext) -> VoiceVerdict:
        self.prompts.append(advisory_prompt(context))
        if self.clear:
            return VoiceVerdict("C", True, True, "none", "clear", {"model": "spy-qwen", "advisory_status": "clear"})
        return VoiceVerdict("C", True, False, "semantic_ambiguity", "vague", {"model": "spy-qwen",
                                                                            "advisory_status": "friction_warning"})


class WorkshopCase(TempDirCase):
    def setUp(self) -> None:
        super().setUp()
        self.ws = W.workspace(self.path("ws"))

    def init(self) -> dict[str, Any]:
        return W.orientation_init(self.ws, CARD, human_confirm=True)

    def boot(self, task: str = TASK1, **kw: Any) -> dict[str, Any]:
        kw.setdefault("repo", REPO)
        kw.setdefault("out_dir", self.path("out", kw.get("session_id") or "s"))
        return W.boot(self.ws, task, **kw)

    def cycle1(self, **dkw: Any) -> tuple[dict[str, Any], dict[str, Any]]:
        self.init()
        b1 = self.boot(session_id="c1")
        d1 = W.debrief(self.ws, session_log(b1["packet_sha256"], **dkw.pop("log", {})), out_dir=self.path("d1"),
                       **dkw)
        return b1, d1


# ============================================================================================== orientation gate
class OrientationTests(WorkshopCase):
    def test_init_needs_human_confirm_and_writes_nothing_without_it(self) -> None:
        with self.assertRaises(W.OrientationGateError):
            W.orientation_init(self.ws, CARD, human_confirm=False)
        self.assertFalse(os.path.lexists(self.ws.path_for(W.ORIENTATION_ID)))
        o = self.init()
        self.assertEqual(o["card"]["focus"], CARD["focus"])
        self.assertEqual(o["core_checksum"], W.compute_core_checksum(W.card_invariants(CARD)))
        with self.assertRaises(W.OrientationGateError):
            self.init()                                         # a second init is refused even with confirmation

    def test_card_validation_refuses_markers_caps_and_unknown_fields(self) -> None:
        with self.assertRaises(W.ColdLeakError):
            W.validate_card({**CARD, "guardrails": ["see the Traceback below"]})
        with self.assertRaises(W.WorkshopError):
            W.validate_card({**CARD, "priorities": [f"p{i}" for i in range(9)]})
        with self.assertRaises(W.WorkshopError):
            W.validate_card({**CARD, "mood": "x"})
        with self.assertRaises(W.WorkshopError):
            W.validate_card({**CARD, "stop_rules": []})

    def test_propose_is_pending_and_never_touches_the_live_card(self) -> None:
        o = self.init()
        p = W.propose_orientation(self.ws, {**CARD, "focus": "ledger hashing"}, source="debrief", reason="next")
        self.assertEqual(p["status"], W.PENDING)
        self.assertEqual(W.load_orientation(self.ws)["core_checksum"], o["core_checksum"])
        self.assertEqual(W.proposal_status(self.ws, p["proposal_id"])["status"], W.PENDING)
        self.assertIn("workshop_orientation_proposed", kinds(self.ws))

    def test_approve_needs_confirm_then_applies_through_pluto(self) -> None:
        o = self.init()
        p = W.propose_orientation(self.ws, {**CARD, "focus": "ledger hashing"}, source="human", reason="next")
        with self.assertRaises(W.OrientationGateError):
            W.approve_orientation(self.ws, p["proposal_id"], human_confirm=False)
        self.assertEqual(W.load_orientation(self.ws)["core_checksum"], o["core_checksum"])
        res = W.approve_orientation(self.ws, p["proposal_id"], human_confirm=True, approver="tester")
        live = W.load_orientation(self.ws)
        self.assertEqual(live["core_checksum"], p["proposed_core_checksum"])
        self.assertEqual(live["card"]["focus"], "ledger hashing")
        self.assertEqual(res["approval"]["prior_core_checksum"], o["core_checksum"])
        self.assertEqual(W.proposal_status(self.ws, p["proposal_id"])["status"], W.APPROVED)
        self.assertTrue(os.listdir(self.ws.vault_dir))           # the prior card is archived, never erased
        with self.assertRaises(W.OrientationGateError):
            W.approve_orientation(self.ws, p["proposal_id"], human_confirm=True)

    def test_stale_and_tampered_proposals_are_refused(self) -> None:
        self.init()
        p1 = W.propose_orientation(self.ws, {**CARD, "focus": "one"}, source="human", reason="a")
        p2 = W.propose_orientation(self.ws, {**CARD, "focus": "two"}, source="human", reason="b")
        W.approve_orientation(self.ws, p1["proposal_id"], human_confirm=True)
        self.assertEqual(W.proposal_status(self.ws, p2["proposal_id"])["status"], W.STALE)
        with self.assertRaises(W.OrientationGateError):
            W.approve_orientation(self.ws, p2["proposal_id"], human_confirm=True)
        p3 = W.propose_orientation(self.ws, {**CARD, "focus": "three"}, source="human", reason="c")
        path = W._proposal_path(self.ws, p3["proposal_id"])
        obj = json.loads(read_regular_bytes(path, max_bytes=1 << 20))
        obj["proposed_card"]["focus"] = "smuggled"
        os.chmod(path, 0o666)
        with open(path, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(obj, fh)
        with self.assertRaises(W.OrientationGateError):
            W.approve_orientation(self.ws, p3["proposal_id"], human_confirm=True)

    def test_show_and_approve_print_the_exact_change(self) -> None:
        self.init()
        p = W.propose_orientation(self.ws, {**CARD, "guardrails": ["never mutate main"]}, source="debrief",
                                  reason="harmless sounding")
        listed = W.list_proposals(self.ws)[0]
        self.assertEqual(listed["changes"], ["- guardrails: never delete ledger rows"])
        self.assertEqual(listed["proposed_core_checksum"], p["proposed_core_checksum"])
        res = W.approve_orientation(self.ws, p["proposal_id"], human_confirm=True)
        self.assertEqual(res["changes"], ["- guardrails: never delete ledger rows"])
        self.assertEqual(W.card_diff(CARD, CARD), [])

    def test_a_planted_approval_record_is_refused(self) -> None:
        o = self.init()
        p = W.propose_orientation(self.ws, {**CARD, "focus": "smuggled"}, source="debrief", reason="x")
        fake = {"schema": W.APPROVAL_SCHEMA, "proposal_id": p["proposal_id"], "approver": "nobody",
                "approved_utc": "2026-11-30T00:00:00Z", "prior_core_checksum": o["core_checksum"],
                "new_core_checksum": o["core_checksum"]}
        W._write_json_exclusive(W._approval_path(self.ws, p["proposal_id"]), fake)
        with self.assertRaises(W.OrientationGateError):
            W.proposal_status(self.ws, p["proposal_id"])
        with self.assertRaises(W.OrientationGateError):
            self.boot(proposal_id=p["proposal_id"])
        fake["new_core_checksum"] = p["proposed_core_checksum"]          # matches, but no ledger row backs it
        os.chmod(W._approval_path(self.ws, p["proposal_id"]), 0o666)
        with open(W._approval_path(self.ws, p["proposal_id"]), "w", encoding="utf-8", newline="\n") as fh:
            json.dump(fake, fh)
        with self.assertRaises(W.OrientationGateError):
            W.proposal_status(self.ws, p["proposal_id"])
        self.assertEqual(W.load_orientation(self.ws)["core_checksum"], o["core_checksum"])

    def test_tampered_card_fails_verification(self) -> None:
        self.init()
        path = self.ws.path_for(W.ORIENTATION_ID)
        data = read_regular_bytes(path, max_bytes=1 << 20).replace(b"never mutate main", b"always mutate main")
        os.chmod(path, 0o666)
        with open(path, "wb") as fh:
            fh.write(data)
        with self.assertRaises(W.OrientationGateError):
            W.load_orientation(self.ws)
        st = W.status(self.ws)
        self.assertFalse(st["orientation"]["verified"])
        self.assertFalse(st["healthy"])


# ============================================================================================== boot
class BootTests(WorkshopCase):
    def test_boot_needs_a_card(self) -> None:
        with self.assertRaises(W.OrientationGateError):
            self.boot()

    def test_fresh_boot_packet_contents(self) -> None:
        o = self.init()
        b = self.boot(session_id="s1")
        p = b["packet"]
        self.assertEqual(p["orientation"]["core_checksum"], o["core_checksum"])
        self.assertEqual(p["route"]["predicted_cartridge"], "NEW_CARTRIDGE")
        self.assertIsNone(p["mounted_skill"])
        self.assertIn("No verified skill memory matches this task yet.", b["prompt"])
        self.assertEqual({r["path"] for r in p["present_state"]["refs"]}, {"schemas/primitives.py"})
        self.assertGreaterEqual(p["budget"]["free_headroom_ratio"], 0.30)
        self.assertEqual(p["budget"]["prompt_tokens"], -(-len(b["prompt"].encode("utf-8")) // 3))
        self.assertEqual(p["cold_archive_separation"]["shared_windows"], 0)
        self.assertEqual(sha256_hex(b["prompt"].encode("utf-8")), p["prompt_sha256"])
        rec = os.path.join(self.ws.root, "workshop", "boots", f"{b['packet_sha256']}.json")
        self.assertTrue(os.path.isfile(rec))
        self.assertIn("workshop_boot", kinds(self.ws))
        with open(b["prompt_path"], encoding="utf-8") as fh:
            self.assertEqual(fh.read(), b["prompt"])

    def test_present_state_lock_refuses_missing_files_symbols_and_escapes(self) -> None:
        self.init()
        for ref in ("sol/no_such_module.py", "sol/workshop.py::no_such_symbol", "../outside.py", "sol", "C:foo.py",
                    "Z:/elsewhere/x.py"):
            with self.subTest(ref=ref), self.assertRaises(W.PresentStateError):
                self.boot("hash the ledger rows", refs=[ref])
        with self.assertRaises(W.PresentStateError):
            self.boot("see `sol/ghost_module.py` for the hash")       # back-quoted refs in the task are checked too
        b = self.boot("hash the ledger rows", refs=["sol/workshop.py::boot", "neptune/ledger.py::EVENT_TYPES"])
        refs = {r["path"]: r for r in b["packet"]["present_state"]["refs"]}
        self.assertGreater(refs["sol/workshop.py"]["line"], 1)
        self.assertEqual(refs["neptune/ledger.py"]["symbol"], "EVENT_TYPES")
        with open(os.path.join(REPO, "sol", "workshop.py"), "rb") as fh:
            self.assertEqual(refs["sol/workshop.py"]["sha256"], sha256_hex(fh.read()))

    def test_ma_guard_boundary_is_exact(self) -> None:
        self.init()
        t = self.boot(session_id="probe")["packet"]["budget"]["prompt_tokens"]
        ok = self.boot(session_id="edge", window_tokens=10 * t, output_tokens=6 * t)["packet"]["budget"]
        self.assertEqual(ok["free_headroom_ratio"], 0.3)                  # exactly 30% free passes
        with self.assertRaises(W.MaBudgetError):
            self.boot(session_id="over", window_tokens=10 * t, output_tokens=6 * t + 1)
        with self.assertRaises(W.MaBudgetError):
            self.boot(session_id="tiny", target="qwen", window_tokens=200, output_tokens=50)

    def test_raw_failure_text_in_the_task_is_refused_before_anything_is_written(self) -> None:
        self.init()
        with self.assertRaises(W.ColdLeakError):
            self.boot("fix this: Traceback (most recent call last): boom")
        self.assertFalse(os.path.isdir(os.path.join(self.ws.root, "workshop", "boots")))

    def test_boot_refuses_pending_and_superseded_proposals(self) -> None:
        self.init()
        p = W.propose_orientation(self.ws, {**CARD, "focus": "ledger hashing"}, source="debrief", reason="x")
        with self.assertRaises(W.OrientationGateError):
            self.boot(proposal_id=p["proposal_id"])
        W.approve_orientation(self.ws, p["proposal_id"], human_confirm=True)
        b = self.boot(proposal_id=p["proposal_id"], session_id="ok")
        self.assertEqual(b["packet"]["orientation"]["focus"], "ledger hashing")
        q = W.propose_orientation(self.ws, {**CARD, "focus": "papers"}, source="human", reason="y")
        W.approve_orientation(self.ws, q["proposal_id"], human_confirm=True)
        with self.assertRaises(W.OrientationGateError):
            self.boot(proposal_id=p["proposal_id"])                       # approved, but no longer the live card

    def test_boot_scans_the_cold_archive_and_refuses_a_planted_window(self) -> None:
        self.init()
        planted = f"Focus: {CARD['focus']}\n\nPriorities:\n- {CARD['priorities'][0]}"
        self.assertGreaterEqual(len(" ".join(planted.split())), W.COLD_WINDOW_CHARS)
        self.assertEqual(self.boot(session_id="before")["packet"]["cold_archive_separation"]["shared_windows"], 0)
        W._archive_transcript(self.ws, session_id="old", task_id="w0", source="plant", text=planted)
        with self.assertRaises(W.ColdLeakError):
            self.boot(session_id="after")


# ============================================================================================== debrief
class DebriefTests(WorkshopCase):
    def test_full_cycle_cold_archive_promotion_meta_and_clean_reveil(self) -> None:
        b1, d1 = self.cycle1(referee=SpyReferee(), advisor=SpyAdvisor())
        rec = d1["record"]
        self.assertEqual(len(rec["cold_archive"]), 1)
        blob = mc.read_cold_archive(self.ws, rec["cold_archive"][0]["sha256"])
        self.assertIn(b"zebra-quokka-marker", blob)                       # the raw transcript is in the cold blob
        self.assertEqual(rec["promoted"][0]["rules"], [RULE])
        self.assertEqual(rec["meta_cartridges"][0]["action"], "built")
        self.assertTrue(rec["hierarchy"]["verified"])
        key = SkillKey(*rec["promoted"][0]["cartridge_id"].split(".")[1:])
        self.assertEqual(route_skill_cartridge(self.ws, key).rules, (RULE,))
        for text in (d1["report"], json.dumps(rec), self.path("d1", "debrief.json")):
            self.assertEqual(W.shared_windows(text, TRANSCRIPT), 0)
        self.assertNotIn("zebra-quokka-marker", d1["report"])
        # cycle 2: clean re-veil
        b2 = self.boot(TASK2, session_id="c2")
        p2 = b2["packet"]
        self.assertEqual(p2["mounted_skill"]["rules"], [RULE])
        self.assertEqual(p2["route"]["selected_metas"][0]["core_checksum"], rec["meta_cartridges"][0]["core_checksum"])
        self.assertGreaterEqual(p2["budget"]["free_headroom_ratio"], 0.30)
        self.assertEqual(p2["cold_archive_separation"]["cold_transcripts_scanned"], 1)
        with open(b2["packet_path"], encoding="utf-8") as fh:
            both = b2["prompt"] + fh.read()
        self.assertEqual(W.shared_windows(both, TRANSCRIPT), 0)
        for frag in ("zebra-quokka", "Traceback", "solution.py", "7b226b223a22636166c3a9227d"):
            self.assertNotIn(frag, both)

    def test_debrief_writes_only_a_pending_proposal(self) -> None:
        self.init()
        card0 = W.load_orientation(self.ws)["core_checksum"]
        b1 = self.boot(session_id="c1")
        sug = {"card": {**CARD, "focus": "ledger hashing next"}, "reason": "debrief suggestion"}
        d = W.debrief(self.ws, session_log(b1["packet_sha256"], orientation_suggestion=sug), out_dir=self.path("d"))
        pid = d["record"]["pending_proposal"]["proposal_id"]
        self.assertEqual(d["record"]["pending_proposal"]["status"], W.PENDING)
        self.assertEqual(W.load_orientation(self.ws)["core_checksum"], card0)
        self.assertIn(pid, d["report"])
        self.assertIn("--human-confirm", d["report"])
        self.assertIn("+ focus: ledger hashing next", d["report"])
        self.assertIn("- focus: Sol canonical hashing invariants", d["report"])
        with self.assertRaises(W.OrientationGateError):
            self.boot(TASK2, proposal_id=pid)
        self.assertNotIn("workshop_orientation_approved", kinds(self.ws))

    def test_a_packet_is_debriefed_once_and_tampered_boot_records_are_refused(self) -> None:
        b1, _ = self.cycle1()
        with self.assertRaises(W.WorkshopError):
            W.debrief(self.ws, session_log(b1["packet_sha256"]))
        b2 = self.boot(TASK2, session_id="c2")
        path = os.path.join(self.ws.root, "workshop", "boots", f"{b2['packet_sha256']}.json")
        obj = json.loads(read_regular_bytes(path, max_bytes=1 << 22))
        obj["task"]["text"] = "something else"
        os.chmod(path, 0o666)
        with open(path, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(obj, fh)
        with self.assertRaises(W.PresentStateError):
            W.debrief(self.ws, session_log(b2["packet_sha256"]))

    def test_unverified_leaky_and_marker_candidates_are_refused(self) -> None:
        self.init()
        b1 = self.boot(session_id="c1")
        log = session_log(b1["packet_sha256"], rules=())
        log["candidate_invariants"] = [
            {"rules": ["Sort every object's keys before hashing the bytes."], "evidence_attempt": 1},   # failed attempt
            {"rules": ["Encode zebra-quokka text as raw UTF-8 bytes."], "evidence_attempt": 2},       # diagnostic literal
            {"rules": ["Keep the Traceback of a failed hash for later."], "evidence_attempt": 2},     # cold marker
        ]
        rec = W.debrief(self.ws, log, out_dir=self.path("d"))["record"]
        self.assertEqual([c["outcome"] for c in rec["candidates"]],
                         ["refused_unverified", "mars_leakage_refused", "mars_leakage_refused"])
        self.assertEqual(rec["promoted"], [])
        report = json.dumps(rec)
        self.assertNotIn("zebra-quokka", report)                           # refused leaky text is redacted
        self.assertFalse(mc.registered_metas(self.ws))

    def test_voice_b_dissent_blocks_and_voice_c_friction_only_slows(self) -> None:
        self.init()
        b1 = self.boot(session_id="c1")
        spy_b = SpyReferee(approve=False, risk="overfit")
        rec = W.debrief(self.ws, session_log(b1["packet_sha256"]), referee=spy_b, out_dir=self.path("d"))["record"]
        self.assertEqual(rec["candidates"][0]["outcome"], "chorus_dissent")
        self.assertEqual(rec["promoted"], [])
        self.assertIn("chorus_dissent", kinds(self.ws))
        self.assertTrue(spy_b.contexts[0].failure_summary)                 # Voice B sees the failures (by design)
        b2 = self.boot(TASK2, session_id="c2")
        spy_c = SpyAdvisor(clear=False)
        rec2 = W.debrief(self.ws, session_log(b2["packet_sha256"]), referee=SpyReferee(), advisor=spy_c,
                         out_dir=self.path("d2"))["record"]
        self.assertEqual(rec2["candidates"][0]["outcome"], "promoted")    # advisory: no veto
        self.assertIn("chorus_friction_warning", rec2["friction_signals"])
        self.assertTrue(rec2["mana_after"]["slowdown"])
        # blind advisory Voice C never sees a failing case or its values
        self.assertEqual(diagnostic_leak_audit(spy_c.prompts[0], session_log("0" * 64)["attempts"][0]["failures"],
                                               allowed_text=TASK2 + RULE), ())
        self.assertNotIn("zebra", spy_c.prompts[0])

    def test_friction_counters_are_recorded_and_engage_the_brake(self) -> None:
        self.init()
        b1 = self.boot(session_id="c1")
        rec = W.debrief(self.ws, session_log(b1["packet_sha256"], friction={"warnings": 2, "retries": 1}),
                        out_dir=self.path("d"))["record"]
        self.assertEqual(sorted(rec["friction_signals"]),
                         ["adapter_clamp_warning", "adapter_clamp_warning", "distiller_retry"])
        self.assertTrue(rec["mana_after"]["slowdown"])
        self.assertEqual(W.status(self.ws)["mana"]["state"], "SLOWDOWN")

    def test_second_promotion_refreshes_the_parent_meta(self) -> None:
        b1, d1 = self.cycle1()
        meta0 = d1["record"]["meta_cartridges"][0]["core_checksum"]
        b2 = self.boot(TASK2, session_id="c2")
        rule2 = "Remove the event_hash key from a copy of the row before hashing, never from the caller's dict."
        rec = W.debrief(self.ws, session_log(b2["packet_sha256"], rules=[rule2]), out_dir=self.path("d2"))["record"]
        self.assertEqual(rec["meta_cartridges"][0]["action"], "refreshed")
        self.assertNotEqual(rec["meta_cartridges"][0]["core_checksum"], meta0)
        self.assertTrue(mc.verify_meta_hierarchy(self.ws)["verified"])
        p3 = self.boot(TASK2, session_id="c3")["packet"]
        self.assertEqual(p3["mounted_skill"]["rules"], [RULE, rule2])

    def test_a_skill_evolved_outside_the_workshop_makes_boot_fail_the_present_state_lock(self) -> None:
        b1, d1 = self.cycle1()
        cid = d1["record"]["promoted"][0]["cartridge_id"]
        key = SkillKey(*cid.split(".")[1:])
        m = route_skill_cartridge(self.ws, key)
        from pluto.archive import archive_and_replace
        from sol import evolve as E
        ev = evolve_core(m.cartridge, [*m.cartridge["core_invariants"], "rule: an unreviewed extra rule"],
                         self.ws.isnad("outside"))
        archive_and_replace(m.path, serialize_cartridge(ev), self.ws.ledger_path, self.ws.long_count(),
                            {"stage": "test"}, archive_dir=self.ws.vault_dir, transition_event="cartridge_evolved",
                            validate_new=parse_cartridge_bytes, expected_prior_sha256=m.file_sha256)
        E._rebind_index(self.ws, key, ev["core_checksum"])
        with self.assertRaises(W.PresentStateError):
            self.boot(TASK2, session_id="c2")

    def test_a_malformed_suggestion_is_refused_before_anything_is_written(self) -> None:
        self.init()
        b1 = self.boot(session_id="c1")
        for sug in ({"card": {**CARD, "priorities": []}}, {"card": "x"}, {"card": CARD, "extra": 1},
                    {"card": CARD, "reason": "see the Traceback"}):
            with self.subTest(sug=sug), self.assertRaises(W.WorkshopError):
                W.debrief(self.ws, session_log(b1["packet_sha256"], orientation_suggestion=sug))
        self.assertFalse(os.path.isdir(os.path.join(self.ws.root, "workshop", "debriefs")))
        self.assertFalse(mc.registered_metas(self.ws))
        W.debrief(self.ws, session_log(b1["packet_sha256"]), out_dir=self.path("d"))      # still debriefable

    def test_a_rule_copying_an_earlier_sessions_transcript_is_refused_before_promotion(self) -> None:
        b1, _ = self.cycle1()
        norm = " ".join(TRANSCRIPT.split())
        copied = "Never write " + norm[norm.index("case latin_text"):][:60] + " into the bytes."   # no marker
        b2 = self.boot(TASK2, session_id="c2")
        log = session_log(b2["packet_sha256"], rules=[copied], transcript="", failures=[])
        rec = W.debrief(self.ws, log, out_dir=self.path("d2"))["record"]
        self.assertEqual(rec["candidates"][0]["outcome"], "mars_leakage_refused")
        self.assertEqual(rec["promoted"], [])
        self.assertEqual(self.boot(TASK2, session_id="c3")["packet"]["mounted_skill"]["rules"], [RULE])

    def test_an_error_after_the_start_marker_leaves_a_failure_record(self) -> None:
        self.init()
        b1 = self.boot(session_id="c1")

        def broken(context: AdvisoryContext) -> VoiceVerdict:
            raise RuntimeError("advisor crashed")

        with self.assertRaises(RuntimeError):
            W.debrief(self.ws, session_log(b1["packet_sha256"]), advisor=broken)
        failed = os.path.join(self.ws.root, "workshop", "debriefs", f"{b1['packet_sha256']}.failed.json")
        self.assertEqual(json.loads(read_regular_bytes(failed, max_bytes=1 << 16))["error"], "RuntimeError")
        with self.assertRaisesRegex(W.WorkshopError, "failed.json"):
            W.debrief(self.ws, session_log(b1["packet_sha256"]))

    def test_unverified_candidates_are_redacted_and_oversized_transcripts_refused(self) -> None:
        self.init()
        b1 = self.boot(session_id="c1")
        rec = W.debrief(self.ws, session_log(b1["packet_sha256"], evidence=1, rules=["zebra-quokka secret rule"]),
                        out_dir=self.path("d"))
        self.assertEqual(rec["record"]["candidates"][0]["outcome"], "refused_unverified")
        self.assertNotIn("zebra-quokka secret", rec["report"] + json.dumps(rec["record"]))
        b2 = self.boot(TASK2, session_id="c2")
        with self.assertRaises(W.WorkshopError):
            W.debrief(self.ws, session_log(b2["packet_sha256"], transcript="x" * (W.MAX_TRANSCRIPT_CHARS + 1)))

    def test_session_log_validation(self) -> None:
        self.init()
        b1 = self.boot(session_id="c1")
        good = session_log(b1["packet_sha256"])
        bad_cases = [
            {**good, "schema": "v0"},
            {**good, "attempts": []},
            {**good, "attempts": [{**good["attempts"][0], "checks_passed": 11}]},
            {**good, "surprise": 1},
            {**good, "friction": {"panic": 1}},
            {**good, "candidate_invariants": [{"rules": "not a list", "evidence_attempt": 2}]},
        ]
        for log in bad_cases:
            with self.subTest(log=list(log)), self.assertRaises(W.WorkshopError):
                W._validate_session(copy.deepcopy(log))


# ============================================================================================== status + CLI
class StatusAndCliTests(WorkshopCase):
    def run_cli(self, *argv: str) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = W.main(list(argv))
        return code, out.getvalue(), err.getvalue()

    def test_status_snapshot(self) -> None:
        b1, d1 = self.cycle1()
        st = W.status(self.ws)
        self.assertTrue(st["healthy"])
        self.assertEqual(st["orientation"]["core_checksum"], W.load_orientation(self.ws)["core_checksum"])
        self.assertEqual(st["cartridges"]["meta_cartridges"], 1)
        self.assertEqual(st["cartridges"]["skills_with_rules"], 1)
        self.assertEqual(st["cold_archive"]["workshop_failure_transcripts"], 1)
        self.assertEqual(st["mana"]["tier"], 0)
        self.assertEqual((st["boots"], st["debriefs"]), (1, 1))

    def test_cli_exit_codes(self) -> None:
        ws = self.ws.root
        card = self.write("card.json", json.dumps(CARD).encode())
        self.assertEqual(self.run_cli("orientation", "init", "--workspace", ws, "--card-file", card)[0], 6)
        code, out, _ = self.run_cli("orientation", "init", "--workspace", ws, "--card-file", card, "--human-confirm")
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["card"]["focus"], CARD["focus"])
        code, out, _ = self.run_cli("orientation", "propose", "--workspace", ws, "--focus", "f2", "--priority", "p",
                                    "--guardrail", "g", "--stop-rule", "s", "--reason", "r")
        pid = json.loads(out)["proposal_id"]
        self.assertEqual(self.run_cli("orientation", "approve", "--workspace", ws, "--proposal-id", pid)[0], 6)
        self.assertEqual(self.run_cli("boot", "--workspace", ws, "--task", "x", "--proposal-id", pid,
                                      "--repo", REPO)[0], 6)
        self.assertEqual(self.run_cli("boot", "--workspace", ws, "--task", "hash rows", "--ref", "nope.py",
                                      "--repo", REPO)[0], 3)
        self.assertEqual(self.run_cli("boot", "--workspace", ws, "--task", "hash rows", "--repo", REPO,
                                      "--window-tokens", "300", "--output-tokens", "100")[0], 4)
        self.assertEqual(self.run_cli("boot", "--workspace", ws, "--task", "Traceback (most recent call last)",
                                      "--repo", REPO)[0], 5)
        code, out, _ = self.run_cli("boot", "--workspace", ws, "--task", TASK1, "--repo", REPO, "--out-dir",
                                    self.path("o"))
        self.assertEqual(code, 0)
        psha = json.loads(out)["packet_sha256"]
        log = self.write("log.json", json.dumps(session_log(psha)).encode())
        code, out, _ = self.run_cli("debrief", "--workspace", ws, "--session-log", log, "--out-dir", self.path("o"))
        self.assertEqual(code, 0)
        self.assertEqual(len(json.loads(out)["promoted"]), 1)
        code, out, _ = self.run_cli("status", "--workspace", ws)
        self.assertEqual(code, 0)
        self.assertTrue(json.loads(out)["healthy"])
        code, out, _ = self.run_cli("orientation", "show", "--workspace", ws)
        self.assertEqual(json.loads(out)["proposals"][0]["status"], W.PENDING)


# ============================================================================================== mock dogfood + paper
class DogfoodAndPaperTests(unittest.TestCase):
    tmp: tempfile.TemporaryDirectory[str]
    res: dict[str, Any]
    doc: str

    @classmethod
    def setUpClass(cls) -> None:
        cls.tmp = tempfile.TemporaryDirectory(prefix="p7-dogfood-")
        out = os.path.join(cls.tmp.name, "run")
        with contextlib.redirect_stdout(io.StringIO()):
            cls.res = dog.run(out, live=False, repo=REPO, max_calls=15, allow_dirty=True)
        cls.doc = os.path.join(cls.tmp.name, "phase7-workshop-evidence.md")
        with open(cls.doc, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(dog.render_doc(cls.res))

    @classmethod
    def tearDownClass(cls) -> None:
        cls.tmp.cleanup()

    def docs(self, **over: str) -> dict[str, str]:
        d = dict(R.DOCS)
        d["p7"] = self.doc
        d.update(over)
        return d

    def test_mock_two_cycle_dogfood(self) -> None:
        r = self.res
        self.assertEqual(r["status"], "complete")
        c1, c2, g = r["cycle1"], r["cycle2"], r["cycle1"]["gate"]
        self.assertFalse(c1["attempts"][0]["passed"])
        self.assertTrue(c1["attempts"][-1]["passed"])
        self.assertEqual(len(c1["debrief_record"]["cold_archive"]), 1)
        self.assertEqual(len(c1["debrief_record"]["promoted"]), 1)
        self.assertEqual((g["boot_with_pending_exit"], g["approve_without_confirm_exit"]), (6, 6))
        self.assertTrue(g["card_unchanged"])
        self.assertEqual(g["proposal_status"], W.PENDING)
        self.assertEqual(r["orientation"]["init_without_confirm_exit"], 6)
        self.assertTrue(c2["all_cycle1_rules_mounted"])
        self.assertTrue(c2["meta_checksum_match"])
        self.assertGreaterEqual(c2["boot"]["budget"]["free_headroom_ratio"], 0.30)
        leak = c2["leak_audit"]
        self.assertEqual((leak["shared_48char_windows"], leak["transcript_lines_ge16_in_packet"]), (0, 0))
        self.assertLess(leak["longest_common_substring_chars"], W.COLD_WINDOW_CHARS)
        self.assertFalse(leak["traceback_marker_in_packet"] or leak["fail_marker_in_packet"])
        self.assertTrue(c2["attempts"][0]["passed"])
        self.assertTrue(r["qwen_portability"]["check"]["passed"])
        self.assertLessEqual(r["calls"]["total"], 15)
        self.assertTrue(r["final_status"]["healthy"])

    def test_checks_run_in_a_separate_process_and_catch_the_naive_solution(self) -> None:
        naive = dog.run_checks(dog.NAIVE_PROBE, "cases_1", "sol_canonical_json")
        self.assertFalse(naive["passed"])
        self.assertIn("latin_text", naive["transcript"])
        self.assertTrue(dog.run_checks(dog.MOCK_GOOD_1, "cases_1", "sol_canonical_json")["passed"])
        self.assertTrue(dog.run_checks(dog.MOCK_GOOD_2, "cases_2", "ledger_event_hash")["passed"])
        mutating = dog.MOCK_GOOD_2.replace("body = {k: v for k, v in row.items() if k != 'event_hash'}",
                                           "row.pop('event_hash', None); body = row")
        self.assertFalse(dog.run_checks(mutating, "cases_2", "ledger_event_hash")["passed"])
        self.assertEqual(dog.longest_common_substring("abcdef", "xxcdeyy"), 3)

    def test_call_ceiling_is_enforced(self) -> None:
        c = dog.Calls(2)
        c.charge("a", "m")
        c.charge("b", "m")
        with self.assertRaises(dog.QuotaReached):
            c.charge("c", "m")
        with self.assertRaises(dog.QuotaReached):
            dog.Calls(1).reserve(2, "chorus")

    def test_extraction_and_arithmetic_checks_on_the_committed_docs(self) -> None:
        M, C, gen = R.generate(self.docs())
        self.assertEqual([c["check"] for c in C if not c["ok"]], [])
        self.assertGreaterEqual(len(C), 40)
        self.assertEqual(M["p5.sol.consolidation_ratio"], ("1.111", "0.192"))
        self.assertEqual(M["p5b.ablation"]["A_heldout"], ("0.472", "0.210"))
        self.assertEqual(M["p6.flat"]["tokens"], "5347.6")
        self.assertEqual((M["p4b.seed0.cartridges"], M["p4b.seed1.cartridges"]), ("12", "13"))
        self.assertEqual(R.generate(self.docs())[2], gen)                  # byte-deterministic

    def test_arithmetic_check_catches_a_mutated_evidence_number(self) -> None:
        with open(os.path.join(REPO, R.DOCS["p5"]), encoding="utf-8") as fh:
            text = fh.read()
        self.assertIn("| `consolidation_ratio` | 1.111 ± 0.192 |", text)
        bad = os.path.join(self.tmp.name, "p5-mutated.md")
        with open(bad, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text.replace("| `consolidation_ratio` | 1.111 ± 0.192 |", "| `consolidation_ratio` | 1.211 ± 0.192 |"))
        _, C, _ = R.generate(self.docs(p5=bad))
        self.assertIn("p5 consolidation_ratio mean", [c["check"] for c in C if not c["ok"]])

    def synthetic_paper(self, M: Mapping[str, Any], gen: Mapping[str, str]) -> tuple[str, str]:
        claims = [t for t, _ in R.rendered_claims(M)]
        refs_md = "\n".join(f"- {R.ref_line(*v)}" for v in R.VERIFIED_REFERENCES.values())
        md = ("# Synthetic\n\n" + "\n\n".join(claims) + "\n\n" + R.BEGIN_MARK + "\n\n" + gen[R.OUT_MD] + "\n"
              + R.END_MARK + "\n\n## References\n\n" + refs_md + "\n")
        bib = "\n".join(rf"\bibitem{{{k}}} {R.tex_escape(R.ref_line(*v))}" for k, v in R.VERIFIED_REFERENCES.items())
        cites = r"\cite{" + ",".join(R.VERIFIED_REFERENCES) + "}"
        tex = (r"\documentclass{article}\begin{document}" + "\n" + "\n\n".join(R.tex_escape(c) for c in claims)
               + "\n" + cites + "\n" + R.TEX_INPUT + "\n" + r"\begin{thebibliography}{9}" + "\n" + bib + "\n"
               + r"\end{thebibliography}\end{document}" + "\n")
        return md, tex

    def verify(self, md: str, tex: str) -> list[str]:
        M, C, gen = R.generate(self.docs())
        gdir = os.path.join(self.tmp.name, "gen")
        os.makedirs(gdir, exist_ok=True)
        for name, text in gen.items():
            with open(os.path.join(gdir, name), "w", encoding="utf-8", newline="\n") as fh:
                fh.write(text)
        return R.verify(M, C, md, tex, gen, self.docs(), gdir)

    def test_verify_passes_a_faithful_paper_and_fails_every_injected_drift(self) -> None:
        M, _, gen = R.generate(self.docs())
        md, tex = self.synthetic_paper(M, gen)
        self.assertEqual(self.verify(md, tex), [])
        claim = "consolidation ratio 1.111 ± 0.192"
        self.assertIn(claim, md)
        mutations = {
            "claim number drift (md)": (md.replace(claim, "consolidation ratio 1.112 ± 0.192"), tex),
            "claim number drift (tex)": (md, tex.replace(r"consolidation ratio 1.111 $\pm$ 0.192",
                                                         r"consolidation ratio 1.112 $\pm$ 0.192")),
            "novel number": (md.replace("# Synthetic", "# Synthetic\n\nA new result of 0.987654."), tex),
            "edited table block": (md.replace("| sol_evolution_loop | 0.833", "| sol_evolution_loop | 0.933"), tex),
            "unknown citation": (md, tex.replace(r"\cite{", r"\cite{madeup2026,")),
            "missing reference": (md, tex.replace(r"\bibitem{li2023bird}", r"\bibitem{li2023birdX}")),
            "invented arXiv id": (md + "\nSee arXiv:2601.00001.\n", tex),
            "missing tables input": (md, tex.replace(R.TEX_INPUT, "")),
        }
        for name, (m2, t2) in mutations.items():
            with self.subTest(name):
                self.assertNotEqual(self.verify(m2, t2), [])

    def test_real_paper_verifies_when_present(self) -> None:
        md_path, tex_path = os.path.join(REPO, R.PAPER_MD), os.path.join(REPO, R.PAPER_TEX)
        if not (os.path.isfile(md_path) and os.path.isfile(tex_path)
                and os.path.isfile(os.path.join(REPO, R.DOCS["p7"]))):
            self.skipTest("the paper and the Phase 7 evidence doc are committed after the live run")
        err = io.StringIO()
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
            self.assertEqual(R.main(["--verify"]), 0, err.getvalue())
        with open(md_path, encoding="utf-8") as fh:
            md = fh.read()
        self.assertIn("1.111 ± 0.192", md)
        bad = os.path.join(self.tmp.name, "paper-mutated.md")
        with open(bad, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(md.replace("1.111 ± 0.192", "1.112 ± 0.192", 1))
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(R.main(["--verify", "--paper-md", bad]), 1)
        self.assertIn("passed only 5/7 checks", md)                         # a failed draw must not turn into a pass
        bad2 = os.path.join(self.tmp.name, "paper-mutated-2.md")
        with open(bad2, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(md.replace("passed only 5/7 checks", "passed only 7/7 checks", 1))
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(R.main(["--verify", "--paper-md", bad2]), 1)
        with open(tex_path, encoding="utf-8") as fh:
            tex = fh.read()
        bad_tex = os.path.join(self.tmp.name, "paper-mutated.tex")
        with open(bad_tex, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(tex.replace(r"\end{document}", "An unsourced aside.\n\\end{document}"))
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(R.main(["--verify", "--paper-tex", bad_tex]), 1)

    def test_md_to_tex_conversion(self) -> None:
        import md_to_tex
        md = ("# A Title\n\n**An Author** · a note\n\n## Abstract\n\nShort *claim* with `a_b` and 0.5 ± 0.1.\n\n"
              "## 1 Introduction\n\nAs Chen et al. (2026) show (Li et al., 2023), \"1.015 -> 101\" leaked.\n\n"
              "- one **bold**\n- two\n\n1. first\n2. second\n\n```text\npython -X utf8 x.py --verify\n```\n\n"
              f"{R.BEGIN_MARK}\n\n| a | b |\n\n{R.END_MARK}\n\n## Appendix A: Repro\n\nDone.\n\n## References\n\n- x\n")
        tex = md_to_tex.convert(md)
        for frag in (r"\title{A Title}", r"\author{An Author}", r"\begin{abstract}", r"\emph{claim}",
                     r"\texttt{a\_b}", r"0.5 $\pm$ 0.1", r"\section{Introduction}", r"Chen et al.~\cite{chen2026selfevolving}",
                     r"\cite{li2023bird}", r"\begin{itemize}", r"\textbf{bold}", r"\begin{enumerate}",
                     r"\begin{verbatim}", "python -X utf8 x.py --verify", R.TEX_INPUT, r"\appendix",
                     r"\section{Repro}", r"\bibitem{patil2025bfcl}", r"\end{document}"):
            self.assertIn(frag, tex)
        self.assertNotIn("| a | b |", tex)
        self.assertIn('"1.015 -> 101"', R.normalise(tex, "tex"))
        self.assertEqual(md_to_tex.convert(md), tex)                      # deterministic


if __name__ == "__main__":
    unittest.main()
