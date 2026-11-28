import sys, os, time
HARN = r"C:\Fidelity\experiments\chaos-horizon\council\scratch-CF4\harness"
RES = r"C:\Fidelity\experiments\chaos-horizon\council\scratch-CF4\results_t3"
sys.path.insert(0, HARN)
import run
run.RESULTS = RES
os.makedirs(RES, exist_ok=True)
run.CURRENT.update(b=24, seed=20261128)
# A: two different files, back to back
for name, body in (("fa_b24_s20261128.json", b"AAA"), ("fb_b24_s20261128.json", b"BBB")):
    open(os.path.join(RES, name), "wb").write(body)
t = time.perf_counter()
f1 = run.archive([os.path.join(RES, "fa_b24_s20261128.json")], "t3")
f2 = run.archive([os.path.join(RES, "fb_b24_s20261128.json")], "t3")
print("A folders distinct:", f1 != f2, os.path.basename(f1), os.path.basename(f2), "elapsed_ms", round((time.perf_counter()-t)*1000,2))
# B: same file name archived twice (second copy must not overwrite the first)
open(os.path.join(RES, "same_b24_s20261128.json"), "wb").write(b"first")
g1 = run.archive([os.path.join(RES, "same_b24_s20261128.json")], "t3")
open(os.path.join(RES, "same_b24_s20261128.json"), "wb").write(b"second")
g2 = run.archive([os.path.join(RES, "same_b24_s20261128.json")], "t3")
print("B same name:", g1 != g2, open(os.path.join(g1, "same_b24_s20261128.json"),"rb").read(), open(os.path.join(g2, "same_b24_s20261128.json"),"rb").read())
# C: stress, 3000 archive calls in one process with one-byte files
errs = 0; folders = set()
for i in range(3000):
    p = os.path.join(RES, f"st{i}_b24_s20261128.json")
    open(p, "wb").write(b"x")
    try:
        folders.add(run.archive([p], "stress"))
    except Exception as e:
        errs += 1; last = repr(e)
print("C stress calls 3000, distinct folders", len(folders), "exceptions", errs, (last if errs else ""))
