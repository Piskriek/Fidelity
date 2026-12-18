import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import contrast


class ContrastTest(unittest.TestCase):
    def test_only_one_token_of_text_changes(self):
        u, lesson = contrast._lessons()
        self.assertEqual(u, lesson.replace("count is one, choose STOP.", "count is one, choose DISPATCH."))
        self.assertEqual([(a,b) for a,b in zip(u.split(),lesson.split()) if a != b], [("DISPATCH.", "STOP.")])

    def test_missing_or_wrong_feedback(self):
        plan, report, replay = contrast._records()
        with patch.object(contrast, "_records", return_value=(plan, report, replay)):
            report["result"]["fresh"]["errors"] = []
            with self.assertRaises(ValueError):
                contrast._lessons()
        plan, report, replay = contrast._records()
        with patch.object(contrast, "_records", return_value=(plan, report, replay)):
            report["simulated"] = True
            with self.assertRaises(ValueError):
                contrast._lessons()

    def test_fresh_process_persists_only_corrected_rule(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve() / "contrast"
            def run(mode):
                return subprocess.run([sys.executable, "-I", "-B", "-X", "utf8", contrast.__file__, mode, str(root)],
                                      capture_output=True, timeout=20)
            saved = run("create")
            self.assertEqual(saved.returncode, 0, saved.stderr)
            self.assertEqual(saved.stdout, run("load").stdout)
            self.assertNotEqual(run("create").returncode, 0)
            data = json.loads(saved.stdout)
            path = root / "candidate.json"
            content = path.read_bytes()
            self.assertIn(data["rule"].encode(), content)
            self.assertNotIn(data["control"].encode(), content)
            path.write_bytes(content.replace(data["rule"].encode(),data["control"].encode()))
            self.assertNotEqual(run("load").returncode, 0)


if __name__ == "__main__":
    unittest.main()
