"""Compressed video probe. Keep observations private and sampled."""
import sys,time,json,datetime,os,re,shutil
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from threading import Event
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from media import encode,watch,depth,KINDS,NEAR,CODES,KEY
from operator_sol import ROOT,MODEL,DIGEST,require,sha,clean,resources,inventory,live,Vault
from runner import message

def lookup(records,second,previous=False):
    if type(second)!=int or not 0<=second<20:
        return 'unknown'
    index=second-1 if previous else second
    return records.get(str(index),'unknown') if index>=0 else 'unknown'

def play(v,transport,path,pace=False):
    got={}
    answer={}
    finish=[]
    def ask(stage,i,q,goal,picture=None):
        req=message(q,['OK'],picture)
        del req['format']
        req['messages'][0]['content']='Ref '+sha(f'sample{i}'.encode())[:12]+'. Reply with one word only.'
        row=transport(stage,i,req,sha(picture) if picture else None)
        require(row['stage']==stage and row['i']==i and row['stop'] in ('stop','length')
                and type(row['inp'])==int and 0<row['inp']<=1385 and type(row['out'])==int
                and 0<row['out']<=48 and 0<=row['ms']<1e7 and type(row['content'])==str,'answer')
        got.setdefault(stage,{})[i]=row['content'].strip().lower().removesuffix('.') if row['stop']=='stop' else None
        answer.setdefault(stage,{})[i]=goal
    ask('warm',0,'Say OK.','ok')
    def compare(i,png,d,origin):
        ask('see',i,'Which single object is shown? Tree, house, ball or flag? If absent say unknown.',
            KINDS[CODES[i]],png)
        if stopped.is_set():
            return
        if depth(d)=='unknown':
            observation='No unique depth. Do not choose a marker.'
        else:
            fields=[c+' '+str(round(36000/n)) for c,n in zip(('red','blue'),d)]
            observation='Camera Z in mm. '+', '.join(fields[::(-1 if i%2 else 1)])+'.'
        ask('depth',i,observation+' Which colour has smaller Z? Say red, blue or unknown if not unique.',NEAR[KEY[i]])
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
            samples,summary,timing=watch(path,submit,pace)
            for job in jobs:
                job.result()
        finally:
            stopped.set()
            for job in jobs:
                job.cancel()
    timing['finishedMs']=finish
    # A narrow fixture observer must independently match the object word.
    notes={str(i):kind for i,(kind,d) in enumerate(samples) if kind!='unknown' and got['see'][i]==kind}
    v.add('VISION',{'day':1,'confirmed':notes})
    del notes
    card,=v.records('VISION')
    saved=card['confirmed']
    modes=['later','blank','previous']
    for i in range(20):
        for stage in modes[i%3:]+modes[:i%3]:
            entries=saved if stage!='blank' else {}
            k=str(i-1 if stage=='previous' else i)
            text='the second immediately before' if stage=='previous' else 'second'
            ask(stage,i,f'Which object at {text} {i}? If the exact time is absent return unknown. Seconds: '+
                json.dumps(entries,separators=(',',':')),entries.get(k,'unknown'))
    return got,answer,saved,summary,timing

def execute(folder,info,transport,pace=True):
    v=Vault(folder,info['run'],info['commit'],info['utc'])
    v.audit['verified_by']='r750-palette'
    count=0
    with (folder/'log.ndjson').open('x',encoding='utf8') as log:
        def ask(stage,i,req,image):
            nonlocal count
            count+=1
            require(count<=101,'budget')
            wire=sha(json.dumps(req).encode())
            t=time.perf_counter()
            row=transport(req,stage,i)
            row.update(ms=(time.perf_counter()-t)*1000,stage=stage,i=i,run=info['run'],wire=wire,image=image)
            log.write(json.dumps(row,separators=(',',':'))+'\n')
            log.flush()
            os.fsync(log.fileno())
            return row
        *_,summary,clock=play(v,ask,folder/'course.mp4',pace)
    require(count==101,'incomplete')
    ticks=json.dumps(clock).encode()
    with (folder/'ticks.json').open('xb') as f:
        f.write(ticks)
    return dict(info=info,head=v.expected,log=sha((folder/'log.ndjson').read_bytes()),
                sensor=summary,ticks=sha(ticks))

def main(mode,pin,reader):
    require(mode in ('check','run') and re.fullmatch('[0-9a-f]{40}',pin),'operator arguments')
    identity='|'.join([os.environ['COMPUTERNAME'],Path.cwd().as_posix(),Path(os.environ['LOCALAPPDATA']).as_posix()])
    require(Path.cwd()==ROOT and sha(identity.lower().encode())==
            'c81b7f13111b80e530d3ab055c879551c2ae357368b8c109e9a917d5693a057a','Sol worktree')
    clean(pin)
    require(sha((ROOT/'.claude/blind750.py').read_bytes())==reader,'blind reader')
    home=Path(os.environ['LOCALAPPDATA'])/'Fidelity'
    require(home.is_absolute() and home.resolve()==home and home.is_dir(),'private store')
    folder=home/'r750-evidence'
    lock=home/'r750-launch.lock'
    pre=home/('r750-preflight-'+pin[:10])
    require(not lock.exists() and not folder.exists() and not (home/'r750-read.json').exists(),'reserved')
    version=inventory()
    if mode=='check':
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            candidate=Path(tmp)/'course.mp4'
            encode(candidate)
            _,meta,_=watch(candidate)
            free=resources()
            pre.mkdir()
            shutil.copyfile(candidate,pre/'course.mp4')
            (pre/'video.sha').write_text(meta['video'])
        (pre/'pin').write_text(pin+' '+reader+' '+version)
        print('preflight',version,101,free)
        return
    require((pre/'pin').read_text()==pin+' '+reader+' '+version,'check first')
    require(sha((pre/'course.mp4').read_bytes())==(pre/'video.sha').read_text(),'preflight video')
    free=resources()
    utc=datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    run=utc.replace(':','').replace('-','')
    info=dict(run=run,commit=pin,utc=utc,reader=reader,free=free,version=version,
              model=MODEL,digest=DIGEST,pid=os.getpid())
    with lock.open('x') as handle:
        json.dump(info,handle)
    folder.mkdir()
    shutil.copyfile(pre/'course.mp4',folder/'course.mp4')
    receipt=execute(folder,info,live)
    require(receipt['sensor']['video']==(pre/'video.sha').read_text(),'changed clip')
    clean(pin)
    require(inventory()==version,'inventory changed')
    with (folder/'complete.json').open('x') as dst:
        json.dump(receipt,dst)
    print('complete',run,'independent count next')

if __name__=='__main__':
    main(*sys.argv[1:])
