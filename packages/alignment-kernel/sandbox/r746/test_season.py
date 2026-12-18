"""Offline checks. No service, model or recorded live data."""
import json,sys,tempfile,unittest,os
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from runner import message,validate,MODEL,DIGEST
from season import *
from memory import Vault
from clip import frame

def vault(root):
    return Vault(root,'dry','0'*40,'2026-12-18T00:00:00Z')

class Checks(unittest.TestCase):
    def test_clock(self):
        t=[0]
        def tick(dt):t[0]+=dt
        def slow(i,x):
            tick(2.2 if not i else .4)
            return i
        self.assertEqual([x[-1] for x in timed([0]*4,slow,lambda:t[0],tick)],[0,None,2,3])
        self.assertEqual(len({frame(i*24) for i in range(12)}),4)
    def test_wire(self):
        m=message('flag',['UNKNOWN'],b'\x89PNGx')
        self.assertEqual(len(m['messages']),2)
        self.assertEqual(m['messages'][1]['images'],['iVBOR3g='])
        self.assertNotIn('images',message('x',['OK'])['messages'][1])
        p=[dict(name=MODEL,digest=DIGEST,size=1,size_vram=1,context_length=2048)]
        r=dict(model=MODEL,done=True,done_reason='stop',message=dict(role='assistant',content='{"action":"OK"}'),
               eval_count=6,prompt_eval_count=101)
        self.assertEqual(validate(r,['OK'],p),'OK')
        for bad in [dict(model='x'),dict(done=False),dict(eval_count=0),dict(prompt_eval_count=1900),
                    dict(message=dict(role='assistant',content='{"action":"OK","action":"OK"}'))]:
            with self.assertRaises(ValueError):validate({**r,**bad},['OK'],p)
    def test_club(self):
        with tempfile.TemporaryDirectory() as tmp:
            v=vault(Path(tmp))
            v.add('A',dict(day=1,shots=[[2,'LEVEL',1,0]]))
            e=dict(day=1,duel=['P','A'],winner='A')
            tip=dict(by='A',metres=2,pace='LEVEL')
            for field,permission in [({'secret':'hidden'},'SHARE'),({'tip':tip},'KEEP'),
                         ({'tip':{**tip,'metres':4}},'SHARE')]:
                with self.assertRaises(ValueError):v.add('CLUB',{**e,**field},permission)
            v.add('CLUB',{**e,'tip':tip},'SHARE')
            self.assertFalse(v.seat('B')['own'])
            self.assertNotIn('shots',str(v.seat('B')))
            with self.assertRaises(ValueError):v.add('A',dict(day=1))
            v.expected['A']=v.expected['CLUB']
            with self.assertRaises(ValueError):v.read('A')
    def test_season(self):
        with tempfile.TemporaryDirectory() as tmp:
            v=vault(Path(tmp))
            table={f'{d}.{who}.{m}':{pace:[0,0.5] for pace in PACE} for d in range(1,7)
                   for who in SEATS for m in range(2,7)}
            calls=[]
            def ask(stage,k,role,q,menu,*args):
                calls.append(stage)
                if stage=='putt':
                    obs=json.loads(q[q.index('{'):])
                    self.assertTrue(all(x['day']<k//10 for x in obs['released']))
                    self.assertTrue(all(x['shots'][0][1]==('FIRM' if role=='P' else 'LEVEL') for x in obs['own']))
                    return 'FIRM' if role=='P' else 'LEVEL'
                return menu[-1]
            sizes=season(table,v,ask,lambda *_:None,[])
            self.assertEqual(sizes,dict(P=6,A=2,B=2,C=2,CLUB=6,VISION=1))
            self.assertEqual(calls.count('putt'),60)
            self.assertTrue(all(x['winner']=='TIE' and 'tip' not in x for x in v.records('CLUB')))

if __name__=='__main__':unittest.main()
