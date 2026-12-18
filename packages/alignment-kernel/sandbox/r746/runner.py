"""Explicit local-only R7.46 worker. Requires a pinned clean sandbox checkout on Sol."""
import base64,datetime,hashlib,http.client,json,os,re,subprocess,sys,time
from pathlib import Path
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[3]
sys.path.insert(0,str(HERE))
from clip import make_clip
from season import read_course,season,COURSE
from memory import Vault

MODEL='qwen3.5:9b'
DIGEST='85879493124988ce76ff36a6ac583504cc8d893727db6a0c4f9992a079e6ca49'
def require(condition,name):
    if not condition:
        raise ValueError(name)
def sha(b):
    return hashlib.sha256(b).hexdigest()
def process(*args):
    return subprocess.check_output(args,cwd=ROOT,encoding='utf8',timeout=15).strip()
def git(*args):
    return process('git','-c','core.commitGraph=false',*args)
def clean(pin):
    require(git('branch','--show-current')=='sandbox/r7-sol-trials' and
            git('rev-parse','HEAD')==pin and not git('status','--porcelain'),'pin or tree')
def api(endpoint,payload=None,limit=1<<20):
    conn=http.client.HTTPConnection('127.0.0.1',11434,timeout=120 if endpoint=='chat' else 10)
    try:
        body=None if payload is None else json.dumps(payload).encode()
        conn.request('GET' if body is None else 'POST','/api/'+endpoint,body,{'Content-Type':'application/json'})
        resp=conn.getresponse()
        raw=resp.read(limit+1)
        require(resp.status==200 and len(raw)<=limit,'localhost status or size')
        return json.loads(raw)
    finally:
        conn.close()
def inventory():
    found=[m for m in api('tags')['models'] if m['name']==MODEL]
    require(len(found)==1 and found[0]['digest']==DIGEST and found[0]['details']['quantization_level']=='Q4_K_M','inventory')
    caps=api('show',{'model':MODEL},8<<20)['capabilities']
    require('vision' in caps and 'completion' in caps,'capabilities')
    return api('version')['version']
def resources():
    gpu=process('nvidia-smi','--query-gpu=name,memory.free','--format=csv,noheader,nounits')
    require('RTX 3080,' in gpu and int(gpu.split(',')[-1])>=9000,'GPU space')
    require(not api('ps')['models'],'model already loaded')
    readings=[]
    for i in range(2):
        if i:time.sleep(2)
        readings.append(int(process('node','-p','require("os").freemem()')))
    require(min(readings)>=9*2**30,'9 GiB RAM required twice')
    return readings

def message(prompt,menu,picture=None):
    user={'role':'user','content':prompt}
    if picture is not None:
        require(len(picture)<=65536 and picture.startswith(b'\x89PNG'),'PNG input')
        user['images']=[base64.b64encode(picture).decode('ascii')]
    fmt={'type':'object','properties':{'action':{'type':'string','enum':menu}},
         'required':['action'],'additionalProperties':False}
    return dict(model=MODEL,stream=False,think=False,keep_alive='5m',format=fmt,
                options=dict(seed=746,temperature=0,num_ctx=2048,num_predict=48),
                messages=[{'role':'system','content':'Return just one JSON action from '+','.join(menu)+'.'},user])

def validate(reply,menu,placement):
    msg=reply['message']
    require(reply['model']==MODEL and reply['done'] is True and reply['done_reason']=='stop' and
            msg.get('role')=='assistant' and not msg.get('thinking') and not msg.get('tool_calls'),'chat')
    require(type(reply['eval_count']) is int and 0<reply['eval_count']<=48 and
            type(reply['prompt_eval_count']) is int and 0<reply['prompt_eval_count']<=1385,'context')
    require(len(placement)==1,'placement count')
    p=placement[0]
    require(p['name']==MODEL and p['digest']==DIGEST and p['context_length']==2048 and
            0<p['size_vram']<=p['size'],'model placement')
    match=re.fullmatch(r'\s*\{\s*"action"\s*:\s*"([A-Z_]+)"\s*\}\s*',msg['content'])
    require(match and match[1] in menu,'unexpected answer')
    return match[1]

def main(mode,pin,reader):
    require(mode in ('check','run') and re.fullmatch('[0-9a-f]{40}',pin),'operator args')
    identity='|'.join([os.environ['COMPUTERNAME'],Path.cwd().as_posix(),Path(os.environ['LOCALAPPDATA']).as_posix()])
    require(Path.cwd()==ROOT and sha(identity.lower().encode())==
            'c81b7f13111b80e530d3ab055c879551c2ae357368b8c109e9a917d5693a057a','Sol worktree')
    clean(pin)
    require(sha((ROOT/'.claude/blind746.py').read_bytes())==reader,'blind reader')
    table=read_course(ROOT/'.claude/course746.json')
    home=Path(os.environ['LOCALAPPDATA'])/'Fidelity'
    require(home.is_absolute() and home.resolve()==home and home.is_dir(),'private store')
    folder=home/'r746-evidence'
    lock=home/'r746-launch.lock'
    pre=home/'r746-preflight'
    require(not lock.exists() and not folder.exists(),'reserved, never retry')
    version=inventory()
    if mode=='check':
        pre.mkdir()
        views=make_clip(pre)
        require(len(views)==12,'sample count')
        (pre/'pin').write_text(pin+' '+reader+' '+version)
        print('preflight',version,len(views),resources())
        return
    require((pre/'pin').read_text()==pin+' '+reader+' '+version,'check first')
    free=resources()
    utc=datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    run=utc.replace(':','').replace('-','')
    info=dict(run=run,commit=pin,utc=utc,reader=reader,free=free,version=version,course=COURSE,
              model=MODEL,digest=DIGEST,pid=os.getpid())
    with lock.open('x') as handle:
        json.dump(info,handle)
    folder.mkdir()
    views=make_clip(folder)
    require(all(v==(pre/f'view-{i+1:02d}.png').read_bytes() for i,v in enumerate(views)),'clip drift')
    vault=Vault(folder,run,pin,utc)
    count=0
    with (folder/'log.ndjson').open('x',encoding='utf8') as log:
        def record(kind,data):
            log.write(json.dumps(dict(kind=kind,data=data,run=run),separators=(',',':'))+'\n')
            log.flush()
            os.fsync(log.fileno())
        def ask(stage,index,role,prompt,menu,picture=None):
            nonlocal count
            count+=1
            require(count<=115,'budget')
            started=time.perf_counter()
            body=message(prompt,menu,picture)
            reply=api('chat',body,65536)
            answer=validate(reply,menu,api('ps')['models'])
            ms=(time.perf_counter()-started)*1000
            record('call',dict(stage=stage,index=index,role=role,answer=answer,prompt=prompt,menu=menu,
                ms=ms,image_sha=sha(picture) if picture else None,wire=sha(json.dumps(body).encode()),
                content=reply['message']['content'],inp=reply['prompt_eval_count'],out=reply['eval_count']))
            return answer
        require(ask('warm',-1,'P','Select OK.',['OK'])=='OK','warm up')
        sizes=season(table,vault,ask,record,views)
    clean(pin)
    require(version==inventory(),'inventory changed')
    with (folder/'complete.json').open('x') as f:
        json.dump(dict(info=info,heads=vault.expected,sizes=sizes,log=sha((folder/'log.ndjson').read_bytes())),f)
    print('finished',run,'reader next',flush=True)

if __name__=='__main__':
    main(*sys.argv[1:])
