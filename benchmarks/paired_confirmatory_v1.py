"""Sol Phase 8: paired 5-seed confirmatory benchmark with exact sign-flip permutation statistics.

why= one commit, one stream per seed, every condition on the same seed: compare like with like, then say exactly how
much five pairs can and cannot show.

**What runs.** ``benchmarks.external_continual_stream`` (unchanged; its default ``CONDITIONS`` and Phase 5 / 5B / 6
behaviour are untouched) with exactly four conditions per seed, all in ONE seed harness so they share the seed's task
stream and its single shared ``R[0]`` draw:

1. ``frozen_seed``  2. ``global_prompt_evolver``  3. ``similarity_memory_bank``
4. ``sol_phase6_calibrated`` (consolidating blind router, Saturn Skill Cartridges, Mars anti-leakage, Opus Voice B,
   blind-advisory local ``qwen3.5:9b`` Voice C, Friction Velocity Brake, reachable Mana).

Seeds ``0..4`` by default, ``--max-calls-per-seed 320``, one child process per seed (``--jobs``), crash-safe JSONL
checkpoints per seed under ``--out`` (``--resume`` replays a crashed slot only; replays are counted and disclosed).

**Audits (each recorded in ``results.json`` with a pass flag; none is assumed).**

* *Zero oracle tags*: every task statement and every worker prompt template of every seed (training view and the
  evaluation view that mixes both suites, empty memory) is scanned for family ids, convention value names, the words
  "Convention A/B", block numbers and split names. The router sees only the task statement.
* *Zero cross-stage reply caching*: every call record of every seed must carry ``cache_hit = False``; every ``eval``
  row of every checkpoint must carry ``cache_hit = False``; per condition, ``fresh_eval_draws == eval_worker_calls``.
* *Diagnostic / held-out disjointness*: for every seed and task, no held-out case equals a diagnostic case, and the
  SQL id / name pools and API user / collection / record pools of the two suites do not intersect (within a seed and
  across seeds: no seed's held-out case equals any seed's diagnostic case).
* *Blind advisory Voice C*: the Phase 6 per-prompt literal audit (``advisory_audit``) must report 0 prompts with a
  leaked diagnostic literal and 0 prompts with a ``failing_cases`` key.

**Statistics (pure standard library).** For each metric (``A_heldout``, ``T_fwd``, ``P``, ``F``, ``S``,
``overfit_gap``) and each baseline, the per-seed paired difference ``delta_s = Sol_s - Baseline_s`` over the seeds where
both values exist, the mean paired difference, the win / tie / loss count in Sol's favour (``F`` and ``overfit_gap``:
lower is better; the others: higher is better), and the exact paired sign-flip permutation p-value over all ``2^n``
sign assignments (one-sided in Sol's favour and two-sided). With n = 5 the smallest attainable p is 1/32 one-sided
and 2/32 two-sided, so no two-sided p can fall below 0.05 and no contrast can survive a family-wise correction over
the 18 contrasts; the evidence document states this whatever the data are.

The evidence document (``--doc``, default ``docs/sol/phase8-paired-evidence.md``) is rendered only from
``<out>/results.json`` and the per-seed result files; no number is typed by hand.
"""
from __future__ import annotations

import argparse
import itertools
import json
import os
import re
import subprocess
import sys
import time
from collections.abc import Mapping, Sequence
from typing import Any, Final

if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from benchmarks import external_continual_stream as ecs  # noqa: E402
from benchmarks.continual_evolution import _git_head, utc_stamps  # noqa: E402
from benchmarks.continual_evolution_v2 import mean_sd  # noqa: E402
from benchmarks.external_sql_api import API_VALUES, SQL_VALUES, canonical_key  # noqa: E402

__all__ = [
    "CONDITIONS", "BASELINES", "SOL", "SEEDS", "PAIRED_METRICS", "sign_flip_test", "paired_analysis",
    "oracle_tag_audit", "disjointness_audit", "cache_audit", "voice_c_audit", "build_results", "render_evidence",
    "main",
]

SOL: Final = ecs.SOL_PHASE6
BASELINES: Final = ("frozen_seed", "global_prompt_evolver", "similarity_memory_bank")
CONDITIONS: Final = (*BASELINES, SOL)
SEEDS: Final = (0, 1, 2, 3, 4)
DEFAULT_OUT: Final = r"E:\ClaudeTemp\sol-phase8-paired"
DEFAULT_MAX_CALLS: Final = 320
DEFAULT_DOC: Final = os.path.join("docs", "sol", "phase8-paired-evidence.md")
# metric -> the direction in which Sol is "better" (F: forgetting; overfit_gap = A_diagnostic - A_heldout)
PAIRED_METRICS: Final[tuple[tuple[str, str], ...]] = (("A_heldout", "higher"), ("T_fwd", "higher"), ("P", "higher"),
                                                       ("F", "lower"), ("S", "higher"), ("overfit_gap", "lower"))
TOL: Final = 1e-9            # metric values are rationals with small denominators (>= 1/72 apart); this is far below
ALPHA: Final = 0.05
SCHEMA: Final = "sol-phase8-paired-v1"
# descriptive sections added to the evidence renderer after the live run at 5f25a9a had been seen (disclosed in the doc)
POST_RUN_SECTIONS: Final = ("the per-block final pass-rate table", "the identical-block disclosure",
                            "the held-out channel and training-misroute table", "the held-out channel disclosure")


# ============================================================================================== statistics
def sign_flip_test(deltas: Sequence[float], better: str) -> dict[str, Any]:
    """Exact paired sign-flip permutation test over all ``2^n`` sign assignments of ``deltas``.

    ``k_one_sided`` counts assignments whose sum is at least as favourable to Sol as the observed sum (``>=`` when
    ``better == "higher"``, ``<=`` when ``"lower"``); ``k_two_sided`` counts assignments with ``|sum| >= |observed|``.
    p = k / 2^n (the identity assignment is always counted, so p >= 1 / 2^n). A zero difference is unchanged by its
    flip, so ties are handled exactly. No normality assumption."""
    if better not in ("higher", "lower"):
        raise ValueError(f"better must be 'higher' or 'lower', got {better!r}")
    xs = [float(d) for d in deltas]
    if any(x != x or x in (float("inf"), float("-inf")) for x in xs):
        raise ValueError("deltas must be finite")
    n = len(xs)
    total = 1 << n
    obs = sum(xs)
    ge = le = two = 0
    for signs in itertools.product((1, -1), repeat=n):
        s = sum(sg * x for sg, x in zip(signs, xs))
        ge += s >= obs - TOL
        le += s <= obs + TOL
        two += abs(s) >= abs(obs) - TOL
    k_one = ge if better == "higher" else le
    return {"n": n, "assignments": total, "observed_sum": obs, "k_one_sided": k_one, "p_one_sided": k_one / total,
            "k_two_sided": two, "p_two_sided": two / total}


def _wtl(deltas: Sequence[float], better: str) -> tuple[int, int, int]:
    sgn = 1.0 if better == "higher" else -1.0
    w = sum(1 for d in deltas if sgn * d > TOL)
    lo = sum(1 for d in deltas if sgn * d < -TOL)
    return w, len(deltas) - w - lo, lo


def flat(per_seed_row: Mapping[str, Any], condition: str) -> dict[str, Any] | None:
    m = (per_seed_row.get("metrics") or {}).get(condition)
    return ecs._flat_metrics(m) if m else None


def paired_analysis(per_seed: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Per-seed paired differences, W-T-L and exact sign-flip p-values over the COMPLETE seeds only."""
    complete = [r for r in per_seed if r.get("complete") and all(flat(r, c) for c in CONDITIONS)]
    raw = {str(r["seed"]): {c: {k: flat(r, c)[k] for k, _ in PAIRED_METRICS} for c in CONDITIONS}  # type: ignore[index]
           for r in complete}
    rows = []
    for metric, better in PAIRED_METRICS:
        for base in BASELINES:
            pairs = [(int(s), v[SOL][metric], v[base][metric]) for s, v in raw.items()
                     if v[SOL][metric] is not None and v[base][metric] is not None]
            deltas = [sv - bv for _, sv, bv in pairs]
            test = sign_flip_test(deltas, better)
            w, t, lo = _wtl(deltas, better)
            rows.append({"metric": metric, "baseline": base, "better": better, "n": len(pairs),
                         "seeds": [s for s, _, _ in pairs], "sol": [sv for _, sv, _ in pairs],
                         "base": [bv for _, _, bv in pairs], "deltas": deltas,
                         "mean_delta": (sum(deltas) / len(deltas)) if deltas else None,
                         "wins": w, "ties": t, "losses": lo, **test})
    n = len(complete)
    return {"seeds_paired": [int(s) for s in raw], "n_seeds": n, "raw": raw, "contrasts": rows,
            "n_contrasts": len(rows), "min_p_one_sided": (1 / (1 << n)) if n else None,
            "min_p_two_sided": (2 / (1 << n)) if n else None,
            "bonferroni_threshold": ALPHA / len(rows) if rows else None}


# ============================================================================================== audits
_SNAKE_VALUES: Final = sorted({v for vals in (*SQL_VALUES.values(), *API_VALUES.values()) for v in vals if "_" in v})
_FORBIDDEN: Final = [re.escape(f) for f in ecs.FAMILIES] + [rf"\b{re.escape(v)}\b" for v in _SNAKE_VALUES] + [
    r"\bConvention [AB]\b", r"\bconv_[ab]\b", r"\bblock [0-9]\b", r"\bheld[- ]?out\b", r"\bdiagnostic_cases\b"]
_FORBIDDEN_RE: Final = re.compile("|".join(_FORBIDDEN), re.IGNORECASE)


def oracle_tag_audit(seeds: Sequence[int]) -> dict[str, Any]:
    """Scan every task statement and worker prompt template (training and evaluation views, empty memory)."""
    hits: list[dict[str, Any]] = []
    scanned = 0
    for seed in seeds:
        for task in ecs.build_stream(seed):
            views = {"task_text": task.text(),
                     "worker_train": ecs.render_worker_prompt(task, (), ("diagnostic",)),
                     "worker_eval": ecs.render_worker_prompt(task, (), ("diagnostic", "heldout"))}
            for view, text in views.items():
                scanned += 1
                found = sorted({m.group(0) for m in _FORBIDDEN_RE.finditer(text)})
                if found:
                    hits.append({"seed": seed, "task_id": task.task_id, "view": view, "found": found})
    return {"prompts_scanned": scanned, "hits": hits, "ok": not hits, "patterns": len(_FORBIDDEN)}


def _sql_pools(case: Mapping[str, Any]) -> dict[str, set[Any]]:
    return {"region_id": {r[0] for r in case["regions"]}, "region_name": {r[1] for r in case["regions"]},
            "account_id": {a[0] for a in case["accounts"]}, "account_name": {a[1] for a in case["accounts"]},
            "txn_id": {t[0] for t in case["transactions"]}, "adj_id": {a[0] for a in case["adjustments"]}}


def _api_pools(sc: Mapping[str, Any]) -> dict[str, set[Any]]:
    return {"user": {sc["user"]}, "collection": set(sc["collections"]), "target": {sc["target"]} - {None},
            "record_id": {r["record_id"] for r in sc["records"]}}


def disjointness_audit(seeds: Sequence[int]) -> dict[str, Any]:
    """Diagnostic vs held-out: no shared case and no shared id / name pool, within a seed and across seeds."""
    problems: list[str] = []
    diag_keys: dict[str, tuple[int, str]] = {}
    held_keys: dict[str, tuple[int, str]] = {}
    pools: dict[str, dict[str, set[Any]]] = {"diagnostic": {}, "heldout": {}}
    tasks = 0
    for seed in seeds:
        for task in ecs.build_stream(seed):
            tasks += 1
            for split, store in (("diagnostic", diag_keys), ("heldout", held_keys)):
                for case in task.cases(split):
                    store.setdefault(ecs.case_key(task, case), (seed, task.task_id))
                    p = _sql_pools(case) if task.domain == "sql" else _api_pools(case)
                    for k, v in p.items():
                        pools[split].setdefault(f"{task.domain}.{k}", set()).update(v)
    shared = sorted(set(diag_keys) & set(held_keys))
    for k in shared[:10]:
        problems.append(f"case {k[:12]} is diagnostic in seed/task {diag_keys[k]} and held-out in {held_keys[k]}")
    pool_overlap = {k: sorted(map(str, pools["diagnostic"][k] & pools["heldout"].get(k, set())))[:10]
                    for k in sorted(pools["diagnostic"]) if pools["diagnostic"][k] & pools["heldout"].get(k, set())}
    for k, v in pool_overlap.items():
        problems.append(f"pool {k} shared by both suites: {v}")
    return {"seeds": list(seeds), "tasks": tasks, "diagnostic_cases": len(diag_keys), "heldout_cases": len(held_keys),
            "shared_cases": len(shared), "pool_overlap": pool_overlap, "problems": problems, "ok": not problems}


def _checkpoint_eval_rows(out_dir: str, seed: int) -> list[dict[str, Any]]:
    path = os.path.join(out_dir, f"seed_{seed}", "checkpoint.jsonl")
    rows = []
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as fh:
            for raw in fh:
                raw = raw.strip()
                if not raw:
                    continue
                try:
                    obj = json.loads(raw)
                except json.JSONDecodeError:
                    continue
                if obj.get("kind") == "eval":
                    rows.append(obj)
    return rows


def cache_audit(out_dir: str, per_seed: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Every call record and every checkpoint ``eval`` row must be a fresh draw (``cache_hit = False``)."""
    calls = [c for r in per_seed for c in r.get("calls", [])]
    hit_calls = sum(1 for c in calls if c.get("cache_hit") is not False)
    evals = [e for r in per_seed for e in _checkpoint_eval_rows(out_dir, int(r["seed"]))]
    retention = [e for e in evals if str(e.get("stage", "")).startswith(("after_block", "pre_block", "seed_eval"))]
    hit_evals = sum(1 for e in evals if e.get("cache_hit") is not False)
    by_cond: dict[str, dict[str, int]] = {}
    for r in per_seed:
        for c, s in (r.get("stats") or {}).items():
            d = by_cond.setdefault(c, {"eval_worker_calls": 0, "fresh_eval_draws": 0, "resume_replays": 0})
            for k in d:
                d[k] += int(s.get(k, 0) or 0)
    fresh_ok = all(v["eval_worker_calls"] == v["fresh_eval_draws"] for v in by_cond.values())
    replays = sum(v["resume_replays"] for v in by_cond.values())
    return {"call_records": len(calls), "call_records_cache_hit": hit_calls, "eval_rows": len(evals),
            "retention_eval_rows": len(retention), "eval_rows_cache_hit": hit_evals, "by_condition": by_cond,
            "resume_replays": replays,
            "ok": bool(calls) and bool(evals) and hit_calls == 0 and hit_evals == 0 and fresh_ok and replays == 0}


def voice_c_audit(per_seed: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {"per_seed": {}}
    tot = {"reviews": 0, "clear": 0, "friction_warning": 0, "unavailable": 0, "prompts_audited": 0,
           "prompts_leaked": 0, "prompts_failing_cases_key": 0}
    for r in per_seed:
        p6 = ((r.get("governance") or {}).get("phase6")) or {}
        row = {"reviews": p6.get("voice_c_reviews", 0), "clear": p6.get("voice_c_clear", 0),
               "friction_warning": p6.get("voice_c_friction_warning", 0),
               "unavailable": p6.get("voice_c_unavailable", 0),
               "prompts_audited": p6.get("advisory_prompts_audited", 0),
               "prompts_leaked": p6.get("advisory_prompts_with_leaked_literals", 0),
               "prompts_failing_cases_key": p6.get("advisory_prompts_with_failing_cases_key", 0),
               "mode": p6.get("voice_c_mode")}
        out["per_seed"][str(r["seed"])] = row
        for k in tot:
            tot[k] += int(row[k] or 0)
    out["total"] = tot
    out["ok"] = bool(out["per_seed"]) and tot["prompts_leaked"] == 0 and tot["prompts_failing_cases_key"] == 0 and \
        all(v["mode"] == "blind_advisory" for v in out["per_seed"].values())
    return out


def sol_telemetry(per_seed: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Per-seed Sol governance, Mana trajectory and friction-brake counts (copied from the per-seed results)."""
    rows = {}
    for r in per_seed:
        g = r.get("governance") or {}
        p6 = g.get("phase6") or {}
        rows[str(r["seed"])] = {
            "consolidation_ratio": g.get("consolidation_ratio"), "cartridges_created": g.get("cartridges_created"),
            "routing_accuracy": (g.get("routing_train") or {}).get("accuracy"),
            "misroutes": (g.get("routing_train") or {}).get("misroutes"),
            "promotions": g.get("promotions"), "HONEST_NULL": g.get("HONEST_NULL"),
            "voice_b_dissents": g.get("voice_b_dissents"), "sentinel_rollbacks": g.get("sentinel_rollbacks"),
            "mars_leakage_refused": g.get("mars_leakage_refused"), "mana_peak_tier": g.get("mana_peak_tier"),
            "mana_final_tier": g.get("mana_final_tier"),
            "mana_tiers": [m.get("tier") for m in r.get("mana_trajectory", []) if isinstance(m.get("tier"), int)],
            "mana_tier_transitions": p6.get("mana_tier_transitions", []),
            "friction_kinds": p6.get("friction_kinds", {}),
            "friction_brake_engaged_rows": p6.get("friction_brake_engaged_rows"),
            "friction_brake_events": p6.get("friction_brake_events"),
            "verified_generalizations": p6.get("verified_generalizations"),
            "heldout_verification_draws": len(p6.get("heldout_checks", [])),
            "heldout_verification_passed": sum(1 for h in p6.get("heldout_checks", []) if h.get("passed")),
            "tier1_multi_candidate_steps": g.get("tier1_multi_candidate_steps"),
            "training_misroutes": [{"task_id": x.get("task_id"), "true_family": x.get("true_family"),
                                    "predicted_owner": x.get("predicted_owner"), "block": x.get("block")}
                                   for x in r.get("routing", []) if x.get("phase") == "train" and x.get("misroute")],
            "sql_rules_learned": p6.get("sql_rules_learned")}
    return rows


# ============================================================================================== results
def build_results(out_dir: str, seeds: Sequence[int], per_seed: Sequence[Mapping[str, Any]],
                  provenance: Mapping[str, Any]) -> dict[str, Any]:
    agg = ecs.aggregate_seeds(per_seed)
    calls = {c: {k: sum(int((r.get("stats") or {}).get(c, {}).get(k, 0) or 0) for r in per_seed)
                 for k in ecs.CALL_KEYS} for c in (*CONDITIONS, ecs.SHARED)}
    return {"schema": SCHEMA, "provenance": dict(provenance), "seeds_requested": list(seeds),
            "conditions": list(CONDITIONS), "sol": SOL, "aggregate": agg, "paired": paired_analysis(per_seed),
            "audits": {"oracle_tags": oracle_tag_audit(seeds), "disjointness": disjointness_audit(seeds),
                       "cache": cache_audit(out_dir, per_seed), "voice_c": voice_c_audit(per_seed)},
            "sol_telemetry": sol_telemetry(per_seed), "final_by_block": final_by_block(per_seed), "calls_total": calls,
            "claude_calls_total": sum(int(r.get("live_calls", 0)) for r in per_seed),
            "per_seed_files": [os.path.join(out_dir, f"seed_{r['seed']}", "results.json") for r in per_seed],
            "per_seed_status": [{"seed": r["seed"], "complete": bool(r.get("complete")), "stopped": r.get("stopped"),
                                 "live_calls": r.get("live_calls"), "wall_s": r.get("wall_s"),
                                 "git_commit": r.get("git_commit"), "git_dirty": r.get("git_dirty"),
                                 "live": r.get("live")} for r in per_seed]}


# ============================================================================================== evidence
def _x(v: Any, nd: int = 6) -> str:
    if v is None:
        return "n/a"
    if not isinstance(v, float):
        return str(v)
    s = f"{v:.{nd}f}"
    return s.lstrip("-") if float(s) == 0 else s      # float noise (e.g. -2.8e-17) never prints as "-0.000"


def final_by_block(per_seed: Sequence[Mapping[str, Any]]) -> dict[str, dict[str, list[float | None]]]:
    """``R_heldout[last][j]`` per condition and block, one value per COMPLETE seed (in seed order)."""
    complete = [r for r in per_seed if r.get("complete")]
    out: dict[str, dict[str, list[float | None]]] = {}
    for c in CONDITIONS:
        for r in complete:
            last = (r.get("R_heldout") or {}).get(c, {}).get(str(r["blocks"]), {})
            for j in range(1, int(r["blocks"]) + 1):
                out.setdefault(c, {}).setdefault(str(j), []).append(last.get(str(j)))
    return out


def _p(k: int, total: int) -> str:
    return f"{k / total:.5f} ({k}/{total})"


def render_evidence(res: Mapping[str, Any]) -> str:
    """The Phase 8 evidence document, generated from ``results.json`` only."""
    prov, agg, pa, au = res["provenance"], res["aggregate"], res["paired"], res["audits"]
    status = res["per_seed_status"]
    live = bool(status) and all(s.get("live") for s in status)
    L: list[str] = ["# Sol Phase 8 — paired 5-seed confirmatory benchmark", "",
                    "> Generated programmatically by `benchmarks/paired_confirmatory_v1.py` from "
                    f"`{os.path.join(str(prov.get('out_dir') or '?'), 'results.json')}` and the per-seed result files. No number is "
                    "typed by hand.", "", "## Provenance", "", "| Item | Value |", "| :--- | :--- |"]
    for k in ("commit_sha", "git_dirty", "seed_commits", "argv", "python_version", "claude_version", "worker_model",
              "referee_model", "router_model", "ollama_model", "ollama_digest", "ollama_version", "out_dir",
              "max_calls_per_seed", "jobs", "started_utc", "finished_utc", "finished_sast", "evidence_regenerated_utc",
              "evidence_argv", "evidence_commit", "evidence_git_dirty"):
        if k in prov:
            L.append(f"| `{k}` | `{ecs._clip(prov[k], 300)}` |")
    L.append(f"| `mode` | `{'live' if live else 'mock'}` |")
    L.append(f"| seeds requested / complete / partial | {res['seeds_requested']} / {agg['seeds_complete']} / "
             f"{agg['seeds_partial'] or 'none'} |")
    L.append(f"| conditions (one seed harness each, shared stream and shared R[0]) | "
             f"{', '.join(f'`{c}`' for c in res['conditions'])} |")
    L += ["", "## Claim strength (Check 15)", "",
          "| Claim | Strength | What it does NOT show |", "| :--- | :--- | :--- |",
          f"| Paired comparison of `{res['sol']}` with three baselines | **Paired, same commit, "
          f"n = {pa['n_seeds']} seeds; exact sign-flip permutation test** | Population-level superiority; any effect "
          "outside this synthetic SQL / API stream; robustness to other worker models. |",
          "| Audits (oracle tags, disjointness, cache, Voice C leakage) | **Deterministic checks over the recorded "
          "run** | That nothing outside the scanned prompt templates and recorded calls could carry information. |",
          ""]
    if not live:
        L += ["**NON-LIVE MOCK RUN: plumbing only, not evidence about any model.**", ""]
    # --------------------------------------------------------------------------------------------- audits
    oa, dj, ca, vc = au["oracle_tags"], au["disjointness"], au["cache"], au["voice_c"]
    L += ["## Audits", "", "| Audit | Result | Detail |", "| :--- | :--- | :--- |",
          f"| zero oracle tags | {'PASS' if oa['ok'] else 'FAIL'} | {oa['prompts_scanned']} task statements and worker "
          f"prompt templates scanned with {oa['patterns']} patterns; hits {len(oa['hits'])} |",
          f"| diagnostic / held-out disjointness | {'PASS' if dj['ok'] else 'FAIL'} | {dj['tasks']} tasks over seeds "
          f"{dj['seeds']}; {dj['diagnostic_cases']} diagnostic and {dj['heldout_cases']} held-out distinct cases; "
          f"shared cases {dj['shared_cases']}; shared id / name pools {len(dj['pool_overlap'])} |",
          f"| zero cross-stage reply caching | {'PASS' if ca['ok'] else 'FAIL'} | {ca['call_records']} call records, "
          f"{ca['call_records_cache_hit']} with cache_hit != False; {ca['eval_rows']} checkpoint eval rows "
          f"({ca['retention_eval_rows']} retention / R[0] rows), {ca['eval_rows_cache_hit']} with cache_hit != False; "
          f"resume replays {ca['resume_replays']} |",
          f"| blind-advisory Voice C leakage | {'PASS' if vc['ok'] else 'FAIL'} | {vc['total']['prompts_audited']} "
          f"advisory prompts audited for {vc['total']['reviews']} reviews; prompts with a leaked diagnostic literal "
          f"{vc['total']['prompts_leaked']}; prompts with a failing_cases key "
          f"{vc['total']['prompts_failing_cases_key']} |", ""]
    for h in oa["hits"][:10]:
        L.append(f"- oracle hit: seed {h['seed']} `{h['task_id']}` {h['view']}: {h['found']}")
    for p in dj["problems"][:10]:
        L.append(f"- disjointness problem: {p}")
    # --------------------------------------------------------------------------------------------- raw
    cols = [k for k, _ in PAIRED_METRICS]
    L += ["## Per-seed raw metrics (the paired inputs)", "",
          "Values are the per-seed results of `external_continual_stream.compute_metrics` on held-out task pass rates, "
          "printed to 6 decimals; every statistic below is recomputed from this table by "
          "`docs/paper/reproduce_tables.py`.", "",
          "| Seed | Condition | " + " | ".join(cols) + " |", "| :--- | :--- | " + " | ".join("---:" for _ in cols) + " |"]
    for s, by_c in pa["raw"].items():
        for c in CONDITIONS:
            L.append(f"| {s} | `{c}` | " + " | ".join(_x(by_c[c][k]) for k in cols) + " |")
    L += ["", "## Five-seed scoreboard (mean ± sample SD over complete seeds)", "",
          "| Condition | " + " | ".join(cols) + " |", "| :--- | " + " | ".join("---:" for _ in cols) + " |"]
    for c in CONDITIONS:
        L.append(f"| `{c}` | " + " | ".join(ecs._ms(agg["summary"][c][k]) for k in cols) + " |")
    # --------------------------------------------------------------------------------------------- paired
    L += ["", "## Paired differences and exact sign-flip permutation tests", "",
          f"`delta_s = {res['sol']}_s - baseline_s` per seed. W-T-L counts seeds in Sol's favour (`F` and "
          "`overfit_gap`: lower is better; the others: higher is better). p one-sided = share of the `2^n` sign "
          "assignments whose sum is at least as favourable to Sol as the observed sum; p two-sided = share with "
          "`|sum| >= |observed sum|`.", "",
          "| Metric | Baseline | better | n | mean delta | W-T-L | p one-sided | p two-sided |",
          "| :--- | :--- | :--- | ---: | ---: | :--- | ---: | ---: |"]
    for r in pa["contrasts"]:
        L.append(f"| {r['metric']} | `{r['baseline']}` | {r['better']} | {r['n']} | {_x(r['mean_delta'], 3)} | "
                 f"{r['wins']}-{r['ties']}-{r['losses']} | {_p(r['k_one_sided'], r['assignments'])} | "
                 f"{_p(r['k_two_sided'], r['assignments'])} |")
    # --------------------------------------------------------------------------------------------- telemetry
    tot = res["calls_total"]
    allb = {k: sum(v[k] for v in tot.values()) for k in ecs.CALL_KEYS}
    tel = res["sol_telemetry"]
    gov = agg.get("sol_governance") or {}
    fb = res.get("final_by_block") or {}
    if fb:
        blocks = sorted({j for by in fb.values() for j in by}, key=int)
        L += ["", "## Where the held-out score comes from: final pass rate per block", "",
              "`R_heldout[last][j]` = held-out task pass rate of block j after the last block (block 1: SQL Convention "
              "A; block 2: SQL Convention B; block 3: API). Per-seed values in seed order, then their mean.", "",
              "| Condition | " + " | ".join(f"block {j} per seed | block {j} mean" for j in blocks) + " |",
              "| :--- | " + " | ".join(":--- | ---:" for _ in blocks) + " |"]
        for c in CONDITIONS:
            cells = []
            for j in blocks:
                v = fb.get(c, {}).get(j, [])
                xs = [x for x in v if x is not None]
                cells.append(", ".join(_x(x, 2) for x in v) + " | " + (_x(sum(xs) / len(xs), 3) if xs else "n/a"))
            L.append(f"| `{c}` | " + " | ".join(cells) + " |")
    L += ["", "## Governance telemetry", "", "| key | value |", "| :--- | :--- |",
          f"| `claude_calls_total` | {res['claude_calls_total']} |",
          f"| `input_tokens_total` | {allb['input_tokens']} |", f"| `output_tokens_total` | {allb['output_tokens']} |",
          f"| `ollama_calls_total` | {allb['ollama_calls']} |",
          f"| `eval_worker_calls_total` | {allb['eval_worker_calls']} |",
          f"| `fresh_eval_draws_total` | {allb['fresh_eval_draws']} |",
          f"| `resume_replays_total` | {allb['resume_replays']} |",
          f"| `tool_use_failures_total` | {allb['tool_use_failures']} |",
          f"| `claude_errors_total` | {allb['errors']} |",
          f"| `voice_c_reviews_total` | {vc['total']['reviews']} |", f"| `voice_c_clear_total` | {vc['total']['clear']} |",
          f"| `voice_c_friction_warning_total` | {vc['total']['friction_warning']} |",
          f"| `voice_c_unavailable_total` | {vc['total']['unavailable']} |",
          f"| `sol_consolidation_ratio` | {ecs._ms(gov.get('consolidation_ratio', {}))} |",
          f"| `sol_routing_accuracy` | {ecs._ms(gov.get('routing_accuracy', {}))} |",
          f"| `sol_mana_peak_tier_max` | {max((t['mana_peak_tier'] or 0) for t in tel.values()) if tel else 'n/a'} |",
          f"| `sol_friction_brake_events_total` | {sum(int(t['friction_brake_events'] or 0) for t in tel.values())} |",
          ""]
    L += ["Per bucket (sums over all seeds):", "", "| Bucket | " + " | ".join(ecs.CALL_KEYS) + " |",
          "| :--- | " + " | ".join("---:" for _ in ecs.CALL_KEYS) + " |"]
    for b, v in tot.items():
        L.append(f"| `{b}` | " + " | ".join(str(v[k]) for k in ecs.CALL_KEYS) + " |")
    L += ["", f"## Sol (`{res['sol']}`) per seed: Voice C, Mana and the Friction Velocity Brake", "",
          "| Seed | complete | Claude calls | wall s | consolidation | routing acc. | promotions | HONEST_NULL | Voice B "
          "dissents | Voice C clear / friction / unavailable | Mana peak / final | brake events | verified generalizations "
          "| SQL rules |", "| :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :--- | :--- | ---: | ---: "
          "| ---: |"]
    st = {str(s["seed"]): s for s in status}
    for s, t in tel.items():
        v = vc["per_seed"].get(s, {})
        L.append(f"| {s} | {st[s]['complete']} | {st[s]['live_calls']} | {st[s]['wall_s']} | "
                 f"{_x(t['consolidation_ratio'], 3)} | {_x(t['routing_accuracy'], 3)} | {t['promotions']} | "
                 f"{t['HONEST_NULL']} | {t['voice_b_dissents']} | {v.get('clear', 0)} / {v.get('friction_warning', 0)} / "
                 f"{v.get('unavailable', 0)} | {t['mana_peak_tier']} / {t['mana_final_tier']} | "
                 f"{t['friction_brake_events']} | {t['verified_generalizations']} | {t['sql_rules_learned']} |")
    L += ["", "Held-out channel into Sol's training and training misroutes. A held-out verification draw re-runs the "
          "worker on a promoted task's held-out cases during training; its pass/fail bit reaches no prompt, but each pass "
          "counts toward Mana's tier, and the tier sets Sol's candidates per failure (1 at Tier 0, 2 above), so "
          "held-out outcomes can change Sol's training path. The baselines have no such channel.", "",
          "| Seed | held-out verification draws | passed | Tier-1 multi-candidate steps | training misroutes (task: true "
          "family -> cartridge owner) |", "| :--- | ---: | ---: | ---: | :--- |"]
    for s_, t in tel.items():
        mis = "; ".join(f"`{m['task_id']}` block {m['block']}: {m['true_family']} -> {m['predicted_owner']}"
                        for m in t.get("training_misroutes", [])) or "none"
        L.append(f"| {s_} | {t.get('heldout_verification_draws')} | {t.get('heldout_verification_passed')} | "
                 f"{t.get('tier1_multi_candidate_steps')} | {mis} |")
    L += ["", "Mana tier trajectory per seed (one entry per Sol training step and per end-of-block jubilee):", ""]
    for s, t in tel.items():
        L.append(f"- seed {s}: tiers {t['mana_tiers']}; tier transitions "
                 f"{[(x.get('task_id'), x.get('from'), x.get('to'), x.get('state')) for x in t['mana_tier_transitions']]}; "
                 f"friction kinds {json.dumps(t['friction_kinds'], sort_keys=True)}; `friction_brake_engaged` rows "
                 f"{t['friction_brake_engaged_rows']}")
    # --------------------------------------------------------------------------------------------- interpretation
    L += ["", "## Interpretation (generated from the numbers above)", ""]
    for line in interpretation(res):
        L.append(f"- {line}")
    L += ["", "## Data-driven disclosures", ""]
    for d in res.get("disclosures", []):
        L.append(f"- {d}")
    L.append("")
    return "\n".join(L)


def interpretation(res: Mapping[str, Any]) -> list[str]:
    pa = res["paired"]
    n = pa["n_seeds"]
    out: list[str] = []
    if n == 0:
        return ["No seed completed all four conditions, so no paired statistic exists."]
    out.append(f"{n} complete paired seed(s) ({pa['seeds_paired']}); each seed ran all four conditions in one harness "
               "on the same task stream, sharing one fresh R[0] draw, at one commit.")
    out.append(f"With n = {n}, the smallest attainable exact p is {_p(1, 1 << n)} one-sided and {_p(2, 1 << n)} "
               f"two-sided{'; a two-sided p below 0.05 is therefore unattainable' if 2 / (1 << n) >= ALPHA else ''}.")
    thr = pa["bonferroni_threshold"]
    out.append(f"{pa['n_contrasts']} contrasts were computed (6 metrics x 3 baselines); a Bonferroni family-wise "
               f"threshold of 0.05 / {pa['n_contrasts']} = {thr:.5f} "
               + ("lies below the smallest attainable p, so no contrast can survive family-wise correction. "
                  if thr < pa["min_p_one_sided"] else "is attainable. ")
               + "Every p-value below is uncorrected.")
    for base in BASELINES:
        r = next(x for x in pa["contrasts"] if x["metric"] == "A_heldout" and x["baseline"] == base)
        out.append(f"A_heldout vs `{base}`: mean delta {_x(r['mean_delta'], 3)}, W-T-L {r['wins']}-{r['ties']}-"
                   f"{r['losses']}, p one-sided {_p(r['k_one_sided'], r['assignments'])}, p two-sided "
                   f"{_p(r['k_two_sided'], r['assignments'])}.")
    nominal = [x for x in pa["contrasts"] if x["n"] and x["p_one_sided"] < ALPHA]
    out.append("Contrasts with an uncorrected one-sided p below 0.05: "
               + ("; ".join(f"{x['metric']} vs `{x['baseline']}` ({_p(x['k_one_sided'], x['assignments'])}, "
                            f"W-T-L {x['wins']}-{x['ties']}-{x['losses']})" for x in nominal) if nominal else "none")
               + ". These are nominal, one-sided and uncorrected; they are not claims of statistical significance.")
    worse = [x for x in pa["contrasts"] if x["n"] and x["losses"] > x["wins"]]
    out.append("Contrasts where Sol lost on more seeds than it won: "
               + ("; ".join(f"{x['metric']} vs `{x['baseline']}` (W-T-L {x['wins']}-{x['ties']}-{x['losses']}, "
                            f"mean delta {_x(x['mean_delta'], 3)})" for x in worse) if worse else "none") + ".")
    ties = [x for x in pa["contrasts"] if x["n"] and x["ties"] == x["n"]]
    if ties:
        out.append("Contrasts tied on every seed (no information): "
                   + "; ".join(f"{x['metric']} vs `{x['baseline']}`" for x in ties) + ".")
    return out


def disclosures(res: Mapping[str, Any], per_seed: Sequence[Mapping[str, Any]]) -> list[str]:
    agg = res["aggregate"]
    out = []
    if agg["seeds_partial"]:
        out.append(f"Partial seeds (excluded from every mean, SD and paired test): {agg['seeds_partial']}.")
    for name, a in res["audits"].items():
        if not a["ok"]:
            out.append(f"Audit `{name}` did NOT pass; see the Audits table.")
    out.extend(ecs._vacuity(agg, per_seed))
    fb = res.get("final_by_block") or {}
    learners = [c for c in CONDITIONS if c != "frozen_seed" and c in fb]
    for j in sorted({j for c in learners for j in fb[c]}, key=int):
        cols = [fb[c][j] for c in learners]
        if cols and all(col == cols[0] for col in cols):
            out.append(f"Block {j}: every learning condition ({', '.join(f'`{c}`' for c in learners)}) ended with the "
                       f"same held-out pass rate in every seed ({', '.join(_x(x, 2) for x in cols[0])}), so block {j} "
                       "contributes nothing to any paired A_heldout difference between them; those differences come "
                       "from the other blocks.")
    gaps = [r["metrics"][c]["overfit_gap"] for r in per_seed if r.get("complete") for c in CONDITIONS
            if c in r.get("metrics", {})]
    if gaps and all(g == 0 for g in gaps):
        out.append("`overfit_gap` is 0 in every condition x seed cell (A_diagnostic and A_heldout are scored on the same "
                   "evaluation draw); its paired contrasts carry no information.")
    out.append("The paired design shares each seed's task stream and its one R[0] draw across conditions; the "
               "remaining draws (training, distillation, routing, review, evaluation) are independent per condition, "
               "so the variance of each paired difference still contains worker sampling noise.")
    out.append(f"`{SOL}` makes more Claude calls than the baselines (router, distiller, Opus Voice B, held-out "
               "verification draws for Mana); the comparison is of learning outcomes, not of cost.")
    tel = res.get("sol_telemetry") or {}
    draws = sum(int(t.get("heldout_verification_draws") or 0) for t in tel.values())
    passed = sum(int(t.get("heldout_verification_passed") or 0) for t in tel.values())
    multi = {s_: t.get("tier1_multi_candidate_steps") for s_, t in tel.items() if t.get("tier1_multi_candidate_steps")}
    out.append(f"Held-out outcomes reached `{SOL}`'s training, though no prompt: Mana's held-out verification draws "
               f"({draws} over the seeds, {passed} passed) re-run the worker on a promoted task's held-out cases, each "
               "pass counts toward Mana's tier, and the tier sets the candidates per failure (1 at Tier 0, 2 above). "
               f"Tier-1 multi-candidate steps per seed: {multi or 'none'}. The draw shares the held-out pool with the "
               "final evaluation (as in Phase 6), so for this condition the held-out suite is not untouched by learning; "
               "the baselines have no such channel.")
    prov = res["provenance"]
    if prov.get("git_dirty") is False and len(prov.get("seed_commits") or []) == 1:
        out.append("The metrics, the direction of each test, the baselines and the sign-flip test were fixed in code "
                   "committed before the run (the `commit_sha` above, clean tree); none of them was changed after the "
                   "results were seen.")
        ev = prov.get("evidence_commit")
        if ev and ev != prov.get("commit_sha"):
            out.append(f"This document was re-rendered after the run (`evidence_commit` {str(ev)[:7]}, numbers read from "
                       f"the same per-seed files). Descriptive sections added by rendering changes after the run "
                       f"was seen: {', '.join(POST_RUN_SECTIONS)}. They change no metric, test, direction or baseline.")
    else:
        out.append("This run was NOT made from one clean commit (`git_dirty` or several `seed_commits`), so it cannot "
                   "show that the analysis was fixed before the results were seen.")
    out.append("Conventions are synthetic house conventions modelled on BIRD (SQL drift) and BFCL (stateful tool "
               "calling); no BIRD / BFCL data is used.")
    return out


# ============================================================================================== running
def preflight_live(ollama_model: str, ollama_host: str) -> dict[str, Any]:
    """``claude auth status`` must report ``loggedIn: true`` and Ollama must serve the Voice C model."""
    from mercury.claude_adapter import resolve_claude_cli
    from mercury.ollama_adapter import OllamaAdapter
    cli = resolve_claude_cli()
    proc = subprocess.run([cli, "auth", "status"], capture_output=True, timeout=60, check=False)
    try:
        logged = bool(json.loads(proc.stdout.decode("utf-8", "replace")).get("loggedIn"))
    except ValueError:
        logged = False
    info = OllamaAdapter(ollama_model, host=ollama_host).probe()
    return {"claude_logged_in": logged, "ollama_ok": bool(info and info.get("digest")),
            "ollama_digest": (info or {}).get("digest")}


def _child_cmd(out: str, seed: int, a: argparse.Namespace) -> list[str]:
    cmd = [sys.executable, "-X", "utf8", os.path.abspath(ecs.__file__), "--live" if a.live else "--mock",
           "--seeds", str(seed), "--no-aggregate", "--out", out, "--max-calls-per-seed", str(a.max_calls_per_seed),
           "--conditions", ",".join(CONDITIONS), "--timeout", str(a.timeout), "--model", a.model, "--effort", a.effort,
           "--referee-model", a.referee_model, "--referee-effort", a.referee_effort, "--router-model", a.router_model,
           "--router-effort", a.router_effort, "--ollama-model", a.ollama_model, "--ollama-host", a.ollama_host]
    if a.resume:
        cmd.append("--resume")
    if a.allow_dirty:
        cmd.append("--allow-dirty")
    return cmd


def run_children(out: str, seeds: Sequence[int], a: argparse.Namespace) -> dict[int, int]:
    """One child process per seed, at most ``a.jobs`` at a time; each child writes its own checkpoint and results."""
    codes: dict[int, int] = {}
    pending = list(seeds)
    running: list[tuple[int, Any, subprocess.Popen[bytes]]] = []
    while pending or running:
        while pending and len(running) < max(1, a.jobs):
            k = pending.pop(0)
            logf = open(os.path.join(out, f"seed_{k}.log"), "a", encoding="utf-8")  # noqa: SIM115
            running.append((k, logf, subprocess.Popen(_child_cmd(out, k, a), stdout=logf, stderr=subprocess.STDOUT)))
        k, logf, p = running.pop(0)
        codes[k] = p.wait()
        logf.close()
    return codes


def _parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--live", action="store_true", help="real blind claude -p calls + local Ollama Voice C")
    mode.add_argument("--mock", action="store_true", help="deterministic NON-LIVE MockBrain (plumbing only)")
    mode.add_argument("--evidence-only", action="store_true", help="re-render from an existing --out directory")
    ap.add_argument("--seeds", default=",".join(map(str, SEEDS)))
    ap.add_argument("--jobs", type=int, default=5, help="seed child processes at a time (1 = in-process, sequential)")
    ap.add_argument("--max-calls-per-seed", type=int, default=DEFAULT_MAX_CALLS)
    ap.add_argument("--out", default=DEFAULT_OUT)
    ap.add_argument("--doc", default=None, help="write the evidence markdown here (repo-relative or absolute)")
    ap.add_argument("--resume", action="store_true")
    ap.add_argument("--allow-dirty", action="store_true")
    ap.add_argument("--timeout", type=float, default=ecs.DEFAULT_TIMEOUT_S)
    ap.add_argument("--model", default=ecs.DEFAULT_MODEL)
    ap.add_argument("--effort", default="low")
    ap.add_argument("--referee-model", default="opus")
    ap.add_argument("--referee-effort", default="medium")
    ap.add_argument("--router-model", default=ecs.DEFAULT_MODEL)
    ap.add_argument("--router-effort", default="low")
    ap.add_argument("--ollama-model", default=ecs.DEFAULT_OLLAMA_MODEL)
    ap.add_argument("--ollama-host", default=ecs.DEFAULT_OLLAMA_HOST)
    return ap


def main(argv: Sequence[str] | None = None) -> int:
    a = _parser().parse_args(argv)
    raw_argv = list(argv if argv is not None else sys.argv[1:])
    out = os.path.abspath(a.out)
    seeds = [int(s) for s in a.seeds.split(",") if s.strip()]
    if not seeds or len(set(seeds)) != len(seeds):
        print("--seeds must list distinct seeds", file=sys.stderr)
        return 2
    sha, dirty = _git_head()
    if a.live and dirty and not a.allow_dirty:
        print("refusing a live run from a dirty working tree (commit first)", file=sys.stderr)
        return 2
    started = utc_stamps()
    os.makedirs(out, exist_ok=True)
    pre: dict[str, Any] = {}
    if a.live:
        pre = preflight_live(a.ollama_model, a.ollama_host)
        if not (pre["claude_logged_in"] and pre["ollama_ok"]):
            print(f"live preflight failed: {pre}", file=sys.stderr)
            return 2
    t0 = time.monotonic()
    if not a.evidence_only:
        if a.jobs > 1 and len(seeds) > 1:
            codes = run_children(out, seeds, a)
            print(f"seed processes finished: {codes}", flush=True)
        else:
            ecs.run_seeds(out, seeds, live=a.live, max_calls=a.max_calls_per_seed, timeout_s=a.timeout,
                          model=a.model, effort=a.effort, referee_model=a.referee_model,
                          referee_effort=a.referee_effort, router_model=a.router_model,
                          router_effort=a.router_effort, ollama_model=a.ollama_model, ollama_host=a.ollama_host,
                          resume=a.resume, conditions=list(CONDITIONS), git_commit=sha, git_dirty=dirty)
    per_seed = ecs.load_seed_results(out, seeds)
    live = bool(per_seed) and all(r.get("live") for r in per_seed)
    prov: dict[str, Any] = {
        "commit_sha": per_seed[0]["git_commit"] if per_seed else sha,
        "git_dirty": any(bool(r.get("git_dirty")) for r in per_seed) if per_seed else dirty,
        "seed_commits": sorted({r["git_commit"] for r in per_seed}),
        "argv": "python -X utf8 benchmarks/paired_confirmatory_v1.py " + " ".join(raw_argv),
        "python_version": sys.version.split()[0], "claude_version": ecs._claude_version(live),
        "worker_model": a.model, "referee_model": a.referee_model, "router_model": a.router_model,
        **ecs._ollama_info(a.ollama_model, a.ollama_host, live), "out_dir": out,
        "max_calls_per_seed": a.max_calls_per_seed, "jobs": a.jobs, "started_utc": started["utc"],
        "finished_utc": max((r["finished"]["utc"] for r in per_seed), default=started["utc"]),
        "finished_sast": max((r["finished"]["sast"] for r in per_seed), default=started["sast"]),
        **({"preflight": pre} if pre else {}),
    }
    top = os.path.join(out, "results.json")
    if a.evidence_only and os.path.isfile(top):
        with open(top, encoding="utf-8") as fh:
            run_prov = json.load(fh).get("provenance") or {}
        if run_prov:                             # keep the RUN's provenance; record the regeneration separately
            prov = {**run_prov, "evidence_regenerated_utc": started["utc"], "evidence_argv": prov["argv"],
                    "evidence_commit": sha, "evidence_git_dirty": dirty}
    res = build_results(out, seeds, per_seed, prov)
    res["disclosures"] = disclosures(res, per_seed)
    res["wall_s"] = round(time.monotonic() - t0, 1)
    with open(top, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(res, fh, indent=2, sort_keys=True, ensure_ascii=False, default=repr)
        fh.write("\n")
    with open(top, encoding="utf-8") as fh:      # render from the file on disk, not from memory
        doc = render_evidence(json.load(fh))
    if a.doc:
        path = a.doc if os.path.isabs(a.doc) else os.path.join(os.path.dirname(os.path.dirname(
            os.path.abspath(__file__))), a.doc)
        with open(path, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(doc)
    print(json.dumps({"seeds_complete": res["aggregate"]["seeds_complete"], "audits": {
        k: v["ok"] for k, v in res["audits"].items()}, "claude_calls": res["claude_calls_total"]}))
    ok = len(res["aggregate"]["seeds_complete"]) == len(seeds) and all(v["ok"] for v in res["audits"].values())
    return 0 if ok else 3


if __name__ == "__main__":
    raise SystemExit(main())
