"""A complete paced rehearsal with no model. Needs FFmpeg, reads no private evidence."""
from pathlib import Path
import tempfile,sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from verify_movie import rebuild
from trial import execute
from media import encode,depth,require

def mock(req,stage,i):
    assert ('images' in req['messages'][1])==(stage=='see')
    text={'warm':'ok','see':'ball','depth':'red','blank':'unknown',
          'later':'ball','previous':'ball'}[stage]
    return dict(content=text,stop='stop',inp=51,out=2)

def check():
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
