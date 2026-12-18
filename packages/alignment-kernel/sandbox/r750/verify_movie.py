"""Offline replay. No external requests."""
import json,sys,tempfile,sqlite3,statistics,math
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from trial import ROOT,sha,clean,MODEL,DIGEST,Vault,play,require,lookup
from sol.planet import mount_verified

def clock_bounds(durations,deadlines,ends,pairs):
    last=0
    for n,(ms,end) in enumerate(zip(durations,deadlines,strict=True)):
        require(end+.001>=max(last,n*1000/24)+ms,'frame interval')
        last=end
    last=0
    for i,(end,busy) in enumerate(zip(ends,pairs,strict=True)):
        n=i*24
        require(n<len(deadlines),'missing sample')
        start=deadlines[n]-durations[n]
        require(end+.001>=max(last,i*1000,start)+busy,'pair interval')
        last=end

def rebuild(base,receipt,raw):
    info=receipt['info']
    require(sha(raw)==receipt['log'],'log')
    ticks=(base/'ticks.json').read_bytes()
    require(sha(ticks)==receipt['ticks'],'ticks')
    timings=json.loads(ticks)
    ends=timings['finishedMs']
    durations=timings['elapsedMs']
    deadlines=timings['endMs']
    require(len(ends)==20 and all(v>=i*1000 and math.isfinite(v) for i,v in enumerate(ends))
            and ends==sorted(ends) and len(durations)==480 and all(0<=v<1e6 for v in durations)
            and len(deadlines)==480 and deadlines==sorted(deadlines)
            and all(math.isfinite(v) and v>=n*1000/24 for n,v in enumerate(deadlines)),'clock')
    with sqlite3.connect(':memory:') as db:
        db.execute('CREATE TABLE trace(n INTEGER PRIMARY KEY,stage TEXT,i INT,record TEXT,UNIQUE(stage,i))')
        pairs=[0.0]*20
        for n,line in enumerate(raw.splitlines()):
            row=json.loads(line)
            require(row['run']==info['run'],'run')
            if row['stage'] in ('see','depth'):
                pairs[row['i']]+=row['ms']
            db.execute('INSERT INTO trace VALUES(?,?,?,?)',(n,row['stage'],row['i'],line.decode()))
        require(db.execute('PRAGMA integrity_check').fetchone()==('ok',) and
                db.execute('SELECT COUNT(*) FROM trace').fetchone()==(101,),'rows')
        clock_bounds(durations,deadlines,ends,pairs)
        stream=iter(db.execute('SELECT record FROM trace ORDER BY n').fetchall())
        def replay(stage,i,req,image):
            row=json.loads(next(stream)[0])
            require(row['image']==image and row['wire']==sha(json.dumps(req).encode()),'input')
            return row
        with tempfile.TemporaryDirectory() as tmp:
            v=Vault(Path(tmp),info['run'],info['commit'],info['utc'])
            v.audit['verified_by']='r750-palette'
            got,key,notes,sensor,_=play(v,replay,base/'course.mp4')
            require(next(stream,None) is None and v.expected==receipt['head'] and sensor==receipt['sensor'],'trace')
            card,digest=mount_verified(str(base/'VISION.json'),str(base/'VISION.jsonl'))
            require(v.read('VISION')==card and digest==v.expected['VISION'],'record')
    hit={s:sorted(i for i,v in variants.items() if v==key[s][i]) for s,variants in got.items()}
    totals={s:len(h) for s,h in hit.items()}
    totals['saved']=len(notes)
    totals['retrieved']=sum(int(i) in hit['later'] for i in notes)
    waits=[v-i*1000 for i,v in enumerate(ends)]
    totals['priorHits']=sum(str(i-1) in notes for i in hit['previous'])
    extra=dict(sensor=sensor,slotHits=hit,sensorLate=[i for i,v in enumerate(deadlines) if v>(i+1)*1000/24],
        sensorMedianMs=round(statistics.median(durations),2),sensorMaxMs=round(max(durations),2),
        medianPairMs=round(statistics.median(waits),2),maxPairMs=round(max(waits),2),
        latePairs=[i for i,v in enumerate(waits) if v>1000],savedSeconds=sorted(map(int,notes)))
    for s in ('see','depth','later','previous'):
        extra[s]=dict(eligible=sum(t!='unknown' for t in key[s].values()),
                      correct=sum(key[s][i]!='unknown' for i in hit[s]),
                      withheld=sum(key[s][i]=='unknown' for i in hit[s]))
    for s in ('later','previous'):
        extra[s]['indexedHits']=sum(lookup(notes,i,s=='previous')==target
                                    for i,target in key[s].items() if target!='unknown')
        extra[s]['indexedFalse']=sum(lookup(notes,i,s=='previous')!='unknown'
                                     for i,target in key[s].items() if target=='unknown')
    return totals,extra

def verify(base,pin):
    clean(pin)
    receipt=json.loads((base/'complete.json').read_bytes())
    info=receipt['info']
    require(info['commit']==pin and info['model']==MODEL and info['digest']==DIGEST and
            sha((ROOT/'.claude/blind750.py').read_bytes())==info['reader'] and
            json.loads((base.parent/'r750-launch.lock').read_bytes())==info,'identity')
    read=(base.parent/'r750-read.json').read_bytes()
    counts,extra=rebuild(base,receipt,(base/'log.ndjson').read_bytes())
    result=dict(run=info['run'],log=receipt['log'],counts=counts)
    require(json.dumps(result,sort_keys=True)==json.dumps(json.loads(read),sort_keys=True),'blind')
    return dict(**result,detail=extra,commit=pin,reader=info['reader'],recount=sha(read),
                sqliteRows=101,version=info['version'])

if __name__=='__main__':
    print(json.dumps(verify(Path(sys.argv[1]),sys.argv[2]),separators=(',',':')))
