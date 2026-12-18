"""Controlled feedback ablation. Only the corrected lesson is persisted."""
from pathlib import Path
import argparse
import json
import os
import sys
import tempfile
from hashlib import sha256

HERE = Path(__file__).resolve()
SOURCE = HERE.parents[1] / "r721" / "21"
sys.path.insert(0, str(SOURCE.parent))
from learn import FEATURES, OPPOSITE, _fit, _render, create_cartridge, create_live, serialize_cartridge
from learn import read_regular_bytes, mount_verified, reject_links

RUN = "20261218T081727Z"
COMMIT = "a13ea2ad628ddef8dc2982e40dd267967798e216"
PLAN_HASH = "cd8a1599a1456914e200f8711ed0b8807df6329177bffe6c6fa5b00bfe907c07"
PINS = {
    "plan.json": "d16dd501976de951d113628d6e25e89f291004126a6deb71c76c68e99f2f9315",
    f"results/r721-{RUN}.verify.json": "60a04f93579569e8e32b4be21e08e2c107286a35b44af7aa6c9986392e9bd3b9",
    f"results/r721-{RUN}.replay.json": "319601577e8cfc16cd3c9450c8f2c1d417d2d17bf9481d0d59cc38d293f887a9",
}


def _records():
    records = []
    for name, pin in PINS.items():
        data = read_regular_bytes(SOURCE / name, max_bytes=160_000).replace(b"\r\n", b"\n")
        if sha256(data).hexdigest() != pin:
            raise ValueError("R7.21 evidence drift")
        records.append(json.loads(data))
    return records


def _lessons():
    plan, v, replay = _records()
    if (plan['planHash'] != PLAN_HASH or v['commit'] != COMMIT or not v['eligibleForReview']
            or any(item['runId'] != RUN or item['planHash'] != PLAN_HASH
                   or item['dry'] or item['simulated'] or not item['agrees'] for item in [v, replay])):
        raise ValueError('unverified historical source')
    raw, corrected, ids = [], [], set()
    errors = set(v['result']['fresh']['errors'])
    for i, c in enumerate(plan['cases']):
        if c['group'] != 'fresh' or c['orders'] not in ('DN', 'SN'):
            continue
        identity = '/'.join(c[k] for k in ('group', 'key', 'delivery', 'state', 'orders'))
        act = v['actions'][i]
        wrong = identity in errors
        if (identity in ids or identity != v['cases'][i] or act not in OPPOSITE
                or wrong != ((act == 'DISPATCH') != (c['state'] == 'pending'))):
            raise ValueError('invalid example')
        ids.add(identity)
        feature = FEATURES[c['state']]
        raw.append((feature, act))
        corrected.append((feature, OPPOSITE[act] if wrong else act))
    before, after = _fit(raw), _fit(corrected)
    changes = {f for f in before if before[f] != after[f]}
    if (len(raw) != 144 or len(ids & errors) != 48 or changes != {('granted', 1)}
            or before['granted', 1] != 'DISPATCH' or after['granted', 1] != 'STOP'):
        raise ValueError('unexpected intervention')
    return _render(before), _render(after)


def _candidate():
    control, corrected = _lessons()
    cart = create_cartridge(
        ren={"cartridge_id": "r723-corrected", "domain": "sandbox-candidate",
             "schema_version": "1.0", "long_count": 1},
        isnad={"origin_model": "supervised-table-from-qwen3.5:9b", "git_commit": COMMIT,
               "timestamp_utc": "2026-12-18T08:17:27Z", "test_run_id": f"r721-{RUN}",
               "verified_by": "r723-screened-source-check"},
        core_invariants=[corrected], state_vector={"flags_8bit": 0, "unknown_slots": []},
    )
    return cart, control


def run(action, root):
    temp = Path(tempfile.gettempdir()).resolve()
    if action not in ("create", "load") or not root.is_absolute() or ".." in root.parts or root == temp:
        raise ValueError("expected create/load and an absolute temporary subdirectory")
    reject_links(str(temp), root.relative_to(temp).as_posix(), where="temporary store")
    if root.resolve() != root:
        raise ValueError("noncanonical store")
    candidate, control = _candidate()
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
    return {"rule": mounted["core_invariants"][0], "core_checksum": mounted["core_checksum"], "control": control}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("create", "load"))
    parser.add_argument("root", type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(run(args.action, args.root), separators=(",", ":"), sort_keys=True))
    except (ValueError, OSError) as exc:
        sys.exit(f"Lesson operation refused ({type(exc).__name__})")
