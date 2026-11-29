"""Verify an on-disk copy against `git ls-tree -r <commit>` output, by git blob SHA-1.

usage: python -I verify_copy.py <ls-tree file> <copy root> <patched path>...
Paths named as patched are expected to differ (reported, not failed).
Then runs real py_compile on harness .py files with cfile under a scratch dir.
"""
import hashlib
import py_compile
import sys
import tempfile
from pathlib import Path


def blob_sha1(data):
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def main(lstree, root, patched):
    root = Path(root)
    entries = []
    for line in Path(lstree).read_text("utf-8").splitlines():
        meta, path = line.split("\t", 1)
        mode, kind, sha = meta.split()
        entries.append((mode, kind, sha, path))
    ok = changed = 0
    bad = []
    for mode, kind, sha, path in entries:
        p = root / path
        if not p.is_file():
            bad.append(("MISSING", path))
            continue
        got = blob_sha1(p.read_bytes())
        if got == sha:
            ok += 1
        elif path in patched:
            changed += 1
            print(f"EXPECTED-CHANGE {path} {sha} -> {got}")
        else:
            bad.append(("MISMATCH", path))
    print(f"pinned entries {len(entries)}: identical {ok}, patched-as-expected {changed}, bad {len(bad)}")
    for b in bad:
        print("FAIL", *b)
    with tempfile.TemporaryDirectory(dir=str(Path(__file__).parent)) as d:
        for rel in ("experiments/chaos-horizon/harness/run.py", "experiments/chaos-horizon/harness/test_harness.py"):
            py_compile.compile(str(root / rel), cfile=str(Path(d) / (Path(rel).name + "c")), doraise=True)
            print("py_compile PASS", rel)
    print("RESULT", "PASS" if not bad else "FAIL")
    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], sys.argv[2], set(sys.argv[3:])))
