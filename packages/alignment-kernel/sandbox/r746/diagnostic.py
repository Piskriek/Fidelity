"""Post-run diagnostic. No model calls. Aggregate results only."""
from pathlib import Path
from collections import Counter
import hashlib,json,subprocess,sys,statistics
home=Path(sys.argv[1])
trace=(home/'log.ndjson').read_bytes()
if hashlib.sha256(trace).hexdigest()!='62ed086e7131965b21657b60d37bf4f630a127e16be901ce9d7b1e48de5a0389':
    raise ValueError('log hash')
events=[json.loads(x) for x in trace.splitlines()]
calls=[e['data'] for e in events if e['kind']=='call']
raw=subprocess.check_output(['ffmpeg','-nostdin','-loglevel','error','-i',str(home/'green.mp4'),
    '-vf',r'select=not(mod(n\,24))','-fps_mode','passthrough','-pix_fmt','rgb24','-f','rawvideo','pipe:1'],timeout=20)
width=384
area=width*224
if len(raw)!=12*area*3:raise ValueError('frames')
png=subprocess.check_output(['ffmpeg','-nostdin','-loglevel','error','-start_number','1','-i',str(home/'view-%02d.png'),
    '-pix_fmt','rgb24','-f','rawvideo','pipe:1'],timeout=20)
if raw!=png:raise ValueError('decoded pixels differ')
def flag(index):
    frame=raw[index*area*3:(index+1)*area*3]
    match=Counter()
    for j in range(0,len(frame),3):
        r,g,b=frame[j:j+3]
        side='LEFT' if (j//3)%width<width/2 else 'RIGHT'
        if r>170 and r-max(g,b)>80:match['RED_'+side]+=1
        if b>170 and b-max(g,r)>80:match['BLUE_'+side]+=1
    if len(match)!=1 or sum(match.values())<3500: raise ValueError('not a single coloured flag')
    return match.most_common()[0][0]
truth=[flag(i) for i in range(12)]
def subset(key):return [x for x in calls if x['stage']==key]
if not all(c['index']==j and c['image_sha']==hashlib.sha256((home/f'view-{j+1:02d}.png').read_bytes()).hexdigest()
           for j,c in enumerate(subset('image'))):
    raise ValueError('wrong image on wire')
image=[x['answer'] for x in subset('image')]
recall=[x['answer'] for x in subset('recall-full')]
parts=Counter()
for g,v,a in zip(truth,image,recall,strict=True):
    parts['seen_right' if g==v else 'seen_wrong']+=1
    parts['correct_colour']+=int(g.split('_')[0]==v.split('_')[0])
    parts['correct_side']+=int(g.split('_')[1]==v.split('_')[1])
    parts[('right' if g==v else 'wrong')+('_repeated' if v==a else '_absent' if a=='UNKNOWN' else '_changed')]+=1
if sum(x==y for x,y in zip(truth,image))!=3 or sum(x==y for x,y in zip(truth,recall))!=2:raise ValueError('pixel mismatch')
timing=next(e['data'] for e in events if e['kind']=='timing')
print(json.dumps(dict(equalFrames=12,pixels=Counter(truth),perceived=Counter(image),diagnostic=parts,
    distinctPng=len({x['image_sha'] for x in subset('image')}),
    inputTokens=sorted({x['inp'] for x in subset('image')}),
    medianMs=round(statistics.median((row[2]-row[1])*1000 for row in timing),1),
    scoreUnknown=sum(c['answer']=='UNKNOWN' for c in subset('winner-full')),
    memoryChoiceCounts=Counter(x['answer'] for x in subset('putt') if x['role']=='P'),
    consent=Counter(x['answer'] for x in subset('release')))))
