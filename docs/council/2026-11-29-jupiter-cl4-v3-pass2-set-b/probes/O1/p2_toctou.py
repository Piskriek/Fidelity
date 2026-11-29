import sys, os, unittest
H = os.path.join(os.path.dirname(os.path.abspath(__file__)), "experiments", "chaos-horizon", "harness")
sys.path.insert(0, H)
import test_harness as T
from unittest.mock import patch
from pathlib import Path

class P(T.RunControl):
    def test_probe_main_reads(self):
        seed = self._small_world(50)
        ctl = os.path.join(self.tmp, f"controls_b24_s{seed}.json")
        gates = os.path.join(self.tmp, f"gates_b24_s{seed}.json")
        real = self.R._open_regular_binary
        opens = []
        def spy(p, **kw):
            if p in (ctl, gates):
                import traceback
                fr = [f.name for f in traceback.extract_stack()[-8:-1]]
                opens.append((os.path.basename(p)[:5], CUR["phase"], fr[-3:]))
            return real(p, **kw)
        CUR = self.R.CURRENT
        with patch.object(self.R, "_open_regular_binary", side_effect=spy), \
             patch.object(self.R, "phase_ladder", return_value=None):          # _passed is NOT mocked here
            code = self._main("--phase", "all", "--seed", str(seed))
        print("PROBE2a exit", code, "| opens of gates/controls in main() with real _passed:", len(opens))
        for o in opens: print("   ", o)

    def test_probe_toctou_between_hash_and_parse(self):
        # file changes AFTER controls_sealed() hashed it and BEFORE _passed() parses it
        seed = self._small_world(51)
        ctl = os.path.join(self.tmp, f"controls_b24_s{seed}.json")
        orig = Path(ctl).read_bytes()
        real_sealed = self.R.controls_sealed
        state = {"n": 0}
        def sealed_then_edit(b, s):
            r = real_sealed(b, s)
            state["n"] += 1
            if state["n"] == 2:        # the call under the lock
                import json
                rec = json.loads(orig); rec["note"] = "edited after hash"
                Path(ctl).write_bytes(json.dumps(rec).encode())
            return r
        with patch.object(self.R, "controls_sealed", side_effect=sealed_then_edit):
            code = self._main("--phase", "all", "--seed", str(seed))
        print("PROBE2b exit", code, "| controls_sealed calls", state["n"], "| reason:", (self._run_record(seed) or {}).get("reason"))

if __name__ == "__main__":
    s = unittest.TestSuite()
    s.addTest(P("test_probe_main_reads")); s.addTest(P("test_probe_toctou_between_hash_and_parse"))
    unittest.TextTestRunner(verbosity=0).run(s)
