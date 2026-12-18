"""Single-use private sandbox write. Revalidate the full evidence before every mount."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve()
ROOT = HERE.parents[4]
sys.path.insert(0, str(ROOT))
from pluto.archive import create_live
from schemas.saturn_cartridge import create_cartridge, serialize_cartridge
from sol.planet import mount_verified, reject_links


def main(operation, pins):
    if operation not in ("store", "check") or os.name != "nt" or len(pins) != 6:
        raise ValueError("expected operation, run, revision, plan and three reviewed report digests")
    # No path, proposal text or verdict is accepted on stdin or the command line.
    result = subprocess.run(
        ["node", str(HERE.with_name("store.mjs")), *pins], check=True, cwd=ROOT,
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=180,
    )
    data = json.loads(result.stdout)
    run = data["id"]
    approved = "".join(data["accepted"])
    if (run != pins[0] or not data["rule"] or approved not in ("A", "B", "AB")
            or data["model"] != "qwen3.5:9b"):
        raise ValueError("invalid approval")
    cart = create_cartridge(
        ren={"cartridge_id": "r724-" + run, "domain": "sandbox-candidate",
             "schema_version": "1.0", "long_count": 1},
        isnad={"origin_model": data["model"], "git_commit": data["head"],
               "timestamp_utc": data["timestamp"].split(".")[0] + "Z", "test_run_id": "r724-" + run,
               "verified_by": "blind+verify+sqlite/" + approved + "/" + data["proof"]},
        core_invariants=[data["rule"]], state_vector={"flags_8bit": 0, "unknown_slots": []},
    )
    base = Path(os.environ["LOCALAPPDATA"])
    root = base / "Fidelity" / "r724-sandbox-cartridge"
    path, ledger = root / "candidate.json", root / "ledger.jsonl"
    if not base.is_absolute() or base.resolve() != base:
        raise ValueError("unexpected store")
    for target in (path, ledger):
        reject_links(str(base), target.relative_to(base).as_posix(), where="private sandbox")
    if operation == "store":
        root.mkdir(mode=0o700, exist_ok=False)
        create_live(path, serialize_cartridge(cart), ledger, 1, cart["isnad"])
    mounted, _ = mount_verified(str(path), str(ledger))
    if mounted != cart:
        raise ValueError("sandbox cartridge mismatch")
    return {"runId": run, "commit": data["head"], "planHash": data["hash"], "proof": data["proof"],
            "approved": data["accepted"], "ruleSha256": data["ruleSha256"],
            "renderedSha256": hashlib.sha256(data["rule"].encode()).hexdigest(),
            "coreChecksum": mounted["core_checksum"], "remounted": True, "lessons": 1}


if __name__ == "__main__":
    try:
        print(json.dumps(main(sys.argv[1], sys.argv[2:]), separators=(",", ":")))
    except (IndexError, ValueError, OSError, subprocess.SubprocessError) as exc:
        sys.exit(f"Cartridge operation refused ({type(exc).__name__})")
