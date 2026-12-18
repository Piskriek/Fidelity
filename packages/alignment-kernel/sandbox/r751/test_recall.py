"""No model or private recording required."""
import sys,json,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from recall import Timeline,play
from movie import CODES
from media import KINDS

def fixture():
    return Timeline.from_record({str(i):KINDS[k] for i,k in enumerate(CODES) if k!=4},20)

class TestRecall(unittest.TestCase):
    def test_inputs(self):
        jobs=[]
        def read(stage,i,req):
            self.assertNotIn('images',req['messages'][1])
            q=req['messages'][1]['content']
            event={} if stage=='warm' else json.loads(q[q.index('{'):])
            if stage=='blank':
                self.assertEqual(event,{})
            jobs.append((stage,i))
            return dict(stage=stage,i=i,content='ok' if stage=='warm' else event.get('object','unknown'),
                        stop='stop',ms=1.,inp=25,out=2)
        counts,detail=play(fixture(),read)
        self.assertEqual(len(set(jobs)),81)
        self.assertEqual(counts,dict(warm=1,previous=20,next=20,prior_event=20,blank=20,previousKnown=16,nextKnown=15,prior_eventKnown=19))
        self.assertFalse(any(v['routerErrors'] or v['abstentionFailures'] for v in detail.values()))
    def test_incomplete(self):
        def cut(stage,i,req):
            return dict(stage=stage,i=i,content='unknown',stop='length',ms=1,inp=12,out=48)
        counts,detail=play(fixture(),cut)
        self.assertEqual(counts['blank'],0)
        self.assertEqual(detail['blank']['truncated'],20)
    def test_no_filling_gaps(self):
        m=fixture()
        for i in (3,10,15):
            self.assertIsNone(m.resolve(i,'previous'))
            self.assertEqual(m.resolve(i,'prior_event').second,i-2)
        self.assertIsNone(m.resolve(19,'next'))

if __name__=='__main__':
    unittest.main()
