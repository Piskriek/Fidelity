"""Fail-closed verification of the frozen Jupiter preflight bundle (read-only).

usage: python -I verify_bundle.py <exported tree root of 8387149>
Exit 0 only if every check passes.
"""
import hashlib
import json
import sys
from pathlib import Path

EXPECT = {
    "experiments/jupiter-preflight/cl4-gates-seal-v3.patch": "e289e7452415fbf7043ecd7f1c7af550b1196f9c34d7a4c782b74429e024948d",
    "experiments/jupiter-preflight/cl4-gates-seal-v2.patch": "325eecac8d89a423125f1b346c36230978e940d022bc9a3ea04e29c1e086bbc0",
    "experiments/jupiter-preflight/cl4-gates-seal.patch": "213722932ea89908f0a55dd071e0ef1edb699e28618aaa16a1760116941048b7",
}
EXPECT_EVENTS = 41
EXPECT_TIP = "1efc1ba035739a28abf6237a8090b311e6883282a75746c82a943dcd6eaaac0b"


def canonical(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")


def sha(b):
    return hashlib.sha256(b).hexdigest()


def main(root):
    root = Path(root)
    fails = []

    def check(ok, msg):
        print(("PASS " if ok else "FAIL ") + msg)
        if not ok:
            fails.append(msg)

    for rel, want in EXPECT.items():
        got = sha((root / rel).read_bytes())
        check(got == want, f"sha256 {rel} = {got}")

    raw = (root / "experiments/jupiter-preflight/evidence.jsonl").read_bytes()
    check(raw.endswith(b"\n"), "evidence.jsonl ends with newline")
    check(b"\r" not in raw, "evidence.jsonl has no CR bytes")
    lines = raw.split(b"\n")[:-1]
    prev, n, art_checked, art_bad = None, 0, 0, []
    for i, line in enumerate(lines, 1):
        row = json.loads(line)
        check(canonical(row) == line, f"event {i} is byte-canonical JSON") if canonical(row) != line else None
        supplied = row.pop("event_sha256")
        ok = row.get("sequence") == i and row.get("previous_event_sha256") == prev and sha(canonical(row)) == supplied
        if not ok:
            check(False, f"event {i} chain link (seq={row.get('sequence')})")
        for a in row.get("artifacts", []):
            p = root / a["path"]
            if p.exists():
                art_checked += 1
                d = p.read_bytes()
                if len(d) != a["bytes"] or sha(d) != a["sha256"]:
                    art_bad.append((i, a["path"]))
        prev, n = supplied, i
    check(n == EXPECT_EVENTS, f"event count = {n}")
    check(prev == EXPECT_TIP, f"chain tip = {prev}")
    # Artifacts can be legitimately superseded later in the chain (logs re-run); report the latest record per path.
    latest = {}
    for line in lines:
        row = json.loads(line)
        for a in row.get("artifacts", []):
            latest[a["path"]] = (row["sequence"], a)
    latest_bad, uncheckable = [], []
    for path, (seq, a) in latest.items():
        if path.startswith("/"):  # absolute sandbox path outside the committed bundle
            uncheckable.append((seq, path))
            continue
        p = root / path
        if not p.exists():
            latest_bad.append((seq, path, "MISSING"))
            continue
        d = p.read_bytes()
        if len(d) != a["bytes"] or sha(d) != a["sha256"]:
            latest_bad.append((seq, path, "MISMATCH"))
    check(not latest_bad, f"latest-recorded in-bundle artifact hashes match tree ({len(latest) - len(uncheckable)} paths) {latest_bad}")
    print(f"UNCHECKABLE (absolute sandbox paths, not in bundle): {uncheckable}")
    print(f"INFO artifact records checked (all events): {art_checked}; historical mismatches (superseded): {art_bad}")

    man = json.loads((root / "experiments/jupiter-preflight/cl4-patch-manifest-v3.json").read_text("utf-8"))
    for k in ("v1", "v2"):
        pr = man["preservation"][k]
        check(sha((root / pr["patch_path"]).read_bytes()) == pr["patch_sha256"], f"manifest-v3 preservation {k} patch hash")
        check(sha((root / pr["manifest_path"]).read_bytes()) == pr["manifest_sha256"], f"manifest-v3 preservation {k} manifest hash")
    check(man["patch"]["sha256"] == EXPECT[man["patch"]["path"]], "manifest-v3 patch.sha256 equals pinned V3 hash")
    check(man["pinned_source_commit"] == "9411d34fb03633f402d756bf81927399bbfa2532", "manifest-v3 pinned_source_commit")
    sm = man["pinned_source_manifest"]
    check(sha((root / sm["path"]).read_bytes()) == sm["sha256"], "source-manifest.json hash")

    print(f"RESULT {'PASS' if not fails else 'FAIL'} ({len(fails)} failures)")
    return 0 if not fails else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
