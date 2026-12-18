"""Issue private and public snapshots using the existing Saturn, Pluto and Sol APIs."""
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[4]))
from schemas.saturn_cartridge import create_cartridge, serialize_cartridge, append_commentary, evolve_core
from pluto.archive import create_live, archive_and_replace
from sol.planet import mount_verified

class Vault:
    def __init__(self,path,run,commit,utc):
        self.base=path
        (self.base/'archive').mkdir(exist_ok=True)
        self.run=run
        self.audit=dict(origin_model='qwen3.5:9b', git_commit=commit,timestamp_utc=utc,
                        test_run_id=run,verified_by='r746-event-guard')
        self.expected={}

    def paths(self,role):
        if role not in ('P','A','B','C','CLUB','VISION'):
            raise ValueError('owner')
        return self.base/(role+'.json'),self.base/(role+'.jsonl')

    def read(self,role):
        path,ledger=self.paths(role)
        data,sha=mount_verified(str(path),str(ledger))
        if (data['ren']['cartridge_id']!=role or data['isnad']!=self.audit
            or self.expected.get(role)!=sha):
            raise ValueError('identity, epoch or file mismatch')
        return data

    def records(self,role):
        self.paths(role)
        if role not in self.expected:
            return []
        return [json.loads(row['note']) for row in self.read(role)['commentary_log']]

    def add(self,role,event,permission=None):
        path,ledger=self.paths(role)
        prior=self.records(role)
        if not isinstance(event,dict) or type(event.get('day')) is not int or not (1<=event['day']<=6):
            raise ValueError('day')
        if prior and prior[-1]['day']>=event['day']:
            raise ValueError('stale event')
        if role=='CLUB':
            day=event['day']
            rival='ABC'[(day-1)%3]
            if (permission not in ('SHARE','KEEP') or event.get('duel')!=['P',rival]
                or event.get('winner') not in ('P',rival,'TIE')
                or set(event)-{'day','duel','winner','tip'}):
                raise ValueError('public schema')
            if 'tip' in event:
                games=self.records(rival)
                if permission!='SHARE' or not games or games[-1]['day']!=day or not any(
                    made==1 and event['tip']==dict(by=rival,metres=m,pace=pace)
                    for m,pace,made,_ in games[-1]['shots']):
                    raise ValueError('unreleased or unverified tip')
        core=['Read only released events and your own experience.']
        if prior:
            card=evolve_core(self.read(role),core,self.audit)
        else:
            card=create_cartridge(ren=dict(cartridge_id=role,domain='synthetic-season',schema_version='1.0',long_count=1),
                                  isnad=self.audit,core_invariants=core,
                                  state_vector=dict(flags_8bit=0,unknown_slots=[]))
        n=len(prior)+1
        card=append_commentary(card,dict(long_count=n,type='audit',note=json.dumps(event,separators=(',',':'))))
        wire=serialize_cartridge(card)
        if prior:
            archive_and_replace(path,wire,ledger,n,self.audit,archive_dir=self.base/'archive',
                                expected_prior_sha256=self.expected[role])
        else:
            create_live(path,wire,ledger,n,self.audit)
        import hashlib
        self.expected[role]=hashlib.sha256(wire).hexdigest()
        if self.records(role)!=prior+[event]:
            raise ValueError('round trip')

    def seat(self,role):
        if role not in ('P','A','B','C'):
            raise ValueError('seat')
        return {'own':self.records(role),'public':self.records('CLUB')}
