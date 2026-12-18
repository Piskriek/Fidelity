"""Time a 24 Hz synthetic sensor and 1 Hz dual model requests independently."""
import sys,time,json,datetime,os,re
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from threading import Event
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from scene import measure,interpret,pose,UNKNOWN,COLORS,world
from operator_sol import ROOT,MODEL,DIGEST,require,sha,clean,resources,inventory,live,Vault
from runner import message

def prompt(stage,i,question):
    req=message(question,['OK'])
    del req['format']
    req['messages'][0]['content']='Ref '+sha(f'sample{i}'.encode())[:12]+'. Reply with one word only.'
    return req

def play(v,transport,pace=False):
    got={}
    answer={}
    finish=[]
    def ask(stage,i,q,goal):
        req=prompt(stage,i,q)
        row=transport(stage,i,req)
        require(row['stage']==stage and row['i']==i and row['stop'] in ('stop','length')
                and type(row['inp'])==int and 0<row['inp']<=1385 and type(row['out'])==int
                and 0<row['out']<=48 and 0<=row['ms']<1e7 and type(row['content'])==str,'answer')
        got.setdefault(stage,{})[i]=row['content'].strip().lower().removesuffix('.') if row['stop']=='stop' else None
        answer.setdefault(stage,{})[i]=goal
    ask('warm',0,'Say OK.','ok')
    def compare(i,points,origin):
        goal=interpret(points)
        if points:
            raw='Camera depth in mm. '+' '.join(c+' '+str(round(points[c][2]))+'.' for c in COLORS[::(-1 if i%2 else 1)])
        else:
            raw='Camera depth unavailable.'
        numeric=raw+' Which colour has smaller depth? Say red, blue or unknown if missing or tied.'
        # A rank explicitly supplies the answer. Measure reading it, never credit geometry to the model.
        ranked=('Sensor nearest first: '+', '.join(sorted(COLORS,key=lambda c:points[c][2]))+'.'
                if goal!=UNKNOWN else 'No unique nearest marker.')
        tasks=[('depth',numeric),('ranked',ranked+' Give the first colour or say unknown if none.')]
        for stage,q in tasks[::-1] if (i & 14).bit_count()%2 else tasks:
            if stopped.is_set():
                return
            ask(stage,i,q,goal)
        finish.append((time.perf_counter()-origin)*1000)
    jobs=[]
    stopped=Event()
    def guarded(*args):
        if stopped.is_set():
            return
        try:
            compare(*args)
        except BaseException:
            stopped.set()
            raise
    with ThreadPoolExecutor(max_workers=1) as pool:
        def submit(*args):
            if stopped.is_set():
                raise RuntimeError('measurement stopped')
            jobs.append(pool.submit(guarded,*args))
        try:
            frames,summary,timing=measure(pace,submit)
            for job in jobs:
                job.result()
        finally:
            stopped.set()
            for job in jobs:
                job.cancel()
    timing['finishedMs']=finish
    # Historical archive. A delayed result can be recorded but never counted as live.
    notes={str(i):interpret(p) for i,p in enumerate(frames)
           if interpret(p)!=UNKNOWN and interpret(p) in (got['ranked'][i],got['depth'][i])}
    v.add('VISION',{'day':1,'confirmed':notes})
    del notes
    for i in range(16):
        x,z=pose(i)
        _,truth=world(i)
        side='left' if x<0 else 'right'
        require(z>0 and x!=0 and truth==side,'reference transform')
        tasks=[('relative',f'Local ball X={x} cm, forward={z} cm. Negative X means left, positive means right. Which side?'),
               ('bearing',f'The player sensor located the ball {abs(x)} cm to the {side} and {z} cm ahead. Which side?')]
        for stage,q in tasks[::-1] if (i//2)%2 else tasks:
            ask(stage,i,q,truth)
    card,=v.records('VISION')
    saved=card['confirmed']
    for i in range(24):
        entries={str(i):saved[str(i)]} if str(i) in saved else {}
        ask('recall',i,'Return the recorded colour or unknown if absent. Record: '+json.dumps(entries),
            saved.get(str(i),UNKNOWN))
    return got,answer,saved,summary,timing

def execute(folder,info,transport,pace=True):
    v=Vault(folder,info['run'],info['commit'],info['utc'])
    v.audit['verified_by']='r749-stereo'
    count=0
    with (folder/'log.ndjson').open('x',encoding='utf8') as log:
        def ask(stage,i,req):
            nonlocal count
            count+=1
            require(count<=105,'budget')
            wire=sha(json.dumps(req).encode())
            t=time.perf_counter()
            row=transport(req,stage,i)
            row.update(ms=(time.perf_counter()-t)*1000,stage=stage,i=i,run=info['run'],wire=wire)
            log.write(json.dumps(row,separators=(',',':'))+'\n')
            log.flush()
            os.fsync(log.fileno())
            return row
        *_,summary,clock=play(v,ask,pace)
    require(count==105,'incomplete')
    ticks=json.dumps(clock).encode()
    with (folder/'ticks.json').open('xb') as f:
        f.write(ticks)
    return dict(info=info,head=v.expected,log=sha((folder/'log.ndjson').read_bytes()),
                sensor=summary,ticks=sha(ticks))

def preflight():
    _,meta,_=measure()
    require(meta['valid']==384 and meta['maxZerrorMM']==0,'calibration')
    for i in range(16):
        require((pose(i)[0]<0)==(world(i)[1]=='left'),'orientation')

def main(mode,pin,reader):
    require(mode in ('check','run') and re.fullmatch('[0-9a-f]{40}',pin),'operator arguments')
    identity='|'.join([os.environ['COMPUTERNAME'],Path.cwd().as_posix(),Path(os.environ['LOCALAPPDATA']).as_posix()])
    require(Path.cwd()==ROOT and sha(identity.lower().encode())==
            'c81b7f13111b80e530d3ab055c879551c2ae357368b8c109e9a917d5693a057a','Sol worktree')
    clean(pin)
    require(sha((ROOT/'.claude/blind749.py').read_bytes())==reader,'blind reader')
    home=Path(os.environ['LOCALAPPDATA'])/'Fidelity'
    require(home.is_absolute() and home.resolve()==home and home.is_dir(),'private store')
    folder=home/'r749-evidence'
    lock=home/'r749-launch.lock'
    pre=home/'r749-preflight'
    require(not lock.exists() and not folder.exists() and not (home/'r749-read.json').exists(),'reserved')
    version=inventory()
    if mode=='check':
        preflight()
        free=resources()
        pre.mkdir()
        (pre/'pin').write_text(pin+' '+reader+' '+version)
        print('preflight',version,105,free)
        return
    require((pre/'pin').read_text()==pin+' '+reader+' '+version,'check first')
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
    main(*sys.argv[1:])
