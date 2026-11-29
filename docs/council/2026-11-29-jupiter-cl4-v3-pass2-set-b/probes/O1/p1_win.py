import sys, os, stat, json, subprocess, time, tempfile
H = os.path.join(os.path.dirname(os.path.abspath(__file__)), "experiments", "chaos-horizon", "harness")
sys.path.insert(0, H)
import run as R
base = os.path.dirname(os.path.abspath(__file__))
R.RESULTS = os.path.join(base, "results"); os.makedirs(R.RESULTS, exist_ok=True)
# --- identity on this NTFS volume
p = os.path.join(R.RESULTS, "ident.bin"); open(p, "wb").write(b"x")
a = os.lstat(p); fd = os.open(p, os.O_RDONLY | os.O_BINARY); b = os.fstat(fd); os.close(fd)
print("P1a lstat dev/ino", a.st_dev, a.st_ino, "| fstat dev/ino", b.st_dev, b.st_ino, "| equal", (a.st_dev, a.st_ino) == (b.st_dev, b.st_ino))
print("P1b O_NOFOLLOW", hasattr(os, "O_NOFOLLOW"), "O_NONBLOCK", hasattr(os, "O_NONBLOCK"), "O_BINARY", hasattr(os, "O_BINARY"))
# scandir entry ino
e = [x for x in os.scandir(R.RESULTS) if x.name == "ident.bin"][0].stat()
print("P1c scandir stat dev/ino", e.st_dev, e.st_ino)
# E: drive
try:
    q = r"E:\fidelity-v3-council\docs\council\2026-11-29-jupiter-cl4-v3-pass2-set-b\.o1probe"
    open(q, "wb").write(b"x"); a = os.lstat(q); fd = os.open(q, os.O_RDONLY | os.O_BINARY); b = os.fstat(fd); os.close(fd); os.remove(q)
    print("P1d E: lstat", a.st_dev, a.st_ino, "fstat", b.st_dev, b.st_ino)
except Exception as ex:
    print("P1d E: skipped", ex)
# --- a+b append behaviour via production ledger_append
R.CURRENT.update(b=24, seed=1, code="x", locked=False, phase="plan")
L = os.path.join(R.RESULTS, "results_ledger.jsonl")
open(L, "wb").write(b'{"a":1}\r\n{"torn')
R.ledger_append("t", "p", "V")
raw = open(L, "rb").read()
print("P2a torn+append lines:", [l[:30] for l in raw.split(b"\n")], "| rows ok", len(R.ledger_rows()), "bad", R.ledger_rows(True)[1])
open(L, "wb").write(b"")
R.ledger_append("t", "p", "V"); R.ledger_append("t", "p", "V2")
raw = open(L, "rb").read(); print("P2b empty->2 appends: nlines", raw.count(b"\n"), "any CR", b"\r" in raw)
open(L, "wb").write(b'{"a":1}\r\n')  # CRLF ledger (autocrlf-like)
print("P2c CRLF ledger parsed rows:", len(R.ledger_rows()))
# --- peak_mb
print("P3 peak_mb", round(R.peak_mb(), 1), "(torch imported)")
# --- lock
child = subprocess.Popen([sys.executable, "-I", "-B", "-c",
 "import sys,os,time; sys.path.insert(0,r'%s'); import run as R; R.RESULTS=r'%s'; fd=R.acquire_lock(24,77); print('child locked',flush=True); time.sleep(30)" % (H, R.RESULTS)],
 stdout=subprocess.PIPE, text=True)
print("P4a", child.stdout.readline().strip())
try:
    R.acquire_lock(24, 77); print("P4b second acquire SUCCEEDED (bad)")
except SystemExit as ex:
    print("P4b second acquire exit", ex.code)
child.kill(); child.wait(); time.sleep(0.3)
fd = R.acquire_lock(24, 77); print("P4c after kill: acquired"); R.release_lock(fd)
# --- non-regular: device
for dev in ("NUL", r"\.\NUL"):
    try:
        R.sha256_file(dev); print("P5", dev, "ACCEPTED")
    except OSError as ex:
        print("P5", dev, "rejected:", type(ex).__name__, ex)
# --- symlink availability
try:
    os.symlink(p, os.path.join(R.RESULTS, "sl")); print("P6 symlink created")
except OSError as ex:
    print("P6 symlink not available:", ex)
