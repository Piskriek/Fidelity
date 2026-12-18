"""A complete paced rehearsal with no model. Needs FFmpeg, reads no private evidence."""
from pathlib import Path
import tempfile,sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from verify_movie import rebuild,clock_bounds
from trial import execute
from media import encode,depth,require

def mock(req,stage,i):
    assert ('images' in req['messages'][1])==(stage=='see')
    text={'warm':'ok','see':'ball','depth':'red','blank':'unknown',
          'later':'ball','previous':'ball'}[stage]
    return dict(content=text,stop='stop',inp=51,out=2)

def check():
    clock_bounds([5,4],[5,46],[85],[75])
    times=[n*1000/24+1 for n in range(24)]+[1031]
    for args in [([5000],[1000],[0],[1]),([1],[1],[0],[5]),
                 ([1]*25,times,[10,1020],[5,10]),([1]*25,times,[1100,1200],[900,300])]:
        try:
            clock_bounds(*args)
        except ValueError:
            continue
        raise AssertionError('invalid clock accepted')
    for sample,want in [(None,'unknown'),((18,18),'unknown'),((18,19),'unknown'),
                        ((20,18),'red'),((12,36),'blue')]:
        require(depth(sample)==want,'tie')
    with tempfile.TemporaryDirectory() as tmp:
        base=Path(tmp)
        encode(base/'course.mp4')
        info=dict(commit='c'*40,utc='2026-12-18T00:00:00Z',run='20261218T000000Z')
        receipt=execute(base,info,mock)
        raw=(base/'log.ndjson').read_bytes()
        counts,extra=rebuild(base,receipt,raw)
        require(counts==dict(warm=1,see=4,depth=7,later=4,blank=20,previous=4,saved=4,
                             retrieved=4,priorHits=4),'mock counts')
        print('mock',counts,extra['sensor'])
if __name__=='__main__':
    check()
