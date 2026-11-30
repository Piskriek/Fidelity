"""Reproduce every headline table and number of the Sol preprint from the COMMITTED evidence documents.

why= a number in the paper exists only if a committed evidence document says so.

Usage (repository root, Python 3.12 standard library only)::

    python -X utf8 docs/paper/reproduce_tables.py            # extract, cross-check, write generated_tables.*
    python -X utf8 docs/paper/reproduce_tables.py --verify   # also check the paper; exit 1 on ANY drift

What it does:

1. **Extract** the headline metrics of Phases 4, 4B, 5, 5B, 6, 7 and 8 from ``docs/sol/*-evidence.md`` by parsing
   their Markdown tables and fixed sentences (``ExtractionError`` if an anchor is missing; nothing is defaulted). The
   Phase 8 document (``OPTIONAL_DOCS``) exists only after the paired live run: while it is absent nothing of Phase 8
   is extracted, and a paper that mentions the paired evaluation then fails ``--verify``.
2. **Cross-check internal arithmetic** (``checks()``; the brief's Check 1 / Check 2): the reported means +- sample SD
   of the paper's tables and headline rows (Phase 4B A_heldout / F / S and fragmentation; Phase 5 A_heldout / P / F /
   S / T_fwd per condition, consolidation and routing accuracy; Phase 5B all five) are recomputed from the per-seed
   values in the same document, Ma headroom ratios are recomputed from token counts, category counts are summed
   against their totals, and quoted cross-phase numbers are compared with their source. Phase 8: every 5-seed mean
   +- sample SD, mean paired difference, win / tie / loss count and exact sign-flip permutation count (all 2^n sign
   assignments, recomputed here independently of the benchmark) is recomputed from the per-seed raw table. A failed
   check exits 1.
3. **Emit** ``generated_tables.json`` (all metrics + check results), ``generated_tables.md`` and
   ``generated_tables.tex`` (canonical tables), byte-deterministic.
4. ``--verify`` additionally fails (exit 1) when, in ``sol_fractal_continual_learning.md`` or ``.tex``:

   * any registered claim (``CLAIMS``: a phrase with its numbers filled from the evidence) is missing; a registered
     number is therefore bound to its exact source value;
   * any other number in the body (outside the reference list and the LaTeX preamble) is not a number that occurs
     somewhere in the evidence documents, a declared derived form (``derived()``: percentages of extracted ratios) or
     a declared structural number (``STRUCTURAL``). This is a membership test, not a binding: an unregistered number
     that drifts to another number of the evidence documents is NOT caught, which is why every headline number is
     registered;
   * the Markdown reference list does not contain each ``VERIFIED_REFERENCES`` entry rendered by ``ref_line``;
   * the generated-table block of the Markdown paper, ``generated_tables.*`` on disk, or the LaTeX ``\\input`` of
     the tables differ from a fresh regeneration;
   * a citation key or arXiv id is not in ``VERIFIED_REFERENCES`` (each one was opened on arXiv / PMLR on
     2026-11-30), or a registered reference is not cited.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import statistics
import sys
from collections.abc import Callable, Mapping, Sequence
from typing import Any, Final

HERE: Final = os.path.dirname(os.path.abspath(__file__))
ROOT: Final = os.path.dirname(os.path.dirname(HERE))
DOCS: Final[Mapping[str, str]] = {
    "p4": "docs/sol/phase4-evidence.md", "p4b": "docs/sol/phase4b-evidence.md", "p5": "docs/sol/phase5-evidence.md",
    "p5b": "docs/sol/phase5b-ablation-evidence.md", "p6": "docs/sol/phase6-evidence.md",
    "p7": "docs/sol/phase7-workshop-evidence.md", "p8": "docs/sol/phase8-paired-evidence.md"}
OPTIONAL_DOCS: Final = frozenset({"p8"})          # absent before the Phase 8 live run; extracted only when present
P8_MARKER: Final = "Paired 5-Seed Confirmatory"   # a paper that says this needs the Phase 8 evidence document
P8_METRICS: Final[tuple[tuple[str, str], ...]] = (("A_heldout", "higher"), ("T_fwd", "higher"), ("P", "higher"),
                                                  ("F", "lower"), ("S", "higher"), ("overfit_gap", "lower"))
P8_BASELINES: Final = ("frozen_seed", "global_prompt_evolver", "similarity_memory_bank")
P8_SOL: Final = "sol_phase6_calibrated"
P8_CONDITIONS: Final = (*P8_BASELINES, P8_SOL)
PAPER_MD: Final = "docs/paper/sol_fractal_continual_learning.md"
PAPER_TEX: Final = "docs/paper/sol_fractal_continual_learning.tex"
OUT_JSON, OUT_MD, OUT_TEX = "generated_tables.json", "generated_tables.md", "generated_tables.tex"
BEGIN_MARK: Final = "<!-- BEGIN GENERATED TABLES (docs/paper/reproduce_tables.py; do not edit by hand) -->"
END_MARK: Final = "<!-- END GENERATED TABLES -->"
TEX_INPUT: Final = r"\input{generated_tables}"

# key -> (authors, title, venue / id). Each was opened on arxiv.org or proceedings.mlr.press on 2026-11-30.
VERIFIED_REFERENCES: Final[Mapping[str, tuple[str, str, str]]] = {
    "chen2026selfevolving": ("X. Chen, Y. Huang, Y. Xu, Z. Zhao, E. McQuinn, J. Liu, H. Yao",
                             "Are Self-Evolving Agents Continual Learners?", "arXiv:2610.25858, 2026"),
    "kirkpatrick2017ewc": ("J. Kirkpatrick et al.", "Overcoming catastrophic forgetting in neural networks",
                           "arXiv:1612.00796, 2016"),
    "lopezpaz2017gem": ("D. Lopez-Paz, M. Ranzato", "Gradient Episodic Memory for Continual Learning",
                        "NeurIPS 2017, arXiv:1706.08840"),
    "li2023bird": ("J. Li et al.", "Can LLM Already Serve as A Database Interface? A BIg Bench for Large-Scale "
                   "Database Grounded Text-to-SQLs", "arXiv:2305.03111, 2023"),
    "wang2023voyager": ("G. Wang et al.", "Voyager: An Open-Ended Embodied Agent with Large Language Models",
                        "arXiv:2305.16291, 2023"),
    "patil2025bfcl": ("S. G. Patil, H. Mao, F. Yan, C. C.-J. Ji, V. Suresh, I. Stoica, J. E. Gonzalez",
                      "The Berkeley Function Calling Leaderboard (BFCL): From Tool Use to Agentic Evaluation of "
                      "Large Language Models", "ICML 2025, PMLR 267:48371-48392"),
}


def ref_line(authors: str, title: str, venue: str) -> str:
    """One reference, punctuated once: ``Authors. Title. Venue.`` (no doubled '.' after 'et al.' or a '?')."""
    def end(x: str) -> str:
        return x if x.endswith((".", "?", "!")) else x + "."
    return f"{end(authors)} {end(title)} {end(venue)}"


class ExtractionError(RuntimeError):
    """An anchor the extractor relies on is missing or malformed in an evidence document."""


# ============================================================================================== parsing helpers
def read(rel: str) -> str:
    with open(os.path.join(ROOT, rel), encoding="utf-8", newline="") as fh:
        return fh.read()


def present(docs: Mapping[str, str]) -> dict[str, str]:
    """The documents to read: every required one, and an optional one only if its file exists."""
    return {k: v for k, v in docs.items() if k not in OPTIONAL_DOCS or os.path.isfile(os.path.join(ROOT, v))}


def md_tables(text: str) -> list[tuple[list[str], list[list[str]]]]:
    """Every pipe table: (header cells, data rows), cells stripped."""
    out: list[tuple[list[str], list[list[str]]]] = []
    lines = text.splitlines()
    i = 0
    while i < len(lines) - 1:
        if lines[i].startswith("|") and re.match(r"^\|\s*:?-+:?\s*\|", lines[i + 1]):
            head = [c.strip() for c in lines[i].strip().strip("|").split("|")]
            rows = []
            j = i + 2
            while j < len(lines) and lines[j].startswith("|"):
                rows.append([c.strip() for c in lines[j].strip().strip("|").split("|")])
                j += 1
            out.append((head, rows))
            i = j
        else:
            i += 1
    return out


def table(text: str, must: Sequence[str], where: str, nth: int = 0) -> list[dict[str, str]]:
    found = [(h, r) for h, r in md_tables(text) if all(m in h for m in must)]
    if len(found) <= nth:
        raise ExtractionError(f"{where}: no table #{nth} with columns {list(must)}")
    head, rows = found[nth]
    return [dict(zip(head, row)) for row in rows]


def row(rows: Sequence[Mapping[str, str]], col: str, value: str, where: str) -> Mapping[str, str]:
    hit = [r for r in rows if r.get(col, "").strip("`") == value or r.get(col, "") == value]
    if len(hit) != 1:
        raise ExtractionError(f"{where}: {len(hit)} rows with {col} == {value!r}")
    return hit[0]


def grab(pattern: str, text: str, where: str, flags: int = 0) -> re.Match[str]:
    m = re.search(pattern, text, flags)
    if m is None:
        raise ExtractionError(f"{where}: anchor not found: {pattern[:90]!r}")
    return m


def pm(cell: str, where: str) -> tuple[str, str]:
    m = re.fullmatch(r"(-?[\d.]+) ± ([\d.]+)", cell.strip())
    if m is None:
        raise ExtractionError(f"{where}: {cell!r} is not 'mean ± sd'")
    return m.group(1), m.group(2)


def section(text: str, start: str, end_rx: str = r"\n### |\n## ") -> str:
    i = text.find(start)
    if i < 0:
        raise ExtractionError(f"section {start!r} not found")
    m = re.search(end_rx, text[i + len(start):])
    return text[i:i + len(start) + (m.start() if m else len(text))]


# ============================================================================================== extraction
def extract(docs: Mapping[str, str] = DOCS) -> dict[str, Any]:
    t = {k: read(v) for k, v in present(docs).items()}
    M: dict[str, Any] = {}
    # ---------------------------------------------------------------- Phase 4
    p4 = table(t["p4"], ["condition", "A_final", "F", "S"], "p4")
    for c in ("frozen_seed", "global_prompt_evolver", "similarity_memory_bank", "sol_evolution_loop"):
        r = row(p4, "condition", c, "p4")
        M[f"p4.{c}"] = {k: r[k] for k in ("P", "F", "S", "A_final", "promotions", "live calls")}
    m = grab(r"\*\*(\d+) live calls of the (\d+) ceiling\*\*", t["p4"], "p4")
    M["p4.live_calls"], M["p4.call_ceiling"] = m.group(1), m.group(2)
    M["p4.leak_example"] = grab(r'"e\.g\. (1\.015 -> 101), 0\.335 -> 33"', t["p4"], "p4").group(1)
    M["p4.suite_tests"] = grab(r"`Ran (345) tests in", t["p4"], "p4").group(1)
    # ---------------------------------------------------------------- Phase 4B
    s4b = table(t["p4b"], ["condition", "A_heldout", "A_heldout (case-level)"], "p4b")
    for c in ("global_prompt_evolver", "similarity_memory_bank", "sol_evolution_loop_blind"):
        r = row(s4b, "condition", c, "p4b")
        M[f"p4b.{c}"] = {k: pm(r[k], f"p4b {c} {k}") for k in ("A_heldout", "F", "S")}
    gov = {r["quantity"]: r["value"] for r in table(t["p4b"], ["quantity", "value"], "p4b gov")}
    for k in ("routing_accuracy", "fragmentation", "misroutes", "promotions"):
        M[f"p4b.sol.{k}"] = pm(gov[k], f"p4b {k}")
    M["p4b.seeds_complete"] = grab(r"\| Seeds requested / complete \| \[0, 1, 2\] / (\[0, 1\]) \|", t["p4b"],
                                   "p4b").group(1)
    for s in (0, 1):
        sec = section(t["p4b"], f"### Seed {s} — complete")
        M[f"p4b.seed{s}.cartridges"] = str(len(re.findall(r"^\| `skill\.auto\.c\d\d` \|", sec, re.MULTILINE)))
        rows = table(sec, ["condition", "A_heldout", "F", "S"], f"p4b seed {s}")
        for c in ("global_prompt_evolver", "similarity_memory_bank", "sol_evolution_loop_blind"):
            r = row(rows, "condition", c, f"p4b seed {s}")
            M[f"p4b.seed{s}.{c}"] = {k: r[k] for k in ("A_heldout", "F", "S")}
        M[f"p4b.seed{s}.fragmentation"] = grab(r"misroutes \d+, fragmentation (\d+), methods", sec,
                                               f"p4b seed {s}").group(1)
    M["p4b.global_cli_failures"] = grab(r"(\d+) live call\(s\) of `global_prompt_evolver` failed in total",
                                        t["p4b"], "p4b").group(1)
    M["p4b.global_cli_failures_by_seed"] = grab(r"\(per seed \{0: (\d+), 1: (\d+), 2: (\d+)\}; not retried",
                                                t["p4b"], "p4b").groups()
    # ---------------------------------------------------------------- Phase 5
    sb = table(t["p5"], ["Condition", "A_heldout", "T_fwd", "F", "S"], "p5 scoreboard")
    for c in ("frozen_seed", "global_prompt_evolver", "similarity_memory_bank", "sol_phase5_chorus"):
        r = row(sb, "Condition", c, "p5")
        M[f"p5.{c}"] = {k: pm(r[k], f"p5 {c} {k}") for k in ("A_heldout", "P", "F", "S", "T_fwd")}
    g5 = {r["Measure"]: r["Value"] for r in table(t["p5"], ["Measure", "Value"], "p5 gov")}
    for k in ("consolidation_ratio", "routing_accuracy", "promotions", "HONEST_NULL", "voice_c_dissents",
              "inter_voice_agreement", "mana_peak_tier"):
        M[f"p5.sol.{k}"] = pm(g5[f"`{k}`"], f"p5 {k}")
    M["p5.total_calls"] = grab(r"Total Claude CLI calls \(all seeds\): \*\*(\d+)\*\*", t["p5"], "p5").group(1)
    m = grab(r"Evaluation worker draws: \*\*(\d+)\*\*, of which fresh live draws \(`cache_hit = False`\): "
             r"\*\*(\d+)\*\*", t["p5"], "p5")
    M["p5.eval_draws"], M["p5.fresh_draws"] = m.group(1), m.group(2)
    m = grab(r"SQL \(blocks 1-2\) candidates: (\d+) reviewed; Voice C approved (\d+) \(rejected (\d+): (\d+) citing "
             r"`leakage`, (\d+) with no usable verdict\); Voice B approved (\d+); promoted (\d+)", t["p5"], "p5")
    M["p5.sql"] = dict(zip(("reviewed", "c_approved", "c_rejected", "c_leakage", "c_no_verdict", "b_approved",
                            "promoted"), m.groups()))
    m = grab(r"created (\d+) and (\d+) cartridges for (\d+) families on its two complete seeds \(([\d.]+), ([\d.]+)\)",
             t["p5"], "p5")
    M["p5.quoted_p4b_fragmentation"] = m.groups()
    M["p5.ollama_digest"] = grab(r"\| `ollama_digest` \| `([0-9a-f]{64})` \|", t["p5"], "p5").group(1)
    for s in (0, 1, 2):
        sec = section(t["p5"], f"### Seed {s} (complete")
        rows = table(sec, ["Condition", "A_heldout", "F", "S"], f"p5 seed {s}")
        for c in ("frozen_seed", "global_prompt_evolver", "similarity_memory_bank", "sol_phase5_chorus"):
            r = row(rows, "Condition", c, f"p5 seed {s}")
            M[f"p5.seed{s}.{c}"] = {k: r[k] for k in ("A_heldout", "P", "F", "S", "T_fwd")}
        m = grab(r"Sol cartridges created: (\d+) for (\d+) true families \(ratio ([\d.]+)\); training routes (\d+), "
                 r"accuracy ([\d.]+), misroutes (\d+)", sec, f"p5 seed {s}")
        M[f"p5.seed{s}.sol"] = {"ratio": m.group(3), "accuracy": m.group(5)}
    # ---------------------------------------------------------------- Phase 5B
    ab = table(t["p5b"], ["Condition (run)", "A_heldout", "F", "S"], "p5b")
    r = row(ab, "Condition (run)", "`sol_phase5_mars_opus` (ablation)", "p5b")
    M["p5b.ablation"] = {k: pm(r[k], f"p5b {k}") for k in ("A_heldout", "P", "F", "S", "T_fwd")}
    for s in (0, 1, 2):
        sec = section(t["p5b"], f"### Seed {s} (complete")
        m = grab(r"- A_heldout ([\d.-]+), A_diagnostic [\d.-]+, overfit_gap [\d.-]+, T_fwd ([\d.-]+), P ([\d.-]+), "
                 r"I [\d.-]+, F ([\d.-]+), S ([\d.-]+)\.", sec, f"p5b seed {s}")
        M[f"p5b.seed{s}"] = dict(zip(("A_heldout", "T_fwd", "P", "F", "S"), m.groups()))
    fx = table(t["p5b"], ["Category", "Test", "Count"], "p5b forensics")
    M["p5b.forensics"] = {r["Category"].strip("`"): r["Count"] for r in fx}
    M["p5b.forensics_total"] = grab(r"(\d+) SQL candidates were rejected by Voice C", t["p5b"], "p5b").group(1)
    M["p5b.unpaired_seeds"] = grab(r"the effect estimate \((\d+) unpaired seeds per arm\) is exploratory",
                                   t["p5b"], "p5b").group(1)
    # ---------------------------------------------------------------- Phase 6
    pa = table(t["p6"], ["Mode", "Mounts within Ma", "Accuracy under Ma guard"], "p6 part A")
    for key, label in (("flat", "Flat (all 60 signatures mounted)"),
                       ("hier", "Hierarchical (meta index + selected branch)")):
        r = row(pa, "Mode", label, "p6")
        M[f"p6.{key}"] = {"tokens": r["Mounted prompt tokens mean (min, max)"].split()[0],
                          "headroom": r["Free headroom mean (min, max)"].split()[0],
                          "within_ma": r["Mounts within Ma"], "acc_ma": r["Accuracy under Ma guard"],
                          "acc_ignored": r["Accuracy if budget ignored"]}
    m = grab(r"(\d+) Skill Cartridges in (\d+) Meta-Cartridges; routing window (\d+) tokens with (\d+) reserved "
             r"output tokens", t["p6"], "p6")
    M["p6.skills"], M["p6.metas"], M["p6.window"], M["p6.reserved"] = m.groups()
    pb = table(t["p6"], ["A_heldout", "A_diagnostic", "Mars leakage refusals"], "p6 part B")[0]
    M["p6.partb"] = {k: pb[k] for k in ("A_heldout", "T_fwd", "F", "S", "promotions", "HONEST_NULL",
                                         "Voice B dissents")}
    vc = table(t["p6"], ["Reviews", "clear", "friction_warning", "SQL reviews approved"], "p6 voice C")[0]
    M["p6.voice_c"] = {"reviews": vc["Reviews"], "clear": vc["clear"], "friction": vc["friction_warning"],
                       "unavailable": vc["unavailable"], "sql_approved": vc["SQL reviews approved"],
                       "prompts": vc["prompts audited"], "leaked": vc["prompts with a leaked diagnostic literal"]}
    m = grab(r"Mana peak tier (\d+), final tier (\d+)", t["p6"], "p6")
    M["p6.mana_peak"], M["p6.mana_final"] = m.groups()
    M["p6.sql_by_domain"] = grab(r'"sql": \{"approved": (\d+), "clear": (\d+), "friction_warning": (\d+), '
                                 r'"unavailable": (\d+), "unexecuted": (\d+)\}', t["p6"], "p6").groups()
    M["p6.sql_reviews"] = str(sum(int(x) for x in M["p6.sql_by_domain"][1:]))
    M["p6.sql_rules_learned"] = grab(r"SQL rules learned \(in cartridges created by SQL tasks\): (\d+)", t["p6"],
                                     "p6").group(1)
    M["p6.suite_tests"] = grab(r"full suite `(\d+) tests OK", t["p6"], "p6").group(1)
    # ---------------------------------------------------------------- Phase 7
    kv = {r["key"].strip("`"): r["value"] for r in table(t["p7"], ["key", "value"], "p7")}
    need = ("live_calls_total", "live_calls_ceiling", "c1_attempts", "c1_first_attempt_checks", "c1_final_passed",
            "c1_probe_transcript_used", "c2_attempts", "final_mana_state", "init_without_confirm_exit",
            "c1_cold_archived_transcripts", "c1_promoted_rules", "c1_proposal_status", "gate_boot_with_pending_exit",
            "gate_approve_without_confirm_exit", "gate_card_unchanged", "c2_mounted_rules",
            "c2_all_cycle1_rules_mounted", "c2_meta_checksum_match", "c2_prompt_tokens", "c2_window_tokens",
            "c2_max_output_tokens", "c2_free_headroom_ratio", "c2_shared_48char_windows",
            "c2_transcript_lines_in_packet", "c2_longest_common_substring_chars", "c1_transcript_bytes",
            "c2_first_attempt_checks", "qwen_prompt_tokens", "qwen_window_tokens", "qwen_max_output_tokens",
            "qwen_free_headroom_ratio", "qwen_check", "final_mana_tier", "final_status_healthy",
            "c1_voice_b_approve", "c1_voice_c_status", "c1_meta_action", "c2_route_method")
    miss = [k for k in need if k not in kv]
    if miss:
        raise ExtractionError(f"p7: missing headline keys {miss}")
    M["p7"] = {k: kv[k] for k in need}
    M["p7.status_complete"] = grab(r"\| status \| (complete) \|", t["p7"], "p7").group(1)
    M["p7.commit"] = grab(r"\| `commit_sha` \| `([0-9a-f]{40})` \|", t["p7"], "p7").group(1)
    M["p7.mode"] = grab(r"\| `mode` \| `(live|mock)` \|", t["p7"], "p7").group(1)
    if "p8" in t:
        M.update(extract_p8(t["p8"]))
    return M


def _exact_table(text: str, head: Sequence[str], where: str) -> list[dict[str, str]]:
    found = [(h, r) for h, r in md_tables(text) if h == list(head)]
    if len(found) != 1:
        raise ExtractionError(f"{where}: {len(found)} tables with exactly the columns {list(head)}")
    return [dict(zip(found[0][0], row)) for row in found[0][1]]


def extract_p8(text: str) -> dict[str, Any]:
    """Phase 8: provenance, audits, the per-seed raw table, the scoreboard, the paired table and telemetry."""
    M: dict[str, Any] = {}
    cols = [k for k, _ in P8_METRICS]
    M["p8.commit"] = grab(r"\| `commit_sha` \| `([0-9a-f]{40})` \|", text, "p8").group(1)
    M["p8.commit_short"] = M["p8.commit"][:7]
    M["p8.git_dirty"] = grab(r"\| `git_dirty` \| `(True|False)` \|", text, "p8").group(1)
    M["p8.mode"] = grab(r"\| `mode` \| `(live|mock)` \|", text, "p8").group(1)
    M["p8.ollama_digest"] = grab(r"\| `ollama_digest` \| `([^`]*)` \|", text, "p8").group(1)
    audits = _exact_table(text, ["Audit", "Result", "Detail"], "p8 audits")
    M["p8.audits"] = {r["Audit"]: r["Result"] for r in audits}
    raw: dict[str, dict[str, dict[str, str]]] = {}
    for r in _exact_table(text, ["Seed", "Condition", *cols], "p8 raw"):
        raw.setdefault(r["Seed"], {})[r["Condition"].strip("`")] = {k: r[k] for k in cols}
    if not raw or any(set(v) != set(P8_CONDITIONS) for v in raw.values()):
        raise ExtractionError("p8 raw: every seed needs one row per condition")
    M["p8.raw"] = raw
    M["p8.n_seeds"] = str(len(raw))
    sb = _exact_table(text, ["Condition", *cols], "p8 scoreboard")
    M["p8.scoreboard"] = {}
    for c in P8_CONDITIONS:
        r = row(sb, "Condition", c, "p8 scoreboard")
        M["p8.scoreboard"][c] = {k: (("n/a", "n/a") if r[k] == "n/a" else pm(r[k], f"p8 {c} {k}")) for k in cols}
    pt = _exact_table(text, ["Metric", "Baseline", "better", "n", "mean delta", "W-T-L", "p one-sided", "p two-sided"],
                      "p8 paired")
    M["p8.paired"] = {}
    for r in pt:
        key = f"{r['Metric']}|{r['Baseline'].strip('`')}"
        p1 = re.fullmatch(r"([\d.]+) \((\d+)/(\d+)\)", r["p one-sided"])
        p2 = re.fullmatch(r"([\d.]+) \((\d+)/(\d+)\)", r["p two-sided"])
        wtl = re.fullmatch(r"(\d+)-(\d+)-(\d+)", r["W-T-L"])
        if p1 is None or p2 is None or wtl is None:
            raise ExtractionError(f"p8 paired {key}: malformed p or W-T-L cell")
        M["p8.paired"].setdefault(r["Metric"], {})[r["Baseline"].strip("`")] = {
                               "better": r["better"], "n": r["n"], "mean_delta": r["mean delta"],
                               "wtl": r["W-T-L"], "p1": r["p one-sided"], "p2": r["p two-sided"],
                               "k1": p1.group(2), "k2": p2.group(2), "total": p1.group(3), "total2": p2.group(3)}
    need = {f"{m}|{b}" for m, _ in P8_METRICS for b in P8_BASELINES}
    got = {f"{m}|{b}" for m, by in M["p8.paired"].items() for b in by}
    if got != need or len(pt) != len(need):
        raise ExtractionError(f"p8 paired: contrasts {sorted(need ^ got)} missing, unexpected or repeated")
    kv = {r["key"].strip("`"): r["value"] for r in _exact_table(text, ["key", "value"], "p8 telemetry")}
    for k in ("claude_calls_total", "input_tokens_total", "output_tokens_total", "ollama_calls_total",
              "eval_worker_calls_total", "fresh_eval_draws_total", "resume_replays_total", "tool_use_failures_total",
              "voice_c_reviews_total", "voice_c_clear_total", "voice_c_friction_warning_total",
              "voice_c_unavailable_total", "sol_consolidation_ratio", "sol_routing_accuracy", "sol_mana_peak_tier_max",
              "sol_friction_brake_events_total"):
        if k not in kv:
            raise ExtractionError(f"p8 telemetry: missing {k}")
    M["p8.tel"] = kv
    vcl = grab(r"(\d+) advisory prompts audited for (\d+) reviews; prompts with a leaked diagnostic literal (\d+); "
               r"prompts with a failing_cases key (\d+)", text, "p8 voice C audit")
    M["p8.vc_audit"] = dict(zip(("audited", "reviews", "leaked", "failing_key"), vcl.groups()))
    buckets = [t for t in md_tables(text) if t[0][:2] == ["Bucket", "live_calls"]]
    if len(buckets) != 1:
        raise ExtractionError("p8: no unique per-bucket calls table")
    M["p8.bucket"] = {r[0].strip("`"): r[1] for r in buckets[0][1]}
    blocks = [t for t in md_tables(text) if t[0][:3] == ["Condition", "block 1 per seed", "block 1 mean"]]
    if len(blocks) != 1:
        raise ExtractionError("p8: no unique per-block final pass-rate table")
    head, rows = blocks[0]
    M["p8.block_mean"] = {r[0].strip("`"): {h.split()[1]: v for h, v in zip(head, r) if h.endswith(" mean")}
                          for r in rows}
    M["p8.block_seeds"] = {r[0].strip("`"): {h.split()[1]: v for h, v in zip(head, r) if h.endswith(" per seed")}
                           for r in rows}
    ch = _exact_table(text, ["Seed", "held-out verification draws", "passed", "Tier-1 multi-candidate steps",
                             "training misroutes (task: true family -> cartridge owner)"], "p8 held-out channel")
    M["p8.heldout_channel"] = {"draws": str(sum(int(r["held-out verification draws"]) for r in ch)),
                               "passed": str(sum(int(r["passed"]) for r in ch)),
                               "multi": str(sum(int(r["Tier-1 multi-candidate steps"]) for r in ch))}
    learners = [c for c in P8_CONDITIONS if c != "frozen_seed"]
    api = [M["p8.block_seeds"][c].get("3") for c in learners]
    M["p8.api_block_seeds"] = api[0] if api[0] and all(v == api[0] for v in api) else "NOT IDENTICAL ACROSS LEARNERS"
    base = max(P8_BASELINES, key=lambda b: float(M["p8.scoreboard"][b]["A_heldout"][0]))
    M["p8.best_baseline_A"] = M["p8.scoreboard"][base]["A_heldout"]
    return M


def sign_flip_counts(deltas: Sequence[float], better: str, tol: float = 1e-5) -> tuple[int, int, int]:
    """(one-sided count in Sol's favour, two-sided count, 2^n) over every sign assignment (independent of the
    benchmark's implementation; ``tol`` absorbs the 6-decimal rounding of the per-seed table)."""
    n = len(deltas)
    obs = sum(deltas)
    one = two = 0
    for mask in range(1 << n):
        s = sum(-d if (mask >> i) & 1 else d for i, d in enumerate(deltas))
        one += (s >= obs - tol) if better == "higher" else (s <= obs + tol)
        two += abs(s) >= abs(obs) - tol
    return one, two, 1 << n


# ============================================================================================== Check 1 / Check 2
def _mean_sd(vals: Sequence[float]) -> tuple[float, float]:
    return statistics.fmean(vals), statistics.stdev(vals)


def checks(M: Mapping[str, Any]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []

    def add(name: str, recomputed: float, reported: float, tol: float) -> None:
        ok = math.isfinite(recomputed) and abs(recomputed - reported) <= tol
        out.append({"check": name, "recomputed": round(recomputed, 6), "reported": reported, "tolerance": tol,
                    "ok": ok})

    def half_unit(x: str) -> float:              # half a unit in the reported value's last decimal place
        return 0.5 * 10 ** -(len(x.split(".", 1)[1]) if "." in x else 0)

    def mean_sd(name: str, seeds: Sequence[str], reported: tuple[str, str]) -> None:
        # per-seed inputs are themselves rounded to 3 dp: allow that (0.0006) plus the reported rounding
        vals = [float(v) for v in seeds]
        m, s = _mean_sd(vals)
        add(f"{name} mean", m, float(reported[0]), round(0.0006 + half_unit(reported[0]), 6))
        add(f"{name} sample SD", s, float(reported[1]), round(0.0015 + half_unit(reported[1]), 6))

    # Phase 6: headroom = 1 - (prompt + reserved) / window (the mean is linear, so it carries over exactly)
    w, r = int(M["p6.window"]), int(M["p6.reserved"])
    for k in ("flat", "hier"):
        add(f"p6 {k} headroom from tokens", 1 - (float(M[f"p6.{k}"]["tokens"]) + r) / w,
            float(M[f"p6.{k}"]["headroom"]), 0.0006)
    vc = M["p6.voice_c"]
    add("p6 Voice C clear + friction + unavailable == reviews",
        int(vc["clear"]) + int(vc["friction"]) + int(vc["unavailable"]), int(vc["reviews"]), 0)
    add("p6 SQL-by-domain approved == table", int(M["p6.sql_by_domain"][0]), int(vc["sql_approved"]), 0)
    add("p6 SQL approved <= SQL reviews", 1.0 if int(vc["sql_approved"]) <= int(M["p6.sql_reviews"]) else 0.0, 1.0, 0)
    # Phase 4B: 2 complete seeds -> mean +- sample SD
    for c in ("global_prompt_evolver", "similarity_memory_bank", "sol_evolution_loop_blind"):
        for k in ("A_heldout", "F", "S"):
            mean_sd(f"p4b {c} {k}", [M[f"p4b.seed{s}.{c}"][k] for s in (0, 1)], M[f"p4b.{c}"][k])
    mean_sd("p4b fragmentation", [M[f"p4b.seed{s}.fragmentation"] for s in (0, 1)], M["p4b.sol.fragmentation"])
    # Phase 5: per-seed -> mean +- SD
    mean_sd("p5 consolidation_ratio", [M[f"p5.seed{s}.sol"]["ratio"] for s in range(3)],
            M["p5.sol.consolidation_ratio"])
    mean_sd("p5 routing_accuracy", [M[f"p5.seed{s}.sol"]["accuracy"] for s in range(3)], M["p5.sol.routing_accuracy"])
    for c in ("frozen_seed", "global_prompt_evolver", "similarity_memory_bank", "sol_phase5_chorus"):
        for k in ("A_heldout", "P", "F", "S", "T_fwd"):
            mean_sd(f"p5 {c} {k}", [M[f"p5.seed{s}.{c}"][k] for s in range(3)], M[f"p5.{c}"][k])
    sql = M["p5.sql"]
    add("p5 SQL Voice C rejected == leakage + no verdict", int(sql["c_leakage"]) + int(sql["c_no_verdict"]),
        int(sql["c_rejected"]), 0)
    add("p5 SQL Voice C approved + rejected == reviewed", int(sql["c_approved"]) + int(sql["c_rejected"]),
        int(sql["reviewed"]), 0)
    # Phase 5B
    for k in ("A_heldout", "P", "F", "S", "T_fwd"):
        mean_sd(f"p5b ablation {k}", [M[f"p5b.seed{s}"][k] for s in range(3)], M["p5b.ablation"][k])
    add("p5b forensic categories sum == rejected", sum(int(v) for v in M["p5b.forensics"].values()),
        int(M["p5b.forensics_total"]), 0)
    add("p5b forensic total == p5 SQL Voice C rejected", int(M["p5b.forensics_total"]), int(sql["c_rejected"]), 0)
    # Phase 4B fragmentation quoted in Phase 5 vs the Phase 4B per-seed cartridge tables
    q = M["p5.quoted_p4b_fragmentation"]
    for i, s in enumerate((0, 1)):
        add(f"p4b seed {s} cartridges (table rows) == quoted in p5", int(M[f"p4b.seed{s}.cartridges"]), int(q[i]), 0)
        add(f"p4b seed {s} cartridges per family == quoted ratio", int(q[i]) / int(q[2]), float(q[3 + i]), 0.0001)
    by_seed = [int(v) for v in M["p4b.global_cli_failures_by_seed"]]
    add("p4b global CLI failures per seed sum == total", sum(by_seed), int(M["p4b.global_cli_failures"]), 0)
    # Phase 7: headroom from tokens; check fractions
    p7 = M["p7"]
    for k in ("c2", "qwen"):
        add(f"p7 {k} headroom from tokens", 1 - (int(p7[f"{k}_prompt_tokens"]) + int(p7[f"{k}_max_output_tokens"]))
            / int(p7[f"{k}_window_tokens"]), float(p7[f"{k}_free_headroom_ratio"]), 0.00006)
        add(f"p7 {k} headroom >= 0.30", 1.0 if float(p7[f"{k}_free_headroom_ratio"]) >= 0.30 else 0.0, 1.0, 0)
    add("p7 live calls <= ceiling", 1.0 if int(p7["live_calls_total"]) <= int(p7["live_calls_ceiling"]) else 0.0,
        1.0, 0)
    if "p8.raw" in M:
        out += checks_p8(M)
    return out


def checks_p8(M: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Recompute every Phase 8 statistic from the per-seed raw table (the brief's Check 1 / Check 2 / Check 11)."""
    out: list[dict[str, Any]] = []

    def add(name: str, recomputed: float, reported: float, tol: float) -> None:
        ok = math.isfinite(recomputed) and abs(recomputed - reported) <= tol
        out.append({"check": name, "recomputed": round(recomputed, 6), "reported": reported, "tolerance": tol,
                    "ok": ok})

    def half_unit(x: str) -> float:
        return 0.5 * 10 ** -(len(x.split(".", 1)[1]) if "." in x else 0)

    raw = M["p8.raw"]

    def vals(c: str, k: str) -> dict[str, float]:
        return {s: float(v[c][k]) for s, v in raw.items() if v[c][k] != "n/a"}

    for c in P8_CONDITIONS:
        for k, _ in P8_METRICS:
            xs = list(vals(c, k).values())
            rep_m, rep_s = M["p8.scoreboard"][c][k]
            if len(xs) >= 2 and rep_m != "n/a" and rep_s != "n/a":
                m, sd = _mean_sd(xs)
                add(f"p8 {c} {k} mean", m, float(rep_m), round(1e-6 + half_unit(rep_m), 7))
                add(f"p8 {c} {k} sample SD", sd, float(rep_s), round(1e-5 + half_unit(rep_s), 7))
            else:
                add(f"p8 {c} {k} has fewer than 2 values exactly when reported n/a",
                    1.0 if (len(xs) < 2) == (rep_s == "n/a") else 0.0, 1.0, 0)
    for k, better in P8_METRICS:
        for b in P8_BASELINES:
            p = M["p8.paired"][k][b]
            sol, base = vals(P8_SOL, k), vals(b, k)
            seeds = sorted(set(sol) & set(base), key=int)
            d = [sol[s] - base[s] for s in seeds]
            name = f"p8 {k} vs {b}"
            add(f"{name} n", len(d), int(p["n"]), 0)
            add(f"{name} direction", 1.0 if p["better"] == better else 0.0, 1.0, 0)
            if d:
                add(f"{name} mean delta", sum(d) / len(d), float(p["mean_delta"]),
                    round(1e-5 + half_unit(p["mean_delta"]), 7))
            sg = 1.0 if better == "higher" else -1.0
            w = sum(1 for x in d if sg * x > 1e-5)
            lo = sum(1 for x in d if sg * x < -1e-5)
            wr, tr, lr = (int(x) for x in p["wtl"].split("-"))
            add(f"{name} wins", w, wr, 0)
            add(f"{name} ties", len(d) - w - lo, tr, 0)
            add(f"{name} losses", lo, lr, 0)
            k1, k2, total = sign_flip_counts(d, better)
            add(f"{name} 2^n assignments", total, int(p["total"]), 0)
            add(f"{name} 2^n assignments (two-sided)", total, int(p["total2"]), 0)
            add(f"{name} sign-flip one-sided count", k1, int(p["k1"]), 0)
            add(f"{name} sign-flip two-sided count", k2, int(p["k2"]), 0)
            add(f"{name} p one-sided = k / 2^n", k1 / total, float(p["p1"].split()[0]), 0.000005)
            add(f"{name} p two-sided = k / 2^n", k2 / total, float(p["p2"].split()[0]), 0.000005)
    tel = M["p8.tel"]
    add("p8 every evaluation draw fresh (fresh == eval)", int(tel["fresh_eval_draws_total"]),
        int(tel["eval_worker_calls_total"]), 0)
    add("p8 zero resume replays", int(tel["resume_replays_total"]), 0, 0)
    add("p8 Voice C clear + friction + unavailable == reviews", int(tel["voice_c_clear_total"])
        + int(tel["voice_c_friction_warning_total"]) + int(tel["voice_c_unavailable_total"]),
        int(tel["voice_c_reviews_total"]), 0)
    add("p8 Voice C audit reviews == telemetry reviews", int(M["p8.vc_audit"]["reviews"]),
        int(tel["voice_c_reviews_total"]), 0)
    for name, result in M["p8.audits"].items():
        add(f"p8 audit passed: {name}", 1.0 if result == "PASS" else 0.0, 1.0, 0)
    return out


# ============================================================================================== tables
def _rows(M: Mapping[str, Any]) -> dict[str, tuple[list[str], list[list[str]], str]]:
    def f(x: tuple[str, str]) -> str:
        return f"{x[0]} ± {x[1]}"

    t1 = (["Condition", "P", "F", "S", "A_final", "live calls"],
          [[c, *[M[f"p4.{c}"][k] for k in ("P", "F", "S", "A_final", "live calls")]]
           for c in ("frozen_seed", "global_prompt_evolver", "similarity_memory_bank", "sol_evolution_loop")],
          "Phase 4 (one live seed, in-sample, 12 tasks; Sol alone also mounted scars of refused rules, and live calls "
          "are confounded by a shared prompt cache, so they are not a cost comparison; docs/sol/phase4-evidence.md §3).")
    t2 = (["Condition", "A_heldout", "F", "S"],
          [[c, *[f(M[f"p4b.{c}"][k]) for k in ("A_heldout", "F", "S")]]
           for c in ("global_prompt_evolver", "similarity_memory_bank", "sol_evolution_loop_blind")],
          f"Phase 4B held-out (mean ± sample SD over complete seeds {M['p4b.seeds_complete']}; "
          "docs/sol/phase4b-evidence.md §3).")
    t3 = (["Condition", "A_heldout", "P", "F", "S"],
          [[c, *[f(M[f"p5.{c}"][k]) for k in ("A_heldout", "P", "F", "S")]]
           for c in ("frozen_seed", "global_prompt_evolver", "similarity_memory_bank", "sol_phase5_chorus")]
          + [["sol_phase5_mars_opus (5B, separate run)", *[f(M["p5b.ablation"][k]) for k in
                                                           ("A_heldout", "P", "F", "S")]]],
          "Phase 5 external SQL/API stream, 3 seeds, and the Phase 5B cross-run exploratory ablation "
          "(docs/sol/phase5-evidence.md; docs/sol/phase5b-ablation-evidence.md).")
    t4 = (["Mode", "Mounted tokens (mean)", "Free headroom (mean)", "Mounts within Ma", "Accuracy under Ma guard"],
          [[lab, M[f"p6.{k}"]["tokens"], M[f"p6.{k}"]["headroom"], M[f"p6.{k}"]["within_ma"], M[f"p6.{k}"]["acc_ma"]]
           for k, lab in (("flat", "Flat (60 signatures)"), ("hier", "Hierarchical (meta index + branch)"))],
          f"Phase 6 deterministic scaling, {M['p6.skills']} skills in {M['p6.metas']} Meta-Cartridges, "
          f"{M['p6.window']}-token routing window (docs/sol/phase6-evidence.md Part A).")
    p7 = M["p7"]
    t5 = (["Property", "Value"],
          [["cycle-1 first attempt (checks)", p7["c1_first_attempt_checks"]],
           ["cycle-1 transcripts cold-archived", p7["c1_cold_archived_transcripts"]],
           ["cycle-1 rules promoted", p7["c1_promoted_rules"]],
           ["orientation proposal after debrief", p7["c1_proposal_status"]],
           ["boot with pending proposal (exit code)", p7["gate_boot_with_pending_exit"]],
           ["approve without --human-confirm (exit code)", p7["gate_approve_without_confirm_exit"]],
           ["cycle-2 mounted rules / all cycle-1 rules mounted",
            f"{p7['c2_mounted_rules']} / {p7['c2_all_cycle1_rules_mounted']}"],
           ["cycle-2 Meta-Cartridge checksum match", p7["c2_meta_checksum_match"]],
           ["cycle-2 free headroom (window)", f"{p7['c2_free_headroom_ratio']} ({p7['c2_window_tokens']})"],
           ["cycle-2 shared 48-char transcript windows", p7["c2_shared_48char_windows"]],
           ["cycle-2 first attempt (checks)", p7["c2_first_attempt_checks"]],
           ["qwen target free headroom (window)", f"{p7['qwen_free_headroom_ratio']} ({p7['qwen_window_tokens']})"],
           ["live calls / ceiling", f"{p7['live_calls_total']} / {p7['live_calls_ceiling']}"]],
          "Phase 7 live 2-cycle Living Workshop run (docs/sol/phase7-workshop-evidence.md).")
    tables = {"phase4": t1, "phase4b": t2, "phase5": t3, "phase6": t4, "phase7": t5}
    if "p8.raw" in M:
        sb = M["p8.scoreboard"]
        tables["phase8"] = (
            ["Metric", "Baseline", "Sol mean ± SD", "Baseline mean ± SD", "mean delta", "W-T-L", "p one-sided",
             "p two-sided"],
            [[k, b, f(sb[P8_SOL][k]), f(sb[b][k]), M["p8.paired"][k][b]["mean_delta"],
              M["p8.paired"][k][b]["wtl"], M["p8.paired"][k][b]["p1"], M["p8.paired"][k][b]["p2"]]
             for k, _ in P8_METRICS for b in P8_BASELINES],
            f"Paired {M['p8.n_seeds']}-seed confirmatory comparison of {P8_SOL} with each baseline (same "
            "commit, same stream per seed; delta = Sol - baseline; W-T-L in Sol's favour, F and overfit_gap lower is "
            "better; exact sign-flip permutation p over all 2^n sign assignments, uncorrected; "
            "docs/sol/phase8-paired-evidence.md).")
    return tables


def _md_cell(s: str) -> str:
    return str(s).replace("|", "\\|")


def render_md(M: Mapping[str, Any]) -> str:
    out = []
    for name, (head, rows, caption) in _rows(M).items():
        out += [f"**Table ({name}).** {caption}", "", "| " + " | ".join(head) + " |",
                "| :--- | " + " | ".join("---:" for _ in head[1:]) + " |"]
        out += ["| " + " | ".join(_md_cell(c) for c in r) + " |" for r in rows] + [""]
    return "\n".join(out).rstrip("\n") + "\n"


def tex_escape(s: str) -> str:
    s = str(s)
    for a, b in (("\\", r"\textbackslash{}"), ("_", r"\_"), ("%", r"\%"), ("&", r"\&"), ("#", r"\#"),
                 ("±", r"$\pm$"), ("§", r"\S{}"), ("--", "-{}-"), ("^", r"\textasciicircum{}")):
        s = s.replace(a, b)
    return s


def render_tex(M: Mapping[str, Any]) -> str:
    out = ["% Generated by docs/paper/reproduce_tables.py from the committed evidence documents. Do not edit."]
    for name, (head, rows, caption) in _rows(M).items():
        size = [r"\small"] if len(head) < 8 else [r"\footnotesize", r"\setlength{\tabcolsep}{3pt}"]  # Table 6 is wide
        out += [r"\begin{table}[ht]", r"\centering", *size, r"\begin{adjustbox}{max width=\textwidth}",
                r"\begin{tabular}{l" + "r" * (len(head) - 1) + "}",
                r"\hline", " & ".join(tex_escape(h) for h in head) + r" \\", r"\hline"]
        out += [" & ".join(tex_escape(c) for c in r) + r" \\" for r in rows]
        out += [r"\hline", r"\end{tabular}", r"\end{adjustbox}", rf"\caption{{{tex_escape(caption)}}}",
                rf"\label{{tab:{name}}}",
                r"\end{table}", ""]
    return "\n".join(out).rstrip("\n") + "\n"


def render_json(M: Mapping[str, Any], C: Sequence[Mapping[str, Any]]) -> str:
    return json.dumps({"generator": "docs/paper/reproduce_tables.py", "sources": dict(present(DOCS)), "metrics": M,
                       "checks": list(C), "claims": [c for c, _ in rendered_claims(M)]},
                      indent=1, sort_keys=True, ensure_ascii=False) + "\n"


# ============================================================================================== claims
def _v(M: Mapping[str, Any], path: str) -> str:
    cur: Any = M
    for part in path.split("|"):
        cur = cur[int(part)] if isinstance(cur, (list, tuple)) else cur[part]
    return str(cur)


# Every phrase below must appear (whitespace-insensitive) in BOTH the Markdown and the LaTeX paper.
CLAIMS: Final[Sequence[tuple[str, str]]] = (
    ("p4 leak", 'quoted "{p4.leak_example}"'),
    ("p4 sol A_final", "Sol tied the similarity bank on A_final ({p4.sol_evolution_loop|A_final} each)"),
    ("p4 bank forgetting", "similarity bank forgot (F = {p4.similarity_memory_bank|F}, S = {p4.similarity_memory_bank|S})"),
    ("p4 calls", "{p4.live_calls} live calls of a {p4.call_ceiling}-call ceiling"),
    ("p4b frag", "{p5.quoted_p4b_fragmentation|0} and {p5.quoted_p4b_fragmentation|1} cartridges for "
                 "{p5.quoted_p4b_fragmentation|2} families ({p5.quoted_p4b_fragmentation|3} and "
                 "{p5.quoted_p4b_fragmentation|4} cartridges per family)"),
    ("p4b fragmentation", "fragmentation {p4b.sol.fragmentation|0} ± {p4b.sol.fragmentation|1}"),
    ("p4b sol heldout", "A_heldout = {p4b.sol_evolution_loop_blind|A_heldout|0} ± "
                        "{p4b.sol_evolution_loop_blind|A_heldout|1}"),
    ("p4b tool_use", "{p4b.global_cli_failures} structured-output calls of the global evolver failed"),
    ("p5 draws", "{p5.eval_draws} evaluation draws, all {p5.fresh_draws} fresh"),
    ("p5 global", "global_prompt_evolver: F = {p5.global_prompt_evolver|F|0} ± {p5.global_prompt_evolver|F|1}, "
                  "S = {p5.global_prompt_evolver|S|0} ± {p5.global_prompt_evolver|S|1}"),
    ("p5 bank", "similarity_memory_bank: F = {p5.similarity_memory_bank|F|0} ± {p5.similarity_memory_bank|F|1}, "
                "S = {p5.similarity_memory_bank|S|0} ± {p5.similarity_memory_bank|S|1}"),
    ("p5 consolidation", "consolidation ratio {p5.sol.consolidation_ratio|0} ± {p5.sol.consolidation_ratio|1}"),
    ("p5 routing", "routing accuracy {p5.sol.routing_accuracy|0} ± {p5.sol.routing_accuracy|1}"),
    ("p5 sol heldout", "sol_phase5_chorus reached A_heldout = {p5.sol_phase5_chorus|A_heldout|0} ± "
                       "{p5.sol_phase5_chorus|A_heldout|1}"),
    ("p5 veto", "Voice C approved {p5.sql|c_approved} of {p5.sql|reviewed} SQL candidates"),
    ("p5 voice B", "Voice B approved {p5.sql|b_approved} of the same {p5.sql|reviewed}"),
    ("p5b cites", "{p5b.forensics|cites_diagnostic_values_absent_from_rule} of {p5b.forensics_total} cite "
                  "diagnostic values the rule does not contain"),
    ("p5b self", "{p5b.forensics|quotes_rule_own_text} of {p5b.forensics_total} quote the candidate rule's own text"),
    ("p5b ablation", "A_heldout = {p5b.ablation|A_heldout|0} ± {p5b.ablation|A_heldout|1}, F = "
                     "{p5b.ablation|F|0} ± {p5b.ablation|F|1}, S = {p5b.ablation|S|0} ± {p5b.ablation|S|1}"),
    ("p5b seeds", "{p5b.unpaired_seeds} unpaired seeds per arm"),
    ("p6 flat", "flat mount of {p6.flat|tokens} tokens (free headroom {p6.flat|headroom})"),
    ("p6 hier", "hierarchical mount of {p6.hier|tokens} tokens (free headroom {p6.hier|headroom})"),
    ("p6 within", "{p6.flat|within_ma} flat mounts and {p6.hier|within_ma} hierarchical mounts fit the Ma guard"),
    ("p6 partb", "A_heldout = {p6.partb|A_heldout} on one seed"),
    ("p6 voice c", "{p6.voice_c|leaked} of {p6.voice_c|prompts} audited Voice C prompts carried a diagnostic literal"),
    ("p6 sql", "Voice C approved {p6.voice_c|sql_approved} of {p6.sql_reviews} SQL reviews"),
    ("p6 friction", "Voice C raised friction on {p6.voice_c|friction} of {p6.voice_c|reviews} reviews"),
    ("p6 promotions", "{p6.partb|promotions} promotions with {p6.partb|Voice B dissents} Voice B dissents"),
    ("p5b spec", "{p5b.forensics|quotes_task_spec_vocabulary} quote only task-statement vocabulary"),
    ("p5b correction", "{p5b.forensics|treats_correction_as_leakage} treat the correction itself as leakage"),
    ("p5b none", "{p5b.forensics|no_usable_verdict} returned no usable verdict"),
    ("p6 mana", "Mana peaked at Tier {p6.mana_peak} and ended at Tier {p6.mana_final}"),
    ("p7 c1 first", "first cycle-1 attempt passed {p7|c1_first_attempt_checks} checks"),
    ("p7 c1 attempts", "the cycle ended after {p7|c1_attempts} attempt(s)"),
    ("p7 c1 probe", "probe transcript used: {p7|c1_probe_transcript_used}"),
    ("p7 c1 promoted", "promoted {p7|c1_promoted_rules} distilled rule(s)"),
    ("p7 approve gate", "approving it without --human-confirm was refused with exit code "
                        "{p7|gate_approve_without_confirm_exit}"),
    ("p7 card", "the live Orientation Card was unchanged ({p7|gate_card_unchanged})"),
    ("p7 c2 lines", "{p7|c2_transcript_lines_in_packet} transcript lines of 16 or more characters"),
    ("p7 c2 bytes", "the {p7|c1_transcript_bytes} bytes of cycle-1 raw transcript"),
    ("p7 c2 first", "The first cycle-2 attempt passed {p7|c2_first_attempt_checks} checks"),
    ("p7 qwen check", "passed only {p7|qwen_check} checks"),
    ("p7 mana", "Earned Mana ended at Tier {p7|final_mana_tier}"),
    ("p7 cold", "{p7|c1_cold_archived_transcripts} raw failure transcript(s) cold-archived"),
    ("p7 gate", "Booting with that pending proposal was refused with exit code {p7|gate_boot_with_pending_exit}"),
    ("p7 c2 rules", "cycle-2 boot mounted {p7|c2_mounted_rules} verified rule(s)"),
    ("p7 c2 headroom", "free headroom {p7|c2_free_headroom_ratio} of a {p7|c2_window_tokens}-token window"),
    ("p7 c2 leak", "{p7|c2_shared_48char_windows} shared 48-character windows"),
    ("p7 c2 lcs", "longest common substring of {p7|c2_longest_common_substring_chars} characters"),
    ("p7 qwen", "free headroom {p7|qwen_free_headroom_ratio} of a {p7|qwen_window_tokens}-token window"),
    ("p7 calls", "{p7|live_calls_total} live calls of a {p7|live_calls_ceiling}-call ceiling"),
)


def _p8_claims() -> list[tuple[str, str]]:
    out = [("p8 seeds", "{p8.n_seeds} complete paired seeds"),
           ("p8 commit", "paired run at commit {p8.commit_short}"),
           ("p8 draws", "{p8.tel|eval_worker_calls_total} evaluation draws, all {p8.tel|fresh_eval_draws_total} fresh"),
           ("p8 calls", "{p8.tel|claude_calls_total} Claude calls"),
           ("p8 voice c", "Voice C returned {p8.tel|voice_c_clear_total} clear and "
                          "{p8.tel|voice_c_friction_warning_total} friction_warning verdicts over "
                          "{p8.tel|voice_c_reviews_total} advisory reviews"),
           ("p8 voice c leak", "{p8.vc_audit|leaked} of {p8.vc_audit|audited} audited advisory prompts carried a "
                               "diagnostic literal"),
           ("p8 mana", "Mana peaked at Tier {p8.tel|sol_mana_peak_tier_max} in the paired run"),
           ("p8 consolidation", "paired consolidation ratio {p8.tel|sol_consolidation_ratio}"),
           ("p8 routing", "paired routing accuracy {p8.tel|sol_routing_accuracy}")]
    for c in P8_CONDITIONS:
        out.append((f"p8 {c} scoreboard", f"{c}: A_heldout = {{p8.scoreboard|{c}|A_heldout|0}} ± "
                                          f"{{p8.scoreboard|{c}|A_heldout|1}}, F = {{p8.scoreboard|{c}|F|0}} ± "
                                          f"{{p8.scoreboard|{c}|F|1}}, S = {{p8.scoreboard|{c}|S|0}} ± "
                                          f"{{p8.scoreboard|{c}|S|1}}"))
    out += [("p8 abstract", "({p8.scoreboard|sol_phase6_calibrated|A_heldout|0} ± "
                            "{p8.scoreboard|sol_phase6_calibrated|A_heldout|1} against at most {p8.best_baseline_A|0} ± "
                            "{p8.best_baseline_A|1})"),
            ("p8 cost", "({p8.bucket|sol_phase6_calibrated} against {p8.bucket|global_prompt_evolver} and "
                        "{p8.bucket|similarity_memory_bank} for the two learning baselines"),
            ("p8 sol blocks", "Sol ended block 1 (Convention A) at a mean of {p8.block_mean|sol_phase6_calibrated|1} "
                              "and block 2 (Convention B) at a mean of {p8.block_mean|sol_phase6_calibrated|2}"),
            ("p8 baseline blocks", "the global evolver ended these blocks at means of "
                                   "{p8.block_mean|global_prompt_evolver|1} and {p8.block_mean|global_prompt_evolver|2}, "
                                   "the similarity bank at {p8.block_mean|similarity_memory_bank|1} and "
                                   "{p8.block_mean|similarity_memory_bank|2}"),
            ("p8 api block", "every learning condition ended the API block (block 3) with the per-seed held-out pass "
                             "rates {p8.api_block_seeds}"),
            ("p8 heldout channel", "{p8.heldout_channel|draws} held-out verification draws over the seeds "
                                   "({p8.heldout_channel|passed} passed)")]
    for k in ("A_heldout", "T_fwd", "P", "F", "S"):
        for b in P8_BASELINES:
            key = f"p8.paired|{k}|{b}"
            out.append((f"p8 {k} vs {b}", f"{k} vs {b}: mean paired difference {{{key}|mean_delta}}, W-T-L "
                                          f"{{{key}|wtl}}, p = {{{key}|p1}} one-sided and {{{key}|p2}} two-sided"))
    return out


def all_claims(M: Mapping[str, Any]) -> list[tuple[str, str]]:
    return [*CLAIMS, *(_p8_claims() if "p8.raw" in M else [])]


def rendered_claims(M: Mapping[str, Any]) -> list[tuple[str, str]]:
    out = []
    for name, tpl in all_claims(M):
        def sub(m: re.Match[str]) -> str:
            key, _, path = m.group(1).partition("|")
            return _v(M, key) if not path else _v(M[key], path)
        out.append((tpl if "{" not in tpl else re.sub(r"\{([^{}]+)\}", sub, tpl), name))
    return [(text, name) for text, name in out]


# ============================================================================================== normalisation
def normalise(text: str, kind: str) -> str:
    """Plain text for matching: LaTeX / Markdown markup removed, minus signs and dashes unified."""
    if kind == "tex":
        text = text.split(r"\begin{document}", 1)[-1]
        text = re.sub(r"(?<!\\)%.*", "", text)
        for a, b in ((r"$\pm$", "±"), (r"\pm", "±"), (r"$\cdot$", "·"), (r"\%", "%"), (r"\_", "_"), (r"\&", "&"),
                     (r"\#", "#"), (r"\,", " "), (r"\ldots", "..."), ("~", " "), (r"\textasciitilde{}", "~"),
                     (r"\textgreater{}", ">"), (r"\textless{}", "<"), (r"\textbackslash{}", "\\"),
                     (r"\textasciicircum{}", "^"), (r"\S{}", "§"), ("``", '"'), ("''", '"'), (r"\geq", ">="),
                     (r"\leq", "<="), (r"\times", "x")):
            text = text.replace(a, b)
        text = re.sub(r"\\(?:texttt|textbf|emph|textit|text|mathrm|url|nolinkurl)\{", "", text)
        text = re.sub(r"\\(?:cite|ref|label|input|eqref)\{[^{}]*\}", "", text)
        text = text.replace("---", "-").replace("--", "-")      # LaTeX dash ligatures (before "-{}-" loses its braces)
        text = text.replace("{", "").replace("}", "").replace("$", "")
    else:
        text = text.replace("**", "").replace("`", "")
    text = text.replace("−", "-").replace("–", "-").replace("—", "-")
    return " ".join(text.split())


def squash(text: str) -> str:
    return "".join(text.split())


_NUM_RE: Final = re.compile(r"(?<![\w.\-])-?\d+(?:\.\d+)*%?(?![\w])")


def numbers_in(text: str) -> list[str]:
    return [m.group(0).rstrip("%").rstrip(".") for m in _NUM_RE.finditer(text)]


def _canon(n: str) -> str:
    n = n.lstrip("+")
    if n.count(".") == 1:
        try:
            return repr(float(n)) if "e" not in n else n
        except ValueError:
            return n
    return n.lstrip("0") or "0" if n.isdigit() else n


STRUCTURAL: Final = frozenset({"3.12", "1989", "2016", "2017", "2023", "2025", "2026", "48", "16", "30"})


def derived(M: Mapping[str, Any]) -> set[str]:
    """Declared derived forms: percentages (x100, 1 dp) of extracted ratios used in prose."""
    out: set[str] = set()
    for v in (M["p6.flat"]["headroom"], M["p6.hier"]["headroom"], M["p5.sol.routing_accuracy"][0],
              M["p7"]["c2_free_headroom_ratio"], M["p7"]["qwen_free_headroom_ratio"]):
        out.add(f"{float(v) * 100:.1f}")
    return out


def allowed_numbers(M: Mapping[str, Any], docs: Mapping[str, str] = DOCS) -> set[str]:
    pool: set[str] = set()
    for rel in present(docs).values():
        pool.update(_canon(n) for n in numbers_in(normalise(read(rel), "md")))
    pool.update(_canon(n) for n in derived(M))
    pool.update(_canon(n) for n in STRUCTURAL)
    return pool


def body(text: str, kind: str) -> str:
    """The paper body that the number scan covers: no reference list, no LaTeX preamble / bibliography."""
    if kind == "tex":
        text = text.split(r"\begin{document}", 1)[-1].split(r"\begin{thebibliography}", 1)[0]
    else:
        text = re.split(r"(?m)^## References\s*$", text, maxsplit=1)[0]
        text = text.split(BEGIN_MARK, 1)[0] + text.split(END_MARK, 1)[-1] if BEGIN_MARK in text else text
        text = re.sub(r"(?m)^(#{2,4})\s+\d+(?:\.\d+)*\s+", r"\1 ", text)   # section numbers are structural
    return normalise(text, kind)


# ============================================================================================== verify
def verify(M: Mapping[str, Any], C: Sequence[Mapping[str, Any]], md: str, tex: str, gen: Mapping[str, str],
           docs: Mapping[str, str] = DOCS, gen_dir: str = HERE) -> list[str]:
    errs: list[str] = [f"arithmetic check failed: {c['check']} (recomputed {c['recomputed']}, reported "
                       f"{c['reported']})" for c in C if not c["ok"]]
    nmd, ntex = squash(normalise(md, "md")), squash(normalise(tex, "tex"))
    if "p8.raw" not in M:
        for label, src in (("md", md), ("tex", tex)):
            if P8_MARKER.lower() in normalise(src, label).lower():
                errs.append(f"the {label} paper reports the {P8_MARKER} evaluation but {DOCS['p8']} is absent")
    for text, name in rendered_claims(M):
        for label, hay in (("md", nmd), ("tex", ntex)):
            if squash(normalise(text, "md")) not in hay:
                errs.append(f"claim {name!r} missing from the {label} paper: {text!r}")
    pool = allowed_numbers(M, docs)
    for label, kind, src in (("md", "md", md), ("tex", "tex", tex)):
        for n in numbers_in(body(src, kind)):
            if _canon(n) not in pool:
                errs.append(f"number {n!r} in the {label} paper is in no evidence document (nor a declared "
                            "derived / structural number)")
    if BEGIN_MARK not in md or END_MARK not in md:
        errs.append("the Markdown paper has no generated-table block")
    else:
        block = md.split(BEGIN_MARK, 1)[1].split(END_MARK, 1)[0].strip("\n") + "\n"
        if block != gen[OUT_MD]:
            errs.append("the Markdown paper's generated-table block differs from a fresh regeneration")
    if TEX_INPUT not in tex:
        errs.append(f"the LaTeX paper does not {TEX_INPUT}")
    for name, want in gen.items():
        path = os.path.join(gen_dir, name)
        if not os.path.isfile(path):
            errs.append(f"{name} is missing (run reproduce_tables.py)")
            continue
        with open(path, encoding="utf-8", newline="") as fh:
            if fh.read() != want:
                errs.append(f"{name} on disk differs from a fresh regeneration")
    cited = set(re.findall(r"\\cite\{([^{}]+)\}", tex))
    cited = {k.strip() for c in cited for k in c.split(",")}
    bib = set(re.findall(r"\\bibitem\{([^{}]+)\}", tex))
    for k in cited | bib:
        if k not in VERIFIED_REFERENCES:
            errs.append(f"citation key {k!r} is not a verified reference")
    for k in VERIFIED_REFERENCES:
        if k not in cited or k not in bib:
            errs.append(f"verified reference {k!r} is not both cited and listed in the LaTeX paper")
    for key, parts in VERIFIED_REFERENCES.items():
        if f"- {ref_line(*parts)}" not in md:
            errs.append(f"the Markdown reference list lacks the registry entry {key!r}: - {ref_line(*parts)}")
    for label, src in (("md", md), ("tex", tex)):
        ids = set(re.findall(r"arXiv:\s*(\d{4}\.\d{4,5})", src))
        known = {i for v in VERIFIED_REFERENCES.values() for i in re.findall(r"arXiv:(\d{4}\.\d{4,5})", v[2])}
        for i in sorted(ids - known):
            errs.append(f"arXiv id {i} in the {label} paper is not a verified reference")
        for i in sorted(known - ids):
            errs.append(f"verified arXiv id {i} is not listed in the {label} paper")
    return errs


def generate(docs: Mapping[str, str] = DOCS) -> tuple[dict[str, Any], list[dict[str, Any]], dict[str, str]]:
    M = extract(docs)
    C = checks(M)
    gen = {OUT_MD: render_md(M), OUT_TEX: render_tex(M), OUT_JSON: render_json(M, C)}
    return M, C, gen


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="reproduce the Sol preprint tables from the committed evidence docs")
    ap.add_argument("--verify", action="store_true", help="also verify the paper (exit 1 on any drift)")
    ap.add_argument("--no-write", action="store_true", help="do not (re)write generated_tables.*")
    ap.add_argument("--paper-md", default=os.path.join(ROOT, PAPER_MD))
    ap.add_argument("--paper-tex", default=os.path.join(ROOT, PAPER_TEX))
    ap.add_argument("--sync-md", action="store_true", help="rewrite the Markdown paper's generated-table block")
    a = ap.parse_args(argv)
    try:
        M, C, gen = generate()
    except (ExtractionError, KeyError, ValueError, OSError) as e:
        print(f"EXTRACTION FAILED: {type(e).__name__}: {e}", file=sys.stderr)
        return 1
    if not a.no_write and not a.verify:
        for name, text in gen.items():
            with open(os.path.join(HERE, name), "w", encoding="utf-8", newline="\n") as fh:
                fh.write(text)
    if a.sync_md:
        with open(a.paper_md, encoding="utf-8", newline="") as fh:
            md = fh.read()
        if BEGIN_MARK not in md or END_MARK not in md:
            print("the Markdown paper has no generated-table block", file=sys.stderr)
            return 1
        head, rest = md.split(BEGIN_MARK, 1)
        md = head + BEGIN_MARK + "\n\n" + gen[OUT_MD] + "\n" + END_MARK + rest.split(END_MARK, 1)[1]
        with open(a.paper_md, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(md)
    bad = [c for c in C if not c["ok"]]
    print(f"extracted {sum(1 for _ in M)} metric groups; {len(C) - len(bad)}/{len(C)} arithmetic checks OK")
    if not a.verify:
        for c in bad:
            print(f"CHECK FAILED: {c['check']}: recomputed {c['recomputed']} vs reported {c['reported']}",
                  file=sys.stderr)
        return 1 if bad else 0
    try:
        with open(a.paper_md, encoding="utf-8", newline="") as fh:
            md = fh.read()
        with open(a.paper_tex, encoding="utf-8", newline="") as fh:
            tex = fh.read()
    except OSError as e:
        print(f"VERIFY FAILED: cannot read the paper: {e}", file=sys.stderr)
        return 1
    errs = verify(M, C, md, tex, gen)
    import md_to_tex                             # the .tex must be the deterministic conversion of the .md
    if md_to_tex.convert(md) != tex:
        errs.append("the LaTeX paper is not the md_to_tex.py conversion of the Markdown paper")
    for e in errs:
        print(f"VERIFY FAILED: {e}", file=sys.stderr)
    print(f"verify: {len(rendered_claims(M))} claims, {len(errs)} problem(s)")
    return 1 if errs else 0


if __name__ == "__main__":
    raise SystemExit(main())
