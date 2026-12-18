"""Synthetic stream. Sensor receives PNGs only. Pose input is numeric only."""
import sys,math,time,json
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'r748'))
import stereo
from eyes import observe
from experiment import world
from runner import require,sha
from hashlib import sha256

DESIGN='rbbxrxxrbrxbbrxrrxbbrxxb'
MISSING=[i for i,c in enumerate(DESIGN) if c=='x']
COLORS=('red','blue')
UNKNOWN='unknown'
DEPTHS=((12,8),(36,24),(24,12),(60,36),(18,15),(30,18),(40,30),(45,40))

def image(i,t):
    # Synthetic point tracks with camera Z held fixed within a second.
    a=math.sin(t*math.pi/12)
    x=110+round(19*a)+i%7
    u=275+round(13*math.cos(t*math.pi/12))+i%11
    if i%2:
        x,u=u,x
    y=55+round(12*a)+i%13
    v=160-round(11*a)-i%9
    dr,db=DEPTHS[i%8]
    if DESIGN[i]=='b':
        dr,db=db,dr
    left=stereo._panel(x,y,u,v)
    yy=y
    if i in MISSING:
        case=MISSING.index(i)%4
        if case==0:
            return stereo._png(left)
        if case==1:
            dr=db
        if case==2:
            yy+=5
        if case==3:
            db=-5
    right=stereo._panel(x-dr,yy,u-db,v)
    return stereo._png(left,right)

def interpret(points):
    if not points or points['red'][2]==points['blue'][2]:
        return UNKNOWN
    return min(COLORS,key=lambda c:points[c][2])

def measure(pace=False,emit=None):
    from time import perf_counter as clock
    h=sha256()
    samples=[]
    elapsed=[]
    late=[]
    confirmed=0
    maximum=0
    origin=clock()
    for n in range(576):
        i,t=divmod(n,24)
        deadline=origin+(n+1)/24
        if pace:
            wait=origin+n/24-clock()
            if wait>0:
                time.sleep(wait)
        start=clock()
        picture=image(i,t)
        points=observe(picture)
        action=interpret(points)
        end=clock()
        elapsed.append((end-start)*1000)
        if pace and end>deadline:
            late.append(n)
        h.update(bytes.fromhex(sha(picture)))
        h.update(json.dumps(points,sort_keys=True).encode())
        goal={'r':'red','b':'blue','x':UNKNOWN}[DESIGN[i]]
        require(action==goal,'wrong or unsupported measurement')
        if goal!=UNKNOWN:
            confirmed+=1
            j,k=DEPTHS[i%8]
            for colour in COLORS:
                expected=36000/(j if colour==goal else k)
                maximum=max(maximum,abs(points[colour][2]-expected))
                require(maximum==0,'axial depth')
        if t==0:
            samples.append(points)
            if emit is not None:
                emit(i,points,origin)
    return samples,dict(stream=h.hexdigest(),frames=576,valid=confirmed,abstain=576-confirmed,maxZerrorMM=maximum),dict(
        elapsedMs=elapsed,late=late,totalSeconds=clock()-origin)

def pose(i):
    # Source the exact player and ball coordinates from the previous no-image comparison.
    import re
    text,_=world(i)
    a,b,x,y=map(int,re.findall('[0-9]+',text))
    heading=text.split('facing ')[1][0]
    # Independent yaw rotation from world XY to local right and forward.
    theta=math.radians({'N':0,'E':90,'S':180,'W':270}[heading])
    right=round((x-a)*math.cos(theta)-(y-b)*math.sin(theta))
    forward=round((x-a)*math.sin(theta)+(y-b)*math.cos(theta))
    return right,forward
