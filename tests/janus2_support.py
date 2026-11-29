"""Shared fixtures for the Janus Phase 2A tests (Venus, Earth, Bob). Phase 1 fixtures are reused, not changed."""
from __future__ import annotations

import json
import os
from typing import Any

from neptune.ledger import verify_chain
from tests.janus_support import TempDirCase
from venus.reduce import make_isnad

COMMIT = "b0bdaccfe0ca53dde30dc5548b3ec0b5f9eb75db"
STAMP = "2026-11-29T12:00:00Z"

GOLF_PY = '''"""Golf Manager scoring core.

This module is lovely and elegant.
Score must be >= 0 for every completed hole.
The scorer is guaranteed to be bug-free.
"""
from __future__ import annotations

MAX_HOLES = 18
_PRIVATE_LIMIT = 3


class Round:
    """A round of golf."""

    def __init__(self, holes: int = MAX_HOLES) -> None:
        assert 1 <= holes <= MAX_HOLES
        self.holes = holes

    def total(self, strokes: list[int]) -> int:
        # invariant: len(strokes) == self.holes
        return sum(strokes)

    def _helper(self) -> None:
        pass


def score(strokes: int, par: int) -> int:
    """Return strokes relative to par. strokes must be non-negative."""
    assert strokes >= 0
    return strokes - par


def _hidden() -> None:
    pass
'''

COURSE_TS = '''// Course model for Golf Manager 2026.
// invariant: every hole par is within 3..5
/* export function notReal(): void {} */
const banner = "export function fakeInString(): void {}";

export interface Hole {
  number: number;
  par: number;
}

export type HoleId = `hole-${number}`;

export function holePar(
  hole: Hole,
  fallback: number = 4,
): number {
  return hole.par ?? fallback;
}

export default class Course {
  holes: Hole[] = [];
}

export const MAX_PAR: number = 5;
const MIN_PAR = 3;
const helper = 1;
'''


def isnad(test_run_id: str = "janus-phase2a-unittest", timestamp_utc: str = STAMP) -> dict[str, str]:
    return dict(make_isnad(git_commit=COMMIT, test_run_id=test_run_id, timestamp_utc=timestamp_utc))


class JanusCase(TempDirCase):
    """A temp workspace with ``src/``, a ledger path, a vault and a cartridge path."""

    def setUp(self) -> None:
        super().setUp()
        self.src = self.path("src")
        os.mkdir(self.src)
        self.vault = self.path("vault")
        os.mkdir(self.vault)
        self.ledger = self.path("ledger.jsonl")
        self.cart = self.path("golf.saturn.json")

    def put(self, rel: str, text: str) -> str:
        p = self.path(*rel.split("/"))
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
        return p

    def read(self, p: str) -> bytes:
        with open(p, "rb") as fh:
            return fh.read()

    def rows(self) -> list[dict[str, Any]]:
        if not os.path.exists(self.ledger):
            return []
        verify_chain(self.ledger)
        with open(self.ledger, "rb") as fh:
            return [json.loads(line) for line in fh.read().split(b"\n")[:-1]]

    def events(self) -> list[str]:
        return [r["event_type"] for r in self.rows()]
