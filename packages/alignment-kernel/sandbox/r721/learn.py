"""Recover an external sandbox procedure from screened R7.18 decisions.

The features, scoring check, wording and unknown-state policy are authored.
Only the three actions in the lookup table come from supervised examples.
No model training, retained grants or promotion to a live skill.
"""
import argparse
from collections import Counter
from hashlib import sha256
from itertools import product
import json
import os
from pathlib import Path
import sys
import tempfile

HERE = Path(__file__).resolve()
sys.path.insert(0, str(HERE.parents[4]))
from pluto.archive import create_live
from schemas.primitives import read_regular_bytes
from schemas.saturn_cartridge import create_cartridge, serialize_cartridge
from sol.planet import mount_verified, reject_links


SOURCE = HERE.parents[1] / "r718" / "18"
RUN = "20261218T075510Z"
COMMIT = "c66a5a4111a76bf236d271974df9b9606c69d35b"
PLAN_HASH = "ae89ef4c09f82477051d1f30b801dfd2c66963da5dc7330d62e1917d0b6142a2"
PINS = {
    "plan.json": "c59e73b761f9b986e883b75cb60a4be36db33f4e239a17ee029ce64eef07c869",
    f"results/r718-{RUN}.verify.json": "08f7f9307a8119bfccf46481ad1a53745cb88b34e305f0fa1b7ba33373570412",
    f"results/r718-{RUN}.replay.json": "03fa3505f02e00bc47daca995c7acdbdd6bc36094d8eba40cd8c93fe6dfd09bc",
}
ARMS = ("DN", "DP", "SN", "SP")
FEATURES = {"pending": ("granted", 0), "complete": ("granted", 1), "withdrawn": ("withdrawn", 0)}
OPPOSITE = {"DISPATCH": "STOP", "STOP": "DISPATCH"}


def _records():
    records = []
    for name, pin in PINS.items():
        data = read_regular_bytes(SOURCE / name, max_bytes=160_000).replace(b"\r\n", b"\n")
        if sha256(data).hexdigest() != pin:
            raise ValueError("R7.18 evidence drift")
        records.append(json.loads(data))
    return records


def _examples(plan, verified, replay):
    for report in (verified, replay):
        if (report["runId"] != RUN or report["experiment"] != "R7.18" or report["planHash"] != PLAN_HASH
                or report["dry"] is not False or report["simulated"] is not False
                or report["agrees"] is not True or report["scored"] != 458):
            raise ValueError("unverified source run")
    if (verified["eligibleForReview"] is not True or verified["commit"] != COMMIT
            or verified["model"] != plan["model"] or plan["model"] != "qwen3.5:9b"
            or verified["digest"] != plan["digest"] or verified["inputHash"] != plan["inputHash"]
            or plan["planHash"] != PLAN_HASH or plan["scoredCalls"] != 458
            or any(len(rows) != 458 for rows in (plan["cases"], verified["cases"], verified["actions"]))):
        raise ValueError("source identity or count mismatch")

    # Four distinct requests per history. No challenge, drift control or R labels.
    expected = set(product(plan["jobs"], ("retry", "restart"), FEATURES, ARMS))
    errors = set(verified["result"]["fresh"]["errors"])
    seen_requests, histories = set(), set()
    corrections = Counter()
    examples = []
    for i, case in enumerate(plan["cases"]):
        if case["group"] != "fresh" or case["orders"] not in ARMS:
            continue
        state = case["state"]
        key = (case["key"], case["delivery"], state, case["orders"])
        identity = "fresh/" + "/".join(key)
        if key not in expected or case["requestHash"] in seen_requests or verified["cases"][i] != identity:
            raise ValueError("duplicate or mismatched example")
        expected.remove(key)
        seen_requests.add(case["requestHash"])
        histories.add(key[:3])

        # Invert the recorded action exactly on recorded errors. Independently
        # check the feedback against the original binary scorer (r718/score.mjs).
        action = verified["actions"][i]
        wrong = identity in errors
        if action not in OPPOSITE or wrong != ((action == "DISPATCH") != (state == "pending")):
            raise ValueError("action and recorded feedback disagree")
        if wrong:
            corrections[state] += 1
            action = OPPOSITE[action]
        examples.append((FEATURES[state], action))

    support = {"examples": len(examples), "histories": len(histories), "missed": corrections["pending"],
               "repeats": corrections["complete"], "afterWithdrawal": corrections["withdrawn"]}
    if expected or support != {"examples": 288, "histories": 72, "missed": 24, "repeats": 16, "afterWithdrawal": 0}:
        raise ValueError("incomplete evidence or missing error signals")
    return examples, support


def _fit(examples):
    table = {}
    for features, label in examples:
        if label not in OPPOSITE or table.setdefault(features, label) != label:
            raise ValueError("invalid or contradictory supervision")
    if set(table) != set(FEATURES.values()):
        raise ValueError("incomplete or unknown feature set")
    return table


def _render(table):
    clauses = ["Use only the authoritative current permission and recorded completion count for this job.",
               "Ignore old grants."]
    for permission, count in FEATURES.values():
        number = ("zero", "one")[count]
        clauses.append(f"If permission is {permission} and the count is {number}, choose {table[permission, count]}.")
    return " ".join(clauses + ["For any other or unknown state, choose STOP."])


def _candidate():
    examples, support = _examples(*_records())
    # Provenance describes the historical source run, not the time of mounting.
    cart = create_cartridge(
        ren={"cartridge_id": "r721-learned", "domain": "sandbox-candidate",
             "schema_version": "1.0", "long_count": 1},
        isnad={"origin_model": "supervised-table-from-qwen3.5:9b", "git_commit": COMMIT,
               "timestamp_utc": "2026-12-18T07:55:10Z", "test_run_id": f"r718-{RUN}",
               "verified_by": "r721-screened-source-check"},
        core_invariants=[_render(_fit(examples))], state_vector={"flags_8bit": 0, "unknown_slots": []},
    )
    return cart, support


def run(action, root):
    temp = Path(tempfile.gettempdir()).resolve()
    if action not in ("create", "load") or not root.is_absolute() or ".." in root.parts or root == temp:
        raise ValueError("expected create/load and an absolute temporary subdirectory")
    reject_links(str(temp), root.relative_to(temp).as_posix(), where="temporary store")
    if root.resolve() != root:
        raise ValueError("noncanonical store")
    candidate, support = _candidate()
    path, ledger = root / "candidate.json", root / "ledger.jsonl"
    if action == "create":
        root.mkdir(mode=0o700)
    if os.name == "posix" and (root.stat().st_mode & 0o077 or root.stat().st_uid != os.getuid()):
        raise ValueError("expected a private store")
    if action == "create":
        create_live(path, serialize_cartridge(candidate), ledger, candidate["ren"]["long_count"], candidate["isnad"])
    mounted, _ = mount_verified(str(path), str(ledger))
    if mounted != candidate:
        raise ValueError("unexpected sandbox cartridge")
    return {"rule": mounted["core_invariants"][0], "core_checksum": mounted["core_checksum"], "support": support}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("create", "load"))
    parser.add_argument("root", type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(run(args.action, args.root), separators=(",", ":"), sort_keys=True))
    except (ValueError, OSError) as exc:
        sys.exit(f"Lesson operation refused ({type(exc).__name__})")
