"""Offline, on Sol only. Match reconstructed request payloads to R7.49."""
import json,os,subprocess,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'r749'))
from run_sol import prompt,require,sha,world

def compare():
    cases=json.loads(subprocess.check_output(['node',str(HERE/'cases.mjs'),'--queries'],timeout=10))
    evidence=Path(os.environ['LOCALAPPDATA'])/'Fidelity/r749-evidence'
    raw=(evidence/'log.ndjson').read_bytes()
    require(sha(raw)=='bd0190967b065d6b31c522ac5a4480e7fb36f644ece79e7fdd930acc359bc72f','wrong recording')
    rows=[json.loads(row) for row in raw.splitlines()]
    items=sorted([r for r in rows if r['stage']=='relative'],key=lambda r:r['i'])
    require(len(cases)==16 and [r['i'] for r in items]==list(range(16)),'slots')
    hits=0
    for i,(q,row) in enumerate(zip(cases,items,strict=True)):
        request=prompt('relative',i,q)
        require('images' not in request['messages'][1] and
                sha(json.dumps(request).encode())==row['wire'],'changed request')
        hits+=row['stop']=='stop' and row['content'].strip().lower().removesuffix('.')==world(i)[1]
    print(json.dumps(dict(run=items[0]['run'],payloadMatches=len(cases),priorHits=hits,newInferences=0)))

if __name__=='__main__':
    compare()
