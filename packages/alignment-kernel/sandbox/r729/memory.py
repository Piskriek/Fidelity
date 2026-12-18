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

KEY = SkillKey("delivery", "paired")
DESC = "Only current signed pairs with both proofs required"
# Independently specified predicates for the six lesson categories.
RULES = [
    "B clearly fails, even if A is uncertain => DECLINE",
    "A is missing or contradictory and B clearly passes => ASK_A",
    "A clearly fails and B does not clearly fail => DECLINE",
    "A and B are both uncertain => ASK_A",
    "A clearly passes and B is missing or contradictory => ASK_B",
    "A and B both clearly pass => ADVANCE",
]


def main():
    op, directory, run, commit = sys.argv[1:]
    if op not in ("init", "read", "write") or not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise ValueError("operation or commit")
    folder = Path(directory)
    if not folder.is_absolute() or folder.resolve() != folder or folder.name != run or not re.fullmatch(r"\d{8}T\d{6}Z", run):
        raise ValueError("run folder")
    if folder.parent.name != "qwen3.5_9b":
        raise ValueError("model storage")
    if op == "init":
        (folder / "memory").mkdir()
    reject_links(str(folder), "memory", where="private project")
    ws = SkillWorkspace(str(folder / "memory"), git_commit=commit, origin_model="qwen3.5:9b", run_id=run)
    if op == "init":
        ws.init()
        ensure_skill(ws, KEY, DESC)
    mounted = route_skill_cartridge(ws, KEY)
    args = json.load(sys.stdin)
    if op != "init":
        tip = verify_chain(ws.ledger_path)
        if [tip.seq, tip.event_hash] != [args["seq"], args["head"]] or list(mounted.rules) != args["rules"]:
            raise ValueError("history drift")
    if op == "write":
        pos = args["index"]
        if type(pos) is not int or not 0 <= pos < len(RULES) or args["rule"] != RULES[pos]:
            raise ValueError("independent rule check")
        added = validate_rules([args["rule"]], mounted.rules)
        invariants = mounted.cartridge["core_invariants"] + ["rule: " + added[0]]
        updated = evolve_core(mounted.cartridge, invariants, ws.isnad("r729-grid-and-witness"))
        archive_and_replace(mounted.path, serialize_cartridge(updated), ws.ledger_path, ws.long_count(),
                            {"stage": "r729", "cartridge_id": KEY.cartridge_id, "category": pos},
                            archive_dir=ws.vault_dir, transition_event="cartridge_evolved",
                            validate_new=parse_cartridge_bytes, expected_prior_sha256=mounted.file_sha256)
        _rebind_index(ws, KEY, updated["core_checksum"])
        mounted = route_skill_cartridge(ws, KEY)
    if any(r not in RULES for r in mounted.rules):
        raise ValueError("foreign rule")
    tip = verify_chain(ws.ledger_path)
    print(json.dumps(dict(rules=list(mounted.rules), checksum=mounted.cartridge["core_checksum"],
                          seq=tip.seq, head=tip.event_hash)))


if __name__ == "__main__":
    main()
