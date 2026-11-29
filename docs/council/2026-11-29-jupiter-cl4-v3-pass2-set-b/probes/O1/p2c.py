import sys, os, unittest
H = os.path.join(os.path.dirname(os.path.abspath(__file__)), "experiments", "chaos-horizon", "harness")
sys.path.insert(0, H)
import test_harness as T
from unittest.mock import patch
class P(T.RunControl):
    def test_c(self):
        seed = self._small_world(50)
        rv = self.R.read_verified_json; reads = []
        def cv(name, phase):
            if name == f"controls_b24_s{seed}.json": reads.append(phase)
            return rv(name, phase)
        with patch.object(self.R, "read_verified_json", side_effect=cv), patch.object(self.R, "phase_ladder", return_value=None):
            code = self._main("--phase", "all", "--seed", str(seed))
        print("PROBE2c exit", code, "controls read_verified_json phases (real _passed):", reads, "| plan reads:", reads.count("plan"))
s = unittest.TestSuite(); s.addTest(P("test_c")); unittest.TextTestRunner(verbosity=0).run(s)
