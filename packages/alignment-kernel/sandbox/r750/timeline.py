"""Exact media-time lookups in the validated, sparse sampled-object record."""
from dataclasses import dataclass

@dataclass(frozen=True)
class Entry:
    second:int
    name:str

@dataclass(frozen=True)
class Timeline:
    seconds:int
    events:tuple

    @classmethod
    def from_record(cls,record,seconds):
        if type(seconds)!=int or seconds<=0 or type(record)!=dict:
            raise ValueError('invalid timeline')
        events=[]
        for k,v in record.items():
            if type(k)!=str or not k.isascii() or not k.isdigit() or str(int(k))!=k or int(k)>=seconds:
                raise ValueError('invalid second')
            if type(v)!=str or not v.strip() or v=='unknown':
                raise ValueError('invalid observation')
            events.append(Entry(int(k),v))
        return cls(seconds,tuple(sorted(events,key=lambda e:e.second)))

    def at(self,second,offset=0):
        """Strictly offset the playback second. Never fill a gap with a neighbour."""
        if type(second)!=int or type(offset)!=int or not 0<=second<self.seconds:
            return None
        return next((e for e in self.events if e.second==second+offset),None)

    def prior_event(self,second):
        """The latest observed object before this second, potentially across a gap."""
        if type(second)!=int or not 0<=second<self.seconds:
            return None
        return next((e for e in reversed(self.events) if e.second<second),None)

    def resolve(self,second,relation):
        if relation=='prior_event':
            return self.prior_event(second)
        if relation not in ('previous','current','next'):
            raise ValueError('unsupported relation')
        return self.at(second,{'previous':-1,'current':0,'next':1}[relation])

def verify_timeline(base):
    # Only the synthetic R7.50 receipt is eligible here. Never start inference.
    import sys,json
    from pathlib import Path
    sys.path.insert(0,str(Path(__file__).resolve().parent))
    from verify_movie import rebuild
    from trial import sha,require
    base=Path(base)
    receipt=json.loads((base/'complete.json').read_bytes())
    info=receipt['info']
    raw=(base/'log.ndjson').read_bytes()
    require(info['commit']=='adcd06edd5d106745f15ac39ce76ba6d799aa17a' and sha(raw)=='21e70dd2a1ddb3c03e6cd2e70d40df123f7fcf565fb78384fdb72c0f82615bd9','different run')
    counts,extra=rebuild(base,receipt,raw)
    # Mount through the same verified read path; do not initialise a writer on the archive.
    from sol.planet import mount_verified
    data,digest=mount_verified(str(base/'VISION.json'),str(base/'VISION.jsonl'))
    require(digest==receipt['head']['VISION'],'record mismatch')
    record,=data['commentary_log']
    events=json.loads(record['note'])['confirmed']
    memory=Timeline.from_record(events,20)
    rows=[json.loads(line) for line in raw.splitlines()]
    by_key={(r['stage'],r['i']):r['content'].strip().lower().removesuffix('.') if r['stop']=='stop' else None for r in rows}
    # Reuse the original exact-key response at t-1. Count this as offline replay only.
    observed=exact=reused=missing=wrong=same_now=unknown=0
    for t in range(20):
        event=memory.resolve(t,'previous')
        label=events.get(str(t-1))
        direct=by_key['previous',t]
        unknown+=direct=='unknown'
        same_now+=direct==by_key['later',t]
        if label is not None:
            observed+=1
            exact+=event==Entry(t-1,label)
            reused+=by_key['later',t-1]==label
        else:
            missing+=1
            wrong+=event is not None
    require(exact==observed==extra['previous']['eligible'] and wrong==0,'lookup mismatch')
    return dict(source=info['run'],log=receipt['log'],savedPrior=observed,exact=exact,
                priorExactQueryReplay=reused,absent=missing,falseFill=wrong,
                modelPreviousUnknown=unknown,modelPreviousSameAsCurrent=same_now,
                strongerTimingReplay=True)

if __name__=='__main__':
    import json,sys
    print(json.dumps(verify_timeline(sys.argv[1])))
