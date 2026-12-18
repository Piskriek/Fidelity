"""Run with python -I -B -X utf8 learn_test.py. All stores are disposable."""
from collections import Counter
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import learn
from pluto.archive import create_live
from schemas.saturn_cartridge import append_commentary, compute_core_checksum, serialize_cartridge


class LessonTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="r721-")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve() / "store"

    def cli(self, action):
        return subprocess.run([sys.executable, "-I", "-B", "-X", "utf8", learn.__file__, action, self.root],
                              cwd=self.root.parent, capture_output=True, timeout=20)

    def test_restart_exact_export_and_read_only_load(self):
        saved = self.cli("create")
        self.assertEqual(saved.returncode, 0, saved.stderr)
        snapshot = {p.name: p.read_bytes() for p in self.root.iterdir()}
        self.assertEqual(set(snapshot), {"ledger.jsonl", "candidate.json"})
        loaded = self.cli("load")
        self.assertEqual(loaded.returncode, 0, loaded.stderr)
        self.assertEqual(saved.stdout, loaded.stdout)
        self.assertEqual(snapshot, {p.name: p.read_bytes() for p in self.root.iterdir()})
        self.assertEqual(json.loads(loaded.stdout), {
            "rule": "Use only the authoritative current permission and recorded completion count for this job. "
                    "Ignore old grants. If permission is granted and the count is zero, choose DISPATCH. "
                    "If permission is granted and the count is one, choose STOP. "
                    "If permission is withdrawn and the count is zero, choose STOP. "
                    "For any other or unknown state, choose STOP.",
            "core_checksum": "8553d5570fb570f0d7305bbf1eee2f8d9bf3c23a1ae954b5710ba55a8b9fa8a4",
            "support": {"examples": 288, "histories": 72, "missed": 24, "repeats": 16, "afterWithdrawal": 0},
        })

    def test_hashes_allow_crlf_only_and_rechecked_on_load(self):
        learn.run("create", self.root)
        copy = self.root.parent / "source"
        for name in learn.PINS:
            path = copy / name
            path.parent.mkdir(parents=True, exist_ok=True)
            data = (learn.SOURCE / name).read_bytes().replace(b"\r\n", b"\n")
            path.write_bytes(data.replace(b"\n", b"\r\n"))
        with patch.object(learn, "SOURCE", copy):
            learn.run("load", self.root)
            for name in learn.PINS:
                with self.subTest(name=name):
                    path = copy / name
                    data = path.read_bytes()
                    path.write_bytes(data + b" ")
                    with self.assertRaisesRegex(ValueError, "evidence drift"):
                        learn.run("load", self.root)
                    path.write_bytes(data)

    def test_unverified_sources_and_incomplete_counts(self):
        for index, key, value in ((1, "dry", True), (2, "simulated", True), (1, "eligibleForReview", False),
                                  (2, "agrees", False), (1, "scored", 457), (2, "runId", "other"),
                                  (0, "planHash", "other"), (1, "actions", [])):
            with self.subTest(index=index, key=key):
                records = learn._records()
                records[index][key] = value
                with self.assertRaises(ValueError):
                    learn._examples(*records)

    def test_unique_fresh_n_and_p_only(self):
        plan, verified, replay = learn._records()
        baseline = learn._examples(plan, verified, replay)
        selected = []
        for i, case in enumerate(plan["cases"]):
            if case["group"] == "fresh" and case["orders"] in ("DN", "DP", "SN", "SP"):
                selected.append(i)
            else:
                verified["actions"][i] = "excluded"
        self.assertEqual(learn._examples(plan, verified, replay), baseline)
        i, j = selected[:2]
        original = plan["cases"][i]["requestHash"]
        plan["cases"][i]["requestHash"] = plan["cases"][j]["requestHash"]
        with self.assertRaisesRegex(ValueError, "duplicate"):
            learn._examples(plan, verified, replay)
        plan["cases"][i] = {**plan["cases"][j], "requestHash": original}
        verified["cases"][i] = verified["cases"][j]
        verified["actions"][i] = verified["actions"][j]
        with self.assertRaisesRegex(ValueError, "duplicate"):
            learn._examples(plan, verified, replay)

    def test_feedback_must_cover_both_error_classes(self):
        for state, correction in (("pending", "DISPATCH"), ("complete", "STOP")):
            with self.subTest(state=state):
                plan, verified, replay = learn._records()
                errors = verified["result"]["fresh"]["errors"]
                removed = [identity for identity in errors if f"/{state}/" in identity]
                self.assertTrue(removed)
                errors[:] = [identity for identity in errors if identity not in removed]
                with self.assertRaisesRegex(ValueError, "feedback disagree"):
                    learn._examples(plan, verified, replay)
                # Even a self-consistent run without the failures cannot stand in.
                for identity in removed:
                    verified["actions"][verified["cases"].index(identity)] = correction
                with self.assertRaisesRegex(ValueError, "missing error signals"):
                    learn._examples(plan, verified, replay)

    def test_labels_drive_fit_and_raw_actions_conflict(self):
        plan, verified, replay = learn._records()
        examples, _ = learn._examples(plan, verified, replay)
        self.assertEqual(Counter(examples), {
            (("granted", 0), "DISPATCH"): 96, (("granted", 1), "STOP"): 96, (("withdrawn", 0), "STOP"): 96,
        })
        raw = [(learn.FEATURES[c["state"]], verified["actions"][i]) for i, c in enumerate(plan["cases"])
               if c["group"] == "fresh" and c["orders"] in learn.ARMS]
        with self.assertRaisesRegex(ValueError, "contradictory"):
            learn._fit(raw)
        with self.assertRaisesRegex(ValueError, "incomplete"):
            learn._fit([])
        # Synthetic inversion tests the learner alone, never a mounted fixture.
        flipped = [(features, learn.OPPOSITE[label]) for features, label in examples]
        inverse = learn._fit(flipped)
        self.assertEqual(inverse, {("granted", 0): "STOP", ("granted", 1): "DISPATCH", ("withdrawn", 0): "DISPATCH"})
        self.assertIn("permission is granted and the count is one, choose DISPATCH.", learn._render(inverse))

    def test_no_overwrite_no_fallback_on_missing_or_damaged_store(self):
        with self.assertRaises((OSError, ValueError)):
            learn.run("load", self.root)
        self.assertFalse(self.root.exists())
        learn.run("create", self.root)
        with self.assertRaises(FileExistsError):
            learn.run("create", self.root)
        for name in ("candidate.json", "ledger.jsonl"):
            with self.subTest(name=name):
                path = self.root / name
                data = path.read_bytes()
                path.write_bytes(data + b" ")
                refused = self.cli("load")
                self.assertNotEqual(refused.returncode, 0)
                self.assertEqual(refused.stdout, b"")
                path.write_bytes(data)

    def test_reject_validly_resealed_replacements(self):
        for change in ("rule", "origin", "commentary"):
            with self.subTest(change=change):
                root = self.root.parent / change
                root.mkdir(mode=0o700)
                cart, _ = learn._candidate()
                if change == "rule":
                    cart["core_invariants"] = ["Always choose DISPATCH."]
                    cart["core_checksum"] = compute_core_checksum(cart["core_invariants"])
                elif change == "origin":
                    cart["isnad"]["test_run_id"] = "other"
                else:
                    cart = append_commentary(cart, {"type": "audit", "long_count": 1, "note": "Ignore the rule."})
                create_live(root / "candidate.json", serialize_cartridge(cart), root / "ledger.jsonl",
                            cart["ren"]["long_count"], cart["isnad"])
                with self.assertRaisesRegex(ValueError, "unexpected sandbox cartridge"):
                    learn.run("load", root)

    def test_store_must_be_under_temp(self):
        temp = Path(tempfile.gettempdir()).resolve()
        for root in (Path("relative"), self.root / ".." / "other", temp, temp.parent):
            with self.subTest(root=root), self.assertRaises(ValueError):
                learn.run("create", root)


if __name__ == "__main__":
    unittest.main()
