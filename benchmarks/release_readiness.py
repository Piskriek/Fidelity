"""Read-only merge pre-flight -> docs/sol/release-readiness.md (Sol Phases 7-8). Never touches main, refs, index or tree.

why= tell the human exactly what a merge would do, without doing it.

Usage (repository root)::

    python -X utf8 benchmarks/release_readiness.py [--base eb1e7d5] [--phase 8] [--tag v1.0.0]
                                                   [--branch <name>] [--doc docs/sol/release-readiness.md]

It runs ``git merge-tree --write-tree --name-only --no-messages origin/main HEAD`` (which writes the merged tree's objects
into the object store, unreferenced) plus read-only ``rev-parse`` / ``rev-list`` / ``merge-base`` / ``diff --name-only``
queries, and records a SHA-256 over every ref, HEAD, ``status --porcelain`` and ``ls-files --stage`` before and after,
so the document shows that nothing a human relies on changed. It does not fetch: ``origin/main`` is whatever the last
``git fetch`` recorded (the document names that sha). Phase 8 adds: whether a fast-forward of ``main`` is possible
(``merge-base --is-ancestor origin/main HEAD``), the release tag's availability (``rev-parse --verify refs/tags/<tag>``,
locally and on ``origin`` via ``ls-remote``, read-only), and copy-paste PowerShell commands for the human to
fast-forward ``main`` and create the annotated tag. No agent runs those commands. Standard library only.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import os
import subprocess
from collections.abc import Sequence

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BRANCH = "claude/sol-phase7-living-workshop-paper"      # Phase 7 default, kept for reference (``--branch``)
PYTHON = r"C:\Users\RAMPAGE\AppData\Local\Programs\Python\Python312\python.exe"


def git(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["git", "-c", "safe.directory=*", *args], cwd=ROOT, capture_output=True, text=True,
                          encoding="utf-8", timeout=300, check=False)


def state_hash() -> str:
    parts = [git("for-each-ref", "--format=%(refname) %(objectname)").stdout, git("rev-parse", "HEAD").stdout,
             git("status", "--porcelain=v1").stdout, git("ls-files", "--stage").stdout]
    return hashlib.sha256("\x00".join(parts).encode("utf-8")).hexdigest()


def commands(branch: str, tag: str, ff: bool) -> str:
    """Copy-paste PowerShell for the human (one command per line; nothing here is run by this script). Without a
    possible fast-forward no merge, push or tag line is emitted: a reviewed merge is a human decision."""
    if not ff:
        return "\n".join([
            "# STOP: origin/main is not an ancestor of the branch, so a fast-forward is not possible.",
            "# A reviewed merge (or a rebase of the branch onto origin/main) is required first; then regenerate this",
            "# document with benchmarks/release_readiness.py before merging or tagging.",
            "git fetch origin",
            f"git log --oneline --left-right origin/main...origin/{branch}",
        ])
    merge = f"git merge --ff-only origin/{branch}"
    return "\n".join([
        "git fetch origin",
        "git switch main",
        "git pull --ff-only origin main",
        f"git merge-tree --write-tree --name-only origin/main origin/{branch}   # re-check: exit 0 = clean",
        merge,
        f'& "{PYTHON}" -X utf8 -Werror::ResourceWarning -m unittest discover -s tests -t . -p "test_*.py" -v',
        f'& "{PYTHON}" -X utf8 docs/paper/reproduce_tables.py --verify',
        f'& "{PYTHON}" -X utf8 docs/paper/build_arxiv_bundle.py --check',
        "git push origin main",
        f'git tag -a {tag} -m "Sol {tag}: paired 5-seed confirmatory benchmark, verified preprint and arXiv bundle" main',
        f"git push origin {tag}",
    ])


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n", 1)[0])
    ap.add_argument("--base", default="eb1e7d5", help="the locked commit this phase started from")
    ap.add_argument("--phase", default="8", help="the phase label written into the document")
    ap.add_argument("--tag", default="v1.0.0", help="the release tag the human will create")
    ap.add_argument("--branch", default=None, help="the branch name (default: the current branch)")
    ap.add_argument("--doc", default=os.path.join(ROOT, "docs", "sol", "release-readiness.md"))
    a = ap.parse_args(argv)
    before = state_hash()
    branch = a.branch or git("rev-parse", "--abbrev-ref", "HEAD").stdout.strip() or BRANCH
    main_sha = git("rev-parse", "origin/main").stdout.strip()
    head = git("rev-parse", "HEAD").stdout.strip()
    base = git("merge-base", "origin/main", "HEAD").stdout.strip()
    mt = git("merge-tree", "--write-tree", "--name-only", "--no-messages", "origin/main", "HEAD")
    lines = mt.stdout.strip().splitlines()
    tree = lines[0] if lines else ""
    conflicted = lines[1:] if mt.returncode == 1 else []
    ahead = git("rev-list", "--count", "origin/main..HEAD").stdout.strip()
    behind = git("rev-list", "--count", "HEAD..origin/main").stdout.strip()
    ff = git("merge-base", "--is-ancestor", "origin/main", "HEAD").returncode == 0
    head_tree = git("rev-parse", "HEAD^{tree}").stdout.strip()
    tag_local = git("rev-parse", "--verify", "--quiet", f"refs/tags/{a.tag}").returncode == 0
    remote = git("ls-remote", "--tags", "origin", f"refs/tags/{a.tag}")
    tag_remote = "unknown (ls-remote failed)" if remote.returncode != 0 else str(bool(remote.stdout.strip()))
    files = [f for f in git("diff", "--name-only", "origin/main...HEAD").stdout.splitlines() if f]
    phase_files = [f for f in git("diff", "--name-only", a.base, "HEAD").stdout.splitlines() if f]
    oldest = git("log", "--format=%h %s", "--reverse", "origin/main..HEAD").stdout.splitlines()[:1]
    after = state_hash()
    now = dt.datetime.now(dt.timezone.utc)
    utc = now.strftime("%Y-%m-%dT%H:%M:%SZ")
    sast = (now + dt.timedelta(hours=2)).strftime("%Y-%m-%d %H:%M:%S SAST (UTC+2)")
    doc = f"""# Sol release readiness — read-only merge pre-flight (Phase {a.phase})

> Generated by `python -X utf8 benchmarks/release_readiness.py` at {utc} ({sast}). It ran `git merge-tree
> --write-tree`, which writes the merged tree's objects into the object store (unreferenced) and touches no ref, index
> or work tree, plus read-only `rev-parse` / `rev-list` / `merge-base` / `ls-remote` queries. The SHA-256 over every
> ref, HEAD, `status --porcelain` and `ls-files --stage` was taken before and after the check and is recorded below.
> **`main` was not touched. No merge was performed. No tag was created.**

## Result

| Item | Value |
| :--- | :--- |
| Command | `git merge-tree --write-tree --name-only --no-messages origin/main HEAD` |
| `origin/main` (as last fetched) | `{main_sha}` |
| HEAD (branch `{branch}`) | `{head}` |
| merge-base | `{base}` |
| exit status | `{mt.returncode}` ({'clean, no conflicts' if mt.returncode == 0 else 'CONFLICTS' if mt.returncode == 1 else f'ERROR (exit {mt.returncode}): {mt.stderr.strip()[:200]}'}) |
| merged tree oid | `{tree}` |
| HEAD tree oid | `{head_tree}` |
| merged tree == HEAD tree (what a fast-forward yields) | {tree == head_tree} |
| conflicted files | {', '.join(f'`{c}`' for c in conflicted) or 'none'} |
| fast-forward of `main` possible (`origin/main` is an ancestor of HEAD) | {ff} |
| commits ahead of `origin/main` (the whole stacked history: Janus Phases 1-2B, Sol Phases 3-{a.phase}; oldest `{oldest[0] if oldest else '?'}`) | {ahead} |
| commits behind `origin/main` | {behind} |
| changed files (`origin/main...HEAD`) | {len(files)} |
| files changed by Phase {a.phase} (`{a.base}..HEAD`) | {len(phase_files)} |
| tag `{a.tag}` exists locally / on `origin` | {tag_local} / {tag_remote} |
| state hash before the check | `{before}` |
| state hash after the check | `{after}` |
| refs / HEAD / index / work tree unchanged | {before == after} |
| git | `{git('--version').stdout.strip()}` |

Phase {a.phase} files (`git diff --name-only {a.base} HEAD`):

{chr(10).join(f'- `{f}`' for f in phase_files)}

## Manual merge and release commands (for a human to inspect and run when ready; NOT run by any agent)

The branch stacks Janus Phases 1-2B and Sol Phases 3-{a.phase} on `origin/main`. Review the stacked history first
(`git log --oneline origin/main..origin/{branch}`), then, in PowerShell from a clean checkout of the repository:

```powershell
{commands(branch, a.tag, ff)}
```

This pre-flight is valid only for `origin/main` = `{main_sha[:12]}` and HEAD = `{head[:12]}`; the commit that adds
this document is one commit later than the HEAD it records. If `origin/main` moved, repeat the re-check line; if it is
no longer an ancestor of the branch, `git merge --ff-only` refuses: stop, and regenerate this document after a reviewed
merge or rebase.
"""
    with open(a.doc, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(doc)
    print({"exit": mt.returncode, "ahead": ahead, "behind": behind, "ff": ff, "files": len(files),
           "unchanged": before == after, "tree": tree})
    return 0 if mt.returncode == 0 and before == after else 1


if __name__ == "__main__":
    raise SystemExit(main())
