"""Local H.264 source, time-paced decoding and narrow-band observers."""
import sys,time,hashlib,struct,zlib,subprocess
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'r748'))
from movie import FPS,FRAMES,W,H,PANEL,frame,observe,CODES,KEY
from operator_sol import require,sha

KINDS=('tree','house','ball','flag','unknown')
NEAR={'r':'red','b':'blue','x':'unknown'}
BYTES=W*H*3
FF=['ffmpeg','-loglevel','error','-nostdin','-threads','1']

def encode(path):
    with subprocess.Popen(FF+['-n','-f','rawvideo','-pix_fmt','rgb24','-s',f'{W}x{H}','-r','24',
            '-i','pipe:0','-c:v','libx264','-crf','18','-threads','1','-pix_fmt','yuv420p',str(path)],
            stdin=subprocess.PIPE) as process:
        for n in range(FRAMES):
            process.stdin.write(frame(n))
        process.stdin.close()
        require(process.wait(timeout=60)==0,'encode')

def crop(rgb):
    # Only the left panel below the calibration beacons goes to Qwen.
    return b''.join(rgb[y*W*3:y*W*3+PANEL*3] for y in range(32,H))

def picture(rows):
    # Quantisation reduces the compressed upload size. The observer reads original RGB.
    def chunk(tag,p):
        return struct.pack('>I',len(p))+tag+p+struct.pack('>I',zlib.crc32(tag+p))
    rows=rows.translate(bytes(i&248 for i in range(256)))
    buf=b''.join(b'\0'+rows[i:i+PANEL*3] for i in range(0,len(rows),PANEL*3))
    return (b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',PANEL,H-32,8,2,0,0,0))
            +chunk(b'IDAT',zlib.compress(buf,3))+chunk(b'IEND',b''))

def shape(rows):
    # Palette signatures for this synthetic film only. No index or renderer state.
    green=roof=white=flag=0
    for n,(r,g,b) in enumerate(zip(rows[::12],rows[1::12],rows[2::12])):
        green+=r<55 and 76<g<120 and 40<b<96
        roof+=165<r<210 and 52<g<98 and 36<b<80
        white+=n>65*PANEL//4 and min(r,g,b)>246
        flag+=(r>210 and g<80 and b<98) or (b>180 and g<110 and r<70)
    selected=[name for name,n in zip(KINDS,(green,roof,white,flag)) if n>500]
    return selected[0] if len(selected)==1 else 'unknown'

def depth(d):
    if d is None or abs(d[0]-d[1])<=1:
        return 'unknown'
    return 'red' if d[0]>d[1] else 'blue'

def watch(path,emit=None,pace=False):
    samples=[]
    h=hashlib.sha256()
    timings=[]
    ends=[]
    valid=ties=0
    with subprocess.Popen(FF+['-i',str(path),'-an','-f','rawvideo','-pix_fmt','rgb24','-threads','1','pipe:1'],
                          stdout=subprocess.PIPE) as process:
        try:
            for n in range(FRAMES):
                i,k=divmod(n,FPS)
                if n and pace:
                    wait=start+n/FPS-time.perf_counter()
                    if wait>0:
                        time.sleep(wait)
                t=time.perf_counter()
                raw=process.stdout.read(BYTES)
                if not n:
                    start=t=time.perf_counter()  # exclude opening the decoder and initial buffering
                require(len(raw)==BYTES,'short frame')
                d=observe(raw)
                measured=depth(d)
                require(d and measured==NEAR[KEY[i]],'disparity fidelity')
                if measured=='unknown':
                    ties+=1
                else:
                    valid+=1
                h.update(raw)
                if k==0:
                    left=crop(raw)
                    kind=shape(left)
                    png=picture(left)
                    require(kind==KINDS[CODES[i]] and len(png)<=65536,'crop check')
                    samples.append((kind,d))
                    if emit is not None:
                        emit(i,png,d,start)
                end=time.perf_counter()
                timings.append((end-t)*1000)
                ends.append((end-start)*1000)
            require(process.stdout.read(1)==b'' and process.wait(timeout=20)==0,'trailing video')
        finally:
            if process.poll() is None:
                process.terminate()
    return samples,dict(raw=h.hexdigest(),valid=valid,tied=ties,video=sha(path.read_bytes())),dict(elapsedMs=timings,endMs=ends)
