"""Original calibration scenes. The observer receives decoded pixels only."""
import math
import subprocess
from pathlib import Path
import sys

BASE=Path(__file__).resolve().parent
sys.path.insert(0,str(BASE.parent/'r746'))
from clip import W,H,LABELS,make_clip

UNKNOWN='UNKNOWN'
CLASSES=(*LABELS,UNKNOWN)
DESIGN=(0,3,1,4,2,1,3,5,0,2,0,6,1,3,2,7)
TRUTH=tuple(CLASSES[min(4,i)] for i in DESIGN)

def scene(t):
    index,phase=divmod(t,24)
    code=DESIGN[index]
    pixels=bytearray(bytes.fromhex('d5e4f7')*W*104 + bytes.fromhex('4d864f')*W*(H-104))
    def box(x,y,w,h,colour):
        row=bytes.fromhex(colour)*w
        for j in range(y,y+h):
            k=3*(j*W+x)
            pixels[k:k+3*w]=row
    def ellipse(x,y,a,b,c):
        for j in range(-b,b+1):
            dx=int(a*math.sqrt(1-(j/b)**2))
            box(x-dx,y+j,2*dx+1,1,c)
    ellipse(192,158,182,53,'96b957')
    def marker(x,colour,pole=True):
        y=21+index*7%24
        if pole:
            ellipse(x,148,11,4,'172e22')
            box(x-2,y-2,5,150-y,'253339')
        box(x+3,y,63+index*11%32,42+index*9%16,colour)
    target=192
    if code<4:
        label=LABELS[code]
        target=(36 if label.endswith('LEFT') else 226)+index*17%46
        marker(target,'ed3232' if label.startswith('RED') else '174dcc')
    elif code==5:
        marker(38,'ed3232')
        marker(245,'174dcc')
    elif code==6:
        marker(54,'174dcc',False)
    elif code==7:
        marker(158,'ed3232')
    ellipse(round(155+74*phase/24),round(200-48*phase/24),5,5,'ffffff')
    return bytes(pixels)

def observer(rgb):
    """Only a single strong rectangular colour with an adjacent dark pole qualifies."""
    if len(rgb)!=W*H*3:
        raise ValueError('dimensions')
    points=[]
    for j in range(0,len(rgb),3):
        r,g,b=rgb[j:j+3]
        if r>160 and r-max(g,b)>90:
            points.append((j//3,'RED'))
        elif b>160 and b-max(r,g)>90:
            points.append((j//3,'BLUE'))
    if not points:
        return UNKNOWN
    xs=[p%W for p,_ in points]
    ys=[p//W for p,_ in points]
    x0,x1,y0,y1=min(xs),max(xs),min(ys),max(ys)
    w,h=x1-x0+1,y1-y0+1
    if (len({s for _,s in points})!=1 or not 45<=w<=110 or not 30<=h<=70 or
        len(points)<w*h*.86 or x0<9 or y1+30>=H or x0<=W//2<=x1
        or len(set(xs))!=w or len(set(ys))!=h):
        return UNKNOWN
    def dark(x,y):
        k=3*(y*W+x)
        return max(rgb[k:k+3])<98
    if not any(sum(dark(x,y) for y in range(y0,y1+31))>.86*(h+30) for x in range(x0-3,x0)):
        return UNKNOWN
    return points[0][1]+('_LEFT' if x1<W//2 else '_RIGHT')

def decode(directory):
    samples=sorted(directory.glob('sample-*.png'))
    if len(samples)!=len(DESIGN):
        raise ValueError('sample count')
    cmd=['ffmpeg','-nostdin','-loglevel','error','-threads','1']
    def raw(args):
        return subprocess.check_output(cmd+args+['-fps_mode','passthrough','-pix_fmt','rgb24','-f','rawvideo','pipe:1'],timeout=40)
    actual=raw(['-start_number','1','-i',str(directory/'sample-%02d.png')])
    media=raw(['-i',str(directory/'course.mp4'),'-vf',r'select=eq(mod(n\,24)\,12)'])
    size=W*H*3
    if actual!=media or len(actual)!=size*len(DESIGN):
        raise ValueError('pixels disagree')
    return [(p.read_bytes(),actual[i*size:(i+1)*size]) for i,p in enumerate(samples)]

def render(directory):
    controls=directory/'controls'
    controls.mkdir()
    familiar=make_clip(controls)
    movie=directory/'course.mp4'
    cmd=['ffmpeg','-nostdin','-loglevel','error','-threads','1']
    subprocess.run(cmd+['-f','rawvideo','-pix_fmt','rgb24','-s',f'{W}x{H}','-r','24','-i','pipe:0',
                       '-c:v','libx264','-threads','1','-pix_fmt','yuv420p',str(movie)],
                   input=b''.join(scene(t) for t in range(24*len(DESIGN))),check=True,timeout=50)
    subprocess.run(cmd+['-i',str(movie),'-vf',r'select=eq(mod(n\,24)\,12)','-fps_mode','passthrough',
                       '-threads','1',str(directory/'sample-%02d.png')],check=True,timeout=50)
    return familiar,decode(directory)
