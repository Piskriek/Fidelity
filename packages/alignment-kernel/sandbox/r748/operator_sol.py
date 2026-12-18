"""Sol only. One launch. Preserve failed and successful evidence alike."""
import datetime,json,os,re,sys,time
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from experiment import play,stereo,world,flag,rgb,objects,observer,CODES,LABELS
from runner import ROOT,MODEL,DIGEST,require,clean,sha,resources,api,inventory
from memory import Vault

def preflight():
    for i in range(20):
        require(observer(rgb(flag(i))).lower().replace('_',' ')==LABELS[CODES[i]],'pixel rule')
        require(max(len(flag(i)),len(objects(i)))<=65536,'size')
    for i,c in enumerate('rbbrrbrbbrbrrbbr'):
        pair,first,position,target=stereo(i)
        require(target[0]==c and max(len(pair),len(first))<=65536 and position,'stereo')
        require(world(i)[1]==('left' if c=='r' else 'right'),'world')
        if i%2:
            other=stereo(i-1)
            require(first==other[1] and pair!=other[0] and target!=other[3],'depth control')

def live(req,stage,i):
    reply=api('chat',req,65536)
    msg=reply['message']
    require(reply.get('model')==MODEL and reply.get('done') is True and
            msg.get('role')=='assistant' and not msg.get('thinking') and not msg.get('tool_calls')
            and isinstance(msg.get('content'),str) and '<think' not in msg['content'].lower(),'model')
    p,=api('ps')['models']
    require(p['name']==MODEL and p['digest']==DIGEST and p['context_length']==2048 and
            0<p['size_vram']<=p['size'],'placement')
    return dict(content=msg['content'],stop=reply['done_reason'],
                inp=reply['prompt_eval_count'],out=reply['eval_count'])

def execute(folder,info,transport):
    v=Vault(folder,info['run'],info['commit'],info['utc'])
    v.audit['verified_by']='r748-flag-observer'
    count=0
    with (folder/'log.ndjson').open('x',encoding='utf8') as log:
        def ask(stage,i,req,picture):
            nonlocal count
            count+=1
            require(count<=245,'budget')
            wire=sha(json.dumps(req).encode())
            t=time.perf_counter()
            row=transport(req,stage,i)
            row.update(ms=(time.perf_counter()-t)*1000,stage=stage,i=i,run=info['run'],wire=wire,image=picture)
            log.write(json.dumps(row,separators=(',',':'))+'\n')
            log.flush()
            os.fsync(log.fileno())
            return row
        play(v,ask)
    require(count==245,'incomplete')
    return dict(info=info,head=v.expected,log=sha((folder/'log.ndjson').read_bytes()))

def main(mode,pin,reader):
    require(mode in ('check','run') and re.fullmatch('[0-9a-f]{40}',pin),'operator arguments')
    identity='|'.join([os.environ['COMPUTERNAME'],Path.cwd().as_posix(),Path(os.environ['LOCALAPPDATA']).as_posix()])
    require(Path.cwd()==ROOT and sha(identity.lower().encode())==
            'c81b7f13111b80e530d3ab055c879551c2ae357368b8c109e9a917d5693a057a','Sol worktree')
    clean(pin)
    require(sha((ROOT/'.claude/blind748.py').read_bytes())==reader,'blind reader')
    home=Path(os.environ['LOCALAPPDATA'])/'Fidelity'
    require(home.is_absolute() and home.resolve()==home and home.is_dir(),'private store')
    folder=home/'r748-evidence'
    lock=home/'r748-launch.lock'
    pre=home/'r748-preflight'
    require(not lock.exists() and not folder.exists() and not (home/'r748-read.json').exists(),'reserved')
    version=inventory()
    if mode=='check':
        preflight()
        free=resources()
        pre.mkdir()
        (pre/'pin').write_text(pin+' '+reader+' '+version)
        print('preflight',version,245,free)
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
