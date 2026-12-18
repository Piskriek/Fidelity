"""Render an original 12 s calibration clip. Decode a one-Hz sample, without file metadata."""
import math
import subprocess
import time

LABELS = ('RED_LEFT','BLUE_RIGHT','BLUE_LEFT','RED_RIGHT')
ORDER = (1,2,0,3,2,3,1,0,3,0,2,1)
W,H = 384,224

def frame(t):
    label = LABELS[ORDER[t//24]]
    pole = 70 if label.endswith('LEFT') else 258
    colour = bytes.fromhex('ef252a' if label.startswith('RED') else '0949ed')
    pix = bytearray(bytes.fromhex('c3e0ed')*(W*97) + bytes.fromhex('629453')*(W*(H-97)))
    def box(x,y,w,h,c):
        for row in range(y,y+h):
            a=(row*W+x)*3
            pix[a:a+w*3]=c*w
    def oval(x,y,a,b,c):
        for h in range(-b,b+1):
            r=int(a*math.sqrt(1-(h/b)**2))
            box(x-r,y+h,2*r+1,1,c)
    oval(192,158,184,56,bytes.fromhex('93bf66'))
    oval(pole,143,11,4,b'\x19\x38\x23')
    box(pole-2,24,4,119,b'\x24\x31\x34')
    box(pole+2,26,82,54,colour)
    frac=(t%24)/24
    oval(round(192+(pole-192)*frac),round(200-57*frac),6,6,b'\xff'*3)
    return bytes(pix)

def make_clip(directory):
    out=directory/'green.mp4'
    args=['ffmpeg','-nostdin','-loglevel','error','-threads','1']
    subprocess.run(args+['-f','rawvideo','-pix_fmt','rgb24','-s',f'{W}x{H}','-r','24',
                          '-i','pipe:0','-c:v','libx264','-pix_fmt','yuv420p','-threads','1',str(out)],
                   input=b''.join(frame(i) for i in range(24*len(ORDER))),check=True,timeout=50)
    subprocess.run(args+['-i',str(out),'-vf',r'select=not(mod(n\,24))','-fps_mode','passthrough',
                          '-threads','1',str(directory/'view-%02d.png')],check=True,timeout=50)
    samples=[p.read_bytes() for p in sorted(directory.glob('view-*.png'))]
    if len(samples)!=len(ORDER) or any(not b.startswith(b'\x89PNG') or len(b)>65536 for b in samples):
        raise ValueError('bad decoded samples')
    return samples

def timed(samples, observe, now=time.perf_counter, sleep=time.sleep):
    # Predecoded, real clock. Skip missed windows. Never replay a late result as current.
    start=now()
    rows=[]
    for i,picture in enumerate(samples):
        due=start+i
        delay=due-now()
        if delay>0:
            sleep(delay)
        began=now()-start
        if began>=i+1:
            rows.append([i,began,None,None])
            continue
        answer=observe(i,picture)
        rows.append([i,began,now()-start,answer])
    return rows
