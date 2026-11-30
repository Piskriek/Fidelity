"""Package the Sol preprint as a clean arXiv source bundle and (optionally) compile it from the unpacked bundle.

why= what arXiv receives is exactly the verified source, and the PDF is built from that, not from a working tree.

Usage (repository root, Python 3.12 standard library only)::

    python -X utf8 docs/paper/build_arxiv_bundle.py                 # write docs/paper/arxiv_submission.tar.gz
    python -X utf8 docs/paper/build_arxiv_bundle.py --check         # exit 1 unless the committed tarball is a fresh build
    python -X utf8 docs/paper/build_arxiv_bundle.py --compile       # also unpack into a scratch dir and run pdflatex

The bundle holds exactly ``BUNDLE_FILES`` (the LaTeX paper and the ``\\input`` generated tables), with fixed member
metadata (mtime 0, uid / gid 0, mode 0644, sorted names) inside a gzip stream with mtime 0, so the same sources give
the same bytes. ``--compile`` unpacks the committed (or freshly built) tarball into a new scratch directory under
``TEMP``, runs the engine twice (``pdflatex`` from ``PATH`` or a user-scope MiKTeX, else ``tectonic``) with
``SOURCE_DATE_EPOCH`` fixed, and records in a JSON report: each pass's exit code, LaTeX errors, undefined control
sequences, undefined citations / references, overfull boxes (the gate fails on a rerun warning or on any overfull box
wider than ``OVERFULL_LIMIT_PT``) and the exact page count. Without an engine the report says
``UNEXECUTED`` and the exit code is 4. Nothing outside the scratch directory, the tarball, the PDF and the report is
written.
"""
from __future__ import annotations

import argparse
import gzip
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
from collections.abc import Mapping, Sequence
from typing import Any, Final

HERE: Final = os.path.dirname(os.path.abspath(__file__))
BUNDLE_FILES: Final = ("generated_tables.tex", "sol_fractal_continual_learning.tex")
MAIN_TEX: Final = "sol_fractal_continual_learning.tex"
TARBALL: Final = os.path.join(HERE, "arxiv_submission.tar.gz")
PDF: Final = os.path.join(HERE, "sol_fractal_continual_learning.pdf")
REPORT: Final = os.path.join(HERE, "pdf_build_report.json")
SOURCE_DATE_EPOCH: Final = "1767225600"          # 2026-01-01T00:00:00Z: a fixed PDF timestamp (reproducible bytes)
OVERFULL_LIMIT_PT: Final = 20.0                  # an overfull box wider than this is visible on the page: the gate fails


def bundle_bytes(src_dir: str = HERE) -> bytes:
    """The deterministic ``.tar.gz`` of ``BUNDLE_FILES`` read from ``src_dir``."""
    raw = io.BytesIO()
    with tarfile.open(fileobj=raw, mode="w", format=tarfile.USTAR_FORMAT) as tar:
        for name in sorted(BUNDLE_FILES):
            with open(os.path.join(src_dir, name), "rb") as fh:
                data = fh.read()
            if b"\r" in data:
                raise ValueError(f"{name} contains CR bytes")
            info = tarfile.TarInfo(name)
            info.size, info.mtime, info.mode, info.uid, info.gid = len(data), 0, 0o644, 0, 0
            info.uname = info.gname = ""
            tar.addfile(info, io.BytesIO(data))
    out = io.BytesIO()
    with gzip.GzipFile(filename="", mode="wb", fileobj=out, mtime=0, compresslevel=9) as gz:
        gz.write(raw.getvalue())
    return out.getvalue()


def inspect(tar_bytes: bytes) -> dict[str, Any]:
    """Members of a bundle and whether it is clean: exactly ``BUNDLE_FILES``, regular files, no paths, no CR bytes."""
    problems: list[str] = []
    members: list[dict[str, Any]] = []
    with tarfile.open(fileobj=io.BytesIO(tar_bytes), mode="r:gz") as tar:
        for m in tar.getmembers():
            members.append({"name": m.name, "size": m.size, "type": "file" if m.isreg() else "other"})
            if not m.isreg():
                problems.append(f"{m.name}: not a regular file")
            if "/" in m.name or "\\" in m.name or m.name.startswith(".") or ".." in m.name:
                problems.append(f"{m.name}: not a plain top-level name")
            data = tar.extractfile(m).read() if m.isreg() else b""   # type: ignore[union-attr]
            if b"\r" in data:
                problems.append(f"{m.name}: contains CR bytes")
    names = sorted(m["name"] for m in members)
    if names != sorted(BUNDLE_FILES):
        problems.append(f"members {names} != expected {sorted(BUNDLE_FILES)}")
    return {"members": members, "clean": not problems, "problems": problems}


def find_engine() -> tuple[str, str] | None:
    """(kind, path) of a TeX engine: ``pdflatex`` on PATH or in a user-scope MiKTeX, else ``tectonic``."""
    found = shutil.which("pdflatex")
    if found:
        return "pdflatex", found
    local = os.environ.get("LOCALAPPDATA")
    if local:
        cand = os.path.join(local, "Programs", "MiKTeX", "miktex", "bin", "x64", "pdflatex.exe")
        if os.path.isfile(cand):
            return "pdflatex", cand
    found = shutil.which("tectonic")
    if found:
        return "tectonic", found
    return None


_ERR_RE: Final = re.compile(r"^! (.*)$", re.MULTILINE)
_UNDEF_CITE_RE: Final = re.compile(r"Citation `([^']+)' (?:on page \d+ )?undefined")
_UNDEF_REF_RE: Final = re.compile(r"Reference `([^']+)' (?:on page \d+ )?undefined")
_PAGES_RE: Final = re.compile(r"Output written on .*? \((\d+) pages?, (\d+) bytes\)", re.DOTALL)
_OVERFULL_RE: Final = re.compile(r"Overfull \\hbox \(([\d.]+)pt too wide\)")


def scan_log(log: str) -> dict[str, Any]:
    joined = log.replace("\n", "")          # TeX wraps log lines at 79 characters
    pages = _PAGES_RE.search(joined)
    return {"latex_errors": _ERR_RE.findall(log), "undefined_control_sequences": log.count("Undefined control sequence"),
            "undefined_citations": sorted(set(_UNDEF_CITE_RE.findall(joined))),
            "undefined_references": sorted(set(_UNDEF_REF_RE.findall(joined))),
            "undefined_references_warning": "There were undefined references" in joined,
            "rerun_warning": "Rerun to get" in joined, "overfull_boxes": log.count("Overfull \\hbox"),
            "overfull_max_pt": max((float(w) for w in _OVERFULL_RE.findall(log)), default=0.0),
            "overfull_over_limit": sum(1 for w in _OVERFULL_RE.findall(log) if float(w) > OVERFULL_LIMIT_PT),
            "pages": int(pages.group(1)) if pages else None, "pdf_bytes": int(pages.group(2)) if pages else None}


def compile_bundle(tar_bytes: bytes, pdf_out: str | None, engine: tuple[str, str] | None = None) -> dict[str, Any]:
    engine = engine or find_engine()
    if engine is None:
        return {"status": "UNEXECUTED", "reason": "no TeX engine (pdflatex / tectonic) found on PATH or in a "
                                                    "user-scope MiKTeX"}
    kind, exe = engine
    env = {**os.environ, "SOURCE_DATE_EPOCH": SOURCE_DATE_EPOCH, "FORCE_SOURCE_DATE": "1"}
    rep: dict[str, Any] = {"engine": kind, "engine_path": exe, "passes": []}
    ver = subprocess.run([exe, "--version"], capture_output=True, timeout=120, check=False, env=env)
    rep["engine_version"] = ver.stdout.decode("utf-8", "replace").splitlines()[0] if ver.stdout else ""
    with tempfile.TemporaryDirectory(prefix="sol-arxiv-") as scratch:
        with tarfile.open(fileobj=io.BytesIO(tar_bytes), mode="r:gz") as tar:
            tar.extractall(scratch, filter="data")
        rep["unpacked"] = sorted(os.listdir(scratch))
        cmd = [exe, "-interaction=nonstopmode", "-halt-on-error", MAIN_TEX] if kind == "pdflatex" else \
            [exe, "--keep-logs", MAIN_TEX]
        for _ in range(2 if kind == "pdflatex" else 1):
            p = subprocess.run(cmd, cwd=scratch, capture_output=True, timeout=900, check=False, env=env)
            rep["passes"].append(p.returncode)
        log_path = os.path.join(scratch, MAIN_TEX[:-4] + ".log")
        if not os.path.isfile(log_path):
            return {**rep, "status": "FAILED", "reason": "the engine wrote no log file"}
        with open(log_path, encoding="utf-8", errors="replace") as fh:
            rep.update(scan_log(fh.read()))
        pdf = os.path.join(scratch, MAIN_TEX[:-4] + ".pdf")
        rep["pdf_produced"] = os.path.isfile(pdf)
        if rep["pdf_produced"] and pdf_out:
            shutil.copyfile(pdf, pdf_out)
            rep["pdf"] = os.path.relpath(pdf_out, os.path.dirname(os.path.dirname(HERE))).replace("\\", "/")
    ok = all(c == 0 for c in rep["passes"]) and rep["pdf_produced"] and not rep["latex_errors"] and \
        not rep["undefined_control_sequences"] and not rep["undefined_citations"] and \
        not rep["undefined_references"] and not rep["undefined_references_warning"] and not rep["rerun_warning"] and \
        rep["overfull_over_limit"] == 0
    rep["overfull_limit_pt"] = OVERFULL_LIMIT_PT
    rep["status"] = "OK" if ok else "FAILED"
    return rep


def write_report(rep: Mapping[str, Any], path: str = REPORT) -> None:
    stable = {k: v for k, v in rep.items() if k != "engine_path"}   # no machine path in a committed file
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(stable, fh, indent=1, sort_keys=True, ensure_ascii=False)
        fh.write("\n")


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    ap.add_argument("--check", action="store_true", help="verify the committed tarball is a fresh, clean build")
    ap.add_argument("--compile", action="store_true", help="compile the bundle from a scratch unpack")
    ap.add_argument("--out", default=TARBALL)
    ap.add_argument("--pdf", default=PDF)
    ap.add_argument("--report", default=REPORT)
    a = ap.parse_args(argv)
    fresh = bundle_bytes()
    info = inspect(fresh)
    if not info["clean"]:
        print(f"bundle is not clean: {info['problems']}", file=sys.stderr)
        return 1
    if a.check:
        if not os.path.isfile(a.out):
            print(f"{a.out} is missing", file=sys.stderr)
            return 1
        with open(a.out, "rb") as fh:
            committed = fh.read()
        if committed != fresh:
            print(f"{a.out} differs from a fresh build of {list(BUNDLE_FILES)}", file=sys.stderr)
            return 1
        print(json.dumps({"tarball": "fresh", **inspect(committed)}))
    else:
        with open(a.out, "wb") as fh:
            fh.write(fresh)
        print(json.dumps({"tarball": os.path.basename(a.out), "bytes": len(fresh), **info}))
    if a.compile:
        rep = compile_bundle(fresh, a.pdf)
        write_report(rep, a.report)
        print(json.dumps({k: rep.get(k) for k in ("status", "engine", "engine_version", "passes", "pages",
                                                   "latex_errors", "undefined_citations", "undefined_references",
                                                   "overfull_boxes", "overfull_max_pt", "overfull_over_limit")}))
        return {"OK": 0, "UNEXECUTED": 4}.get(rep["status"], 1)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
