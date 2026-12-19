"""Interactive story only. Execute from the authorized Sol worktree over SSH stdio."""
import hashlib
import json
import msvcrt
import os
import queue
import threading
from pathlib import Path
import sys
import time
import valley as v
import river

HERE=Path(__file__).resolve().parent
BASE=Path.cwd().resolve()
HOME=Path(os.environ['LOCALAPPDATA'])/'Fidelity'
PRIOR=HOME/'r780-evidence'
ROOM=HOME/'vallei369'
PIN='163b6c264e384c317482d5c363f09f157414e85a'

def emit(obj):
    print(json.dumps(obj,ensure_ascii=True,separators=(',',':')),flush=True)

def need(ok,label):
    if not ok: raise RuntimeError(label)

def checked(file,digest):
    raw=(PRIOR/file).read_bytes()
    need(hashlib.sha256(raw).hexdigest()==digest,'seed')
    return json.loads(raw)

def lines():
    inbox=queue.Queue(1)
    def read():
        buf=b''
        while True:
            chunk=os.read(0,4096)
            if not chunk: return inbox.put(b'')
            buf+=chunk
            while b'\n' in buf:
                row,buf=buf.split(b'\n',1)
                inbox.put(row+b'\n')
            if len(buf)>4096: return inbox.put(b'')
    threading.Thread(target=read,daemon=True).start()
    deadline=time.monotonic()+7200
    while True:
        while True:
            need(time.monotonic()<deadline,'session')
            need(not (ROOM/'STOP').exists(),'stop')
            try: raw=inbox.get(timeout=1)
            except queue.Empty: continue
            if not raw: return
            need(len(raw)<=4096,'request')
            yield raw
            break

def main():
    need(os.environ['COMPUTERNAME'].upper()=='PISKRIEKDESK' and
         hashlib.sha256(('|'.join([BASE.as_posix(),HOME.as_posix()])).lower().encode()).hexdigest()=='0b227069598472a7801ad84c79a98a0009a9ed8cc12c22c35f5acde63baaa31b' and
         (BASE/'.claude/vallei369')==HERE and
         HOME.is_dir() and HOME.resolve()==HOME and ROOM.resolve()==ROOM,'location')
    sys.path.insert(0,str(BASE/'.claude/night61'))
    import night_sol as n
    from runner import api
    n.clean(PIN)
    need(n.pin()=='572133306528f73d6fb2cd5ea99a1e64dcefebbd9815f5b2c464704f6f736794','operator')
    ch=checked('chapter.json','984d69de7d36ecdbe5657259e23b27e8f63cbfcc631bc65b2cf8ba68c1835e74')
    original=checked('blind.json','7b2cf5cc0a24fffd92f2267ea5097fbef247893d9ec7856b1a110afedfe496eb')
    seats=v.seed(json.loads((HERE/'seats.json').read_bytes()),original['answers'],dict(ch['fragments']))
    ROOM.mkdir(exist_ok=True)
    need(not (ROOM/'STOP').exists(),'stop')
    for file in ['river.sqlite','session.guard']:
        need((ROOM/file).resolve()==ROOM/file,'store')
    visible=[{k:s[k] for k in ('colour','name','story','thought')} for s in seats]
    mode=sys.argv[1:]
    need(mode in ([],['--river']),'mode')
    db=v.open_book(ROOM/'river.sqlite')
    river.init(db)
    if not mode and river.active(river.get(db)):
        river.watch(db,visible,lines,emit)
        db.close()
        return
    with (ROOM/'session.guard').open('a+b') as lock:
        lock.seek(0)
        msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
        if not mode: emit(dict(kind='open',at=v.count(db),seats=visible,beats=v.history(db)))
        try:
            sources=river.stream(db,ROOM) if mode else lines()
            run(db,seats,sources,n,api,bool(mode))
        except BaseException:
            if mode: river.close(db,'interrupted')
            raise
        if mode: river.close(db,'resting')
        db.close()

def run(db,seats,sources,n,api,auto):
        last_call=None
        for raw in sources:
            cmd=json.loads(raw)
            idx,who,prompt=v.prepare(db,seats,cmd)
            need(not (ROOM/'STOP').exists(),'stop')
            n.health(ROOM)
            loaded=api('ps')['models']
            warm=last_call is not None and time.monotonic()-last_call<42
            if not warm and len(loaded)==1 and loaded[0]['digest']==n.DIGEST:
                # Allow the last room to expire naturally. Never evict a different session.
                for _ in range(24):
                    need(not (ROOM/'STOP').exists(),'stop')
                    time.sleep(2)
                    loaded=api('ps')['models']
                    if not loaded: break
            if not loaded:
                n.inventory()
                n.resources()
            else:
                need(warm and len(loaded)==1 and loaded[0]['digest']==n.DIGEST,'occupied')
            req=n.message(prompt,[])
            req['messages'][0]['content']=v.SYS
            req.update(format=v.FMT,keep_alive='45s')
            req['options'].update(seed=369000+idx,temperature=0.78,num_predict=170)
            need(not (ROOM/'STOP').exists() and not req['think'] and 'tools' not in req,'guard')
            row=n.live(req,'valley',idx)
            last_call=time.monotonic()
            need(0<row['inp']<1800 and row['stop']=='stop' and not (ROOM/'STOP').exists(),'incomplete')
            beat=v.land(db,idx,who,cmd['note'],json.loads(row['content']),river.admit if auto else None)
            if not auto: emit(dict(kind='beat',beat=beat))

if __name__=='__main__':
    try:
        main()
    except Exception as e:
        # Do not return raw prompts, local paths or service messages across the bridge.
        allowed={'occupied','session','reload','stop','guard','incomplete','request','seed','line','operator',
                 '9 GiB RAM required twice','GPU space','model already loaded','resource_limit'}
        emit(dict(kind='paused',why=str(e) if str(e) in allowed else type(e).__name__))
        sys.exit(1)
