import sys, os, unittest, builtins
H = os.path.join(os.path.dirname(os.path.abspath(__file__)), "experiments", "chaos-horizon", "harness")
sys.path.insert(0, H)
import test_harness as T
from unittest.mock import patch
class P(T.RunControl):
    def test_s(self):
        seed = self._small_world(49); restore = self._fake_learners()
        name = f"ladder_state_b24_s{seed}.json"; sp = os.path.join(self.tmp, name)
        try:
            self.assertEqual(self._main("--phase","ladder","--seed",str(seed),"--max-minutes","1e-9"), 4)
            real_osopen = os.open; real_open = builtins.open; seen = []
            def oo(p, *a, **k):
                if str(p) == sp: seen.append(("os.open", a[0] if a else None))
                return real_osopen(p, *a, **k)
            def bo(p, *a, **k):
                if isinstance(p, str) and p == sp: seen.append(("open", a[0] if a else k.get("mode")))
                return real_open(p, *a, **k)
            with patch("os.open", side_effect=oo), patch("builtins.open", side_effect=bo):
                code = self._main("--phase","ladder","--seed",str(seed),"--max-minutes","1e-9")
            print("PROBE4 exit", code, "| actual OS-level opens of ladder_state on a resume:", seen)
        finally:
            restore()
s = unittest.TestSuite(); s.addTest(P("test_s")); unittest.TextTestRunner(verbosity=0).run(s)
