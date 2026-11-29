import os,sys
d=os.path.join(r"C:\Users\RAMPAGE\AppData\Local\Temp\claude\d7d386f6373fd0cf\fef898f3-1d9c-4ec2-bd0d-1023eb11180d\scratchpad\probes\B1","symp")
t=os.path.join(d,"t.json"); open(t,"wb").write(b'{"ok": true}')
l=os.path.join(d,"l.json")
try:
    os.symlink(t,l); print("symlink created")
except Exception as e:
    print("symlink NOT available:",type(e).__name__,e); sys.exit(0)
sys.path.insert(0,r"C:\Users\RAMPAGE\AppData\Local\Temp\claude\d7d386f6373fd0cf\fef898f3-1d9c-4ec2-bd0d-1023eb11180d\scratchpad\probes\B1\v3\experiments\chaos-horizon\harness")
import run
try: run.sha256_file(l); print("NOT rejected")
except OSError as e: print("rejected:",e)
