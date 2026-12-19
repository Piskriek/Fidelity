"""Story clock on Sol. One writer of beats, one pending visitor turn. No network."""
import json
import os
import time
import sqlite3
import valley as v

# A pre-upgrade writer compares finish numerically at every beat. This value
# keeps that writer alive without restarting it. New sessions use SQL NULL.
LEGACY_OPEN=253402300799

def init(db):
    db.execute("""CREATE TABLE IF NOT EXISTS river(
        id INTEGER PRIMARY KEY CHECK(id=1), pid INTEGER, finish INTEGER, updated INTEGER,
        state TEXT, delay INTEGER, pending TEXT, progress TEXT, gap REAL)""")
    db.row_factory=sqlite3.Row

def get(db):
    return db.execute('SELECT * FROM river WHERE id=1').fetchone()

def active(row):
    now=time.time()
    return (row and row['state'] in ('play','wait')
            and (row['finish'] in (None,LEGACY_OPEN) or now<row['finish'])
            and now-row['updated']<180)

def pulse(db):
    r=get(db)
    return dict(state=r['state'] if active(r) else 'end',delay=r['delay'],
                queued=bool(r['pending']),progress=r['progress'],
                finish=None if r['finish']==LEGACY_OPEN else r['finish'],gap=r['gap'])

def visit(db,cmd):
    op=cmd.get('op')
    if op=='read': return 'ok'
    with db:
        db.execute('BEGIN IMMEDIATE')
        r=get(db)
        if not active(r): return 'end'
        if op=='tempo' and cmd.get('delay') in [0,5,12,22]:
            db.execute('UPDATE river SET delay=?',(cmd['delay'],))
        elif op in ('play','wait','end'):
            if op=='end' and r['pending']: return 'busy'
            db.execute('UPDATE river SET state=?',(op,))
        elif op=='turn':
            if r['pending']: return 'busy'
            seat=cmd.get('seat')
            note=cmd.get('note')
            if type(seat)!=int or seat not in range(-1,8) or not v.valid(note,240): return 'invalid'
            db.execute('UPDATE river SET pending=?',(json.dumps(dict(seat=seat,note=note)),))
        else: return 'invalid'
    return 'ok'

def watch(db,visible,lines,emit):
    def send(kind,status):
        with db:
            db.execute('BEGIN')
            emit(dict(kind=kind,at=v.count(db),seats=visible,beats=v.history(db),river=pulse(db),ack=status))
    send('open','ok')
    for raw in lines():
        send('snapshot',visit(db,json.loads(raw)))

def admit(db):
    r=get(db)
    if not active(r) or r['pid']!=os.getpid(): raise RuntimeError('session')
    if r['progress']=='answering':
        db.execute('UPDATE river SET pending=NULL')

def stream(db,room):
    start=int(time.time())
    with db:
        db.execute('BEGIN IMMEDIATE')
        old=get(db)
        db.execute('INSERT OR REPLACE INTO river VALUES(1,?,?,?,?,?,?,?,?)',
                   (os.getpid(),None,start,'play',0,old['pending'] if old else None,'ready',12))
    last=None
    wait=12
    while not (room/'STOP').exists():
        r=get(db)
        if not active(r): break
        now=int(time.time())
        if now-r['updated']>=5:
            with db: db.execute('UPDATE river SET updated=?',(now,))
        if not r['pending'] and (r['state']=='wait' or
            (last is not None and time.monotonic()-last<(r['delay'] or wait))):
            time.sleep(.45)
            continue
        with db:
            db.execute('BEGIN IMMEDIATE')
            r=get(db)
            if not active(r): break
            pending=r['pending']
            if not pending and r['state']=='wait': continue
            cmd=json.loads(pending) if pending else dict(note='',seat=-1)
            cmd['after']=v.count(db)
            db.execute("UPDATE river SET updated=?,progress=?",(now,'answering' if pending else 'speaking'))
        began=time.monotonic()
        yield json.dumps(cmd)
        # The beat is durable before the next visitor note is accepted.
        last=time.monotonic()
        beat=v.history(db,limit=1)[0]
        # Burst only on request. A long inference automatically earns recovery time.
        goal={'slow':22,'flow':12,'quick':5,'faster':max(1,wait/2)}[beat['pace']]
        wait=round(max(goal,min(22,last-began)),1)
        with db:
            db.execute("UPDATE river SET updated=?,progress='ready',gap=?",(int(time.time()),wait))

def close(db,reason):
    with db:
        db.execute("UPDATE river SET state='end',progress=? WHERE pid=?",(reason,os.getpid()))
