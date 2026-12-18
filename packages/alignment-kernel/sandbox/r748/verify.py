"""Offline only. Reconstruct every request, memory admission and outcome."""
import json,sys,tempfile,sqlite3,statistics
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from operator_sol import ROOT,sha,clean,MODEL,DIGEST,Vault,play,require
from experiment import FLAGS,NEG,LABELS,KINDS
from sol.planet import mount_verified

def measure(got,key,ms,notes,predicted):
    hits={s:[i for i in range(len(answers)) if answers[i]==key[s][i]] for s,answers in got.items()}
    require(all(predicted[i]==key['plain'][i] for i in range(24)),'observer')
    extra={}
    for s in FLAGS+('objects',):
        names=KINDS if s=='objects' else LABELS
        extra[s]=dict(perClass=[sum(i in hits[s] and i<20 and key[s][i]==name for i in got[s]) for name in names],
            absent=sum(i>=20 for i in hits[s]),outside=sum(a not in names for a in got[s].values()))
    for s in ('world','stereo','numbers','mono'):
        extra[s]=dict(bothInPair=sum(i in hits[s] and i+1 in hits[s] for i in range(0,16,2)),
                      unknown=sum(a==NEG for a in got[s].values()))
    extra['world']['perAxis']=[sum(i//2%2==j for i in hits['world']) for j in range(2)]
    extra['saved']=len(notes)
    extra['wrong']=sum(v!=key['plain'][int(k)] for k,v in notes.items())
    extra['recovered']=sum(int(k) not in hits['plain'] for k in notes)
    extra['bothConfirmed']=sum(int(k) in hits['plain'] and int(k) in hits['mirror'] for k in notes)
    extra['contradicted']=sum(any(got[s][int(k)] in LABELS[:-1] and got[s][int(k)]!=label
                                  for s in ('plain','mirror')) for k,label in notes.items())
    extra['savedHits']=sum(key['recall'][i]!=NEG for i in hits['recall'])
    extra['emptyMisses']=sum(x==NEG and i not in hits['recall'] for i,x in key['recall'].items())
    extra['medianMs']={s:round(statistics.median(times.values()),2) for s,times in ms.items()}
    extra['slotHits']=hits
    return {s:len(v) for s,v in hits.items()},extra

def rebuild(base,receipt,raw):
    info=receipt['info']
    require(sha(raw)==receipt['log'],'log')
    with sqlite3.connect(':memory:') as db:
        db.execute('CREATE TABLE transcript(n INTEGER PRIMARY KEY,stage TEXT,i INT,record TEXT,UNIQUE(stage,i))')
        for n,line in enumerate(raw.splitlines()):
            row=json.loads(line)
            require(row['run']==info['run'],'identity')
            db.execute('INSERT INTO transcript VALUES(?,?,?,?)',(n,row['stage'],row['i'],line.decode()))
        require(db.execute('PRAGMA integrity_check').fetchone()==('ok',) and
                db.execute('SELECT COUNT(*) FROM transcript').fetchone()==(245,),'rows')
        stream=iter(db.execute('SELECT record FROM transcript ORDER BY n'))
        def replay(stage,i,req,image):
            row=json.loads(next(stream)[0])
            require(row['wire']==sha(json.dumps(req).encode()) and row['image']==image,'input')
            return row
        with tempfile.TemporaryDirectory() as tmp:
            v=Vault(Path(tmp),info['run'],info['commit'],info['utc'])
            v.audit['verified_by']='r748-flag-observer'
            summary=measure(*play(v,replay))
            for s in FLAGS:
                truncated=db.execute("SELECT COUNT(*) FROM transcript WHERE stage=? AND json_extract(record,'$.stop')='length'",(s,)).fetchone()[0]
                summary[1][s]['truncated']=truncated
                if s in FLAGS[:4]:
                    from experiment import parse
                    bad=sum(parse(s,json.loads(r)) is None for r, in db.execute('SELECT record FROM transcript WHERE stage=?',(s,)))
                    summary[1][s]['malformed']=bad-truncated
            require(next(stream,None) is None and v.expected==receipt['head'],'timeline')
            card,digest=mount_verified(str(base/'VISION.json'),str(base/'VISION.jsonl'))
            require(v.read('VISION')==card and digest==v.expected['VISION'],'record')
    return summary

def verify(base,pin):
    clean(pin)
    receipt=json.loads((base/'complete.json').read_bytes())
    info=receipt['info']
    require(info['commit']==pin and info['model']==MODEL and info['digest']==DIGEST and
            sha((ROOT/'.claude/blind748.py').read_bytes())==info['reader'] and
            json.loads((base.parent/'r748-launch.lock').read_bytes())==info,'identity')
    read=(base.parent/'r748-read.json').read_bytes()
    counts,extra=rebuild(base,receipt,(base/'log.ndjson').read_bytes())
    result=dict(run=info['run'],log=receipt['log'],counts=counts)
    require(json.dumps(result,sort_keys=True)==json.dumps(json.loads(read),sort_keys=True),'blind')
    return dict(**result,detail=extra,commit=pin,reader=info['reader'],recount=sha(read),
                sqliteRows=245,version=info['version'])

if __name__=='__main__':
    print(json.dumps(verify(Path(sys.argv[1]),sys.argv[2]),separators=(',',':')))
