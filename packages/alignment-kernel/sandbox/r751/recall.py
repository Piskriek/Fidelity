"""Fresh process. Resolve the time before passing one attested event to Qwen."""
import sys,datetime,json,os,re,time,sqlite3
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
sys.path.insert(1,str(HERE.parent/'r750'))
from timeline import Timeline
from trial import ROOT,MODEL,DIGEST,require,clean,inventory,sha,resources,live,message
from sol.planet import mount_verified

SOURCE='080fabdc02a994af6c17b332f5605a0c347bc90fc7d4a0442f51cef4123f9e23'
LEDGER='0e86f182ea32185915f1ac711027cb3de33791ccf524c199415e7b38e2700d33'
MODES=('previous','next','prior_event','blank')

def mount(home):
    base=home/'r750-evidence'
    blob=(base/'complete.json').read_bytes()
    require(sha(blob)==SOURCE,'wrong recording')
    receipt=json.loads(blob)
    data,digest=mount_verified(str(base/'VISION.json'),str(base/'VISION.jsonl'))
    require(digest==receipt['head']['VISION']==LEDGER and data['ren']['cartridge_id']=='VISION'
        and data['isnad']['test_run_id']==receipt['info']['run'],'wrong memory')
    row,=data['commentary_log']
    return Timeline.from_record(json.loads(row['note'])['confirmed'],20)

def play(memory,send):
    totals={'warm':0,**{s:0 for s in MODES},**{s+'Known':0 for s in MODES[:-1]}}
    extra={s:dict(known=0,missing=0,abstentionFailures=0,truncated=0,routerErrors=0,success=[]) for s in MODES}
    def ask(stage,i,prompt):
        req=message(prompt,['OK'])
        del req['format']
        req['messages'][0]['content']='Read only the supplied record. Reply with one word.'
        row=send(stage,i,req)
        require(row['stage']==stage and row['i']==i and row['stop'] in ('stop','length')
                and type(row['inp'])==int and 0<row['inp']<=1385 and type(row['out'])==int and
                0<row['out']<=48 and 0<=row['ms']<1e7 and type(row['content'])==str,'reply')
        return row['content'].strip().lower().removesuffix('.') if row['stop']=='stop' else None
    totals['warm']=int(ask('warm',0,'Say OK.')=='ok')
    events={e.second:e.name for e in memory.events}
    for j in range(20):
        i=(j*7+13)%20
        for s in MODES[j%4:]+MODES[:j%4]:
            entry=None if s=='blank' else memory.resolve(i,s)
            record={} if entry is None else {'second':entry.second,'object':entry.name}
            answer=ask(s,i,'Return the object name, or unknown if no record. '+json.dumps(record,separators=(',',':')))
            expected={'blank':None,'previous':i-1,'next':i+1,
                      'prior_event':max((t for t in events if t<i),default=None)}[s]
            label=events.get(expected,'unknown')
            d=extra[s]
            d['routerErrors']+=record!=({} if label=='unknown' else {'second':expected,'object':label})
            d['known' if label!='unknown' else 'missing']+=1
            d['truncated']+=answer is None
            d['abstentionFailures']+=label=='unknown' and answer!='unknown'
            if answer==label:
                totals[s]+=1
                d['success'].append(i)
                if label!='unknown':
                    totals[s+'Known']+=1
    return totals,extra

def execute(folder,info,transport):
    memory=mount(folder.parent)
    count=0
    with (folder/'log.ndjson').open('x',encoding='utf8') as log:
        def ask(stage,i,req):
            nonlocal count
            count+=1
            require(count<=81,'budget')
            wire=sha(json.dumps(req).encode())
            t=time.perf_counter()
            row=transport(req,stage,i)
            row.update(ms=(time.perf_counter()-t)*1000,stage=stage,i=i,run=info['run'],wire=wire)
            log.write(json.dumps(row,separators=(',',':'))+'\n')
            log.flush()
            os.fsync(log.fileno())
            return row
        play(memory,ask)
    require(count==81 and mount(folder.parent)==memory,'incomplete or changed')
    return dict(info=info,source=SOURCE,log=sha((folder/'log.ndjson').read_bytes()))

def replay(folder,pin):
    clean(pin)
    receipt=json.loads((folder/'complete.json').read_bytes())
    info=receipt['info']
    require(json.loads((folder.parent/'r751-launch.lock').read_bytes())==info and info['commit']==pin
            and info['model']==MODEL and info['digest']==DIGEST and receipt['source']==SOURCE
            and sha((ROOT/'.claude/blind751.py').read_bytes())==info['reader'],'identity')
    raw=(folder/'log.ndjson').read_bytes()
    require(sha(raw)==receipt['log'],'trace')
    with sqlite3.connect(':memory:') as db:
        db.execute('CREATE TABLE trace(n INTEGER PRIMARY KEY,stage TEXT,i INT,record TEXT,UNIQUE(stage,i))')
        for n,line in enumerate(raw.splitlines()):
            row=json.loads(line)
            require(row['run']==info['run'],'run')
            db.execute('INSERT INTO trace VALUES(?,?,?,?)',(n,row['stage'],row['i'],line.decode()))
        require(db.execute('PRAGMA integrity_check').fetchone()==('ok',) and
                db.execute('SELECT COUNT(*) FROM trace').fetchone()==(81,),'rows')
        stream=iter(db.execute('SELECT record FROM trace ORDER BY n'))
        def resend(stage,i,req):
            row=json.loads(next(stream)[0])
            require(row['wire']==sha(json.dumps(req).encode()),'input')
            return row
        counts,detail=play(mount(folder.parent),resend)
        require(next(stream,None) is None,'trailing')
    result=dict(run=info['run'],log=receipt['log'],counts=counts)
    read=(folder.parent/'r751-read.json').read_bytes()
    require(json.dumps(result,sort_keys=True)==json.dumps(json.loads(read),sort_keys=True),'blind')
    return dict(**result,detail=detail,commit=pin,reader=info['reader'],recount=sha(read),
                sqliteRows=81,source=SOURCE,version=info['version'])

def main(mode,pin,reader):
    require(mode in ('check','run') and re.fullmatch('[0-9a-f]{40}',pin),'operator arguments')
    identity='|'.join([os.environ['COMPUTERNAME'],Path.cwd().as_posix(),Path(os.environ['LOCALAPPDATA']).as_posix()])
    require(Path.cwd()==ROOT and sha(identity.lower().encode())==
            'c81b7f13111b80e530d3ab055c879551c2ae357368b8c109e9a917d5693a057a','Sol worktree')
    clean(pin)
    require(sha((ROOT/'.claude/blind751.py').read_bytes())==reader,'blind reader')
    home=Path(os.environ['LOCALAPPDATA'])/'Fidelity'
    require(home.is_absolute() and home.resolve()==home and home.is_dir(),'private store')
    folder=home/'r751-evidence'
    lock=home/'r751-launch.lock'
    pre=home/'r751-preflight'
    require(not lock.exists() and not folder.exists() and not (home/'r751-read.json').exists(),'reserved')
    version=inventory()
    if mode=='check':
        require(len(mount(home).events)==16,'source coverage')
        free=resources()
        pre.mkdir()
        (pre/'pin').write_text(pin+' '+reader+' '+version)
        print('preflight',version,81,free)
        return
    require((pre/'pin').read_text()==pin+' '+reader+' '+version,'check first')
    mount(home)
    free=resources()
    utc=datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    run=utc.replace(':','').replace('-','')
    info=dict(run=run,commit=pin,utc=utc,reader=reader,free=free,version=version,
              model=MODEL,digest=DIGEST,pid=os.getpid())
    with lock.open('x') as handle:
        json.dump(info,handle)
    folder.mkdir()
    receipt=execute(folder,info,live)
    clean(pin)
    require(inventory()==version,'inventory changed')
    with (folder/'complete.json').open('x') as dst:
        json.dump(receipt,dst)
    print('complete',run,'independent count next')

if __name__=='__main__':
    if sys.argv[1]=='replay':
        print(json.dumps(replay(Path(sys.argv[2]),sys.argv[3]),separators=(',',':')))
    else:
        main(*sys.argv[1:])
