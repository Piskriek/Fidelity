"""Shared fixtures for the Janus Tier 2 tests."""
from __future__ import annotations

import os
import tempfile
import unittest
from typing import Any

from schemas.saturn_cartridge import Cartridge, Isnad, create_cartridge

ISNAD: Isnad = {
    "origin_model": "claude-opus-5-5",
    "git_commit": "4c5730e5cc9e3b6c60c8e3d0e83a3ac7930d1e31",
    "timestamp_utc": "2026-11-29T16:55:22Z",
    "test_run_id": "janus-phase1-unittest",
    "verified_by": "unittest",
}
INVARIANTS = [
    "counter_value >= 0 after every transition",
    "ledger rows are never rewritten in place",
]
ZERO_SHA = "0" * 64


def make_cartridge(**overrides: Any) -> Cartridge:
    fields: dict[str, Any] = {
        "ren": {"cartridge_id": "golf-manager-core", "domain": "golf_manager_2026", "schema_version": "1.0",
                "long_count": 0},
        "isnad": dict(ISNAD),
        "core_invariants": list(INVARIANTS),
        "state_vector": {"flags_8bit": 5, "unknown_slots": ["calibration_source"]},
        "pointers": [{"target_cartridge": "wellness-core", "sha256": ZERO_SHA, "relation": "sibling"}],
        "commentary_log": [],
    }
    fields.update(overrides)
    return create_cartridge(**fields)


class TempDirCase(unittest.TestCase):
    """Each test gets a fresh temporary directory (under the TEMP/TMP the runner sets)."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="janus-")
        self.addCleanup(self._tmp.cleanup)
        self.dir = self._tmp.name

    def path(self, *parts: str) -> str:
        return os.path.join(self.dir, *parts)

    def write(self, name: str, data: bytes) -> str:
        p = self.path(name)
        with open(p, "wb") as fh:
            fh.write(data)
        return p

    def symlink_or_skip(self, target: str, link: str) -> None:
        try:
            os.symlink(target, link)
        except (OSError, NotImplementedError) as e:      # Windows without Developer Mode / admin
            self.skipTest(f"cannot create a symlink here: {type(e).__name__}: {e}")
