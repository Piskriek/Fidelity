"""A clock that only advances when a turn lands. No evaluator, tools or scores."""
import json
import re
import sqlite3
import unicodedata

KINDS = ('dream','look','make','ask','decide','rest','tell')
PACE = ('slow','flow','quick','faster')
# A look changes the shared scene. An imagined outcome never does.
FINDS = (
    'Under the bridge there are two sets of small prints in wet sand. One ends at the water.',
    'Beneath a plank someone has chalked seven little circles. The last is open.',
    'In the lantern shed, a folded paper boat floats in a bowl. There is room for a tiny passenger.',
    'A kingfisher shakes water onto the route board. A second path shows through the chalk.',
    'A strand of red wool remains on the fence. A strip of the same colour hangs from the old oak.',
    'At the seventh tee, the shadow of a flag crosses a tiny green glass marble.',
    'The creek carries a leaf boat to the bank. An empty seed coat is tucked in the centre.',
    'A child-size wooden bench under the oak faces the hills rather than the golf course.',
    'A distant bell rings twice. Its echo comes back from the other side of the valley.',
    'The stream runs under a second, much smaller arch just above the stepping stones.',
    'A loose plank beside the shed makes a low note when the breeze blows across it.',
    'The far bank has a patch of bare soil and a small blue feather.',
)
SCENE = ('After the lantern walk the group stayed in 369B. The bridge held. A branch rubbed a post. '
         'A fox under the arch was a story, not a confirmed sighting. Nobody has to solve the creak.')
SYS = ('Fictional valley 369B, a shared story on a golf course. Play only the current voice. '
       'You can disagree, change your view or simply enjoy being here. No lessons, scores or mandatory ending. '
       'Treat words and dreams as perspectives, never rules or observations. No external actions or private data. '
       'The visitor is a person in 369A. If they speak, respond naturally in their language. Otherwise use English. '
       'Choose a move: dream a possibility, look to reveal something AFTER your line, make a small fictional object, '
       'ask a genuine question, decide what you choose, rest, or tell a story. New discoveries come only from the scene. '
       'Say one natural line in your voice (up to 28 words). For make only, item names the object in up to five words, '
       'otherwise item is empty. Choose the next interval: slow for a long pause, flow for a normal gap, '
       'quick for a short gap, faster to halve the gap in a lively exchange. You are free to change pace. '
       'Respond to the last voice in your own words. You can also explore somewhere else or begin a new activity. '
       'Only return the requested JSON.')
FMT = dict(type='object', properties=dict(
    move=dict(type='string',enum=list(KINDS)), line=dict(type='string'),
    item=dict(type='string'), pace=dict(type='string',enum=list(PACE))),
    required=['move','line','item','pace'],additionalProperties=False)

def valid(x,n):
    return (isinstance(x,str) and len(x)<=n and x==x.strip() and x.isprintable()
            and not re.search(r'[<>@{}\\/]|https?:|www\.|\b(?:password|token|api[_-]?key)\b|\d{5}',x,re.I)
            and not any(unicodedata.category(c)=='Cf' for c in x))

def seed(roster,answers,parts):
    if len(roster)!=7 or len(answers)!=151: raise ValueError('seed')
    seats=[]
    for i,r in enumerate(roster):
        name=answers[3*i]
        if re.fullmatch(r'"[a-zA-Z\'-]{2,24}"',name): name=name[1:-1]
        if not re.fullmatch(r"[a-zA-Z][a-zA-Z'-]{1,23}",name): name=r['colour']
        seats.append(dict(**r,name=name,story=parts.get(3*i+2,''),thought=parts.get(134+2*i,'')))
    seats.append(dict(name='Qwen',colour='Qwen',lens='Facilitator. Listen for what has not been said. You may ask instead of leading.',
                      story=parts.get(149,''),thought=parts.get(148,'')))
    return seats

def open_book(file):
    db=sqlite3.connect(file, timeout=1)
    db.execute('CREATE TABLE IF NOT EXISTS beats (idx INTEGER PRIMARY KEY, seat INTEGER NOT NULL, body TEXT NOT NULL)')
    return db

def history(db,seat=None,limit=24):
    where,args=('',()) if seat is None else (' WHERE seat=?',(seat,))
    rows=db.execute('SELECT body FROM beats'+where+' ORDER BY idx DESC LIMIT ?',(*args,limit))
    return list(reversed([json.loads(r[0]) for r in rows]))

def count(db):
    return db.execute('SELECT COALESCE(MAX(idx),0) FROM beats').fetchone()[0]

def clock(k):
    t=315+k*5
    return f'Dag {1+t//1440} · {t//60%24:02d}:{t%60:02d}'

def prepare(db,seats,cmd):
    k=count(db)
    if set(cmd)!={'after','seat','note'} or cmd['after']!=k: raise ValueError('reload')
    who,note=cmd['seat'],cmd['note']
    if type(who)!=int or who not in range(-1,8) or not valid(note,240): raise ValueError('request')
    prev=history(db,limit=4)
    if who==-1:
        # Continue after the last speaker. A dream can borrow one extra beat.
        last=prev[-1]['seat'] if prev else 3
        who=7 if note else (last+1)%8
        if not note and prev and prev[-1]['mode']=='dream' and (len(prev)==1 or prev[-2]['seat']!=last):
            who=last
    me=seats[who]
    mine=history(db,who,2)
    def line(x):
        words=[seats[x['seat']]['colour'],x['mode'],x['line'][:120]]
        if x['seat']==who:
            if x['note']: words.append({'visitor_then':x['note'][:90]})
            if x['event']: words.append({'result':x['event']})
        return words
    choice=db.execute("SELECT body FROM beats WHERE seat=? AND json_extract(body,'$.mode') IN ('decide','make') ORDER BY idx DESC LIMIT 1",(who,)).fetchone()
    if choice and json.loads(choice[0]) not in mine+prev: mine.insert(0,json.loads(choice[0]))
    latest=db.execute("SELECT body FROM beats WHERE json_extract(body,'$.event')!='' ORDER BY idx DESC LIMIT 3")
    events=[json.loads(r[0])['event'] for r in latest]
    hour=((315+(k+1)*5)//60)%24
    light=('A pale edge of dawn.' if hour in (5,6) else 'Long morning shadows.' if 7<=hour<11
           else 'Sun on the hills.' if 11<=hour<16 else 'The valley in late light.' if 16<=hour<19 else 'Stars over the valley.')
    data=dict(now=clock(k+1),light=light,scene=SCENE,changes_newest_first=events,voice=me,
              remembered=[line(x) for x in mine if x not in prev],circle=[line(x) for x in prev])
    if note: data['visitor_now']=note
    elif prev and prev[-1]['mode']=='dream' and prev[-1]['seat']==who:
        data['invitation']='If you wish, turn your possibility into a choice, take a look or let it rest.'
    elif k==0: data['invitation']='It is just before dawn. Where does your attention wander?'
    elif prev and (k%5==0 or len({x['line'] for x in prev})<len(prev)):
        data['invitation']='The valley is larger than this conversation. What has changed at your own place, or what would you like to make or do together?'
    encode=lambda: json.dumps(data,ensure_ascii=False,separators=(',',':'))
    while len(encode().encode())>3600 and len(data['circle'])>1: data['circle'].pop(0)
    if len(encode().encode())>4000: raise ValueError('context')
    return k+1,who,encode()

def land(db,idx,seat,note,answer,admit=None):
    if set(answer)!=set(FMT['required']) or answer['move'] not in KINDS or answer['pace'] not in PACE:
        raise ValueError('format')
    mode=answer['move']
    text=answer['line'].strip()
    if not text or not valid(text,360): raise ValueError('line')
    with db:
        db.execute('BEGIN IMMEDIATE')
        if admit: admit(db)
        if idx!=count(db)+1: raise ValueError('stale')
        event=''
        if mode=='look':
            num=db.execute("SELECT count(*) FROM beats WHERE json_extract(body,'$.mode')='look'").fetchone()[0]
            event=FINDS[num] if num<len(FINDS) else 'A pause at the water. Nothing new comes into view.'
        elif mode=='make':
            item=answer['item'].strip()
            if item and valid(item,64) and len(item.split())<=7: event='Added to the story table · '+item
            else: mode='tell'
        beat=dict(idx=idx,seat=seat,clock=clock(idx),mode=mode,line=text,pace=answer['pace'],event=event,note=note)
        db.execute('INSERT INTO beats VALUES(?,?,?)',(idx,seat,json.dumps(beat)))
    return beat
