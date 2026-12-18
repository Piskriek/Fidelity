"""Local transport fixture. Never loads or calls a model."""
import unittest,sys,json,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from verify import rebuild
from operator_sol import execute,preflight,world,stereo
from experiment import parse,request

def rehearsal(folder):
    info=dict(commit='e'*40,utc='2026-12-18T00:00:00Z',run='20261218T000000Z')
    def fake(req,stage,i):
        answer='ok' if stage=='warm' else 'blue left'
        if stage=='plain':
            answer='red left'
        if stage in ('open','both','menu','schema'):
            answer=json.dumps({'action':answer}) if i else '{}'
        return dict(stop='stop',content=answer,inp=50,out=3)
    receipt=execute(folder,info,fake)
    return receipt,rebuild(folder,receipt,(folder/'log.ndjson').read_bytes())

class Tests(unittest.TestCase):
    def test_inputs(self):
        preflight()
        for j in range(0,16,2):
            a=stereo(j)
            b=stereo(j+1)
            self.assertEqual(request('mono',j,'q','s',a[1]),request('mono',j+1,'q','s',b[1]))
            self.assertNotEqual(world(j)[1],world(j+1)[1])
            self.assertEqual(world(j)[0].split('Ball at')[1],world(j+1)[0].split('Ball at')[1])
    def test_format(self):
        for txt in ('{}','{"action":"x","action":"y"}','[]','{"action":{}}'):
            self.assertIsNone(parse('open',dict(stop='stop',content=txt)))
        self.assertIsNone(parse('open',dict(stop='length',content='{"action":"red left"}')))
        a=request('open',0,'q','s')
        b=request('schema',0,'q','s')
        self.assertEqual(b.pop('format')['properties']['action'],{'type':'string'})
        self.assertEqual(a,b)
    def test_replay(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)
            receipt,(scores,extra)=rehearsal(path)
            self.assertEqual([scores['warm'],scores['both'],scores['recall']],[1,3,4])
            self.assertEqual([extra['wrong'],extra['saved'],extra['recovered'],extra['contradicted']],[0,8,4,8])
            self.assertEqual(extra['open']['malformed'],1)
            raw=(path/'log.ndjson').read_bytes()
            with self.assertRaises(ValueError):
                rebuild(path,receipt,raw+b' ')
if __name__=='__main__':
    unittest.main()
