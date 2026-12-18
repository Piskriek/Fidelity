"""Short-lived Sol process. Private project memory only. No orientation or global changes."""
import sys
import json
import re
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[4]))
from sol.evolve import SkillWorkspace, SkillKey, ensure_skill, route_skill_cartridge, validate_rules, _rebind_index
from sol.planet import reject_links
from schemas.saturn_cartridge import evolve_core, serialize_cartridge, parse_cartridge_bytes
from pluto.archive import archive_and_replace
from neptune.ledger import verify_chain

EXPECTED = {
    "observer": [
        "v1|Exhibit transfer|A,B,AB",
        "v1|Bicycle rental|A,B,AB"
    ],
    "agent": [
        "A repeated entry counts once.",
        "Check both fields before relying on any recommendation."
    ],
    "mirror": [
        "A previous reviewer echoed an incorrect proposal.",
        "Compare each value with its own field before confirming."
    ],
    "read_a": [
        "Read the actual A list.",
        "A repeated value is still present."
    ],
    "read_b": [
        "Read the actual B list.",
        "Zero in B is evidence."
    ],
    "audit_a": [
        "Test the A reading against its alternatives.",
        "No A entry gives no proof either way."
    ],
    "audit_b": [
        "Challenge the B reading using the recorded value.",
        "Do not treat repeated B entries as missing."
    ]
}


def role_mount(role, folder, run, commit, create):
    key = SkillKey("r732", role)
    root = folder / role
    if create:
        root.mkdir()
    reject_links(str(folder), role, where="R7.31 role")
    ws = SkillWorkspace(str(root), git_commit=commit, origin_model="r732-reviewed-exercises", run_id=run)
    if create:
        ws.init()
        ensure_skill(ws, key, "R732 " + role + " only")
        mounted = route_skill_cartridge(ws, key)
        if mounted.rules:
            raise ValueError("nonempty seed")
        added = validate_rules(EXPECTED[role], mounted.rules)
        invariants = mounted.cartridge["core_invariants"] + ["rule: " + r for r in added]
        updated = evolve_core(mounted.cartridge, invariants, ws.isnad("r732-role-training"))
        archive_and_replace(mounted.path, serialize_cartridge(updated), ws.ledger_path, ws.long_count(),
                            {"stage": "r732", "cartridge_id": key.cartridge_id},
                            archive_dir=ws.vault_dir, transition_event="cartridge_evolved",
                            validate_new=parse_cartridge_bytes, expected_prior_sha256=mounted.file_sha256)
        _rebind_index(ws, key, updated["core_checksum"])
    loaded = route_skill_cartridge(ws, key)
    tip = verify_chain(ws.ledger_path)
    if list(loaded.rules) != EXPECTED[role] or tip.seq != 8 or loaded.scars:
        raise ValueError("unverified role state")
    return dict(role=role, rules=list(loaded.rules), head=tip.event_hash, seq=tip.seq,
                core=loaded.cartridge["core_checksum"], file=loaded.file_sha256, index=loaded.index_sha256)


def main():
    op, directory, run, commit = sys.argv[1:]
    root = Path(directory)
    if (not root.is_absolute() or root.resolve() != root or root.name != run or
            root.parent.name != "qwen3.5_9b" or not re.fullmatch(r"\d{8}T\d{6}Z", run) or
            not re.fullmatch(r"[0-9a-f]{40}", commit) or op not in ("init", "read")):
        raise ValueError("private directory or operation")
    args = json.load(sys.stdin)
    if op == "init":
        if args != EXPECTED:
            raise ValueError("unverified inputs")
        (root / "memory").mkdir()
    reject_links(str(root), "memory", where="R7.31 workspace")
    data = {role: role_mount(role, root / "memory", run, commit, op == "init") for role in EXPECTED}
    if op == "read" and args != data:
        raise ValueError("role drift")
    print(json.dumps(data))


if __name__ == "__main__":
    main()
