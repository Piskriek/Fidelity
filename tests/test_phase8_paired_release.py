"""Sol Phase 8: exact paired sign-flip statistics, the paired 5-seed benchmark (mock), the two workshop fixes, the
arXiv bundle and the Phase 8 table verifier.

Hermetic: no model call, no network. One class runs the paired benchmark once in ``--mock`` mode (5 seeds in 5 child
processes, ~1.5 min) and reuses its evidence document for the ``reproduce_tables`` tests.
"""
from __future__ import annotations

import contextlib
import dataclasses
import gzip
import io
import itertools
import json
import os
import random
import re
import sys
import tarfile
import tempfile
import unittest
from collections.abc import Mapping
from typing import Any
from unittest import mock

from benchmarks import external_continual_stream as ecs
from benchmarks import paired_confirmatory_v1 as pc
from benchmarks import release_readiness as rr
from sol import workshop as W
from tests.test_phase7_workshop_paper import CARD, TASK1, WorkshopCase, session_log

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "docs", "paper"))
import build_arxiv_bundle as B  # noqa: E402
import reproduce_tables as R  # noqa: E402

SEEDS = (0, 1, 2, 3, 4)


def brute_force(deltas: list[float], better: str) -> tuple[int, int]:
    """Reference: enumerate the 2^n sign vectors explicitly (an independent third implementation)."""
    obs = sum(deltas)
    one = two = 0
    for signs in itertools.product((1, -1), repeat=len(deltas)):
        s = sum(a * b for a, b in zip(signs, deltas))
        one += (s >= obs - 1e-9) if better == "higher" else (s <= obs + 1e-9)
        two += abs(s) >= abs(obs) - 1e-9
    return one, two


# ============================================================================================== statistics
class SignFlipTests(unittest.TestCase):
    def check(self, deltas: list[float], better: str, k1: int, k2: int) -> None:
        r = pc.sign_flip_test(deltas, better)
        self.assertEqual((r["k_one_sided"], r["k_two_sided"], r["assignments"]), (k1, k2, 1 << len(deltas)))
        self.assertEqual(r["p_one_sided"], k1 / (1 << len(deltas)))
        self.assertEqual(r["p_two_sided"], k2 / (1 << len(deltas)))
        self.assertEqual(R.sign_flip_counts(deltas, better), (k1, k2, 1 << len(deltas)))

    def test_unanimous_five_of_five(self) -> None:
        self.check([0.1, 0.25, 0.5, 0.0833333, 1.0], "higher", 1, 2)       # p = 1/32 = 0.03125, 2/32 = 0.0625
        self.assertEqual(pc.sign_flip_test([0.1, 0.25, 0.5, 0.08, 1.0], "higher")["p_one_sided"], 0.03125)
        self.assertEqual(pc.sign_flip_test([0.1, 0.25, 0.5, 0.08, 1.0], "higher")["p_two_sided"], 0.0625)
        self.check([-0.5, -0.125, -0.25, -0.5, -0.125], "lower", 1, 2)     # F: lower is better
        self.check([0.5, 0.5, 0.5, 0.5, 0.5], "lower", 32, 2)              # unanimous, but in the wrong direction

    def test_all_zero_ties(self) -> None:
        self.check([0.0] * 5, "higher", 32, 32)
        self.check([0.0] * 5, "lower", 32, 32)
        w, t, lo = pc._wtl([0.0] * 5, "higher")
        self.assertEqual((w, t, lo), (0, 5, 0))

    def test_mixed_signs_and_ties(self) -> None:
        # +-1 terms: the sum is a sum of 5 fair +-1 signs; P(sum >= 1) = (10 + 5 + 1) / 32, |sum| >= 1 always
        self.check([1.0, -1.0, 1.0, -1.0, 1.0], "higher", 16, 32)
        self.check([1.0, -1.0, 1.0, -1.0, 1.0], "lower", 26, 32)
        self.check([1.0, 1.0, 1.0, 1.0, 0.0], "higher", 2, 4)              # a tie's sign is irrelevant: 2/32
        self.check([0.0, 0.0, 0.0, 0.0, 2.0], "higher", 16, 32)
        # obs 1.25; of the 16 sign vectors of (0.75, 0.25, 0.25, 0.5) only all-plus (1.75) and the two with one 0.25
        # flipped (1.25) reach it; the zero doubles every count: 6/32 one-sided, 12/32 two-sided
        self.check([0.75, 0.25, -0.25, 0.5, 0.0], "higher", 6, 12)
        self.assertEqual(pc._wtl([0.75, 0.25, -0.25, 0.5, 0.0], "higher"), (3, 1, 1))
        self.assertEqual(pc._wtl([0.75, 0.25, -0.25, 0.5, 0.0], "lower"), (1, 1, 3))

    def test_three_implementations_agree_on_random_rational_deltas(self) -> None:
        rng = random.Random(8)
        for _ in range(200):
            n = rng.randint(0, 6)
            d = [rng.randint(-6, 6) / rng.choice((4, 8, 9, 12)) for _ in range(n)]
            for better in ("higher", "lower"):
                r = pc.sign_flip_test(d, better)
                self.assertEqual((r["k_one_sided"], r["k_two_sided"]), brute_force(d, better))
                self.assertEqual(R.sign_flip_counts(d, better)[:2], brute_force(d, better))

    def test_degenerate_and_invalid_inputs(self) -> None:
        r = pc.sign_flip_test([], "higher")
        self.assertEqual((r["n"], r["assignments"], r["p_one_sided"], r["p_two_sided"]), (0, 1, 1.0, 1.0))
        with self.assertRaises(ValueError):
            pc.sign_flip_test([0.1], "sideways")
        for bad in (float("nan"), float("inf"), float("-inf")):
            with self.assertRaises(ValueError):
                pc.sign_flip_test([0.1, bad], "higher")

    def test_float_noise_does_not_break_ties(self) -> None:
        # 1/3 computed two ways differs in the last bit; the tie must still count both assignments
        d = [1 / 3, -(1 - 2 / 3)]
        self.assertEqual(pc.sign_flip_test(d, "higher")["k_two_sided"], 4)


# ============================================================================================== audits
class StreamAuditTests(unittest.TestCase):
    def test_diagnostic_and_heldout_are_disjoint_on_seeds_0_to_4(self) -> None:
        a = pc.disjointness_audit(SEEDS)
        self.assertTrue(a["ok"], a["problems"])
        self.assertEqual(a["tasks"], 60)
        self.assertEqual(a["shared_cases"], 0)
        self.assertEqual(a["pool_overlap"], {})
        for seed in SEEDS:                                   # direct per-task check, independent of the audit
            for t in ecs.build_stream(seed):
                diag = {ecs.case_key(t, c) for c in t.diagnostic_cases}
                held = {ecs.case_key(t, c) for c in t.heldout_cases}
                self.assertEqual(diag & held, set(), (seed, t.task_id))
                self.assertEqual(len(diag), len(t.diagnostic_cases))
                self.assertGreater(len(held), 0)

    def test_disjointness_audit_catches_a_planted_shared_case(self) -> None:
        real = ecs.build_stream(0)
        t0 = real[0]
        leaky = dataclasses.replace(t0, heldout_cases=(*t0.heldout_cases, t0.diagnostic_cases[0]))
        with mock.patch.object(ecs, "build_stream", lambda s: (leaky, *real[1:])):
            a = pc.disjointness_audit([0])
        self.assertFalse(a["ok"])
        self.assertEqual(a["shared_cases"], 1)
        self.assertTrue(a["pool_overlap"])

    def test_no_oracle_tags_in_any_prompt_template(self) -> None:
        a = pc.oracle_tag_audit(SEEDS)
        self.assertTrue(a["ok"], a["hits"][:3])
        self.assertEqual(a["prompts_scanned"], 60 * 3)

    def test_oracle_audit_catches_a_planted_tag(self) -> None:
        real = ecs.build_stream(1)
        for cue in ("Use Convention B here.", "This is the sql_ledger_conv_a family.", "Use settled_pending.",
                    "Held-out case below.", "This is block 2."):
            tagged = dataclasses.replace(real[3], cue=cue)
            with self.subTest(cue), mock.patch.object(ecs, "build_stream", lambda s: (*real[:3], tagged, *real[4:])):
                a = pc.oracle_tag_audit([1])
                self.assertFalse(a["ok"])
                self.assertEqual({h["task_id"] for h in a["hits"]}, {real[3].task_id})

    def test_phase5_defaults_are_untouched(self) -> None:
        self.assertEqual(ecs.CONDITIONS, ("frozen_seed", "global_prompt_evolver", "similarity_memory_bank",
                                          "sol_phase5_chorus"))
        self.assertEqual(ecs.DEFAULT_MAX_CALLS_PER_SEED, 280)
        self.assertEqual(pc.CONDITIONS, ("frozen_seed", "global_prompt_evolver", "similarity_memory_bank",
                                         "sol_phase6_calibrated"))
        self.assertEqual(pc.DEFAULT_MAX_CALLS, 320)
        self.assertEqual(pc.SEEDS, SEEDS)

    def test_child_command_never_passes_bare_and_pins_the_conditions(self) -> None:
        a = pc._parser().parse_args(["--live", "--out", "x"])
        cmd = pc._child_cmd("x", 3, a)
        self.assertNotIn("--bare", cmd)
        self.assertIn("--live", cmd)
        self.assertEqual(cmd[cmd.index("--conditions") + 1], ",".join(pc.CONDITIONS))
        self.assertEqual(cmd[cmd.index("--max-calls-per-seed") + 1], "320")
        self.assertEqual(cmd[cmd.index("--seeds") + 1], "3")
        self.assertIn("--no-aggregate", cmd)

    def test_live_refuses_a_dirty_tree(self) -> None:
        with mock.patch.object(pc, "_git_head", return_value=("f" * 40, True)), \
                contextlib.redirect_stderr(io.StringIO()) as err:
            self.assertEqual(pc.main(["--live", "--out", os.path.join(tempfile.gettempdir(), "never-used")]), 2)
        self.assertIn("dirty", err.getvalue())


# ============================================================================================== mock run
class MockPairedRunTests(unittest.TestCase):
    out: str
    res: dict[str, Any]
    doc: str

    @classmethod
    def setUpClass(cls) -> None:
        cls.tmp = tempfile.TemporaryDirectory(prefix="p8-paired-")
        cls.out = os.path.join(cls.tmp.name, "run")
        cls.doc = os.path.join(cls.tmp.name, "phase8-paired-evidence.md")
        with contextlib.redirect_stdout(io.StringIO()):
            cls.code = pc.main(["--mock", "--seeds", "0,1,2,3,4", "--jobs", "5", "--max-calls-per-seed", "320",
                                "--out", cls.out, "--doc", cls.doc])
        with open(os.path.join(cls.out, "results.json"), encoding="utf-8") as fh:
            cls.res = json.load(fh)
        with open(cls.doc, encoding="utf-8") as fh:
            cls.text = fh.read()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.tmp.cleanup()

    def docs(self, **over: str) -> dict[str, str]:
        return {**R.DOCS, "p8": self.doc, **over}

    def test_end_to_end_aggregation(self) -> None:
        self.assertEqual(self.code, 0)
        r = self.res
        self.assertEqual(r["schema"], pc.SCHEMA)
        self.assertEqual(r["aggregate"]["seeds_complete"], list(SEEDS))
        self.assertEqual(r["paired"]["n_seeds"], 5)
        self.assertEqual(r["paired"]["n_contrasts"], 18)
        self.assertEqual(r["paired"]["min_p_one_sided"], 1 / 32)
        self.assertEqual(r["paired"]["min_p_two_sided"], 2 / 32)
        self.assertTrue(all(a["ok"] for a in r["audits"].values()), {k: a["ok"] for k, a in r["audits"].items()})
        for s in r["per_seed_status"]:
            self.assertTrue(s["complete"])
            self.assertLessEqual(s["live_calls"], 320)
            self.assertFalse(s["live"])

    def test_paired_numbers_match_the_per_seed_files(self) -> None:
        per_seed = ecs.load_seed_results(self.out, SEEDS)
        for c in self.res["paired"]["contrasts"]:
            sol = [pc.flat(r, pc.SOL)[c["metric"]] for r in per_seed]
            base = [pc.flat(r, c["baseline"])[c["metric"]] for r in per_seed]
            d = [a - b for a, b in zip(sol, base)]
            self.assertEqual(c["deltas"], d)
            self.assertEqual((c["k_one_sided"], c["k_two_sided"]), brute_force(d, c["better"]))
            agg = self.res["aggregate"]["summary"][pc.SOL][c["metric"]]["mean"]
            self.assertAlmostEqual(agg, sum(sol) / 5, places=12)

    def test_every_evaluation_row_is_a_fresh_draw(self) -> None:
        ca = self.res["audits"]["cache"]
        self.assertEqual(ca["call_records_cache_hit"], 0)
        self.assertEqual(ca["eval_rows_cache_hit"], 0)
        self.assertGreater(ca["retention_eval_rows"], 0)
        self.assertEqual(ca["resume_replays"], 0)
        for c, v in ca["by_condition"].items():
            self.assertEqual(v["eval_worker_calls"], v["fresh_eval_draws"], c)

    def test_cache_audit_fails_on_a_replayed_record(self) -> None:
        per_seed = ecs.load_seed_results(self.out, SEEDS)
        per_seed[2]["calls"][5]["cache_hit"] = True
        self.assertFalse(pc.cache_audit(self.out, per_seed)["ok"])
        per_seed = ecs.load_seed_results(self.out, SEEDS)
        per_seed[0]["stats"]["frozen_seed"]["fresh_eval_draws"] -= 1
        self.assertFalse(pc.cache_audit(self.out, per_seed)["ok"])

    def test_voice_c_audit_fails_on_a_leaked_prompt(self) -> None:
        per_seed = ecs.load_seed_results(self.out, SEEDS)
        self.assertTrue(pc.voice_c_audit(per_seed)["ok"])
        per_seed[1]["governance"]["phase6"]["advisory_prompts_with_leaked_literals"] = 1
        self.assertFalse(pc.voice_c_audit(per_seed)["ok"])

    def test_evidence_is_rendered_from_the_results_file(self) -> None:
        with open(os.path.join(self.out, "results.json"), encoding="utf-8") as fh:
            self.assertEqual(pc.render_evidence(json.load(fh)), self.text)
        for frag in ("NON-LIVE MOCK RUN", "| zero oracle tags | PASS", "0.03125 (1/32)", "a two-sided p below 0.05 is "
                     "therefore unattainable", "no contrast can survive family-wise correction",
                     "## Per-seed raw metrics (the paired inputs)", "Mana tier trajectory per seed"):
            self.assertIn(frag, self.text)
        if self.res["provenance"]["git_dirty"]:
            self.assertIn("NOT made from one clean commit", self.text)
        else:
            self.assertIn("fixed in code committed before the run", self.text)

    def test_zero_never_prints_with_a_minus_sign(self) -> None:
        self.assertEqual(pc._x(-2.7755575615628914e-17, 3), "0.000")
        self.assertEqual(pc._x(-0.25, 3), "-0.250")
        self.assertEqual(pc._x(None), "n/a")
        self.assertNotIn("| -0.000 |", self.text)

    def test_final_pass_rate_per_block_and_the_identical_block_disclosure(self) -> None:
        fb = self.res["final_by_block"]
        self.assertEqual(sorted(fb), sorted(pc.CONDITIONS))
        for c in pc.CONDITIONS:
            self.assertEqual(sorted(fb[c]), ["1", "2", "3"])
            self.assertTrue(all(len(v) == 5 for v in fb[c].values()))
        self.assertIn("## Where the held-out score comes from: final pass rate per block", self.text)
        res = json.loads(json.dumps(self.res))
        same = [0.5, 0.5, 0.5, 0.5, 0.5]
        for c in pc.CONDITIONS:
            res["final_by_block"][c]["3"] = list(same) if c != "frozen_seed" else [0.0] * 5
        res["final_by_block"]["global_prompt_evolver"]["2"] = [0.1, 0.2, 0.3, 0.4, 0.5]
        lines = pc.disclosures(res, [])
        self.assertTrue(any(ln.startswith("Block 3: every learning condition") for ln in lines))
        self.assertFalse(any(ln.startswith("Block 2: every learning condition") for ln in lines))

    def test_heldout_channel_and_post_run_rendering_are_disclosed(self) -> None:
        self.assertIn("Held-out channel into Sol's training and training misroutes", self.text)
        self.assertIn("Held-out outcomes reached `sol_phase6_calibrated`'s training, though no prompt", self.text)
        res = json.loads(json.dumps(self.res))
        res["provenance"].update(git_dirty=False, seed_commits=["a" * 40], commit_sha="a" * 40,
                                 evidence_commit="b" * 40)
        lines = pc.disclosures(res, [])
        self.assertTrue(any("re-rendered after the run" in ln and "per-block final pass-rate table" in ln
                            for ln in lines))
        res["provenance"]["evidence_commit"] = "a" * 40
        self.assertFalse(any("re-rendered after the run" in ln for ln in pc.disclosures(res, [])))

    def test_evidence_only_keeps_the_run_provenance(self) -> None:
        doc2 = os.path.join(self.tmp.name, "regen.md")
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(pc.main(["--evidence-only", "--seeds", "0,1,2,3,4", "--out", self.out, "--doc", doc2]), 0)
        with open(os.path.join(self.out, "results.json"), encoding="utf-8") as fh:
            prov = json.load(fh)["provenance"]
        self.assertEqual(prov["started_utc"], self.res["provenance"]["started_utc"])
        self.assertIn("evidence_regenerated_utc", prov)
        with open(doc2, encoding="utf-8") as fh:
            regen = fh.read()
        self.assertEqual(regen.split("## Claim strength")[1], self.text.split("## Claim strength")[1])

    # ------------------------------------------------------------------------------------- reproduce_tables
    def test_reproduce_tables_recomputes_every_phase8_statistic(self) -> None:
        M, C, gen = R.generate(self.docs())
        p8 = [c for c in C if c["check"].startswith("p8 ")]
        self.assertEqual([c["check"] for c in C if not c["ok"]], [])
        self.assertGreaterEqual(len(p8), 18 * 12 + 4 * 6 * 2)
        self.assertEqual(M["p8.n_seeds"], "5")
        self.assertIn("**Table (phase8).** Paired 5-seed confirmatory comparison", gen[R.OUT_MD])
        self.assertNotIn("Table 6:", gen[R.OUT_TEX])                       # LaTeX numbers the table itself
        self.assertEqual(gen[R.OUT_TEX].count(r"\begin{adjustbox}{max width=\textwidth}"),
                         gen[R.OUT_TEX].count(r"\begin{table}"))
        for k in ("p8.bucket", "p8.block_mean", "p8.heldout_channel", "p8.api_block_seeds", "p8.best_baseline_A"):
            self.assertIn(k, M)
        self.assertIn(r"\label{tab:phase8}", gen[R.OUT_TEX])
        self.assertNotIn("^", gen[R.OUT_TEX].replace(r"\textasciicircum{}", ""))
        self.assertEqual(R.generate(self.docs())[2], gen)                  # byte-deterministic

    def mutated(self, old: str, new: str) -> str:
        self.assertIn(old, self.text)
        path = os.path.join(self.tmp.name, f"mut-{abs(hash((old, new)))}.md")
        with open(path, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(self.text.replace(old, new, 1))
        return path

    def test_a_mutated_per_seed_value_or_p_value_is_caught(self) -> None:
        raw = re.search(r"^\| 3 \| `sol_phase6_calibrated` \| ([\d.]+) \|", self.text, re.MULTILINE)
        assert raw is not None
        line = raw.group(0)
        bumped = f"{float(raw.group(1)) - 0.25:.6f}"
        _, C, _ = R.generate(self.docs(p8=self.mutated(line, line.replace(raw.group(1), bumped))))
        bad = {c["check"] for c in C if not c["ok"]}
        self.assertIn("p8 sol_phase6_calibrated A_heldout mean", bad)
        row = next(ln for ln in self.text.splitlines() if ln.startswith("| A_heldout | `frozen_seed` |"))
        p1 = re.search(r"\| ([\d.]+ \((\d+)/32\)) \|", row)
        assert p1 is not None
        k = int(p1.group(2))
        fake = f"{(k + 1) / 32:.5f} ({k + 1}/32)"
        _, C, _ = R.generate(self.docs(p8=self.mutated(row, row.replace(p1.group(1), fake, 1))))
        self.assertIn("p8 A_heldout vs frozen_seed sign-flip one-sided count", {c["check"] for c in C if not c["ok"]})
        wtl_row = row.replace(re.search(r"\| (\d+-\d+-\d+) \|", row).group(1), "2-2-1")  # type: ignore[union-attr]
        _, C, _ = R.generate(self.docs(p8=self.mutated(row, wtl_row)))
        self.assertTrue({"p8 A_heldout vs frozen_seed wins", "p8 A_heldout vs frozen_seed ties"}
                        & {c["check"] for c in C if not c["ok"]})

    def test_a_failed_audit_row_fails_the_checks(self) -> None:
        _, C, _ = R.generate(self.docs(p8=self.mutated("| zero oracle tags | PASS |", "| zero oracle tags | FAIL |")))
        self.assertIn("p8 audit passed: zero oracle tags", {c["check"] for c in C if not c["ok"]})

    def synthetic_paper(self, M: Mapping[str, Any], gen: Mapping[str, str]) -> tuple[str, str]:
        claims = [t for t, _ in R.rendered_claims(M)]
        refs_md = "\n".join(f"- {R.ref_line(*v)}" for v in R.VERIFIED_REFERENCES.values())
        md = ("# Synthetic\n\n" + "\n\n".join(claims) + "\n\n" + R.BEGIN_MARK + "\n\n" + gen[R.OUT_MD] + "\n"
              + R.END_MARK + "\n\n## References\n\n" + refs_md + "\n")
        bib = "\n".join(rf"\bibitem{{{k}}} {R.tex_escape(R.ref_line(*v))}" for k, v in R.VERIFIED_REFERENCES.items())
        tex = (r"\documentclass{article}\begin{document}" + "\n" + "\n\n".join(R.tex_escape(c) for c in claims)
               + "\n" + r"\cite{" + ",".join(R.VERIFIED_REFERENCES) + "}\n" + R.TEX_INPUT + "\n"
               + r"\begin{thebibliography}{9}" + "\n" + bib + "\n" + r"\end{thebibliography}\end{document}" + "\n")
        return md, tex

    def verify(self, md: str, tex: str, docs: Mapping[str, str]) -> list[str]:
        M, C, gen = R.generate(docs)
        gdir = os.path.join(self.tmp.name, "gen")
        os.makedirs(gdir, exist_ok=True)
        for name, text in gen.items():
            with open(os.path.join(gdir, name), "w", encoding="utf-8", newline="\n") as fh:
                fh.write(text)
        return R.verify(M, C, md, tex, gen, docs, gdir)

    def test_verify_binds_phase8_claims_and_catches_drift(self) -> None:
        docs = self.docs()
        M, _, gen = R.generate(docs)
        md, tex = self.synthetic_paper(M, gen)
        self.assertEqual(self.verify(md, tex, docs), [])
        claim = next(t for t, n in R.rendered_claims(M) if n == "p8 A_heldout vs similarity_memory_bank")
        self.assertIn("mean paired difference", claim)
        m = re.search(r"mean paired difference (-?[\d.]+)", claim)
        assert m is not None
        drift = claim.replace(m.group(0), f"mean paired difference {float(m.group(1)) + 0.111:.3f}")
        errs = self.verify(md.replace(claim, drift), tex, docs)
        self.assertTrue(any("p8 A_heldout vs similarity_memory_bank" in e for e in errs), errs)
        tclaim = next(t for t, n in R.rendered_claims(M) if n == "p8 sol_phase6_calibrated scoreboard")
        errs = self.verify(md, tex.replace(R.tex_escape(tclaim), R.tex_escape(tclaim.replace("A_heldout =", "A_heldout ~"))),
                           docs)
        self.assertTrue(any("p8 sol_phase6_calibrated scoreboard" in e for e in errs), errs)

    def test_a_paper_reporting_phase8_without_its_evidence_fails(self) -> None:
        absent = {**R.DOCS, "p8": os.path.join(self.tmp.name, "does-not-exist.md")}
        M, _, gen = R.generate(absent)
        self.assertNotIn("p8.raw", M)
        md, tex = self.synthetic_paper(M, gen)
        self.assertEqual(self.verify(md, tex, absent), [])
        md2 = md.replace("# Synthetic", "# Synthetic\n\n### Paired 5-Seed Confirmatory Evaluation")
        errs = self.verify(md2, tex, absent)
        self.assertTrue(any("Paired 5-Seed Confirmatory" in e for e in errs), errs)


# ============================================================================================== workshop fixes
class WorkshopFixTests(WorkshopCase):
    def test_transcript_cap_counts_utf8_bytes(self) -> None:
        self.init()
        b1 = self.boot(session_id="u1")
        cap = W.MAX_TRANSCRIPT_BYTES
        self.assertEqual(W.MAX_TRANSCRIPT_CHARS, cap)                   # the Phase 7 name is an alias
        multi = "é" * (cap // 2 + 1)                                    # under the cap in characters, over in bytes
        self.assertLess(len(multi), cap)
        self.assertGreater(len(multi.encode("utf-8")), cap)
        with self.assertRaisesRegex(W.WorkshopError, "UTF-8 bytes"):
            W._validate_session(session_log(b1["packet_sha256"], transcript=multi))
        emoji = "\U0001F600" * (cap // 4 + 1)                           # 4-byte characters
        with self.assertRaisesRegex(W.WorkshopError, "UTF-8 bytes"):
            W._validate_session(session_log(b1["packet_sha256"], transcript=emoji))
        with self.assertRaisesRegex(W.WorkshopError, "failure_transcripts"):
            W._validate_session(session_log(b1["packet_sha256"], failure_transcripts=[multi]))
        exact = "é" * (cap // 2)                                        # exactly at the byte cap: accepted
        self.assertEqual(len(exact.encode("utf-8")), cap)
        W._validate_session(session_log(b1["packet_sha256"], transcript=exact, failure_transcripts=[exact]))
        W._validate_session(session_log(b1["packet_sha256"], transcript="x" * cap))   # ASCII unchanged
        with self.assertRaises(W.WorkshopError):
            W._validate_session(session_log(b1["packet_sha256"], transcript="x" * (cap + 1)))
        with self.assertRaisesRegex(W.WorkshopError, "not valid UTF-8"):    # refused during validation, not later
            W._validate_session(session_log(b1["packet_sha256"], transcript="ok \ud800 text"))
        with self.assertRaisesRegex(W.WorkshopError, "not valid UTF-8"):
            W._validate_session(session_log(b1["packet_sha256"], failure_transcripts=["\udfff"]))

    def test_debrief_refuses_a_multibyte_transcript_over_the_byte_cap(self) -> None:
        self.init()
        b1 = self.boot(session_id="u2")
        with self.assertRaises(W.WorkshopError):
            W.debrief(self.ws, session_log(b1["packet_sha256"], transcript="ü" * (W.MAX_TRANSCRIPT_BYTES // 2 + 1)),
                      out_dir=self.path("d"))

    def test_lone_surrogate_is_refused_before_the_start_marker(self) -> None:
        self.init()
        b1 = self.boot(session_id="u3")
        with self.assertRaisesRegex(W.WorkshopError, "not valid UTF-8"):
            W.debrief(self.ws, session_log(b1["packet_sha256"], transcript="bad \ud800"), out_dir=self.path("d"))
        debriefs = os.path.join(self.ws.root, "workshop", "debriefs")
        names = os.listdir(debriefs) if os.path.isdir(debriefs) else []
        self.assertFalse([n for n in names if n.startswith(b1["packet_sha256"])], names)
        d = W.debrief(self.ws, session_log(b1["packet_sha256"]), out_dir=self.path("d2"))   # still debriefable
        self.assertEqual(d["record"]["boot_packet_sha256"], b1["packet_sha256"])

    def test_card_diff_shows_a_pure_reorder(self) -> None:
        reordered = {**CARD, "guardrails": list(reversed(CARD["guardrails"]))}
        diff = W.card_diff(CARD, reordered)
        self.assertEqual(diff, ["~ guardrails: never delete ledger rows (order 2 -> 1 among kept lines)",
                                "~ guardrails: never mutate main (order 1 -> 2 among kept lines)"])
        self.assertNotEqual(W.card_invariants(CARD), W.card_invariants(reordered))   # a real change to the card
        self.assertEqual(W.card_diff(CARD, CARD), [])
        mixed = {**CARD, "guardrails": ["new rule", "never delete ledger rows", "never mutate main"]}
        self.assertEqual(W.card_diff(CARD, mixed), [
            "+ guardrails: new rule", "~ guardrails: never delete ledger rows (order 2 -> 1 among kept lines)",
            "~ guardrails: never mutate main (order 1 -> 2 among kept lines)"])
        for line in W.card_diff(CARD, mixed):                                     # a marked line never shows n -> n
            m = re.search(r"order (\d+) -> (\d+)", line)
            self.assertTrue(m is None or m.group(1) != m.group(2), line)
        kept_order = {**CARD, "guardrails": ["never mutate main", "x", "never delete ledger rows"]}
        self.assertEqual(W.card_diff(CARD, kept_order), ["+ guardrails: x"])        # relative order unchanged

    def test_reorder_proposal_is_listed_approved_and_reported_with_its_diff(self) -> None:
        self.init()
        reordered = {**CARD, "guardrails": list(reversed(CARD["guardrails"]))}
        p = W.propose_orientation(self.ws, reordered, source="human", reason="reorder only")
        listed = W.list_proposals(self.ws)[0]
        self.assertTrue(listed["changes"])
        self.assertTrue(all(c.startswith("~ guardrails:") for c in listed["changes"]))
        res = W.approve_orientation(self.ws, p["proposal_id"], human_confirm=True)
        self.assertEqual(res["changes"], listed["changes"])
        self.assertEqual(W.load_orientation(self.ws)["card"]["guardrails"], reordered["guardrails"])

    def test_debrief_report_shows_a_reorder_instead_of_no_change(self) -> None:
        self.init()
        b1 = self.boot(session_id="r1")
        sug = {"card": {**CARD, "guardrails": list(reversed(CARD["guardrails"]))}, "reason": "reorder only"}
        d = W.debrief(self.ws, session_log(b1["packet_sha256"], orientation_suggestion=sug), out_dir=self.path("d"))
        self.assertNotIn("(no change)", d["report"])
        self.assertIn("~ guardrails: never mutate main (order 1 -> 2 among kept lines)", d["report"])
        self.assertIn("`~` reordered", d["report"])


# ============================================================================================== arXiv bundle
class BundleTests(unittest.TestCase):
    def test_bundle_is_deterministic_clean_and_exact(self) -> None:
        a, b = B.bundle_bytes(), B.bundle_bytes()
        self.assertEqual(a, b)
        info = B.inspect(a)
        self.assertTrue(info["clean"], info["problems"])
        self.assertEqual(sorted(m["name"] for m in info["members"]), sorted(B.BUNDLE_FILES))
        with tarfile.open(fileobj=io.BytesIO(a), mode="r:gz") as tar:
            for m in tar.getmembers():
                self.assertEqual((m.mtime, m.uid, m.gid, m.mode), (0, 0, 0, 0o644))
                with open(os.path.join(B.HERE, m.name), "rb") as fh:
                    self.assertEqual(tar.extractfile(m).read(), fh.read())     # type: ignore[union-attr]
        self.assertEqual(gzip.decompress(a)[:len("generated_tables.tex")], b"generated_tables.tex")

    def test_committed_tarball_is_a_fresh_build(self) -> None:
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()) as err:
            self.assertEqual(B.main(["--check"]), 0, err.getvalue())

    def test_inspect_refuses_stray_or_unsafe_members(self) -> None:
        def tar_of(files: Mapping[str, bytes]) -> bytes:
            raw = io.BytesIO()
            with tarfile.open(fileobj=raw, mode="w") as tar:
                for name, data in files.items():
                    info = tarfile.TarInfo(name)
                    info.size = len(data)
                    tar.addfile(info, io.BytesIO(data))
            return gzip.compress(raw.getvalue())
        good = {n: b"x\n" for n in B.BUNDLE_FILES}
        self.assertTrue(B.inspect(tar_of(good))["clean"])
        for name, files in {"stray aux": {**good, "paper.aux": b"x"}, "missing": {B.MAIN_TEX: b"x"},
                            "path": {**good, "../evil.tex": b"x"}, "cr": {**good, B.MAIN_TEX: b"a\r\nb"}}.items():
            with self.subTest(name):
                self.assertFalse(B.inspect(tar_of(files))["clean"])

    def test_scan_log(self) -> None:
        log = ("! LaTeX Error: File `x.sty' not found.\nLaTeX Warning: Citation `foo' on page 2 undefined on input "
               "line 9.\nLaTeX Warning: Reference `tab:x' on page 3 undefined on input line 4.\nOverfull \\hbox (1pt "
               "too wide)\nLaTeX Warning: There were undefined references.\nOutput written on a.pdf (12 pa\nges, 4567 "
               "bytes).\n")
        r = B.scan_log(log + "Overfull \\hbox (25.5pt too wide) in paragraph\n")
        self.assertEqual(r["latex_errors"], ["LaTeX Error: File `x.sty' not found."])
        self.assertEqual((r["undefined_citations"], r["undefined_references"]), (["foo"], ["tab:x"]))
        self.assertTrue(r["undefined_references_warning"])
        self.assertEqual((r["pages"], r["pdf_bytes"], r["overfull_boxes"]), (12, 4567, 2))
        self.assertEqual((r["overfull_max_pt"], r["overfull_over_limit"]), (25.5, 1))
        clean = B.scan_log("Output written on a.pdf (1 page, 10 bytes).\n")
        self.assertEqual((clean["latex_errors"], clean["pages"], clean["undefined_references_warning"]), ([], 1, False))

    def test_an_engine_that_writes_no_log_is_a_failed_build_not_a_crash(self) -> None:
        rep = B.compile_bundle(B.bundle_bytes(), None, engine=("pdflatex", sys.executable))
        self.assertEqual(rep["status"], "FAILED")
        self.assertIn("no log", rep["reason"])

    def test_compile_from_the_unpacked_bundle_or_disclose_unexecuted(self) -> None:
        with mock.patch.object(B, "find_engine", return_value=None):
            self.assertEqual(B.compile_bundle(B.bundle_bytes(), None)["status"], "UNEXECUTED")
        if B.find_engine() is None:
            return                                   # no engine here: the UNEXECUTED path above is what runs
        with tempfile.TemporaryDirectory(prefix="p8-pdf-") as d:
            pdf = os.path.join(d, "paper.pdf")
            rep = B.compile_bundle(B.bundle_bytes(), pdf)
            self.assertEqual(rep["status"], "OK", {k: rep.get(k) for k in ("passes", "latex_errors",
                                                                           "undefined_references")})
            self.assertEqual(rep["unpacked"], sorted(B.BUNDLE_FILES))
            self.assertGreater(rep["pages"], 0)
            self.assertEqual(rep["overfull_over_limit"], 0, rep["overfull_max_pt"])
            self.assertFalse(rep["rerun_warning"])
            with open(pdf, "rb") as fh:
                self.assertEqual(fh.read(5), b"%PDF-")


# ============================================================================================== release readiness
class ReleaseCommandTests(unittest.TestCase):
    def test_commands_fast_forward_and_tag_without_running_anything(self) -> None:
        cmds = rr.commands("claude/sol-phase8-paired-v1-release", "v1.0.0", True)
        self.assertIn("git merge --ff-only origin/claude/sol-phase8-paired-v1-release", cmds)
        self.assertIn("git tag -a v1.0.0", cmds)
        self.assertIn("git push origin v1.0.0", cmds)
        self.assertIn("reproduce_tables.py --verify", cmds)
        self.assertIn("build_arxiv_bundle.py --check", cmds)
        self.assertNotIn("--force", cmds)
        self.assertNotIn("&&", cmds)                 # one PowerShell command per line
        stop = rr.commands("b", "v1.0.0", False)
        self.assertIn("STOP", stop)
        for forbidden in ("git merge", "git push", "git tag"):
            self.assertNotIn(forbidden, stop)


if __name__ == "__main__":
    unittest.main()
