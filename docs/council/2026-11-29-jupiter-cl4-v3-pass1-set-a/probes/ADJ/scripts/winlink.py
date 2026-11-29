"""Exercise _open_regular_binary's link branch on existing Windows reparse points (no link is created)."""
import os, stat, sys, importlib.util
harness = sys.argv[1]
sys.path.insert(0, harness)
spec = importlib.util.spec_from_file_location("run_adj", os.path.join(harness, "run.py"))
R = importlib.util.module_from_spec(spec); spec.loader.exec_module(R)
for p in [r"C:\Users\All Users", r"C:\Documents and Settings", r"C:\ProgramData\Application Data"]:
    if not os.path.lexists(p):
        print(p, "absent"); continue
    st = os.lstat(p)
    kind = "LNK" if stat.S_ISLNK(st.st_mode) else ("DIR" if stat.S_ISDIR(st.st_mode) else "OTHER")
    try:
        R._open_regular_binary(p); res = "OPENED"
    except OSError as e:
        res = f"refused: {e.strerror if hasattr(e,'strerror') else e}"
    try:
        R.sha256_file(p); res2 = "HASHED"
    except OSError as e:
        res2 = f"sha refused: {type(e).__name__}"
    print(p, kind, getattr(st, "st_reparse_tag", None), res, "|", res2)
# hardlink: allowed without privilege on NTFS; it is a regular file, so it is accepted (platform-neutral)
import tempfile
d = tempfile.mkdtemp(dir=os.path.dirname(os.path.abspath(__file__)))
a = os.path.join(d, "a.json"); open(a, "wb").write(b"{}")
h = os.path.join(d, "h.json")
try:
    os.link(a, h); R._open_regular_binary(h).close(); print("hardlink accepted (regular file, nlink", os.stat(h).st_nlink, ")")
except OSError as e:
    print("hardlink", e)
