import sys,unittest,tempfile,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from film import observer,scene,TRUTH,UNKNOWN,W
from worker import plain,Vault
from study import trials,release,body

class Checks(unittest.TestCase):
    def test_observer(self):
        for phase in (0,12,23):
            self.assertEqual(tuple(observer(scene(i*24+phase)) for i in range(16)),TRUTH)
        with self.assertRaises(ValueError):observer(b'')
        for x,width in [(68,4),(39,6)]:
            im=bytearray(scene(0))
            for y in range(18,72):
                k=3*(y*W+x)
                im[k:k+width*3]=bytes.fromhex('d5e4f7')*width
            self.assertEqual(observer(im),UNKNOWN)

    def test_late_ambiguous_missing(self):
        a,b='RED_LEFT','BLUE_RIGHT'
        rows=[[0,0,1,[b,a,a]],[1,1,2.1,[a,a,a]],[2,2.1,2.5,[b,b,a]],
              [3,3,4,[a,a,UNKNOWN]],[4,5,None,None],[5,5,5.9,[b,a,b]]]
        self.assertEqual(release(rows),{'0':a,'5':b})
        for bad in [[0,-1,.4,[a]*3],[0,0,float('nan'),[a]*3],[1,0,.3,[a]*3],[0,0,None,None]]:
            with self.assertRaises(ValueError):release([bad])

    def test_language(self):
        self.assertEqual(plain('Blue, right!'),'BLUE_RIGHT')
        self.assertEqual(plain('red left or right'),'OTHER')
        self.assertEqual(plain('unknown'),UNKNOWN)
        self.assertNotIn('format',body('a',None,None,''))
        self.assertNotIn('images',body('a',['OK'],None,'')['messages'][1])

    def test_separation(self):
        log=[]
        def ask(stage,index,q,menu,image,prefix):
            log.append((stage,index,q,menu,image,prefix))
            if stage=='mirror':return TRUTH[index]
            return UNKNOWN
        def clock(pairs,scan):
            return [[i,i,i+0.5,scan(i,f)] for i,f in enumerate(pairs)]
        frames=[(str(i),scene(i*24)) for i in range(16)]
        with tempfile.TemporaryDirectory() as d:
            v=Vault(Path(d),'dry','1'*40,'2026-12-18T00:00:00Z')
            trials(v,ask,lambda *_:None,list(range(12)),frames,clock)
            entries=v.records('VISION')[0]['confirmed']
            self.assertEqual(entries,{str(i):a for i,a in enumerate(TRUTH) if a!=UNKNOWN})
            self.assertEqual(v.seat('P'),dict(own=[],public=[]))
            v.expected['VISION']='f'*64
            with self.assertRaises(ValueError):v.records('VISION')
        stable,tagged=([r for r in log if r[0]==label] for label in ['stable','tagged'])
        self.assertEqual(len(log),248)
        for start in range(0,64,4):
            self.assertEqual(len({r[5] for r in stable[start:start+4]}),1)
            self.assertEqual(len({r[5] for r in tagged[start:start+4]}),4)
        for n,(a,b) in enumerate(zip(stable,tagged,strict=True)):
            self.assertEqual(a[1:5],b[1:5])
            self.assertEqual(a[5]==b[5],n%4==0)
        for label,i,q,menu,image,prefix in log[-48:]:
            self.assertIsNone(image)
            book=json.loads(q.split('Entries: ')[1])
            if label=='blank':self.assertEqual(book,{})
            if label=='lookup':self.assertEqual(book,{str(i):entries[str(i)]} if str(i) in entries else {})
            if label=='list':self.assertEqual(book,entries)

if __name__=='__main__':unittest.main()
