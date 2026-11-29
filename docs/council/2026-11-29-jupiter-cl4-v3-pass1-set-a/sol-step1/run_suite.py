"""Run the full synthetic unittest suite on the V3-patched copy, mirroring run-log 20's header.

usage: <venv python> -I -B run_suite.py <copy root> <log path>
The suite is launched as a child exactly as on Linux:
    python -I -B -m unittest discover -s experiments/chaos-horizon/harness -v
with cwd = <copy root>. Exit code is the child's.
"""
import os
import platform
import subprocess
import sys
import time
from datetime import datetime, timezone

root, log = sys.argv[1], sys.argv[2]
import mpmath  # noqa: E402
import numpy  # noqa: E402
import torch  # noqa: E402

cmd = [sys.executable, "-I", "-B", "-m", "unittest", "discover", "-s", "experiments/chaos-horizon/harness", "-v"]
header = [
    "V3 full synthetic unittest suite on a fresh V3 patch-applied pinned-source copy (Sol host, Referee session)",
    "Pinned source commit: 9411d34fb03633f402d756bf81927399bbfa2532",
    "V3 patch sha256: e289e7452415fbf7043ecd7f1c7af550b1196f9c34d7a4c782b74429e024948d",
    f"Verification copy: {root}",
    f"Python: {platform.python_version()} ({sys.version})",
    f"Executable: {sys.executable}",
    f"Platform: {platform.platform()} | machine {platform.machine()}",
    f"NumPy: {numpy.__version__}",
    f"Torch: {torch.__version__}",
    f"mpmath: {mpmath.__version__}",
    f"CUDA available: {torch.cuda.is_available()}",
    f"Started UTC: {datetime.now(timezone.utc).isoformat()}",
    "Command: " + " ".join(["python"] + cmd[1:]),
]
t0 = time.perf_counter()
with open(log, "w", encoding="utf-8", newline="\n") as fh:
    fh.write("\n".join(header) + "\n")
    fh.flush()
    proc = subprocess.run(cmd, cwd=root, stdout=fh, stderr=subprocess.STDOUT, env={**os.environ, "PYTHONIOENCODING": "utf-8"})
    fh.write(f"\nFinished UTC: {datetime.now(timezone.utc).isoformat()} | wall {time.perf_counter() - t0:.3f}s | exit {proc.returncode}\n")
sys.exit(proc.returncode)
