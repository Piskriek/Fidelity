"""Offline replay of a completed run. No service calls or edits to the original evidence."""
import sys,sqlite3,tempfile,json,statistics,hashlib
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from runner import sha,require,message,MODEL,DIGEST,ROOT,clean
from clip import LABELS,ORDER
from memory import Vault
from sol.planet import mount_verified
import season

def verify(base,pin):
    clean(pin)
    receipt=json.loads((base/'complete.json').read_text())
    info=receipt['info']
    require(info['commit']==pin and info['model']==MODEL and info['digest']==DIGEST,'identity')
    require(json.loads((base.parent/'r746-launch.lock').read_text())==info,'lock')
    raw=(base/'log.ndjson').read_bytes()
    require(sha(raw)==receipt['log'],'trace')
    db=sqlite3.connect(':memory:')
    db.execute('CREATE TABLE trace(seq INTEGER PRIMARY KEY, kind TEXT, data TEXT)')
    for i,line in enumerate(raw.splitlines()):
        row=json.loads(line)
        require(row['run']==info['run'],'run')
        db.execute('INSERT INTO trace VALUES(?,?,?)',(i,row['kind'],json.dumps(row['data'])))
    db.commit()
    require(db.execute('pragma integrity_check').fetchone()==('ok',),'db')
    def of(kind):
        return [json.loads(d) for d, in db.execute('SELECT data FROM trace WHERE kind=? ORDER BY seq',(kind,))]
    (rows,)=of('timing')
    events=iter(db.execute('SELECT kind,data FROM trace ORDER BY seq'))
    def take(kind):
        key,text=next(events)
        require(key==kind,'sequence')
        return json.loads(text)
    def record(kind,data):
        require(take(kind)==data,'event')
    def repeat(stage,index,role,prompt,menu,picture=None):
        c=take('call')
        request=message(prompt,menu,picture)
        require((stage,index,role,prompt,menu)==tuple(c[k] for k in ['stage','index','role','prompt','menu']),'context')
        require(sha(json.dumps(request).encode())==c['wire'] and
                c['image_sha']==(sha(picture) if picture else None),'wire')
        require(json.loads(c['content'])=={'action':c['answer']} and c['answer'] in menu,'decode')
        return c['answer']
    def reconstruct(samples,observe):
        for i,(tick,start,end,value) in enumerate(rows):
            require(tick==i and start>=i,'clock')
            if end is None:
                require(start>=i+1 and value is None,'skip')
            else:
                require(observe(i,samples[i])==value and end>=start,'image')
        return rows
    season.timed=reconstruct
    table=season.read_course(ROOT/'.claude/course746.json')
    repeat('warm',-1,'P','Select OK.',['OK'])
    images=[(base/f'view-{k+1:02d}.png').read_bytes() for k in range(12)]
    with tempfile.TemporaryDirectory() as t:
        v=Vault(Path(t),info['run'],pin,info['utc'])
        sizes=season.season(table,v,repeat,record,images)
        require(next(events,None) is None and sizes==receipt['sizes'] and v.expected==receipt['heads'],'replay')
        for name,key in v.expected.items():
            card,stamp=mount_verified(str(base/(name+'.json')),str(base/(name+'.jsonl')))
            require(stamp==key and v.read(name)==card,'saturn')
    calls=of('call')
    played=of('round')
    sent=[r for r in rows if r[2] is not None]
    good=[r for r in sent if r[2]<=r[0]+1]
    kept={i:v for i,_,_,v in good if v in LABELS}
    truth=[LABELS[k] for k in ORDER]
    def answers(stage):
        return [c['answer'] for c in calls if c['stage']==stage]
    def hits(stage,target):
        return sum(a==b for a,b in zip(answers(stage),target,strict=True))
    def guesses(stage):
        return sum(a!='UNKNOWN' for a in answers(stage))
    results=[d['public']['winner'] for d in played]
    scores=[[sum(s[2] for s in shots) for shots in d['games'].values()] for d in played]
    counts=dict(calls=len(calls),attempts=len(sent),ontime=len(good),visible=sum(v==truth[i] for i,_,_,v in good),
        dropped=12-len(good),remembered=hits('recall-full',truth),
        faithful=sum(val==kept.get(i) for i,val in enumerate(answers('recall-full'))),
        false_memory=sum(i not in kept and v!='UNKNOWN' for i,v in enumerate(answers('recall-full'))),
        blank_guesses=guesses('recall-blank'),winner_hits=hits('winner-full',results),
        winner_guesses=guesses('winner-blank'),shared=sum('tip' in r['public'] for r in played),
        wins=results.count('P'),makes=sum(x[0] for x in scores),other_makes=sum(x[1] for x in scores))
    independent=base.parent/'r746-read.json'
    require(sha((ROOT/'.claude/blind746.py').read_bytes())==info['reader'],'reader')
    expected=dict(run=info['run'],log=receipt['log'],counts=counts)
    require(expected==json.loads(independent.read_text(encoding='utf-8-sig')),'independent mismatch')
    ms=[round(1000*(end-start),1) for _,start,end,_ in sent]
    starts=[round(1000*start,1) for _,start,_,_ in sent]
    summary=dict(counts=counts,shots=scores,winners=results,daysPerCartridge=sizes,visionEntries=len(kept),
        allImageHits=sum(v==truth[i] for i,_,_,v in sent),latencyMs=ms,startsMs=starts,
        correctNotes=sum(v==truth[i] for i,v in kept.items()),late=len(sent)-len(good),skipped=12-len(sent),
        paceChoices={a:answers('putt').count(a) for a in season.PACE},
        unknownWithNotes=answers('recall-full').count('UNKNOWN'),traceHash=receipt['log'],
        reader=info['reader'],commit=pin,run=info['run'],sqliteRows=len(raw.splitlines()),version=info['version'])
    print(json.dumps(summary,separators=(',',':')))

if __name__=='__main__':
    verify(Path(sys.argv[1]),sys.argv[2])
