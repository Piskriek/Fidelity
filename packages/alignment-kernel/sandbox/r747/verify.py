"""Offline reconstruction. Nothing is read from a model or a live web service."""
import json,sys,tempfile,sqlite3,statistics
from collections import Counter
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from worker import plain,sha,ROOT,require,clean,MODEL,DIGEST,Vault
from film import TRUTH,LABELS,UNKNOWN,decode,observer
from study import trials,body,release
from sol.planet import mount_verified
from clip import ORDER

def metrics(calls,clock,notes):
    def pick(stage):
        return [c for c in calls if c['stage']==stage]
    def arms(stage):
        items=pick(stage)
        return [dict(hits=sum(r['answer']==LABELS[r['index']] for r in items[k:k+4]),
                     repeats=sum(r['answer']==items[k]['answer'] for r in items[k+1:k+4]),
                     first=items[k]['answer']==LABELS[items[k]['index']],
                     firstCopies=sum(r['answer']==LABELS[items[k]['index']] for r in items[k+1:k+4]))
                for k in range(0,64,4)]
    actual=[row for row in clock if row[2] is not None]
    timely=[row for row in actual if row[2]<=row[0]+1]
    out=dict(calls=len(calls),attempted=len(actual),timely=len(timely),saved=len(notes),
             saved_wrong=sum(v!=TRUTH[int(k)] for k,v in notes.items()),
             recovered=sum(v!=clock[int(k)][3][0] for k,v in notes.items()))
    for j,name in enumerate(('primary','mirror','pixel')):
        out[name+'_hits']=sum(r[3][j]==TRUTH[r[0]] for r in actual)
    for name in ('list','lookup'):
        answers={str(c['index']):c['answer'] for c in pick(name)}
        out[name+'_hits']=sum(answers[k]==v for k,v in notes.items())
        out[name+'_false']=sum(k not in notes and a!=UNKNOWN for k,a in answers.items())
    out['blank_guesses']=sum(c['answer']!=UNKNOWN for c in pick('blank'))
    extra={}
    for name in ['stable','tagged']:
        blocks=arms(name)
        out[name+'_hits']=sum(b['hits'] for b in blocks)
        extra[name]=dict(correctLead=sum(b['first'] for b in blocks),
           laterEqualsLeadAnswer=sum(b['repeats'] for b in blocks),
           laterEqualsLeadImage=sum(b['firstCopies'] for b in blocks),
           perMenu=[sum(b['hits'] for b in blocks[i::4]) for i in range(4)],
           perLead=[sum(b['hits'] for j,b in enumerate(blocks) if (j//4+j%4)%4==i) for i in range(4)],
           answers=Counter(c['answer'] for c in pick(name)))
    diff=Counter()
    for a,b in zip(pick('stable'),pick('tagged'),strict=True):
        require((a['menu'],a['index'],a['image_sha'])==(b['menu'],b['index'],b['image_sha']),'pair')
        goal=LABELS[a['index']]
        diff['both' if a['answer']==b['answer']==goal else 'stableOnly' if a['answer']==goal
             else 'taggedOnly' if b['answer']==goal else 'neither']+=1
    extra['paired']=diff
    original=[2,0,1,3,6,4,7,5,9,8,11,10]
    extra['baseline']=dict(correct=sum(c['answer']==LABELS[ORDER[original[c['index']]]] for c in pick('baseline')),
                           answers=Counter(c['answer'] for c in pick('baseline')))
    extra['plainHits']=sum(c['answer']==LABELS[c['index']] for c in pick('plain'))
    extra['plainUnparsed']=sum(c['answer']=='OTHER' for c in pick('plain'))
    for n,k in enumerate(('colour','side')):
        extra[k+'Hits']=sum(c['answer']==LABELS[c['index']].split('_')[n] for c in pick(k))
    extra['noImageGuesses']=sum(c['answer']!=UNKNOWN for c in pick('no-image'))
    valid=[r for r in actual if TRUTH[r[0]]!=UNKNOWN]
    extra['concreteHits']=[sum(r[3][j]==TRUTH[r[0]] for r in valid) for j in range(3)]
    extra['concreteAttempts']=len(valid)
    extra['invalidReleases']=sum(TRUTH[int(k)]==UNKNOWN for k in notes)
    extra['consensus']=sum(clock[int(k)][3]==[v,v,v] for k,v in notes.items())
    extra['constantSingleViewCoverage']={x:sum(v==x==TRUTH[i] for i,_,_,(_,_,v) in timely) for x in LABELS}
    extra['ms']=[round((r[2]-r[1])*1000,2) if r[2] is not None else None for r in clock]
    extra['medianMs']=round(1000*statistics.median([r[2]-r[1] for r in actual]),1) if actual else None
    extra['releasedSeconds']=sorted(map(int,notes))
    extra['pixelSequenceCorrect']=[r[0] for r in actual if r[3][2]==TRUTH[r[0]]]
    extra['primarySequenceCorrect']=[r[0] for r in actual if r[3][0]==TRUTH[r[0]]]
    extra['mirrorSequenceCorrect']=[r[0] for r in actual if r[3][1]==TRUTH[r[0]]]
    for key in ('lookup','list'):
        extra[key+'CorrectKeys']=[c['index'] for c in pick(key) if c['answer']==notes.get(str(c['index']))]
    return out,extra

def replay(base,pin):
    clean(pin)
    receipt=json.loads((base/'complete.json').read_text())
    info=receipt['info']
    require(info['commit']==pin and info['model']==MODEL and info['digest']==DIGEST,'identity')
    require(json.loads((base.parent/'r747-launch.lock').read_text())==info,'lock')
    require(sha((ROOT/'.claude/blind747.py').read_bytes())==info['reader'],'reader')
    raw=(base/'log.ndjson').read_bytes()
    require(sha(raw)==receipt['log'],'trace')
    db=sqlite3.connect(':memory:')
    db.execute('CREATE TABLE e(i INTEGER PRIMARY KEY,k TEXT,d TEXT)')
    for i,line in enumerate(raw.splitlines()):
        event=json.loads(line)
        require(event['run']==info['run'],'run')
        db.execute('INSERT INTO e VALUES(?,?,?)',(i,event['kind'],json.dumps(event['data'])))
    db.commit()
    require(db.execute('pragma integrity_check').fetchone()==('ok',),'SQLite')
    def of(kind):
        return [json.loads(d) for d, in db.execute('SELECT d FROM e WHERE k=? ORDER BY i',(kind,))]
    (clock,)=of('clock')
    (notes,)=of('release')
    stream=iter(db.execute('SELECT k,d FROM e ORDER BY i'))
    def take(kind):
        k,d=next(stream)
        require(k==kind,'chronology')
        return json.loads(d)
    def record(kind,d):
        require(take(kind)==d,'event')
    def ask(stage,index,prompt,menu,picture,prefix):
        c=take('call')
        require([stage,index,prompt,menu,prefix]==[c[k] for k in ('stage','index','prompt','menu','prefix')],'request')
        require(c['wire']==sha(json.dumps(body(prompt,menu,picture,prefix)).encode()),'wire')
        require(c['image_sha']==(sha(picture) if picture else None),'image')
        require(type(c['inp']) is int and type(c['out']) is int and
                0<c['inp']<=1385 and 0<c['out']<=48,'tokens')
        if menu is not None:
            require(json.loads(c['content'])=={'action':c['answer']} and c['stop']=='stop' and c['answer'] in menu,'menu')
        else:
            require(c['stop'] in ('stop','length') and isinstance(c['content'],str) and
                    c['answer']==(plain(c['content']) if c['stop']=='stop' else 'OTHER'),'free')
        return c['answer']
    def again(frames,scan):
        require(len(clock)==len(frames),'size')
        for i,_,end,a in clock:
            if end is not None:
                require(scan(i,frames[i])==a,'pixel and model answers')
        return clock
    control=[p.read_bytes() for p in sorted((base/'controls').glob('view-*.png'))]
    require(len(control)==12,'control size')
    frames=decode(base)
    ask('warm',-1,'Select OK.',['OK'],None,'')
    with tempfile.TemporaryDirectory() as t:
        v=Vault(Path(t),info['run'],pin,info['utc'])
        v.audit['verified_by']='r747-observer'
        trials(v,ask,record,control,frames,again)
        require(next(stream,None) is None and v.expected==receipt['head'],'head')
        card,digest=mount_verified(str(base/'VISION.json'),str(base/'VISION.jsonl'))
        require(v.read('VISION')==card and digest==v.expected['VISION'],'cartridge')
    counts,extra=metrics(of('call'),clock,notes)
    read=(base.parent/'r747-read.json').read_bytes()
    envelope=dict(run=info['run'],log=receipt['log'],counts=counts)
    require(json.dumps(json.loads(read),sort_keys=True)==json.dumps(envelope,sort_keys=True),'blind totals')
    result=dict(**envelope,detail=extra,clip=sha((base/'course.mp4').read_bytes()),
        reader=info['reader'],recount=sha(read),commit=pin,version=info['version'],sqliteRows=len(raw.splitlines()))
    print(json.dumps(result,separators=(',',':')))

if __name__=='__main__':
    replay(Path(sys.argv[1]),sys.argv[2])
