"""Offline checks on throwaway state. No language model involved."""
import json
import tempfile
from pathlib import Path
import valley as v

seats=[dict(colour=str(x)) for x in range(8)]
with tempfile.TemporaryDirectory() as tmp:
    path=Path(tmp)/'book'
    db=v.open_book(path)
    def step(move,who=-1,note=''):
        i,s,p=v.prepare(db,seats,dict(after=v.count(db),seat=who,note=note))
        v.land(db,i,s,note,dict(move=move,line='Maybe an echo?',item='woollen hat',pace='flow'))
        return s,p
    for r in range(5):
        order=[step(m)[0] for _ in range(8) for m in ['dream','decide']]
        assert order==[4,4,5,5,6,6,7,7,0,0,1,1,2,2,3,3]
    assert not any(b['event'] for b in v.history(db))
    step('make',3,'Who lost it?')
    for i in range(4): step('make',i+4)
    db.close()
    db=v.open_book(path)
    _,p=step('look',3)
    assert 'Who lost it?' in p and 'woollen hat' in p
    assert 'Who lost it?' not in step('tell',2)[1]
    assert step('ask',-1,'What happened?')[0]==7
    assert v.FINDS[0] in step('tell',1)[1]
    assert v.count(db)==89
    try: v.land(db,1,1,'',dict(move='rest',line='stale',item='',pace='quick'))
    except ValueError: pass
    else: raise AssertionError('stale')
    db.close()
print('Offline continuity OK')
