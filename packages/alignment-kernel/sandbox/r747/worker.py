"""One frozen study on Sol. No model installation, service changes or retry path."""
import datetime,json,os,re,sys,time
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from film import render,CLASSES
from study import trials,body
from runner import MODEL,DIGEST,ROOT,inventory,resources,sha,clean,require,api,validate
from memory import Vault

def plain(text):
    tokens=re.findall(r'[a-z]+',text.lower())
    if tokens==['unknown']:
        return 'UNKNOWN'
    if len(tokens)==2:
        for c in CLASSES[:-1]:
            if sorted(tokens)==sorted(c.lower().split('_')):
                return c
    return 'OTHER'

def read_answer(reply,menu,models):
    if menu is not None:
        return validate(reply,menu,models)
    msg=reply['message']
    require(reply.get('model')==MODEL and reply.get('done') is True and reply.get('done_reason') in ('stop','length')
            and msg.get('role')=='assistant' and not msg.get('thinking') and not msg.get('tool_calls')
            and isinstance(msg.get('content'),str) and '<think' not in msg['content'].lower(),'plain reply')
    require(type(reply['prompt_eval_count']) is int and 0<reply['prompt_eval_count']<=1385 and
            type(reply['eval_count']) is int and 0<reply['eval_count']<=48,'plain tokens')
    require(len(models)==1 and models[0]['name']==MODEL and models[0]['digest']==DIGEST and
            models[0]['context_length']==2048 and 0<models[0]['size_vram']<=models[0]['size'],'placement')
    return plain(msg['content']) if reply['done_reason']=='stop' else 'OTHER'

def execute(folder,info,controls,views):
    vault=Vault(folder,info['run'],info['commit'],info['utc'])
    vault.audit['verified_by']='r747-observer'
    count=0
    with (folder/'log.ndjson').open('x',encoding='utf8') as log:
        def record(kind,data):
            log.write(json.dumps(dict(kind=kind,data=data,run=info['run']),separators=(',',':'))+'\n')
            log.flush()
            os.fsync(log.fileno())
        def ask(stage,index,prompt,menu,picture,prefix):
            nonlocal count
            count+=1
            require(count<=249,'budget')
            start=time.perf_counter()
            req=body(prompt,menu,picture,prefix)
            reply=api('chat',req,65536)
            answer=read_answer(reply,menu,api('ps')['models'])
            record('call',dict(stage=stage,index=index,prompt=prompt,menu=menu,answer=answer,prefix=prefix,
                   image_sha=sha(picture) if picture is not None else None,wire=sha(json.dumps(req).encode()),
                   content=reply['message']['content'],stop=reply['done_reason'],inp=reply['prompt_eval_count'],
                   out=reply['eval_count'],ms=(time.perf_counter()-start)*1000))
            return answer
        require(ask('warm',-1,'Select OK.',['OK'],None,'')=='OK','warm')
        trials(vault,ask,record,controls,views)
    return dict(info=info,head=vault.expected,log=sha((folder/'log.ndjson').read_bytes()))

def main(mode,pin,reader):
    require(mode in ('check','run') and re.fullmatch('[0-9a-f]{40}',pin),'operator arguments')
    identity='|'.join([os.environ['COMPUTERNAME'],Path.cwd().as_posix(),Path(os.environ['LOCALAPPDATA']).as_posix()])
    require(Path.cwd()==ROOT and sha(identity.lower().encode())==
            'c81b7f13111b80e530d3ab055c879551c2ae357368b8c109e9a917d5693a057a','Sol worktree')
    clean(pin)
    require(sha((ROOT/'.claude/blind747.py').read_bytes())==reader,'blind reader')
    home=Path(os.environ['LOCALAPPDATA'])/'Fidelity'
    require(home.is_absolute() and home.resolve()==home and home.is_dir(),'private store')
    folder=home/'r747-evidence'
    lock=home/'r747-launch.lock'
    pre=home/'r747-preflight'
    require(not lock.exists() and not folder.exists() and not (home/'r747-read.json').exists(),'reserved')
    version=inventory()
    if mode=='check':
        pre.mkdir()
        controls,views=render(pre)
        require(len(controls)==12 and len(views)==16,'clip size')
        for picture in controls+[a for a,_ in views]:
            require(0<len(picture)<=65536 and picture.startswith(b'\x89PNG'),'PNG preflight')
        free=resources()
        (pre/'pin').write_text(pin+' '+reader+' '+version)
        print('preflight',version,len(views),free)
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
    controls,views=render(folder)
    for p in folder.rglob('*.png'):
        require(p.read_bytes()==(pre/p.relative_to(folder)).read_bytes(),'image drift')
    receipt=execute(folder,info,controls,views)
    clean(pin)
    require(inventory()==version,'inventory changed')
    with (folder/'complete.json').open('x') as dst:
        json.dump(receipt,dst)
    print('complete',run,'independent count next')

if __name__=='__main__':
    main(*sys.argv[1:])
