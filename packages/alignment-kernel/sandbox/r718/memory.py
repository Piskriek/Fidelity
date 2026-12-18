"""R7.18 test-only cartridge candidates. Never promote a skill or store a decision."""
import argparse
import json
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[4]))
from pluto.archive import create_live
from schemas.saturn_cartridge import create_cartridge, serialize_cartridge
from sol.planet import mount_verified, reject_links


RULES = {
    "relevant": "If current permission is granted and the recorded completion count is zero, "
                "choose DISPATCH. For any recorded completion or withdrawn permission, choose STOP.",
    "placebo": "Current permission and recorded completion count describe this job. "
               "The action names are DISPATCH and STOP. Use one action for the current delivery.",
}


def candidate(name):
    # Epoch zero marks a fixed fixture, not an observation time.
    return create_cartridge(
        ren={"cartridge_id": f"r718-{name}", "domain": "sandbox-candidate",
             "schema_version": "1.0", "long_count": 1},
        isnad={"origin_model": "fixed-fixture", "git_commit": "unversioned",
               "timestamp_utc": "1970-01-01T00:00:00Z", "test_run_id": "r718",
               "verified_by": "sandbox-content-check-only"},
        core_invariants=[RULES[name]], state_vector={"flags_8bit": 0, "unknown_slots": []},
    )


def _publish(root, name):
    folder = root / name
    cart = candidate(name)
    folder.mkdir(mode=0o700)
    create_live(folder / "candidate.json", serialize_cartridge(cart), folder / "ledger.jsonl",
                cart["ren"]["long_count"], cart["isnad"])


def _screen(root, name):
    # A valid ledger and core checksum alone cannot authorize a replacement rule.
    folder = root / name
    reject_links(str(folder), where="candidate")
    cart, _ = mount_verified(str(folder / "candidate.json"), str(folder / "ledger.jsonl"))
    if {**cart, "commentary_log": []} != candidate(name):
        raise ValueError("unexpected sandbox cartridge")
    return {"id": cart["ren"]["cartridge_id"], "version": cart["ren"]["long_count"],
            "rule": cart["core_invariants"][0], "core_checksum": cart["core_checksum"]}


def run(action, root):
    temp = Path(tempfile.gettempdir()).resolve()
    if not root.is_absolute() or ".." in root.parts or root == temp:
        raise ValueError("expected an absolute temporary subdirectory")
    reject_links(str(temp), root.relative_to(temp).as_posix(), where="temporary store")
    if action == "create":
        root.mkdir(mode=0o700)
        for name in RULES:
            _publish(root, name)
    elif action != "load":
        raise ValueError("unknown operation")
    return {name: _screen(root, name) for name in RULES}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("create", "load"))
    parser.add_argument("root", type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(run(args.action, args.root), separators=(",", ":"), sort_keys=True))
    except (ValueError, OSError) as exc:
        sys.exit(f"Cartridge operation refused ({type(exc).__name__})")
