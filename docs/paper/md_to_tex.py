"""Convert the Markdown preprint into its arXiv LaTeX twin (deterministic; standard library only).

why= one source of prose, so the .md and the .tex can never say different things.

Usage (repository root)::

    python -X utf8 docs/paper/md_to_tex.py            # writes docs/paper/sol_fractal_continual_learning.tex
    python -X utf8 docs/paper/md_to_tex.py --check    # exit 1 if the committed .tex differs from a fresh conversion

Supported Markdown subset (what the paper uses): ``#`` title, a bold author line, ``## Abstract``, numbered ``##`` /
``###`` headings (numbers dropped; LaTeX numbers them), ``## Appendix ...`` (``\\appendix``), paragraphs, ``-`` and
``1.`` lists, ``**bold**``, ``*emphasis*``, ```code```, fenced code blocks (``verbatim``), the generated-table block of
``reproduce_tables.py`` (replaced by ``\\input{generated_tables}``) and ``## References`` (rendered from
``reproduce_tables.VERIFIED_REFERENCES``). Author-year citations listed in ``CITES`` become ``\\cite`` commands.
"""
from __future__ import annotations

import argparse
import os
import re
import sys
from collections.abc import Sequence
from typing import Final

HERE: Final = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import reproduce_tables as R  # noqa: E402

MD: Final = os.path.join(R.ROOT, R.PAPER_MD)
TEX: Final = os.path.join(R.ROOT, R.PAPER_TEX)
# Markdown citation text -> LaTeX (longest first; applied to escaped text).
CITES: Final[Sequence[tuple[str, str]]] = (
    ("Chen et al. (2026)", r"Chen et al.~\cite{chen2026selfevolving}"),
    ("(Chen et al., 2026)", r"\cite{chen2026selfevolving}"),
    ("Kirkpatrick et al. (2016)", r"Kirkpatrick et al.~\cite{kirkpatrick2017ewc}"),
    ("(Kirkpatrick et al., 2016)", r"\cite{kirkpatrick2017ewc}"),
    ("(Lopez-Paz and Ranzato, 2017)", r"\cite{lopezpaz2017gem}"),
    ("(Li et al., 2023)", r"\cite{li2023bird}"),
    ("(Patil et al., 2025)", r"\cite{patil2025bfcl}"),
    ("(Wang et al., 2023)", r"\cite{wang2023voyager}"),
)
PREAMBLE: Final = r"""\documentclass[11pt]{article}
\usepackage[utf8]{inputenc}
\usepackage[T1]{fontenc}
\usepackage{lmodern}
\usepackage[margin=1in]{geometry}
\usepackage{url}
\usepackage[hidelinks]{hyperref}
\usepackage{adjustbox}
\setlength{\parskip}{0.4em}
\setlength{\emergencystretch}{3em}
"""


def esc(text: str) -> str:
    out = []
    for ch in text:
        out.append({"\\": r"\textbackslash{}", "&": r"\&", "%": r"\%", "$": r"\$", "#": r"\#", "_": r"\_",
                    "{": r"\{", "}": r"\}", "~": r"\textasciitilde{}", "^": r"\textasciicircum{}",
                    "±": r"$\pm$", "·": r"$\cdot$", "§": r"\S{}", "<": r"\textless{}", ">": r"\textgreater{}"
                    }.get(ch, ch))
    return "".join(out)


def inline(text: str) -> str:
    """Inline Markdown -> LaTeX: code spans first (verbatim-escaped), then bold / emphasis, then citations."""
    parts = re.split(r"(`[^`]+`)", text)
    out = []
    for p in parts:
        if p.startswith("`") and p.endswith("`") and len(p) > 1:
            out.append(r"\texttt{" + esc(p[1:-1]).replace("-", "-{}") + "}")
            continue
        s = p
        quoted = re.split(r'("[^"]+")', s)
        seg = []
        for q in quoted:
            if q.startswith('"') and q.endswith('"') and len(q) > 1:
                seg.append("``" + _emph(esc(q[1:-1])) + "''")
            else:
                seg.append(_emph(esc(q)))
        out.append("".join(seg))
    s = "".join(out)
    for md, tex in CITES:
        s = s.replace(esc(md), tex)
    return re.sub(r"\bTable (phase[0-9a-z]+)\b", r"Table~\\ref{tab:\1}", s)


def _emph(s: str) -> str:
    s = re.sub(r"\*\*(.+?)\*\*", r"\\textbf{\1}", s)
    return re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])", r"\\emph{\1}", s)


def heading(line: str) -> str:
    level = len(line) - len(line.lstrip("#"))
    title = line[level:].strip()
    title = re.sub(r"^(\d+(?:\.\d+)*)\s+", "", title)
    cmd = {2: "section", 3: "subsection", 4: "subsubsection"}[level]
    return f"\\{cmd}{{{inline(title)}}}"


def convert(md: str) -> str:
    lines = md.split("\n")
    title = lines[0][2:].strip() if lines and lines[0].startswith("# ") else "Untitled"
    author = ""
    body: list[str] = []
    i = 1
    if i < len(lines) and not lines[i].strip():
        i += 1
    if i < len(lines) and lines[i].startswith("**"):
        m = re.match(r"\*\*(.+?)\*\*\s*(?:·\s*(.*))?$", lines[i])
        author = m.group(1) if m else lines[i]
        subtitle = (m.group(2) or "") if m else ""
        i += 1
    else:
        subtitle = ""
    in_abstract = in_list = in_code = in_tables = False
    list_env = ""
    para: list[str] = []

    def flush() -> None:
        nonlocal para
        if para:
            body.append(inline(" ".join(x.strip() for x in para)))
            body.append("")
            para = []

    def close_list() -> None:
        nonlocal in_list
        if in_list:
            body.append(f"\\end{{{list_env}}}")
            body.append("")
            in_list = False

    for line in lines[i:]:
        if in_code:
            if line.startswith("```"):
                body.append(r"\end{verbatim}")
                body.append("")
                in_code = False
            else:
                body.append(line)
            continue
        if in_tables:
            if line.strip() == R.END_MARK:
                in_tables = False
                body.append(R.TEX_INPUT)
                body.append("")
            continue
        if line.strip() == R.BEGIN_MARK:
            flush()
            close_list()
            in_tables = True
            continue
        if line.startswith("```"):
            flush()
            close_list()
            body.append(r"\begin{verbatim}")
            in_code = True
            continue
        if line.startswith("## References"):
            flush()
            close_list()
            if in_abstract:
                body.append(r"\end{abstract}")
            break
        if line.startswith("#"):
            flush()
            close_list()
            if in_abstract:
                body.append(r"\end{abstract}")
                body.append("")
                in_abstract = False
            name = line.lstrip("#").strip()
            if name == "Abstract":
                body.append(r"\begin{abstract}")
                in_abstract = True
                continue
            if name.startswith("Appendix"):
                body.append(r"\appendix")
                body.append(f"\\section{{{inline(name.split(':', 1)[-1].strip())}}}")
                continue
            body.append(heading(line))
            body.append("")
            continue
        m = re.match(r"^(\s*)(?:-|(\d+)\.)\s+(.*)$", line)
        if m and not para:
            env = "enumerate" if m.group(2) else "itemize"
            if not in_list or env != list_env:
                close_list()
                list_env = env
                body.append(f"\\begin{{{env}}}")
                in_list = True
            body.append(r"\item " + inline(m.group(3)))
            continue
        if not line.strip():
            flush()
            close_list()
            continue
        if in_list and line.startswith("  "):
            body[-1] += " " + inline(line.strip())
            continue
        close_list()
        para.append(line)
    flush()
    close_list()
    bib = [r"\begin{thebibliography}{9}"]
    for key, parts in R.VERIFIED_REFERENCES.items():
        bib.append(f"\\bibitem{{{key}}} {esc(R.ref_line(*parts))}")
    bib.append(r"\end{thebibliography}")
    head = (PREAMBLE + f"\\title{{{esc(title)}}}\n\\author{{{esc(author)}}}\n\\date{{{inline(subtitle)}}}\n"
            "\\begin{document}\n\\maketitle\n\n")
    text = head + "\n".join(body).rstrip() + "\n\n" + "\n".join(bib) + "\n\\end{document}\n"
    return re.sub(r"\n{3,}", "\n\n", text)


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Markdown preprint -> LaTeX")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--md", default=MD)
    ap.add_argument("--tex", default=TEX)
    a = ap.parse_args(argv)
    with open(a.md, encoding="utf-8", newline="") as fh:
        tex = convert(fh.read())
    if a.check:
        try:
            with open(a.tex, encoding="utf-8", newline="") as fh:
                same = fh.read() == tex
        except OSError:
            same = False
        print("tex matches the md conversion" if same else "tex DIFFERS from the md conversion")
        return 0 if same else 1
    with open(a.tex, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(tex)
    print(f"wrote {a.tex}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
