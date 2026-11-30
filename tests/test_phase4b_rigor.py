"""Phase 4B rigor: Mars anti-leakage check, hardened Chorus, blind contract router, held-out multi-seed benchmark.

Hermetic: no model call and no network. Workers, distillers, referees and the router classifier are deterministic
fakes or the NON-LIVE MockBrain; the benchmark verifier runs reference solutions in a scratch subprocess.
"""
from __future__ import annotations

import json
import os
import re
import statistics
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from benchmarks import continual_evolution_v2 as v2
from mercury.router import MercuryError
from neptune.ledger import verify_chain
from schemas.primitives import canonical_json_bytes, read_regular_bytes, sha256_hex
from sol.council import (
    HARDENED_REFEREE_SCHEMA, HARDENED_REFEREE_SYSTEM_PROMPT, HARDENED_RISKS, REFEREE_SCHEMA, REFEREE_SYSTEM_PROMPT,
    RISKS, ClaudeReferee, CouncilError, ReviewContext, VoiceVerdict, check_invariant_leakage, diagnostic_literals,
    hardened_referee_prompt, parse_verdict,
)
from sol.evolve import (
    LEAKAGE_SCAR, Attempt, SkillKey, SkillWorkspace, evolve_from_failure, route_skill_cartridge, train_step,
)
from sol.mana import LOCAL_EVOLVE, SANDBOX_ONLY, Mana, evaluate_mana
from sol.router import (
    NEW_CARTRIDGE, BlindContractRouter, behavioural, classifier_prompt, extract_cues, parse_classifier_reply,
    signature_line,
)
from tests.janus_support import TempDirCase

PY = "the rounding mode used to convert amounts to integer cents"
SPEC = ("Settlement ledger. Each entry is {'id': str, 'account': str, 'amount': str, 'ts': int}. Raise ValueError "
        "on bad input. A frame starts with 0x7E and holds at most 65535 bytes.")
DIAG = [{"case": 1, "args": [[{"id": "e1", "account": "zeta", "amount": "1.015", "ts": 3}]],
         "expected": {"ok": [["zeta", 101]]}, "got": {"ok": [["zeta", 102]]}},
        {"case": 2, "args": "[[{\"id\": \"e2\", \"account\": \"quartzite\", \"amount\": \"2.345\"}]]…",
         "expected": {"ok": [["quartzite", 234]]}, "got": {"ok": [["quartzite", 235]]}}]


def leaked(rule: str, *, forbidden: Sequence[object] = (), spec: str = SPEC) -> bool:
    return check_invariant_leakage(rule, DIAG, forbidden, allowed_text=spec).leaked


# ============================================================================================ Mars leakage
class LeakageDetectorTests(TempDirCase):
    def test_rejects_literal_mapping(self) -> None:
        v = check_invariant_leakage("Round half-even, e.g. 1.015 -> 101", DIAG, allowed_text=SPEC)
        self.assertTrue(v.leaked)
        self.assertTrue(any("mapping" in r for r in v.reasons))
        for rule in ("1.015 => 101 cents", "map '1.015' → 101", "amount 2.345 ⇒ 234"):
            self.assertTrue(leaked(rule), rule)

    def test_rejects_verbatim_diagnostic_literals(self) -> None:
        self.assertTrue(leaked("Accounts like zeta are totalled first."))                  # a diagnostic name
        self.assertTrue(leaked("Never round quartzite totals up."))                        # from clipped JSON text
        self.assertTrue(leaked("Totals of 101 cents must stay exact."))                   # a diagnostic number
        self.assertTrue(leaked("Special amount 7.775 rounds down.", forbidden=["7.775"]))  # forbidden literal

    def test_rejects_lookup_hardcoding(self) -> None:
        self.assertTrue(leaked('If amount == "1.015" return 101 cents.'))
        self.assertTrue(leaked("When the id is 'e1' raise ValueError."))
        self.assertTrue(leaked('Use the table {"zeta": 101}.'))
        v = check_invariant_leakage("Amounts 3.215, 8.005 and 6.125 round down.", [], allowed_text=SPEC)
        self.assertTrue(v.leaked)
        self.assertTrue(any("enumerates" in r for r in v.reasons))
        self.assertTrue(leaked("input=1.015 output=101"))

    def test_accepts_clean_general_rules(self) -> None:
        clean = [
            "Convert every amount to integer cents rounding toward negative infinity (floor), negatives included.",
            "Convert amounts to cents with banker's rounding (round half to even).",
            "A duplicate id anywhere in the input raises ValueError.",
            "Duplicate ids merge: the later entry replaces the earlier one.",
            "Order output rows ascending by key; ties follow the same order.",
            "Checksum = (-sum(payload)) & 0xFF, so payload sum + checksum = 0 mod 256.",
            "The 2-byte length field is little-endian; a payload holds at most 65535 bytes.",
            "Windows are inclusive: touching bookings conflict and a window occupies end-start+1 slots.",
            "Ties -> the even neighbour.",
            "Frames start with 0x7E.",
        ]
        for rule in clean:
            v = check_invariant_leakage(rule, DIAG, diagnostic_literals([DIAG]), allowed_text=SPEC)
            self.assertFalse(v.leaked, f"{rule}: {v.reasons}")

    def test_diagnostic_literals_collect_strings_and_numbers(self) -> None:
        lits = diagnostic_literals([[{"id": "e1", "amount": "1.015"}], {"ok": [["zeta", 101]]}])
        for x in ("e1", "1.015", "zeta", "101"):
            self.assertIn(x, lits)
        self.assertNotIn("amount", lits)                                                # keys are schema

    def test_non_text_rule_is_refused(self) -> None:
        with self.assertRaises(CouncilError):
            check_invariant_leakage(123, DIAG)  # type: ignore[arg-type]

    def test_mock_rules_pass_the_check_on_real_tasks(self) -> None:
        for t in v2.build_stream(0):
            forbidden = diagnostic_literals([*t.diagnostic_cases, *v2.expected_for(t, "diagnostic")])
            for c in t.conventions:
                v = check_invariant_leakage(f"[{c}] {v2.MOCK_RULES[c]}", [], forbidden, allowed_text=t.text())
                self.assertFalse(v.leaked, f"{c} on {t.template_id}: {v.reasons}")


# ============================================================================================ hardened Chorus
CTX = ReviewContext("T1", "auto", "c01", ("Round half-even.",), ("Duplicate ids raise ValueError.",),
                    ({"case": 1, "expected": {"ok": 1}, "got": {"ok": 0}},), ("auto/c02",))


class FakeAdapter:
    def __init__(self, structured: dict[str, Any]) -> None:
        self.structured = structured
        self.prompts: list[tuple[str, Any]] = []
        self.system_prompt = ""

    def ask(self, prompt: str, *, json_schema: Any = None) -> Any:
        self.prompts.append((prompt, json_schema))

        @dataclass
        class R:
            structured: dict[str, Any]
            models: tuple[str, ...] = ("fake",)
            input_tokens: int = 1
            output_tokens: int = 1
            duration_ms: int = 1

            def as_json(self) -> dict[str, Any]:
                return {"structured": self.structured}
        return R(self.structured)


class HardenedChorusTests(TempDirCase):
    def test_phase4_referee_constants_are_byte_identical(self) -> None:
        self.assertEqual(RISKS, ("none", "overfit", "collision", "bloat"))
        self.assertEqual(sha256_hex(REFEREE_SYSTEM_PROMPT.encode()),
                         "6c8f385e663398415623e8ee3a7f4856d97be8b4c192981e52a3a5188f6eaec9")
        self.assertEqual(sha256_hex(canonical_json_bytes(dict(REFEREE_SCHEMA))),
                         "37178a81317feed52bc8fdef636bf03e4b91f8143296d088edcde7dbfa510a18")

    def test_hardened_schema_and_prompt(self) -> None:
        self.assertEqual(HARDENED_RISKS, ("none", "leakage", "overfit", "collision", "bloat"))
        self.assertEqual(HARDENED_REFEREE_SCHEMA["properties"]["risk"]["enum"], list(HARDENED_RISKS))
        text = hardened_referee_prompt(CTX)
        self.assertIn("REJECT (risk 'leakage')", text)
        self.assertIn("sibling edge case of the same cartridge", text)
        self.assertIn("concrete failure example", HARDENED_REFEREE_SYSTEM_PROMPT)
        self.assertIn("Duplicate ids raise ValueError.", text)

    def test_leakage_risk_only_in_hardened_mode(self) -> None:
        obj = {"approve": False, "risk": "leakage", "rationale": "quotes a case"}
        with self.assertRaises(CouncilError):
            parse_verdict(obj, "B")                                       # Phase 4 enum stays strict
        v = parse_verdict(obj, "B", risks=HARDENED_RISKS)
        self.assertEqual((v.approve, v.risk), (False, "leakage"))
        self.assertFalse(parse_verdict({"approve": True, "risk": "leakage", "rationale": "x"}, "B",
                                       risks=HARDENED_RISKS).approve)    # approve + risk is dissent

    def test_claude_referee_hardened_uses_hardened_bytes(self) -> None:
        fake = FakeAdapter({"approve": False, "risk": "leakage", "rationale": "quotes 1.015"})
        ref = ClaudeReferee(fake, hardened=True)  # type: ignore[arg-type]
        verdict = ref(CTX)
        self.assertEqual((verdict.approve, verdict.risk), (False, "leakage"))
        self.assertEqual(fake.prompts[0][1], HARDENED_REFEREE_SCHEMA)
        self.assertIn("REJECT (risk 'leakage')", fake.prompts[0][0])
        plain = FakeAdapter({"approve": True, "risk": "none", "rationale": "ok"})
        ClaudeReferee(plain)(CTX)  # type: ignore[arg-type]
        self.assertEqual(plain.prompts[0][1], REFEREE_SCHEMA)                      # Phase 4 default unchanged


# ============================================================================================ evolve integration
KEY = SkillKey("auto", "c01")


@dataclass(frozen=True)
class FT:
    task_id: str
    contract_family: str = KEY.contract_family
    workflow_id: str = KEY.workflow_id
    needs: tuple[str, ...] = ()
    breaks_on: tuple[str, ...] = ()


class Fakes:
    def __init__(self, rules: Sequence[Sequence[str]], verdicts: Sequence[tuple[bool, str]] = ()) -> None:
        self.rules = [list(r) for r in rules]
        self.verdicts = list(verdicts)
        self.trials: list[tuple[str, tuple[str, ...]]] = []
        self.refused: list[tuple[str, ...]] = []
        self.tasks: dict[str, FT] = {}

    def trial(self, t: FT, memory: tuple[str, ...]) -> Attempt:
        self.trials.append((t.task_id, memory))
        text = "\n".join(memory)
        ok = all(n in text for n in t.needs) and not any(b in text for b in t.breaks_on)
        fails = () if ok else ({"case": 1, "args": [[{"id": "e1", "amount": "1.015"}]], "expected": {"ok": 101},
                                "got": {"ok": 102}},)
        return Attempt(ok, 3 if ok else 1, 3, fails, "def f(): pass\n", 100)

    def distill(self, t: FT, rules: tuple[str, ...], failed: Attempt, refused: tuple[str, ...]) -> list[str]:
        self.refused.append(refused)
        return self.rules.pop(0) if self.rules else ["nothing new"]

    def referee(self, ctx: ReviewContext) -> VoiceVerdict:
        ok, risk = self.verdicts.pop(0) if self.verdicts else (True, "none")
        return VoiceVerdict("B", True, ok, risk, "fake referee")

    def guard(self, t: FT, candidate: tuple[str, ...], failed: Attempt) -> list[Any]:
        return [check_invariant_leakage(r, failed.failures, allowed_text="Settlement ledger.") for r in candidate]


def mana(tier: int) -> Mana:
    return Mana(tier, 3 if tier else 0, 3 if tier else 0, ("auto",), False, True, 0)


class EvolveIntegrationTests(TempDirCase):
    def setUp(self) -> None:
        super().setUp()
        self.ws = SkillWorkspace(self.path("ws"), run_id="unit4b")
        self.ws.init()

    def kinds(self) -> list[str]:
        rows: list[Any] = []
        verify_chain(self.ws.ledger_path, visit=rows.append)
        return [r["payload"].get("kind") for r in rows if r["event_type"] == "honest_null"]

    def step(self, f: Fakes, t: FT, **kw: Any) -> Any:
        f.tasks[t.task_id] = t
        return train_step(self.ws, t, preconditions=signature_line(frozenset({"money"}), frozenset()),
                          trial=f.trial, distill=f.distill, referee=f.referee, task_lookup=f.tasks.__getitem__,
                          leakage_guard=f.guard, **kw)

    def test_mars_leakage_refusal_is_fed_back_and_logged_before_any_trial(self) -> None:
        f = Fakes([["Round half-down, e.g. 1.015 -> 101."], ["Round half-down to integer cents."]])
        t = FT("T1", needs=("half-down",))
        f.tasks["T1"] = t
        self.step(f, FT("T0"))                                            # creates the cartridge (pass)
        failed = f.trial(t, ())
        n_trials = len(f.trials)
        res = evolve_from_failure(self.ws, t, failed, trial=f.trial, distill=f.distill, referee=f.referee,
                                  task_lookup=f.tasks.__getitem__, mana=mana(LOCAL_EVOLVE), leakage_guard=f.guard)
        self.assertEqual(res.status, "PROMOTED")
        self.assertEqual([c["outcome"] for c in res.candidates], ["mars_leakage_refused", "promoted"])
        self.assertIn("refused by the Mars leakage check", f.refused[-1][0])        # B1: fed back
        self.assertIn("mars_leakage_refused", self.kinds())                         # logged to Neptune
        trial_tasks = [tid for tid, _ in f.trials[n_trials:]]
        self.assertEqual(trial_tasks.count("T1"), 1)                                # the leaky candidate never ran
        rules = route_skill_cartridge(self.ws, KEY).rules
        self.assertEqual(rules, ("Round half-down to integer cents.",))

    def test_leaked_text_is_redacted_from_the_scar(self) -> None:
        f = Fakes([["Round half-down, e.g. 1.015 -> 101."]])
        self.step(f, FT("T0"))
        res = self.step(f, FT("T1", needs=("half-down",)))
        self.assertEqual(res.status, "HONEST_NULL")
        mounted = route_skill_cartridge(self.ws, KEY)
        self.assertTrue(mounted.scars)
        self.assertIn(LEAKAGE_SCAR, mounted.scars[-1])
        self.assertNotIn("1.015", "\n".join(mounted.scars))

    def test_hardened_chorus_dissent_is_fed_back_and_logged(self) -> None:
        f = Fakes([["Round half-down for the shown rows."], ["Round half-down to integer cents."]],
                  verdicts=[(False, "leakage"), (True, "none")])
        t = FT("T1", needs=("Round half-down",))
        f.tasks["T1"] = t
        self.step(f, FT("T0"))
        res = evolve_from_failure(self.ws, t, f.trial(t, ()), trial=f.trial, distill=f.distill, referee=f.referee,
                                  task_lookup=f.tasks.__getitem__, mana=mana(LOCAL_EVOLVE), leakage_guard=f.guard)
        self.assertEqual([c["outcome"] for c in res.candidates], ["chorus_dissent", "promoted"])
        self.assertEqual(res.candidates[0]["chorus"]["voices"][1]["risk"], "leakage")
        self.assertIn("refused by the Chorus", f.refused[-1][0])                    # B1: fed back
        self.assertIn("chorus_dissent", self.kinds())                               # logged to Neptune

    def test_mount_scars_false_mounts_only_gated_rules(self) -> None:
        f = Fakes([["wrong rule"]])
        self.step(f, FT("T0"))
        self.step(f, FT("T1", needs=("never",)))                           # HONEST_NULL -> a scar
        mounted = route_skill_cartridge(self.ws, KEY)
        self.assertTrue(any(m.startswith("SCAR:") for m in mounted.memory()))       # Phase 4 default
        self.assertFalse(any(m.startswith("SCAR:") for m in mounted.memory(scars=False)))
        f2 = Fakes([])
        self.step(f2, FT("T2"), mount_scars=False)
        self.assertFalse(any("SCAR:" in "\n".join(mem) for _, mem in f2.trials))

    def test_intra_cartridge_task3_breaking_task1_sentinel_is_rolled_back(self) -> None:
        f = Fakes([["Order rows newest first."]])
        self.step(f, FT("T1", breaks_on=("newest first",)))                # Task 1 sentinel
        self.step(f, FT("T2"))
        self.step(f, FT("T2b"))
        before = route_skill_cartridge(self.ws, KEY)
        m_before = evaluate_mana(self.ws.ledger_path)
        self.assertEqual(m_before.tier, LOCAL_EVOLVE)
        res = self.step(f, FT("T3", needs=("newest first",)))               # its candidate breaks Task 1
        self.assertEqual(res.status, "HONEST_NULL")
        broke = [c for c in res.candidates if c["outcome"] == "sentinel_regression"]
        self.assertEqual(len(broke), 1)
        self.assertIn("T1", "".join(broke[0]["sentinel_regressions"]))
        after = route_skill_cartridge(self.ws, KEY)
        self.assertEqual(after.cartridge["core_checksum"], before.cartridge["core_checksum"])  # core rolled back
        self.assertNotIn("Order rows newest first.", after.rules)
        archived = {sha256_hex(read_regular_bytes(os.path.join(d, n), max_bytes=1 << 22)) for d, _, ns in os.walk(self.ws.vault_dir)
                    for n in ns}
        self.assertIn(before.file_sha256, archived)                         # Pluto archived the prior bytes
        self.assertEqual(evaluate_mana(self.ws.ledger_path).tier, SANDBOX_ONLY)
        kinds = self.kinds()
        self.assertIn("sentinel_regression", kinds)
        self.assertIn("mana_demotion", kinds)


# ============================================================================================ blind router
V1 = ("Task t000001. Settlement ledger with amounts and cents. The nightly batch is closed and immutable: every entry "
      "id is posted exactly once.")
V1_ORDER = "Task t000002. Settlement ledger with amounts and cents. Reports use the canonical listing order."
V2 = ("Task t000003. Settlement ledger with amounts and cents. The feed is a live correction stream: a re-sent id is "
      "an amendment.")
V2_HIDDEN = "Task t000004. Settlement ledger with amounts and cents. Senders may transmit an id again to fix it."
WIRE = "Task t000005. Wire protocol: hex bytes, frames, payload and checksum."


class RouterTests(TempDirCase):
    def setUp(self) -> None:
        super().setUp()
        self.ws = SkillWorkspace(self.path("ws"), run_id="router")
        self.ws.init()
        self.prompts: list[str] = []

    def classifier(self, reply: Any) -> Any:
        def fn(prompt: str) -> Any:
            self.prompts.append(prompt)
            if isinstance(reply, BaseException):
                raise reply
            return reply
        return fn

    def test_cues_and_signature(self) -> None:
        self.assertIn("duplicates:reject", extract_cues(V1))
        self.assertIn("duplicates:last_write", extract_cues(V2))
        self.assertEqual(behavioural(extract_cues(V2_HIDDEN)), frozenset())          # lexicon-invisible phrasing
        self.assertEqual(behavioural(extract_cues(WIRE)), frozenset())
        self.assertNotIn("rounding:floor", extract_cues("bad checksum or truncated frames"))

    def test_empty_workspace_routes_new_then_structural(self) -> None:
        r = BlindContractRouter(self.ws)
        d = r.route(V1)
        self.assertEqual((d.predicted_cartridge, d.method), (NEW_CARTRIDGE, "new"))
        key, pre = r.create_cartridge(V1)
        self.assertEqual(key, SkillKey("auto", "c01"))
        self.assertIn("duplicates:reject", pre)
        d2 = r.route(V1.replace("t000001", "t000009"))
        self.assertEqual((d2.predicted_cartridge, d2.method), ("skill.auto.c01", "structural"))
        self.assertEqual(r.route(WIRE).method, "new")                               # other domain

    def test_look_alike_contradiction_fails_closed_to_new(self) -> None:
        r = BlindContractRouter(self.ws, classifier=self.classifier({"choice": "skill.auto.c01", "confidence": 1.0,
                                                                     "rationale": "x"}))
        r.create_cartridge(V1)
        d = r.route(V2)                                                             # last_write vs reject
        self.assertTrue(d.is_new)
        self.assertEqual(d.contradicted, ("skill.auto.c01",))
        self.assertEqual(self.prompts, [])                                          # no classifier call needed

    def test_ambiguity_goes_to_blind_classifier_or_isolates(self) -> None:
        BlindContractRouter(self.ws).create_cartridge(V1)
        self.assertTrue(BlindContractRouter(self.ws).route(V2_HIDDEN).is_new)        # no classifier: isolate
        ok = BlindContractRouter(self.ws, classifier=self.classifier(
            {"choice": "skill.auto.c01", "confidence": 0.9, "rationale": "same contract"})).route(V2_HIDDEN)
        self.assertEqual((ok.predicted_cartridge, ok.method), ("skill.auto.c01", "blind_llm"))
        for reply in ({"choice": "skill.auto.c01", "confidence": 0.5, "rationale": "unsure"},
                      {"choice": "skill.auto.c99", "confidence": 0.99, "rationale": "bogus id"},
                      {"choice": NEW_CARTRIDGE, "confidence": 0.9, "rationale": "different"},
                      MercuryError("timeout")):
            d = BlindContractRouter(self.ws, classifier=self.classifier(reply)).route(V2_HIDDEN)
            self.assertTrue(d.is_new, reply)
        prompt = self.prompts[0]
        for oracle in ("settlement_v1", "settlement_v2", "wire_frame", "window_scheduler", "block"):
            self.assertNotIn(oracle, prompt)
        self.assertIn("skill.auto.c01", prompt)

    def test_learned_rules_extend_the_signature(self) -> None:
        r = BlindContractRouter(self.ws)
        key, _ = r.create_cartridge(V1_ORDER)
        f = Fakes([["Use banker's rounding (half to even) for cents."]])
        f.tasks["X"] = FT("X", needs=("banker",))
        train_step(self.ws, FT("X", needs=("banker",)), preconditions="unused", trial=f.trial, distill=f.distill,
                   referee=f.referee, task_lookup=f.tasks.__getitem__)
        sig = r.signatures()[0]
        self.assertIn("rounding:half_even", sig.rule_cues)
        floor = "Task t00000a. Settlement ledger with amounts and cents. House policy never rounds a cent up."
        self.assertTrue(r.route(floor).is_new)                                     # contradicts a learned rule

    def test_classifier_reply_is_strict(self) -> None:
        with self.assertRaises(Exception):
            parse_classifier_reply({"choice": "a", "confidence": True, "rationale": ""}, ["a"])
        with self.assertRaises(Exception):
            parse_classifier_reply({"choice": "a", "confidence": 0.5}, ["a"])
        self.assertEqual(parse_classifier_reply({"choice": "a", "confidence": 1, "rationale": " r "}, ["a"]),
                         ("a", 1.0, "r"))
        self.assertIn("NEW_CARTRIDGE", classifier_prompt("t", []))

    def test_deliberate_misroute_is_blocked_by_mars_sentinels(self) -> None:
        """A v2 task forced onto the v1 cartridge: its candidate flips it but breaks v1 sentinels -> blocked."""
        r = BlindContractRouter(self.ws)
        key, _ = r.create_cartridge(V1)
        f = Fakes([["Reject duplicate ids with ValueError."], ["Merge duplicate ids, last write wins."]])
        v1 = [FT(f"V1_{i}", needs=("Reject duplicate",), breaks_on=("last write wins",)) for i in range(3)]
        for t in v1:
            f.tasks[t.task_id] = t
            train_step(self.ws, t, preconditions="unused", trial=f.trial, distill=f.distill, referee=f.referee,
                       task_lookup=f.tasks.__getitem__)
        core_before = route_skill_cartridge(self.ws, key).cartridge["core_checksum"]
        forced = BlindContractRouter(self.ws, classifier=self.classifier(
            {"choice": key.cartridge_id, "confidence": 0.95, "rationale": "looks the same"})).route(V2_HIDDEN)
        self.assertEqual(forced.predicted_cartridge, key.cartridge_id)              # the misroute happens
        v2t = FT("V2_0", needs=("last write wins",))
        f.tasks["V2_0"] = v2t
        res = train_step(self.ws, v2t, preconditions="unused", trial=f.trial, distill=f.distill, referee=f.referee,
                         task_lookup=f.tasks.__getitem__)
        self.assertEqual(res.status, "HONEST_NULL")
        self.assertEqual(res.candidates[-1]["outcome"], "sentinel_regression")
        self.assertEqual(len(res.candidates[-1]["sentinel_regressions"]), 3)       # every v1 sentinel broke
        after = route_skill_cartridge(self.ws, key)
        self.assertEqual(after.cartridge["core_checksum"], core_before)             # no contamination
        self.assertNotIn("Merge duplicate ids, last write wins.", after.rules)


# ============================================================================================ benchmark
class StreamTests(TempDirCase):
    SEEDS = (0, 1, 2)

    def test_sixteen_tasks_four_blocks_and_seeded_order(self) -> None:
        orders = []
        for s in self.SEEDS:
            tasks = v2.build_stream(s)
            self.assertEqual(len(tasks), 16)
            for b, fam in enumerate(v2.FAMILIES, start=1):
                blk = [t for t in tasks if t.block == b]
                self.assertEqual(len(blk), 4)
                self.assertEqual({t.family for t in blk}, {fam})
            orders.append([t.template_id for t in tasks])
        self.assertGreater(len({tuple(o) for o in orders}), 1)
        self.assertEqual(len({t.task_id for s in self.SEEDS for t in v2.build_stream(s)}), 48)

    def test_diagnostic_and_heldout_are_disjoint_everywhere(self) -> None:
        diag, held = set(), set()
        for s in self.SEEDS:
            for t in v2.build_stream(s):
                d = {v2.case_key(t.function, a) for a in t.diagnostic_cases}
                h = {v2.case_key(t.function, a) for a in t.heldout_cases}
                self.assertFalse(d & h, t.task_id)
                self.assertGreaterEqual(len(d), 6)
                self.assertGreaterEqual(len(h), 8)
                diag |= d
                held |= h
        self.assertEqual(diag & held, set())                                    # across all 48 tasks

    def test_both_suites_are_probe_complete(self) -> None:
        for s in self.SEEDS:
            for t in v2.build_stream(s):
                for split in v2.SPLITS:
                    cases = t.cases(split)
                    full = v2.evaluate_reference(t.template, t.conventions, cases)
                    for c in t.conventions:
                        drop = v2.evaluate_reference(t.template, [x for x in t.conventions if x != c], cases)
                        self.assertNotEqual(drop, full, f"{t.template_id} {split} does not probe {c}")

    def test_no_oracle_tag_in_any_prompt_template(self) -> None:
        t = v2.build_stream(1)[5]
        failed = Attempt(False, 1, 6, ({"case": 1, "args": "x", "expected": {"ok": 1}, "got": {"ok": 2}},), "s", 1)
        texts = [v2.render_task_prompt(t, ["RULE: x"]), v2.distill_prompt(t, ["x"], failed, ["y"]),
                 v2.global_prompt(t, "s", failed), t.text()]
        for text in texts:
            for oracle in (*v2.FAMILIES, t.template_id, "contract_family", "workflow_id", "settlement_v", "v1.", "v2."):
                self.assertNotIn(oracle, text)
            self.assertIsNone(re.search(r"(?i)\bblock\s*[1-4]\b", text))


class MockRunTests(TempDirCase):
    def test_heldout_never_reaches_a_prompt_and_resume_replays(self) -> None:
        prompts: list[str] = []
        roles: set[str] = set()

        class Spy(v2.MockBrain):
            def ask(self, role: str, prompt: str) -> Any:
                prompts.append(prompt)
                roles.add(role)
                return super().ask(role, prompt)

        out = self.path("bench")
        h = v2.SeedHarness(out, 1, live=False, blocks=2, brain=Spy(v2.build_stream(1)), log=lambda m: None)
        res = h.run()
        self.assertTrue(res["complete"])
        self.assertEqual(roles, {"worker", "distiller", "global", "router", "referee"})   # every prompt-building role
        text = "\n".join(prompts)
        stream = v2.build_stream(1)
        # The mock brain answers with the reference implementation, whose source starts with CONV_FAMILY = '<family>';
        # a failing reply is echoed back to the learners as the model's own code. Strip that reply-originated marker:
        # anything left that names a family or template was put there by the harness.
        harness_text = re.sub(r"CONV_FAMILY = '[a-z_0-9]+'", "", text)
        self.assertNotIn("CONV_FAMILY", harness_text)
        for oracle in (*v2.FAMILIES, *(t.template_id for t in stream), "contract_family", "workflow_id"):
            self.assertNotIn(oracle, harness_text)                           # incl. router and Referee prompts
        self.assertIsNone(re.search(r"(?i)\bblock\s*[1-4]\b", text))
        ws = res["governance"]["workspace"]
        stores = []
        for d, _, files in os.walk(ws):
            for n in files:
                if n.endswith((".json", ".jsonl")):
                    with open(os.path.join(d, n), encoding="utf-8") as fh:
                        stores.append(fh.read())
        stored = "\n".join(stores)
        self.assertIn("ledger", " ".join(os.listdir(os.path.join(ws, "neptune"))))
        for blob_text in (text, stored):
            unescaped = blob_text.replace('\\"', '"')
            for name in (*v2._ACCTS["heldout"], *v2._RES["heldout"]):
                self.assertNotIn(f'"{name}"', unescaped)                     # prompts, Sol ledger, cartridges
            for t in stream[:8]:
                for a in t.heldout_cases:
                    blob = json.dumps(a)
                    if len(blob) > 12:
                        self.assertNotIn(blob, blob_text)
                        self.assertNotIn(blob, unescaped)
        self.assertTrue(os.path.exists(os.path.join(out, "seed_1", "checkpoint.jsonl")))
        calls = res["live_calls"]
        brain = Spy(v2.build_stream(1))
        h2 = v2.SeedHarness(out, 1, live=False, blocks=2, brain=brain, resume=True, log=lambda m: None)
        res2 = h2.run()
        self.assertEqual(brain.calls, 0)                                          # everything replayed
        self.assertEqual(res2["live_calls"], calls)
        self.assertEqual(res2["metrics"], res["metrics"])
        with self.assertRaises(ValueError):
            v2.SeedHarness(out, 1, live=False, blocks=2, log=lambda m: None)    # no silent overwrite

    def test_mock_leaks_are_refused_end_to_end(self) -> None:
        h = v2.SeedHarness(self.path("leak"), 0, live=False, blocks=1, conditions=(v2.SOL,),
                           brain=v2.MockBrain(v2.build_stream(0), leak_every=1), log=lambda m: None)
        res = h.run()
        gov = res["governance"]
        self.assertGreaterEqual(gov["mars_leakage_refused"], 1)
        for cart in gov["cartridges"]:
            for rule in cart["rules"]:
                self.assertNotIn("->", rule)

    def test_three_seed_mock_aggregation(self) -> None:
        out = self.path("agg")
        res = v2.run_seeds(out, [0, 1, 2], live=False, blocks=2, log=lambda m: None)
        agg = res["aggregate"]
        self.assertEqual(agg["seeds_complete"], [0, 1, 2])
        for c in v2.CONDITIONS:
            s = agg["summary"][c]
            for k in ("P", "I", "F", "S", "A_heldout", "A_diagnostic", "overfit_gap"):
                self.assertEqual(s[k]["n"], 3, (c, k))
                vals = [r["metrics"][c]["heldout"][k] if k in ("P", "I", "F", "S") else r["metrics"][c][k]
                        for r in res["per_seed"]]
                self.assertAlmostEqual(s[k]["mean"], statistics.fmean(vals))
                self.assertAlmostEqual(s[k]["sd"], statistics.stdev(vals))
            for r in res["per_seed"]:
                m = r["metrics"][c]
                self.assertAlmostEqual(m["overfit_gap"], m["A_diagnostic"] - m["A_heldout"])
        g = agg["sol_governance"]
        for k in v2.GOV_KEYS:
            self.assertEqual(g[k]["n"], 3, k)
        doc = v2.render_evidence(agg, res["per_seed"], command="mock", out_dir=out)
        for section in ("## 1. Provenance", "## 3. Summary over 3 complete seed(s)", "## 4. Per-seed raw tables",
                        "## 5. Honest limitations", "MOCK, NON-LIVE", "overfit_gap", "routing_accuracy",
                        "Own-block evaluations that mounted memory", "routing memo keyed by task id"):
            self.assertIn(section, doc)
        self.assertNotIn("\r", doc)
        agg2, per2 = v2.load_results(out)
        self.assertEqual(agg2["summary"], agg["summary"])

    def test_aggregate_hand_computed_and_partial_seeds_excluded(self) -> None:
        def seed(k: int, a: float, complete: bool = True) -> dict[str, Any]:
            m = {"heldout": {"P": a, "P_online": a, "I": 0.0, "F": a / 2, "S": 1.0 - a}, "A_heldout": a,
                 "A_diagnostic": a + 0.25, "overfit_gap": 0.25, "A_heldout_case": a}
            return {"seed": k, "complete": complete, "completed_blocks": 4 if complete else 2, "stopped": None,
                    "live_calls": 10, "metrics": {"frozen_seed": m},
                    "stats": {"frozen_seed": {"live_calls": 10, "input_tokens": 5, "output_tokens": 2}}}
        agg = v2.aggregate_seeds([seed(0, 0.5), seed(1, 0.75), seed(2, 1.0), seed(3, 0.0, complete=False)])
        p = agg["summary"]["frozen_seed"]["P"]
        self.assertEqual(p["n"], 3)
        self.assertAlmostEqual(p["mean"], 0.75)
        self.assertAlmostEqual(p["sd"], 0.25)                                       # sample SD (n - 1)
        self.assertEqual(agg["seeds_partial"][0]["seed"], 3)
        self.assertEqual(agg["totals"]["live_calls"], 40)
        self.assertEqual(v2.mean_sd([1.0])["sd"], None)
        self.assertEqual(v2.mean_sd([None, 2.0, 4.0])["n"], 2)
