"""Sol Phase 5B: Voice C ablation evidence (sealed 4-condition Phase 5 run vs the 2-voice ``sol_phase5_mars_opus`` run).

why= measure what the local reviewer cost, without rewriting the sealed run.

Reads two result directories and writes one Markdown document, programmatically:

* **Sealed run** (``--sealed``, the Phase 5 live run at ``6931a64``): its four condition rows (mean +- sample SD over
  complete seeds) and its Chorus reviews.
* **Ablation run** (``--ablation``): the ``sol_phase5_mars_opus`` row (same stream, verifiers, prompts, router, Mars
  gate, sentinels, Opus Voice B, Mana and fresh draws; only ``require_voice_c=False``).
* **Voice C SQL-veto forensics**: every SQL candidate that Voice C (``qwen3.5:9b``) rejected in the sealed run, its
  verbatim rationale and the candidate rules, and a deterministic category from checkable facts
  (``categorize_veto``): quoted fragments / numbers in the rationale tested against the rule text, the task statement
  and the task's diagnostic literals; the Mars leakage check is re-run on each rule.

Nothing here calls a model. The comparison is across two separate live runs (different commits and times, independent
worker draws, separately measured ``R[0]``); the document says so.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from collections.abc import Mapping, Sequence
from typing import Any, Final

if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from benchmarks.continual_evolution import _git_head, utc_stamps  # noqa: E402
from benchmarks.external_continual_stream import (  # noqa: E402
    CONDITIONS, SHARED, SOL, SOL_MARS_OPUS, _f, _ms, _vacuity, aggregate_seeds, build_stream, expected_for,
    load_seed_results,
)
from sol.council import check_invariant_leakage, diagnostic_literals  # noqa: E402

__all__ = ["CATEGORIES", "categorize_veto", "veto_forensics", "comparison_rows", "render", "main"]

CATEGORIES: Final[Mapping[str, str]] = {
    "no_usable_verdict": "Voice C returned no usable verdict (conservative dissent)",
    "cites_diagnostic_values_absent_from_rule": "cites diagnostic values (numbers / names from the failing cases) that "
                                                "the candidate rule does not contain",
    "quotes_task_spec_vocabulary": "every quoted fragment is task-statement vocabulary (e.g. the status names listed "
                                   "in the schema notes)",
    "quotes_rule_own_text": "quotes the candidate rule's own text as the alleged leaked example",
    "treats_correction_as_leakage": "no quote or value: argues that a rule derived from the failure is itself leakage",
}
_QUOTE_RE: Final = re.compile(r"'([^']{3,})'")
_NUM_RE: Final = re.compile(r"(?<![\w.])\d{3,}(?![\w])")
_ELLIPSIS_RE: Final = re.compile(r"\.\.\.|…")


def _fragments(rationale: str) -> list[str]:
    out = []
    for span in _QUOTE_RE.findall(rationale):
        for frag in _ELLIPSIS_RE.split(span):
            frag = frag.strip().strip(".,;:").strip()
            if len(frag) >= 3:
                out.append(frag)
    return out


def categorize_veto(rules: Sequence[str], rationale: str, *, error: bool, spec_text: str,
                    diag_literals: Sequence[str]) -> dict[str, Any]:
    """Deterministic facts about one Voice C veto and the first matching category (order of ``CATEGORIES``)."""
    rules_text = " ".join(rules)
    low_rules, low_spec = rules_text.casefold(), spec_text.casefold()
    lits = set(diag_literals)
    frags = _fragments(rationale)
    nums = _NUM_RE.findall(rationale)
    in_rule = [f for f in frags if f.casefold() in low_rules]
    in_spec = [f for f in frags if f.casefold() in low_spec]
    # a value the task statement itself contains is allowed vocabulary, never a leaked diagnostic value
    absent_names = [f for f in frags if f.casefold() not in low_rules and f.casefold() not in low_spec and f in lits]
    absent_nums = [n for n in nums if n not in rules_text and n not in spec_text and n in lits]
    if error:
        cat = "no_usable_verdict"
    elif absent_nums or absent_names:
        cat = "cites_diagnostic_values_absent_from_rule"
    elif frags and len(in_spec) == len(frags):
        cat = "quotes_task_spec_vocabulary"
    elif in_rule:
        cat = "quotes_rule_own_text"
    else:
        cat = "treats_correction_as_leakage"
    return {"category": cat, "quoted_fragments": frags, "fragments_in_rule": in_rule, "fragments_in_spec": in_spec,
            "cited_values_absent_from_rule": sorted(set(absent_nums + absent_names)), "cited_numbers": nums}


def veto_forensics(per_seed: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Every SQL candidate Voice C rejected (executed, not approved), with verbatim text and deterministic facts."""
    out: list[dict[str, Any]] = []
    for r in per_seed:
        tasks = {t.task_id: t for t in build_stream(int(r["seed"]))}
        recorded = {t["task_id"]: t for t in r.get("stream", [])}
        for rv in r.get("chorus_reviews", []):
            task = tasks.get(rv["task_id"])
            if task is None or task.domain != "sql":
                continue
            if recorded.get(task.task_id, {}).get("template_id") not in (None, task.template_id):
                raise ValueError(f"seed {r['seed']}: rebuilt stream does not match the recorded stream")
            voices = {v["voice"]: v for v in rv["voices"]}
            c, b = voices["C"], voices["B"]
            if not c.get("executed") or c.get("approve"):
                continue
            rules = list(rv.get("rules") or [])
            lits = diagnostic_literals([*task.diagnostic_cases, *expected_for(task, "diagnostic")])
            facts = categorize_veto(rules, str(c.get("rationale", "")), error=bool((c.get("detail") or {}).get("error")),
                                    spec_text=task.text(), diag_literals=lits)
            mars = [check_invariant_leakage(x, [], lits, allowed_text=task.text()).as_json() for x in rules]
            out.append({"seed": r["seed"], "task_id": task.task_id, "family": task.family,
                        "template_id": task.template_id, "rules": rules, "voice_c_risk": c.get("risk"),
                        "voice_c_rationale": c.get("rationale"), "voice_b_approve": b.get("approve"),
                        "voice_b_risk": b.get("risk"), "voice_b_rationale": b.get("rationale"),
                        "mars_recheck_leaked": [m["leaked"] for m in mars], "promoted": bool(rv.get("approved")),
                        **facts})
    return out


ROW_METRICS: Final = ("A_heldout", "T_fwd", "P", "I", "F", "S", "overfit_gap")
ROW_GOV: Final = ("consolidation_ratio", "routing_accuracy", "misroutes", "voice_b_dissents", "sentinel_rollbacks",
                  "mana_peak_tier")
ROW_CALLS: Final = ("fresh_eval_draws", "live_calls", "input_tokens", "output_tokens")


def comparison_rows(agg_sealed: Mapping[str, Any], agg_abl: Mapping[str, Any]) -> list[dict[str, Any]]:
    rows = []
    for c in agg_sealed["conditions"]:
        gov = agg_sealed.get("sol_governance") if c == SOL else None
        rows.append({"condition": c, "run": "sealed", "summary": agg_sealed["summary"][c], "gov": gov})
    if SOL_MARS_OPUS in agg_abl["conditions"]:
        rows.append({"condition": SOL_MARS_OPUS, "run": "ablation", "summary": agg_abl["summary"][SOL_MARS_OPUS],
                     "gov": agg_abl.get("sol_governance")})
    return rows


def _clean(text: Any) -> str:
    return " ".join(str(text).split()).replace("|", "\\|")


def render(sealed: Sequence[Mapping[str, Any]], abl: Sequence[Mapping[str, Any]], *,
           provenance: Mapping[str, Any]) -> str:
    agg_s, agg_a = aggregate_seeds(sealed), aggregate_seeds(abl)
    rows = comparison_rows(agg_s, agg_a)
    fx = veto_forensics([r for r in sealed if r.get("complete")])
    L: list[str] = []
    L.append("# Sol Phase 5B — Voice C ablation (`sol_phase5_mars_opus`) vs the sealed Phase 5 run")
    L.append("")
    L.append("> Generated programmatically by `benchmarks/phase5b_ablation.py` from the two runs' result files. No "
             "number is typed by hand.")
    L.append("")
    L.append("## Provenance")
    L.append("")
    L.append("| Item | Sealed Phase 5 run | Ablation run |")
    L.append("| :--- | :--- | :--- |")
    ps, pa = provenance.get("sealed", {}), provenance.get("ablation", {})
    for k in ("commit_sha", "git_dirty", "argv", "claude_version", "worker_model", "referee_model", "ollama_model",
              "ollama_digest", "out_dir", "started_utc", "finished_utc", "finished_sast"):
        L.append(f"| `{k}` | `{_clean(ps.get(k, 'n/a'))}` | `{_clean(pa.get(k, 'n/a'))}` |")
    L.append(f"| seeds complete / partial | {agg_s['seeds_complete']} / {agg_s['seeds_partial'] or 'none'} | "
             f"{agg_a['seeds_complete']} / {agg_a['seeds_partial'] or 'none'} |")
    for k in ("doc_commit", "doc_git_dirty", "doc_argv", "doc_generated_utc", "doc_generated_sast"):
        if k in provenance:
            L.append(f"| `{k}` | `{_clean(provenance[k])}` | |")
    L.append("")
    same = all(any(rs["seed"] == ra["seed"] and rs.get("stream") == ra.get("stream") for rs in sealed) for ra in abl)
    L.append("## Cross-run comparison caveat")
    L.append("")
    L.append(f"- The four sealed rows come from the Phase 5 live run at `{_clean(ps.get('commit_sha'))}`; the "
             f"`{SOL_MARS_OPUS}` row comes from a separate, later live run at `{_clean(pa.get('commit_sha'))}`. Worker, "
             "router, distiller and Referee replies are independent live draws in each run, and `R[0]` (empty memory) "
             "was measured separately in each run (table below). This is a cross-run comparison, not a paired one.")
    L.append(f"- Task streams (tasks, cue sentences, diagnostic / held-out cases) per seed: "
             f"{'identical in both runs (recorded stream metadata compared seed by seed)' if same else 'NOT identical - see per-seed stream metadata'}.")
    L.append(f"- The only intended difference between `{SOL}` and `{SOL_MARS_OPUS}` is `require_voice_c=False` (no "
             "Voice C call). Because Voice C changes which rules reach memory, every later draw differs; the ablation "
             "measures Sol without Voice C, not the sealed run's draws with Voice C removed.")
    L.append("")
    L.append("## Side-by-side scoreboard (mean ± sample SD over complete seeds)")
    L.append("")
    cols = (*ROW_METRICS, *ROW_GOV, *ROW_CALLS)
    L.append("| Condition (run) | " + " | ".join(cols) + " |")
    L.append("| :--- | " + " | ".join("---:" for _ in cols) + " |")
    for row in rows:
        cells = [_ms(row["summary"][k]) for k in ROW_METRICS]
        cells += [_ms(row["gov"][k]) if row["gov"] else "n/a" for k in ROW_GOV]
        cells += [_ms(row["summary"][k], 1) for k in ROW_CALLS]
        L.append(f"| `{row['condition']}` ({row['run']}) | " + " | ".join(cells) + " |")
    L.append("")
    L.append("`n/a` = not applicable (baselines have no router, Chorus or Mana). `live_calls` = Claude CLI calls per "
             "seed for that condition (the shared `R[0]` draw is a separate bucket). `fresh_eval_draws` = evaluation "
             "worker draws with `cache_hit = False`.")
    L.append("")
    L.append("`R[0]` (shared empty-memory draw, mean held-out task pass rate per block over complete seeds):")
    L.append("")
    for name, per in (("sealed", sealed), ("ablation", abl)):
        comp = [r for r in per if r.get("complete")]
        if comp:
            c0 = next(iter(comp[0]["R_heldout"]))
            blocks = sorted({j for r in comp for j in r["R_heldout"][c0].get("0", {})}, key=int)
            vals = ", ".join(f"block {j} {_f(sum(r['R_heldout'][next(iter(r['R_heldout']))]['0'][j] for r in comp) / len(comp), 2)}"
                             for j in blocks)
            L.append(f"- {name}: {vals}")
    L.append("")
    # ablation detail
    L.append(f"## `{SOL_MARS_OPUS}` per seed")
    L.append("")
    for r in abl:
        m = r.get("metrics", {}).get(SOL_MARS_OPUS)
        g = r.get("governance") or {}
        st = r["stats"].get(SOL_MARS_OPUS, {})
        sh = r["stats"].get(SHARED, {})
        status = "complete" if r.get("complete") else f"PARTIAL: {r.get('stopped')}"
        L.append(f"### Seed {r['seed']} ({status}; {r['live_calls']} Claude calls incl. the shared R[0] draw; "
                 f"voice_c_required={r.get('voice_c_required')})")
        L.append("")
        if m:
            h = m["heldout"]
            L.append(f"- A_heldout {_f(m['A_heldout'])}, A_diagnostic {_f(m['A_diagnostic'])}, overfit_gap "
                     f"{_f(m['overfit_gap'])}, T_fwd {_f(m['T_fwd'])}, P {_f(h['P'])}, I {_f(h['I'])}, F {_f(h['F'])}, "
                     f"S {_f(h['S'])}.")
            R = r["R_heldout"][SOL_MARS_OPUS]
            L.append("- R_heldout: " + "; ".join(f"R[{i}] = " + ", ".join(_f(v, 2) for _, v in sorted(row.items()))
                                                 for i, row in sorted(R.items())))
        L.append(f"- Calls: {st.get('live_calls')} for the condition + {sh.get('live_calls')} shared R[0]; eval draws "
                 f"{st.get('eval_worker_calls', 0) + sh.get('eval_worker_calls', 0)}, fresh "
                 f"{st.get('fresh_eval_draws', 0) + sh.get('fresh_eval_draws', 0)}, resume replays "
                 f"{st.get('resume_replays', 0) + sh.get('resume_replays', 0)}, tool_use failures "
                 f"{st.get('tool_use_failures', 0)}, Voice C calls {st.get('ollama_calls', 0)}.")
        if g:
            L.append(f"- Cartridges {g['cartridges_created']} for {g['true_families']} families (ratio "
                     f"{_f(g['consolidation_ratio'])}); routing accuracy {_f(g['routing_train']['accuracy'])}, misroutes "
                     f"{g['routing_train']['misroutes']}; Chorus reviews {g['chorus_reviews']}, Voice B dissents "
                     f"{g['voice_b_dissents']}; promotions {g['promotions']}, HONEST_NULL {g['HONEST_NULL']}, first-pass "
                     f"{g['first_pass']}; sentinel rollbacks {g['sentinel_rollbacks']}, Mars leakage refusals "
                     f"{g['mars_leakage_refused']}; Mana peak tier {g['mana_peak_tier']}, final tier "
                     f"{g['mana_final_tier']}, Tier-1 multi-candidate steps {g['tier1_multi_candidate_steps']}.")
            for cart in g["cartridges"]:
                L.append(f"  - `{cart['cartridge_id']}` (created by a `{cart['owner_family']}` task; families routed "
                         f"here {cart['families_routed']}; {len(cart['tasks'])} task(s); {len(cart['rules'])} rule(s))")
            for d in g.get("chorus_dissents", []):
                for v in d.get("dissent_voices") or []:
                    L.append(f"  - dissent `{d['task_id']}` voice {v['voice_id']} (`{v['model']}`, risk `{v['risk']}`): "
                             f"{_clean(v['rationale'])[:300]}")
        L.append("")
    # forensics
    L.append("## Voice C SQL-veto forensics (sealed run, verbatim)")
    L.append("")
    counts: dict[str, int] = {k: 0 for k in CATEGORIES}
    for x in fx:
        counts[x["category"]] += 1
    L.append(f"{len(fx)} SQL candidates were rejected by Voice C (`qwen3.5:9b`) in the sealed run's complete seeds. "
             f"Voice B (Claude Opus) approved {sum(1 for x in fx if x['voice_b_approve'])} of them; the Mars leakage "
             f"check re-run on each candidate rule (task diagnostic literals, task statement allowed) flags "
             f"{sum(1 for x in fx if any(x['mars_recheck_leaked']))} of them. Categories (first matching test, in "
             "this order):")
    L.append("")
    L.append("| Category | Test | Count |")
    L.append("| :--- | :--- | ---: |")
    for k, desc in CATEGORIES.items():
        L.append(f"| `{k}` | {desc} | {counts[k]} |")
    L.append("")
    for i, x in enumerate(fx, 1):
        L.append(f"**V{i}. seed {x['seed']} `{x['task_id']}` ({x['family']} / {x['template_id']}) — `{x['category']}`; "
                 f"Voice B {'approved' if x['voice_b_approve'] else 'rejected'} (risk `{x['voice_b_risk']}`); Mars "
                 f"re-check leaked: {x['mars_recheck_leaked']}**")
        L.append("")
        for rule in x["rules"]:
            L.append(f"- rule: {_clean(rule)}")
        L.append(f"- Voice C (risk `{x['voice_c_risk']}`): \"{_clean(x['voice_c_rationale'])}\"")
        facts = []
        if x["cited_values_absent_from_rule"]:
            facts.append(f"cited values not in the rule but in the diagnostic data: {x['cited_values_absent_from_rule']}")
        if x["fragments_in_rule"]:
            facts.append(f"quoted fragments found in the rule text: {x['fragments_in_rule']}")
        if x["fragments_in_spec"]:
            facts.append(f"quoted fragments found in the task statement: {x['fragments_in_spec']}")
        if facts:
            L.append("- facts: " + "; ".join(_clean(f) for f in facts))
        L.append("")
    L.append("## Data-driven disclosures")
    L.append("")
    disc = []
    if agg_a["seeds_partial"]:
        disc.append(f"Ablation partial seeds (excluded from mean ± SD): {agg_a['seeds_partial']}.")
    tool = sum(r["stats"].get(SOL_MARS_OPUS, {}).get("tool_use_failures", 0) for r in abl)
    disc.append(f"Ablation unretried `tool_use` / `error_max_turns` failures: {tool}.")
    ev = sum(r["stats"].get(b, {}).get("eval_worker_calls", 0) for r in abl for b in (SOL_MARS_OPUS, SHARED))
    fr = sum(r["stats"].get(b, {}).get("fresh_eval_draws", 0) for r in abl for b in (SOL_MARS_OPUS, SHARED))
    disc.append(f"Ablation evaluation draws: {ev}, fresh (`cache_hit = False`): {fr}.")
    vc = sum(r["stats"].get(SOL_MARS_OPUS, {}).get("ollama_calls", 0) for r in abl)
    disc.append(f"Voice C calls in the ablation run: {vc}.")
    disc.extend(f"Ablation: {d}" for d in _vacuity(agg_a, abl))
    disc.extend(f"Sealed run: {d}" for d in _vacuity(agg_s, sealed))
    disc.append("With 3 seeds per run the SDs are wide; no difference is claimed as statistically significant.")
    disc.append("Forensic categories are deterministic string tests on the verbatim rationale (quoted fragments split "
                "at ellipses, numbers of three or more digits) against the rule text, the task statement and the "
                "task's diagnostic literals; they describe what the rationale cites, not Voice C's intent.")
    for d in disc:
        L.append(f"- {d}")
    L.append("")
    return "\n".join(L)


def _top_provenance(out_dir: str) -> dict[str, Any]:
    path = os.path.join(out_dir, "results.json")
    if not os.path.isfile(path):
        return {}
    with open(path, encoding="utf-8") as fh:
        return dict(json.load(fh).get("provenance") or {})


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    ap.add_argument("--sealed", default=r"E:\ClaudeTemp\sol-phase5-bench")
    ap.add_argument("--ablation", default=r"E:\ClaudeTemp\sol-phase5b-ablation")
    ap.add_argument("--seeds", default="0,1,2")
    ap.add_argument("--doc", default=None)
    ap.add_argument("--forensics-json", default=None)
    args = ap.parse_args(argv)
    seeds = [int(s) for s in args.seeds.split(",") if s.strip()]
    sealed, abl = load_seed_results(args.sealed, seeds), load_seed_results(args.ablation, seeds)
    if not sealed or not abl:
        print("missing sealed or ablation seed results", file=sys.stderr)
        return 2
    if any(c not in CONDITIONS for r in sealed for c in r.get("metrics", {})):
        print("the sealed directory holds a non-Phase-5 condition", file=sys.stderr)
        return 2
    sha, dirty = _git_head()
    now = utc_stamps()
    prov = {"sealed": _top_provenance(args.sealed), "ablation": _top_provenance(args.ablation), "doc_commit": sha,
            "doc_git_dirty": dirty,
            "doc_argv": "python -X utf8 benchmarks/phase5b_ablation.py " + " ".join(argv if argv is not None
                                                                                  else sys.argv[1:]),
            "doc_generated_utc": now["utc"], "doc_generated_sast": now["sast"]}
    doc = render(sealed, abl, provenance=prov)
    if args.doc:
        with open(args.doc, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(doc)
    if args.forensics_json:
        with open(args.forensics_json, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(veto_forensics([r for r in sealed if r.get("complete")]), fh, indent=1, ensure_ascii=False)
            fh.write("\n")
    print(doc)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
