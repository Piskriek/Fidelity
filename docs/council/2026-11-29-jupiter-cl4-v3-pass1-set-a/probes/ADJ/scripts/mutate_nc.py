"""Probe copy only: drop NO_COPY at one cited site (by line number) and write the mutant."""
import sys

src, dst, lineno = sys.argv[1], sys.argv[2], int(sys.argv[3])
lines = open(src, encoding="utf-8", newline="").read().split("\n")
line = lines[lineno - 1]
assert line.count(" + NO_COPY") == 1, line
lines[lineno - 1] = line.replace(" + NO_COPY", "")
open(dst, "w", encoding="utf-8", newline="").write("\n".join(lines))
print("dropped NO_COPY at", lineno, "->", lines[lineno - 1].strip())
