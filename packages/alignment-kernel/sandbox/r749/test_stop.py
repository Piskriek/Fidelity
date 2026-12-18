"""Single worker must stop after a failed check, even with a full queue."""
from pathlib import Path
import sys,time,unittest
from threading import Event
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parent))
import run_sol

class TestStop(unittest.TestCase):
    def test_first_rejection(self):
        filled=Event()
        sent=[]
        def fake(pace,submit):
            for n in range(24):
                submit(n,None,time.perf_counter())
            filled.set()
            return [],{},{}
        def transport(stage,i,req):
            sent.append(stage)
            if stage!='warm':
                self.assertTrue(filled.wait(5))
                raise ValueError('placement')
            return dict(stage=stage,i=i,content='ok',stop='stop',ms=1,inp=3,out=1)
        with patch.object(run_sol,'measure',fake), self.assertRaisesRegex(ValueError,'placement'):
            run_sol.play(None,transport)
        self.assertEqual(sent,['warm','depth'])

    def test_producer_failure_during_request(self):
        active=Event()
        stopped=Event()
        sent=[]
        def fake(pace,submit):
            submit(0,None,time.perf_counter())
            self.assertTrue(active.wait(5))
            raise ValueError('sensor')
        def transport(stage,i,req):
            sent.append(stage)
            if stage!='warm':
                active.set()
                self.assertTrue(stopped.wait(5))
            return dict(stage=stage,i=i,content='ok',stop='stop',ms=1,inp=3,out=1)
        with patch.object(run_sol,'measure',fake), patch.object(run_sol,'Event',return_value=stopped), self.assertRaisesRegex(ValueError,'sensor'):
            run_sol.play(None,transport)
        self.assertEqual(sent,['warm','depth'])

    def test_rejected_measurement_never_submitted(self):
        import scene
        with patch.object(scene,'observe',return_value=None), self.assertRaisesRegex(ValueError,'measurement'):
            scene.measure(emit=lambda *args:self.fail('unverified observation'))

if __name__=='__main__':
    unittest.main()
