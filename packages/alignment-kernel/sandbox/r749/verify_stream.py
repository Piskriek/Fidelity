"""Offline replay. No external requests."""
import json,sys,tempfile,sqlite3,statistics,math
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from run_sol import ROOT,sha,clean,MODEL,DIGEST,Vault,play,require,UNKNOWN
from sol.planet import mount_verified

def rebuild(base,receipt,raw):
    info=receipt['info']
    require(sha(raw)==receipt['log'],'log')
    ticks=(base/'ticks.json').read_bytes()
    require(sha(ticks)==receipt['ticks'],'ticks')
    timings=json.loads(ticks)
    ends=timings['finishedMs']
    durations=timings['elapsedMs']
    late=timings['late']
    require(len(ends)==24 and all(v>=i*1000 and math.isfinite(v) for i,v in enumerate(ends))
            and ends==sorted(ends) and len(durations)==576 and all(0<=v<1e6 for v in durations)
            and late==sorted(set(late)) and all(type(i)==int and 0<=i<576 for i in late),'clock')
    with sqlite3.connect(':memory:') as db:
        db.execute('CREATE TABLE trace(n INTEGER PRIMARY KEY,stage TEXT,i INT,record TEXT,UNIQUE(stage,i))')
        for n,line in enumerate(raw.splitlines()):
            row=json.loads(line)
            require(row['run']==info['run'],'run')
            db.execute('INSERT INTO trace VALUES(?,?,?,?)',(n,row['stage'],row['i'],line.decode()))
        require(db.execute('PRAGMA integrity_check').fetchone()==('ok',) and
                db.execute('SELECT COUNT(*) FROM trace').fetchone()==(105,),'rows')
        stream=iter(db.execute('SELECT record FROM trace ORDER BY n').fetchall())
        def replay(stage,i,req):
            row=json.loads(next(stream)[0])
            require(row['wire']==sha(json.dumps(req).encode()),'input')
            return row
        with tempfile.TemporaryDirectory() as tmp:
            v=Vault(Path(tmp),info['run'],info['commit'],info['utc'])
            v.audit['verified_by']='r749-stereo'
            got,key,notes,sensor,_=play(v,replay)
            require(next(stream,None) is None and v.expected==receipt['head'] and sensor==receipt['sensor'],'trace')
            card,digest=mount_verified(str(base/'VISION.json'),str(base/'VISION.jsonl'))
            require(v.read('VISION')==card and digest==v.expected['VISION'],'record')
    hit={s:sorted(i for i,v in variants.items() if v==key[s][i]) for s,variants in got.items()}
    totals={s:len(h) for s,h in hit.items()}
    totals['saved']=len(notes)
    totals['retrieved']=sum(int(i) in hit['recall'] for i in notes)
    waits=[v-i*1000 for i,v in enumerate(ends)]
    extra=dict(sensor=sensor,slotHits=hit,sensorLate=late,sensorMedianMs=round(statistics.median(durations),2),
               sensorMaxMs=round(max(durations),2),medianPairMs=round(statistics.median(waits),2),
               maxPairMs=round(max(waits),2),latePairs=[i for i,v in enumerate(waits) if v>1000],
               unsupportedRecall=sum(str(i) not in notes and i not in hit['recall'] for i in range(24)))
    for s in ('relative','bearing'):
        extra[s+'Both']=sum(i in hit[s] and i+1 in hit[s] for i in range(0,16,2))
    for s in ('depth','ranked'):
        extra[s+'Valid']=sum(key[s][i]!=UNKNOWN for i in hit[s])
        extra[s+'Invalid']=len(hit[s])-extra[s+'Valid']
    return totals,extra

def verify(base,pin):
    clean(pin)
    receipt=json.loads((base/'complete.json').read_bytes())
    info=receipt['info']
    require(info['commit']==pin and info['model']==MODEL and info['digest']==DIGEST and
            sha((ROOT/'.claude/blind749.py').read_bytes())==info['reader'] and
            json.loads((base.parent/'r749-launch.lock').read_bytes())==info,'identity')
    read=(base.parent/'r749-read.json').read_bytes()
    counts,extra=rebuild(base,receipt,(base/'log.ndjson').read_bytes())
    result=dict(run=info['run'],log=receipt['log'],counts=counts)
    require(json.dumps(result,sort_keys=True)==json.dumps(json.loads(read),sort_keys=True),'blind')
    return dict(**result,detail=extra,commit=pin,reader=info['reader'],recount=sha(read),
                sqliteRows=105,version=info['version'])

if __name__=='__main__':
    print(json.dumps(verify(Path(sys.argv[1]),sys.argv[2]),separators=(',',':')))
