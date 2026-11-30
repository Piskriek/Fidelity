"""Sol Phase 5B: the opt-in ``sol_phase5_mars_opus`` Voice C ablation and its side-by-side evidence builder.
Hermetic: mock brains only, no subprocess, socket or model."""
from __future__ import annotations

import contextlib
import io
import json
import os
from typing import Any

from benchmarks import external_continual_stream as p5
from benchmarks import phase5b_ablation as ab
from tests.janus_support import TempDirCase


class RecordingBrain(p5.MockBrain):
    def __init__(self, *a: Any, **kw: Any) -> None:
        super().__init__(*a, **kw)
        self.roles: list[str] = []

    def ask(self, role: str, prompt: str) -> Any:
        self.roles.append(role)
        return super().ask(role, prompt)

    def voice_c(self, prompt: str) -> dict[str, Any]:
        self.roles.append("voice_c")
        return super().voice_c(prompt)


class CategorizeVetoTests(TempDirCase):
    SPEC = "status is one of 'settled', 'pending', 'voided'. House cent conversion applies."
    LITS = ("North", "2757", "settled", "pending", "voided")

    def cat(self, rationale: str, rules: tuple[str, ...] = ("Convert mills to cents by truncating.",),
            error: bool = False) -> dict[str, Any]:
        return ab.categorize_veto(rules, rationale, error=error, spec_text=self.SPEC, diag_literals=self.LITS)

    def test_each_category_by_its_deterministic_test(self) -> None:
        self.assertEqual(self.cat("anything", error=True)["category"], "no_usable_verdict")
        x = self.cat("It quotes 'North' expected 2757 but got 2758.")
        self.assertEqual(x["category"], "cites_diagnostic_values_absent_from_rule")
        self.assertEqual(x["cited_values_absent_from_rule"], ["2757", "North"])
        self.assertEqual(self.cat("It names 'voided' and 'settled'.")["category"], "quotes_task_spec_vocabulary")
        x = self.cat("It quotes 'Convert mills to cents... truncating' as an example.")
        self.assertEqual(x["category"], "quotes_rule_own_text")
        self.assertEqual(x["fragments_in_rule"], ["Convert mills to cents", "truncating"])
        self.assertEqual(self.cat("The rule codifies the correction for case 3.")["category"],
                         "treats_correction_as_leakage")
        self.assertEqual(list(ab.CATEGORIES)[0], "no_usable_verdict")


class AblationHarnessTests(TempDirCase):
    def test_defaults_are_unchanged_and_variants_are_exclusive(self) -> None:
        self.assertEqual(p5.CONDITIONS, ("frozen_seed", "global_prompt_evolver", "similarity_memory_bank",
                                         "sol_phase5_chorus"))
        self.assertNotIn(p5.SOL_MARS_OPUS, p5.CONDITIONS)
        with self.assertRaises(ValueError):
            p5.SeedHarness(self.path("x"), 0, live=False, conditions=(p5.SOL, p5.SOL_MARS_OPUS), log=lambda m: None)
        with self.assertRaises(ValueError):
            p5.SeedHarness(self.path("y"), 0, live=False, conditions=("nope",), log=lambda m: None)

    def test_two_voice_ablation_never_calls_voice_c_and_promotes_on_mars_plus_opus(self) -> None:
        # a Voice C that would veto everything: the ablation must not consult it at all
        brain = RecordingBrain(p5.build_stream(0), c_dissent_every=1)
        h = p5.SeedHarness(self.path("abl"), 0, live=False, conditions=(p5.SOL_MARS_OPUS,), blocks=2, brain=brain,
                           log=lambda m: None)
        self.assertIsNone(h.ollama)
        r = h.run()
        self.assertTrue(r["complete"])
        self.assertEqual((r["sol_variant"], r["voice_c_required"]), (p5.SOL_MARS_OPUS, False))
        self.assertNotIn("voice_c", brain.roles)
        g = r["governance"]
        self.assertGreater(g["promotions"], 0)
        self.assertEqual(g["voice_c_dissents"], 0)
        self.assertTrue(all(v["executed"] is False for rv in r["chorus_reviews"] for v in rv["voices"]
                            if v["voice"] == "C"))
        self.assertEqual(g["inter_voice"]["reviews_both_executed"], 0)
        st = r["stats"]
        self.assertEqual(st[p5.SOL_MARS_OPUS]["ollama_calls"], 0)
        self.assertEqual(st[p5.SOL_MARS_OPUS]["fresh_eval_draws"], st[p5.SOL_MARS_OPUS]["eval_worker_calls"])
        self.assertTrue(all(c["cache_hit"] is False for c in r["calls"]))
        self.assertIn(p5.SOL_MARS_OPUS, p5.aggregate_seeds([r])["conditions"])
        # the same brain under the 3-voice condition is vetoed every time
        brain3 = RecordingBrain(p5.build_stream(0), c_dissent_every=1)
        r3 = p5.SeedHarness(self.path("three"), 0, live=False, conditions=(p5.SOL,), blocks=2, brain=brain3,
                            log=lambda m: None).run()
        self.assertEqual(r3["governance"]["promotions"], 0)
        self.assertIn("voice_c", brain3.roles)


class AblationEvidenceTests(TempDirCase):
    def run_dir(self, name: str, conditions: tuple[str, ...], **brain_kw: Any) -> str:
        out = self.path(name)
        for k in (0, 1):
            brain = p5.MockBrain(p5.build_stream(k), **brain_kw)
            p5.SeedHarness(out, k, live=False, conditions=conditions, blocks=1, brain=brain, log=lambda m: None).run()
        return out

    def test_side_by_side_doc_with_forensics_and_caveats(self) -> None:
        sealed = self.run_dir("sealed", ("frozen_seed", p5.SOL), c_dissent_every=1)
        abl = self.run_dir("abl", (p5.SOL_MARS_OPUS,))
        doc_path, fx_path = self.path("doc.md"), self.path("fx.json")
        with contextlib.redirect_stdout(io.StringIO()):
            code = ab.main(["--sealed", sealed, "--ablation", abl, "--seeds", "0,1", "--doc", doc_path,
                            "--forensics-json", fx_path])
        self.assertEqual(code, 0)
        with open(doc_path, encoding="utf-8") as fh:
            doc = fh.read()
        for needle in ("Cross-run comparison caveat", "identical in both runs", f"`{p5.SOL}` (sealed)",
                       f"`{p5.SOL_MARS_OPUS}` (ablation)", "`frozen_seed` (sealed)", "Voice C SQL-veto forensics",
                       "consolidation_ratio", "voice_b_dissents", "sentinel_rollbacks", "mana_peak_tier",
                       "fresh_eval_draws", "Voice C calls in the ablation run: 0", "not a paired one",
                       "Sealed run: `R[0][j] = 0`"):
            self.assertIn(needle, doc)
        self.assertNotIn("\r", doc)
        with open(fx_path, encoding="utf-8") as fh:
            fx = json.load(fh)
        self.assertTrue(fx)                                           # the mock Voice C vetoed SQL candidates
        self.assertTrue(all(x["family"].startswith("sql_") and x["voice_c_rationale"] for x in fx))
        self.assertTrue(all(x["category"] in ab.CATEGORIES for x in fx))
        self.assertIn(f"{len(fx)} SQL candidates were rejected by Voice C", doc)
        # refuses a sealed directory that holds the ablation condition
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(ab.main(["--sealed", abl, "--ablation", abl, "--seeds", "0,1"]), 2)
        self.assertTrue(os.path.isfile(os.path.join(abl, "seed_0", "results.json")))
