"""Offline clock checks. No Sol, story records, model calls or prompts."""
from pathlib import Path
import sqlite3
import tempfile
from unittest.mock import patch
import river

with tempfile.TemporaryDirectory() as private, patch.object(river.time,'time',return_value=10000) as now:
    db=sqlite3.connect(':memory:')
    river.init(db)
    it=river.stream(db,Path(private))
    db.execute('CREATE TABLE beats (idx INTEGER PRIMARY KEY)')
    next(it)
    assert river.pulse(db)['finish'] is None
    assert river.visit(db,dict(op='wait'))=='ok'
    for tick in (10000+7200,10000+86400*365):
        now.return_value=tick
        with db: db.execute('UPDATE river SET updated=?',(tick,))
        assert river.pulse(db)['state']=='wait'
        assert river.active(river.get(db))
    with db: db.execute('UPDATE river SET finish=?',(river.LEGACY_OPEN,))
    assert now()<river.get(db)['finish'] and river.pulse(db)['finish'] is None
    assert river.visit(db,dict(op='play'))=='ok'
    now.return_value+=180
    assert not river.active(river.get(db))
    with db: db.execute('UPDATE river SET updated=?,finish=?',(now(),now()))
    assert not river.active(river.get(db))
    with db: db.execute('UPDATE river SET finish=NULL')
    assert river.visit(db,dict(op='end'))=='ok'
    assert not river.active(river.get(db))
    it.close()
    db.close()
print('Open-ended and legacy clocks, expiry, pause, stale writer and stop verified')
