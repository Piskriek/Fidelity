"""Chaos-horizon harness: gates, negative controls and the k-ladder (brief v3.1, plus code-council fixes).

Usage (absolute interpreter, isolated mode, no .pyc; send console output to a log file):
  C:\\MarbleGp\\tools\\python312\\python.exe -I -B C:\\Fidelity\\experiments\\chaos-horizon\\harness\\run.py
      --phase prepare|controls|ladder|all [--b 24] [--seed 20261128] [--shuffle-k 8,12,16,20] [--max-minutes M] [--fresh]

  --shuffle-k  k values for the label-shuffle control (an open owner decision; there is no default). Required the first
               time controls run; afterwards `--phase all` reuses the k set of the passing controls record.
  all          runs prepare, controls and ladder, skipping prepare and controls when their records already passed with
               the same code, data and k set; so the same command also resumes a paused or crashed ladder.
  --fresh      lets prepare or controls start over when a ladder exists (otherwise they refuse). Prepare and controls
               always archive the records they replace (prepare: gates, controls, config and the old data file), so a
               plain prepare means the controls must run again. Nothing is deleted: files move to
               results/archive_<utc>_<phase>_p<pid>/.

Exit codes: 0 done or ok; 2 halted (reason in the run record) or an argument refused before anything was touched
(no record); 3 another run holds the lock; 4 paused (--max-minutes); a crash or Ctrl-C ends with Python's non-zero
code (status "crashed" or "stopped" in the run record).
Writes only under ../results/; run record results/run_b<b>_s<seed>.json; append-only ledger results/results_ledger.jsonl;
an OS file lock results/lock_b<b>_s<seed>.lck is held while running and released by the OS if the process dies.
Reads only this experiment folder, plus the interpreter's own libraries under C:\\MarbleGp\\tools\\python312.
No learner is fitted or scored on the test split before the ladder (gate 2 reads the base rates of all splits' labels).
"""
from __future__ import annotations

import argparse
import csv
import ctypes
import errno
import glob
import hashlib
import io
import json
import os
import platform
import stat
import sys
import time
from datetime import datetime, timezone

if __name__ == "__main__" and not (sys.flags.isolated and sys.flags.dont_write_bytecode):
    # before any harness or numerical import (only the standard library above has loaded), so nothing (no
    # __pycache__) is written into the harness folder (CJ3 #5, CJ4 #1, CJ5 #2; wording CK1 #2)
    print("start run.py with python -I -B (isolated mode, no .pyc written into the harness folder); nothing was "
          "changed", flush=True)
    sys.exit(2)
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.append(HERE)        # last, so a stray numpy.py or torch.py in this folder cannot shadow the real one (CK4 #7)
CODE_FILES = ("run.py", "chaos_data.py", "chaos_stats.py", "chaos_bayes.py", "chaos_models.py")


def _hash_code_files() -> str:
    h = hashlib.sha256()
    for name in CODE_FILES:
        with open(os.path.join(HERE, name), "rb") as fh:
            h.update(name.encode())
            h.update(hashlib.sha256(fh.read()).hexdigest().encode())
    return h.hexdigest()


START_CODE_HASH = _hash_code_files()     # taken before the harness modules are imported (council CG2, CG4)

import mpmath  # noqa: E402
import numpy as np  # noqa: E402
import torch  # noqa: E402

import chaos_bayes as cb  # noqa: E402
import chaos_data as cd  # noqa: E402
import chaos_models as cm  # noqa: E402,F401  (imported here, not lazily, so the code hash covers what runs; CH4 #7)
import chaos_stats as cs  # noqa: E402

if _hash_code_files() != START_CODE_HASH:      # a harness file changed while the modules were being imported
    print("the harness code changed while this process was starting; nothing was changed", flush=True)
    sys.exit(2)

RESULTS = os.path.normpath(os.path.join(HERE, "..", "results"))
LEARNERS = ("A1_lookup", "A2_logistic", "B_mlp", "C1_regrow", "C2_curriculum")
CANDIDATES = ("C1_regrow", "C2_curriculum")           # Fidelity-inspired; judged against the plain baseline B
CSV_COLUMNS = ["model", "b", "split", "k", "n", "acc", "auc_or_bacc", "p_two_sided", "se_kind", "bayes_acc",
               "steps_rung", "steps_cum", "wall_s", "peak_mb", "seed", "tag", "edge_share", "settings"]
DERIVED = ("gates_", "controls_", "ladder_state_", "metrics_", "cliffs_", "config_", "c1_seed_", "c2_", "b_mlp_")
LADDER_PROGRESS = ("ladder_state_", "metrics_", "cliffs_", "c1_seed_", "c2_", "b_mlp_")
PROCESS_STARTED_UTC = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
CURRENT = {"phase": "start", "b": None, "seed": None, "code": None, "locked": False}
NO_GOALPOST = ("Do not change k, seed or a setting to make a check pass; any such change needs the owner's word and is "
               "recorded in results/results_ledger.jsonl.")
NO_COPY = ("; if no archive folder holds the exact copy, do not rebuild or edit files by hand: stop and tell the "
           "owner (a DONE ledger row, when present, holds the full cliffs record)")
# Control-1 history: v3 had k = 1; moved to b - 8 after the first controls run halted (2026-11-28); the owner then chose
# the k set 8, 12, 16, 20 (ledger row "owner_decision"). There is no default. Recorded in every controls file.
CONTROL1_DEVIATION = {
    "planned_in_brief_v3": "label shuffle at k = 1",
    "halted_record": "results/pre_fix_1/controls_b24.halted-1.json",
    "evidence": "results/shuffle_null_b24.json, shuffle_null2_b24.json, shuffle_mechanism_b24.json, "
                "shuffle_mechanism2_b24.json, shuffle_sweep_b24.json",
    "chosen_after_seeing_validation_shuffle_outcomes": True,
    "pre_registered": False,
    "owner_decision": "the k set is passed explicitly with --shuffle-k; there is no default",
}


# ---------------------------------------------------------------- bookkeeping
def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def path(*parts) -> str:
    return os.path.join(RESULTS, *parts)


def tag(b: int, seed: int) -> str:
    return f"b{b}_s{seed}"


def files_for(prefixes, b: int, seed: int, include_tmp: bool = False) -> list:
    """Files of exactly this (b, seed): the tag must be followed by '.' or '_' (not a longer seed)."""
    T = tag(b, seed)
    root = glob.escape(RESULTS)
    out = []
    for p in prefixes:
        out += glob.glob(os.path.join(root, f"{p}{T}.*")) + glob.glob(os.path.join(root, f"{p}{T}_*"))
    return sorted(set(f for f in out if include_tmp or not f.endswith(".tmp")))


def _open_regular_binary(p: str, *, append: bool = False):
    """Open only a regular file, rejecting links and special files without blocking on a FIFO."""
    try:
        before = os.lstat(p)
    except FileNotFoundError:
        if not append:
            raise
        before = None
    if before is not None and not stat.S_ISREG(before.st_mode):
        raise OSError(errno.EINVAL, "refusing a symlink or non-regular file", p)
    flags = (os.O_RDWR | os.O_APPEND | os.O_CREAT) if append else os.O_RDONLY
    flags |= getattr(os, "O_BINARY", 0) | getattr(os, "O_NONBLOCK", 0)
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    fd = os.open(p, flags, 0o666) if append else os.open(p, flags)
    try:
        opened = os.fstat(fd)
        if not stat.S_ISREG(opened.st_mode):
            raise OSError(errno.EINVAL, "refusing a symlink or non-regular file", p)
        if before is not None and (before.st_dev, before.st_ino) != (opened.st_dev, opened.st_ino):
            raise OSError(getattr(errno, "ESTALE", errno.EIO), "file changed while it was being opened", p)
        return os.fdopen(fd, "a+b" if append else "rb")
    except BaseException:
        os.close(fd)
        raise


def sha256_file(p: str) -> str:
    h = hashlib.sha256()
    with _open_regular_binary(p) as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def code_hash() -> str:
    return _hash_code_files()


def code_unchanged(phase: str) -> str:
    """The code hash taken at process start; halts if the harness files changed while this process ran."""
    if code_hash() != CURRENT["code"]:
        halt(phase, "the harness code changed while this run was going; results would not match one code version",
             {"code_at_start": CURRENT["code"]},
             next_step="if the edit was not intended, put the original file back (the code hash must match again) and "
                       "rerun the same command, which resumes; if it was intended (record why), start over with "
                       "--phase all --fresh --shuffle-k <same k set>; the old run is archived, nothing is deleted")
    return CURRENT["code"]


def replace_retry(src: str, dst: str) -> None:
    for attempt in range(20):
        try:
            os.replace(src, dst)
            return
        except PermissionError:          # Windows: a scanner or indexer may hold the target briefly
            time.sleep(0.25 * (attempt + 1))
    os.replace(src, dst)


def json_bytes(obj) -> bytes:
    return json.dumps(obj, indent=2, allow_nan=False,
                      default=lambda o: o.item() if hasattr(o, "item") else str(o)).encode("utf-8")


def write_bytes(name: str, data: bytes) -> None:
    tmp = path(name + ".tmp")
    with open(tmp, "wb") as fh:
        fh.write(data)
        fh.flush()
        os.fsync(fh.fileno())
    replace_retry(tmp, path(name))


def write_json(name: str, obj) -> str:
    """Atomic write of exactly these bytes (no newline translation); returns their SHA-256, which a seal stores."""
    data = json_bytes(obj)
    write_bytes(name, data)
    return hashlib.sha256(data).hexdigest()


def runtime_versions() -> dict:
    """The interpreter and libraries a result was computed with; the controls record them and the ladder must match
    (council CK5 #3: results from two library versions are never mixed)."""
    return {"python": sys.version.split()[0], "numpy": np.__version__, "torch": torch.__version__,
            "mpmath": mpmath.__version__}


def read_verified_json(name: str, phase: str):
    """Read a regular record once, then parse and fingerprint those exact bytes."""
    try:
        with _open_regular_binary(path(name)) as fh:
            data = fh.read()
    except FileNotFoundError:
        reason = f"record {name} disappeared while it was being read"
    except OSError as e:
        reason = f"record {name} could not be read ({type(e).__name__}: {e})"
    else:
        try:
            obj = json.loads(data.decode("utf-8"))
        except (ValueError, UnicodeDecodeError) as e:
            reason = f"record {name} is unreadable (torn or edited): {type(e).__name__}: {e}"
        else:
            if isinstance(obj, dict):
                return obj, hashlib.sha256(data).hexdigest()
            reason = f"record {name} is not a JSON object (found {type(obj).__name__}; edited?)"
    step = ("put back the copy from the newest results/archive_* folder that holds it, or start over with "
            "--phase all --fresh --shuffle-k <k set> (old files are archived)")
    _io_failure(phase, reason, name, step)


def read_json(name: str):
    """Read a JSON object from a regular file; malformed records halt cleanly rather than restarting silently."""
    return read_verified_json(name, CURRENT.get("phase", "plan"))[0]


def ledger_rows(count_unreadable: bool = False):
    """Read every valid JSONL row without rewriting or silently repairing the append-only ledger."""
    p = path("results_ledger.jsonl")
    out, bad = [], 0
    if os.path.lexists(p):
        try:
            with _open_regular_binary(p) as fh:
                for raw in fh:
                    if not raw.strip():
                        continue
                    try:
                        row = json.loads(raw.decode("utf-8"))
                    except ValueError:          # UnicodeDecodeError and JSONDecodeError are both ValueErrors
                        bad += 1
                        continue
                    if isinstance(row, dict):
                        out.append(row)
                    else:
                        bad += 1
        except OSError as e:
            step = ("check ledger permissions and disk state without replacing results_ledger.jsonl; restore only "
                    "the affected result record or rerun the phase chain")
            _io_failure(CURRENT.get("phase", "plan"),
                        f"results ledger could not be read ({type(e).__name__}: {e})", p, step)
    return (out, bad) if count_unreadable else out


def ledger_unreadable_note() -> str:
    count = ledger_rows(count_unreadable=True)[1]
    return (f"; the ledger also has {count} unreadable line(s), so a PASS row may have been torn by a crash"
            if count else "")


def last_ledger(b: int, seed: int, event: str, verdict: str):
    """Return the latest seal unless a matching archive or explicitly invalidating halt superseded it."""
    rows = ledger_rows()
    matches = [(i, r) for i, r in enumerate(rows)
               if r.get("b") == b and r.get("seed") == seed and r.get("event") == event
               and r.get("verdict") == verdict]
    if not matches:
        return None
    index, latest = matches[-1]
    invalidating_phases = {"gates": {"prepare"}, "controls": {"prepare", "controls"}}.get(event, set())
    invalidated = any(
        i > index and r.get("b") == b and r.get("seed") == seed
        and r.get("phase") in invalidating_phases
        and (r.get("event") == "archive"
             or (r.get("event") == "halt" and r.get("invalidates_seal") is True))
        for i, r in enumerate(rows)
    )
    return None if invalidated else latest


def metrics_rows_kept(csv_path: str, next_k: int):
    """Read strict UTF-8 CSV; return all rows and the header plus completed rungs k < next_k."""
    if not os.path.lexists(csv_path):
        return [], []
    try:
        with io.TextIOWrapper(_open_regular_binary(csv_path), encoding="utf-8", newline="") as fh:
            reader = csv.reader(fh)
            rows = []
            for row in reader:
                if any("\x00" in field for field in row):
                    raise csv.Error("metrics CSV contains a NUL byte")
                rows.append(row)
    except (OSError, UnicodeDecodeError, csv.Error) as e:
        step = ("put back the metrics file from the newest results/archive_* folder that holds it, or start over with "
                "--phase all --fresh --shuffle-k <same k set>")
        _io_failure(CURRENT.get("phase", "ladder"),
                    f"metrics file {os.path.basename(csv_path)} is unreadable or corrupt "
                    f"({type(e).__name__}: {e})", csv_path, step)

    def rung(r):
        try:
            return int(r[3]) if len(r) == len(CSV_COLUMNS) else None
        except ValueError:
            return None
    return rows, rows[:1] + [r for r in rows[1:] if rung(r) is not None and rung(r) < next_k]


def rows_sha(rows: list) -> str:
    return hashlib.sha256(json.dumps(rows).encode("utf-8")).hexdigest()


def gates_sealed(b: int, seed: int) -> bool:
    """True when the current gates bytes match the latest non-invalidated gates PASS row."""
    name = path(f"gates_{tag(b, seed)}.json")
    row = last_ledger(b, seed, "gates", "PASS")
    if not row or not os.path.lexists(name):
        return False
    digest = sha256_or_halt(name, CURRENT.get("phase", "plan"), "gates record could not be read",
                            "restore only the matching gates record or rerun the phase chain")
    return row.get("gates_sha256") == digest


def controls_sealed(b: int, seed: int) -> bool:
    """True when the current controls bytes match the latest non-invalidated controls PASS row."""
    name = path(f"controls_{tag(b, seed)}.json")
    row = last_ledger(b, seed, "controls", "PASS")
    if not row or not os.path.lexists(name):
        return False
    digest = sha256_or_halt(name, CURRENT.get("phase", "plan"), "controls record could not be read",
                            "restore only the matching controls record or rerun the phase chain")
    return row.get("controls_sha256") == digest


def ledger_append(event: str, phase: str, verdict: str, **fields) -> None:
    """Append-only record of every gate, control and ladder outcome, including halts (never rewritten)."""
    row = {"utc": utc_now(), "experiment": "chaos-horizon", "b": CURRENT["b"], "seed": CURRENT["seed"],
           "code_sha256": CURRENT["code"], "event": event, "phase": phase, "verdict": verdict, **fields}
    line = (json.dumps(row, allow_nan=False,
                       default=lambda o: o.item() if hasattr(o, "item") else str(o)) + "\n").encode("utf-8")
    p = path("results_ledger.jsonl")
    with _open_regular_binary(p, append=True) as fh:
        lead = b""
        if fh.seek(0, os.SEEK_END) > 0:
            fh.seek(-1, os.SEEK_END)
            if fh.read(1) != b"\n":
                lead = b"\n"       # a torn line stays intact; this append starts on a new line
        fh.write(lead + line)
        fh.flush()
        os.fsync(fh.fileno())


def require_json(name: str, phase: str):
    if not os.path.exists(path(name)):
        halt(phase, f"required record {name} is missing; run the earlier phase first", name)
    return read_json(name)


def save_torch(obj, name: str) -> None:
    import torch
    tmp = path(name + ".tmp")
    with open(tmp, "wb") as fh:
        torch.save(obj, fh)
        fh.flush()
        os.fsync(fh.fileno())
    replace_retry(tmp, path(name))


def load_run_record(name: str):
    """The run record, or None. An unreadable one is moved to an archive folder (never deleted) and None returned."""
    p = path(name)
    if not os.path.exists(p):
        return None
    try:
        with open(p, encoding="utf-8") as fh:
            rec = json.load(fh)
        if isinstance(rec, dict):
            return rec
    except (ValueError, UnicodeDecodeError):
        pass
    folder = archive([p], "unreadable-run-record")             # torn, or valid JSON of the wrong shape
    return {"previous_record_unreadable": os.path.basename(folder) if folder else True}


def run_state(status: str, phase: str, *, clear=(), **extra) -> None:
    """One record per (b, seed); per-process fields are rewritten by each invocation."""
    name = f"run_{tag(CURRENT['b'], CURRENT['seed'])}.json"
    state = load_run_record(name) or {}
    state.setdefault("first_started_utc", PROCESS_STARTED_UTC)
    if status in ("running", "ok", "done"):
        for key in ("reason", "detail", "next_step"):
            state.pop(key, None)
    for key in clear:
        state.pop(key, None)
    state.update({"pid": os.getpid(), "command": " ".join([sys.executable] + sys.argv),
                  "flags": {"isolated": sys.flags.isolated, "dont_write_bytecode": sys.flags.dont_write_bytecode},
                  "code_sha256_at_start": CURRENT["code"], "process_started_utc": PROCESS_STARTED_UTC,
                  "status": status, "phase": phase, "updated_utc": utc_now(), **extra})
    write_json(name, state)


def halt(phase: str, reason: str, detail, *, next_step: str = "", invalidates_seal: bool = False) -> None:
    try:
        run_state("halted", phase, reason=reason, detail=detail, next_step=next_step or NO_GOALPOST)
    except OSError as e:
        print(f"could not write the halted run record ({type(e).__name__}: {e})", flush=True)
    try:
        fields = {"reason": reason}
        if invalidates_seal:
            fields["invalidates_seal"] = True
        ledger_append("halt", phase, "HALTED", **fields)
    except OSError as e:
        print(f"could not append the halt to results_ledger.jsonl ({type(e).__name__}: {e}); ledger left untouched",
              flush=True)
    print(f"HALTED in {phase}: {reason}", flush=True)
    if next_step:
        print(f"next step: {next_step}", flush=True)
    print(NO_GOALPOST, flush=True)
    sys.exit(2)


def _io_failure(phase: str, reason: str, detail, next_step: str) -> None:
    """Fail with exit 2; before the lock, do not write any run or ledger records."""
    if not CURRENT.get("locked"):
        print(f"{reason}; {next_step}; nothing was changed", flush=True)
        sys.exit(2)
    halt(phase, reason, detail, next_step=next_step)


def sha256_or_halt(p: str, phase: str, reason: str, next_step: str) -> str:
    try:
        return sha256_file(p)
    except OSError as e:
        _io_failure(phase, f"{reason} ({type(e).__name__}: {e})", p, next_step)


def acquire_lock(b: int, seed: int):
    """OS-level exclusive lock on results/lock_<tag>.lck, held for the life of the process. The OS releases it when
    the process ends for any reason, so there are no stale locks and no process-id checks."""
    lock = path(f"lock_{tag(b, seed)}.lck")
    fd = os.open(lock, os.O_RDWR | os.O_CREAT)
    try:
        if platform.system() == "Windows":
            import msvcrt
            msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        os.close(fd)
        print(f"another run holds {lock}; refusing to start", flush=True)
        sys.exit(3)
    return fd


def release_lock(fd) -> None:
    try:
        if platform.system() == "Windows":
            import msvcrt
            os.lseek(fd, 0, os.SEEK_SET)
            msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
        os.close(fd)
    except OSError:
        pass


def archive(files: list, phase: str) -> str | None:
    """Move files into results/archive_<utc>_<phase>/ instead of deleting them; returns the folder or None."""
    files = sorted(set(f for f in files if os.path.exists(f)))
    if not files:
        return None
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    folder = path(f"archive_{stamp}_{phase}_p{os.getpid()}")
    os.makedirs(folder, exist_ok=False)                 # a fresh folder per call: nothing can be overwritten
    log_cmd(f"{phase} archiving {len(files)} files to {os.path.basename(folder)}: "
            + ", ".join(os.path.basename(f) for f in files))
    for f in files:
        replace_retry(f, os.path.join(folder, os.path.basename(f)))
    record = path(f"run_{tag(CURRENT['b'], CURRENT['seed'])}.json")
    if CURRENT["b"] is not None and os.path.exists(record):   # keep a copy of the run record as it was
        import shutil
        shutil.copy2(record, os.path.join(folder, os.path.basename(record)))
    if CURRENT["b"] is not None:
        ledger_append("archive", phase, "ARCHIVED", folder=os.path.basename(folder),
                      files=[os.path.basename(f) for f in files])
    return folder


def peak_mb() -> float:
    """Peak process working set in MB; use Windows API or POSIX getrusage, NaN only on genuine failure."""
    if platform.system() == "Windows":
        class PMC(ctypes.Structure):
            _fields_ = [("cb", ctypes.c_ulong), ("PageFaultCount", ctypes.c_ulong),
                        ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t),
                        ("QuotaPeakPagedPoolUsage", ctypes.c_size_t), ("QuotaPagedPoolUsage", ctypes.c_size_t),
                        ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t), ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                        ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t)]
        try:
            k32, psapi = ctypes.windll.kernel32, ctypes.windll.psapi
            k32.GetCurrentProcess.restype = ctypes.c_void_p
            psapi.GetProcessMemoryInfo.argtypes = [ctypes.c_void_p, ctypes.POINTER(PMC), ctypes.c_ulong]
            psapi.GetProcessMemoryInfo.restype = ctypes.c_int
            pmc = PMC()
            pmc.cb = ctypes.sizeof(PMC)
            ok = psapi.GetProcessMemoryInfo(k32.GetCurrentProcess(), ctypes.byref(pmc), pmc.cb)
            return pmc.PeakWorkingSetSize / 2 ** 20 if ok else float("nan")
        except (AttributeError, OSError):
            return float("nan")
    try:
        import resource
        peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    except (ImportError, AttributeError, OSError, ValueError):
        return float("nan")
    # Linux and the common BSDs report KiB; macOS reports bytes.
    return peak / (2 ** 20) if platform.system() == "Darwin" else peak / 1024.0


def log_cmd(line: str) -> None:
    with open(path("commands.log"), "a", encoding="utf-8") as fh:
        fh.write(f"{utc_now()}  {line}\n")


class GuardError(ValueError):
    """A learner was about to get something other than x_hat and its labels: a failed check, so the run halts
    (exit 2) instead of crashing (council CJ2 #5)."""


def visible(x: np.ndarray, y: np.ndarray | None = None, *, cells: np.ndarray | None = None, b: int | None = None,
            target: np.ndarray | None = None):
    """Check a learner gets only x_hat (1-D float64 in [0, 1], equal to cells / 2^b) and, for training, 0/1 labels or
    (C1) finite one-step targets in [0, 1]. Explicit raises, so the checks survive python -O."""
    if not (isinstance(x, np.ndarray) and x.dtype == np.float64 and x.ndim == 1):
        raise GuardError("x_hat must be 1-D float64")
    if not np.all((x >= 0.0) & (x <= 1.0)):
        raise GuardError("x_hat outside [0, 1]")
    if cells is not None and not np.array_equal(x, cells.astype(np.float64) / 2.0 ** b):
        raise GuardError("x_hat is not m / 2^b")
    if y is not None:
        if not (isinstance(y, np.ndarray) and y.dtype == np.int8 and y.shape == x.shape):
            raise GuardError("labels must be int8, same shape")
        if not set(np.unique(y).tolist()) <= {0, 1}:
            raise GuardError("labels must be 0/1")
    if target is not None:
        if not (target.dtype == np.float64 and target.shape == x.shape and np.all(np.isfinite(target))
                and np.all((target >= 0.0) & (target <= 1.0))):
            raise GuardError("C1 targets must be finite float64 in [0, 1], same shape")


# ---------------------------------------------------------------- data
def quotas_for(b: int) -> dict:
    if b == 24:
        return {"train": 1 << 17, "val": 1 << 15, "test": 1 << 16}
    raise SystemExit(f"b={b}: quotas are only defined for b = 24 in this first pass (brief section 7)")


def load_data(b: int, seed: int):
    with np.load(path(f"data_{tag(b, seed)}.npz"), allow_pickle=False) as z:
        return {s: cd.Split(z[f"{s}_m"].copy(), z[f"{s}_top"].copy()) for s in cd.SPLITS}


# ---------------------------------------------------------------- phase 1: prepare + gates
def gate1_labels(b: int, seed: int, samples: int = 1000) -> dict:
    """The harness's own label function (chaos_data.labels on top64) vs direct 400-bit iteration of 4x(1-x)."""
    import random
    rng = random.Random(seed + 1)
    kmax = min(b + 20, 280, cd.MAX_LABEL_K)
    mismatches = ties = checked = 0
    first = None
    with mpmath.workprec(cd.MP_PREC):
        half = mpmath.mpf(1) / 2
        tie_band = mpmath.mpf(2) ** -350
        for _ in range(samples):
            n = cd.draw_n(rng)
            top = cd.top64([n])
            x = mpmath.sin(mpmath.pi * mpmath.mpf(n) / mpmath.mpf(2) ** cd.PHI_BITS) ** 2
            for k in range(kmax + 1):
                if abs(x - half) < tie_band:
                    ties += 1
                else:
                    checked += 1
                    direct = 1 if x > half else 0
                    mine = int(cd.labels(top, k)[0])
                    if mine != direct:
                        mismatches += 1
                        first = first or {"n_hex": hex(n), "k": k, "harness": mine, "direct": direct}
                x = 4 * x * (1 - x)
    return {"samples": samples, "seed_offset": 1, "k_max": kmax, "checked": checked, "ties_skipped": ties,
            "mismatches": mismatches, "first_mismatch": first, "pass": mismatches == 0}


def gate1b_rounding(b: int, seed: int, samples: int = 2000, scan: int = 400_000, near_factor: float = 100.0) -> dict:
    """Hybrid rounding vs pure mpmath on (a) fresh samples and (b) every sample among `scan` extra draws whose
    x * 2^b lies within near_factor x the guard band of a rounding boundary (exercises the recompute branch)."""
    import random
    rng = random.Random(seed + 2)
    ns = [cd.draw_n(rng) for _ in range(samples)]
    fast, recomputed = cd.x_hat_cells(ns, b)
    bad = int((fast != np.array([cd.x_hat_mp(n, b) for n in ns], dtype=np.int64)).sum())
    rng2 = random.Random(seed + 4)
    pool = [cd.draw_n(rng2) for _ in range(scan)]
    phi = np.array([float(n) for n in pool]) / 2.0 ** cd.PHI_BITS
    scaled = np.sin(np.pi * phi) ** 2 * 2.0 ** b
    guard = max(cd.GUARD, 2.0 ** b * 1e-12)
    near_idx = np.flatnonzero(np.abs(scaled - np.floor(scaled) - 0.5) < near_factor * guard)
    near = [pool[i] for i in near_idx]
    fast_near, rec_near = cd.x_hat_cells(near, b) if near else (np.array([], dtype=np.int64), 0)
    bad_near = int((fast_near != np.array([cd.x_hat_mp(n, b) for n in near], dtype=np.int64)).sum())
    return {"samples": samples, "mpmath_recomputed": recomputed, "mismatches": bad,
            "near_boundary_scan": scan, "near_boundary_cases": len(near), "near_recomputed": rec_near,
            "near_mismatches": bad_near, "pass": bad == 0 and bad_near == 0 and rec_near > 0}


def guard_ladder(b: int, seed: int, fresh: bool, phase: str) -> list:
    """Returns the ladder files to archive; halts if a ladder exists and --fresh was not given."""
    progress = files_for(LADDER_PROGRESS, b, seed, include_tmp=True)
    if progress and not fresh:
        changed = ""
        ctl = path(f"controls_{tag(b, seed)}.json")
        if os.path.exists(ctl) and read_json(os.path.basename(ctl)).get("code_sha256") != CURRENT["code"]:
            changed = " (and the harness code changed since its controls ran)"
        halt(phase, f"a ladder (in progress or finished) exists for this b and seed{changed}",
             [os.path.basename(f) for f in progress],
             next_step=("the code changed, so this ladder cannot resume as it is: put the original harness files back "
                        "to resume it, or start over with --phase all --fresh --shuffle-k <same k set> (the old ladder "
                        "is archived, nothing is deleted)") if changed else
                       ("to resume it unchanged: --phase ladder (or --phase all with the same code, data and k set); "
                        "to start over: --phase all --fresh --shuffle-k <k set> (the old ladder moves to "
                        "results/archive_*/, nothing is deleted)"))
    return progress


def phase_prepare(b: int, seed: int, fresh: bool) -> None:
    progress = guard_ladder(b, seed, fresh, "prepare")
    data_name = f"data_{tag(b, seed)}.npz"
    # the records this prepare replaces, and the old data file, move to an archive folder; nothing is deleted
    archive(progress + files_for(DERIVED, b, seed, include_tmp=True)
            + [path(data_name), path(data_name + ".tmp")], "prepare")
    run_state("running", "prepare", clear=("cliffs", "next_k"))
    t0 = time.perf_counter()
    ds = cd.build_dataset(b, seed, quotas_for(b))
    tmp = path(data_name + ".tmp")
    with open(tmp, "wb") as fh:
        np.savez(fh, **{f"{s}_m": ds.splits[s].m for s in cd.SPLITS}, **{f"{s}_top": ds.splits[s].top for s in cd.SPLITS})
        fh.flush()
        os.fsync(fh.fileno())
    replace_retry(tmp, path(data_name))
    data_info = {"draws": ds.draws, "mpmath_recomputed": ds.recomputed, "quotas": ds.quotas,
                 "sizes": {s: int(ds.splits[s].m.size) for s in cd.SPLITS},
                 "distinct_cells": {s: int(np.unique(ds.splits[s].m).size) for s in cd.SPLITS},
                 "seconds": round(time.perf_counter() - t0, 1)}
    print("data:", json.dumps(data_info), flush=True)

    g1 = gate1_labels(b, seed)
    g1b = gate1b_rounding(b, seed)
    print("gate 1:", json.dumps(g1), "\ngate 1b:", json.dumps(g1b), flush=True)

    kmax = b + 10
    g2_ks = list(range(kmax + 1)) + [b + 20]       # + the beyond control's k, whose labels it trains on (CJ2 #8)
    g2_rows, g2_ok, g2_max = [], True, {}
    for s in cd.SPLITS:   # base rates of the labels only; no learner is involved
        sp = ds.splits[s]
        se = cs.se_half(sp.m)
        zs = []
        for k in g2_ks:
            rate = float(cd.labels(sp.top, k).mean())
            z = (rate - 0.5) / se
            zs.append(abs(z))
            ok = bool(abs(rate - 0.5) <= 4 * se)
            g2_ok &= ok
            if not ok or k in (0, 1, kmax, b + 20):
                g2_rows.append({"split": s, "k": k, "rate": round(rate, 5), "se": round(se, 6), "z": round(z, 2),
                                "ok": ok})
        g2_max[s] = {"max_abs_z": round(max(zs), 3), "at_k": int(g2_ks[int(np.argmax(zs))])}
    g2 = {"band": "0.5 +- 4 SE (cell-clustered, worst case)", "k_range": [0, kmax], "also_k": [b + 20],
          "pass": g2_ok, "max_abs_z_per_split": g2_max, "rows_shown": g2_rows}
    print("gate 2:", "pass" if g2_ok else "FAIL", json.dumps(g2_max), flush=True)

    overlap = cd.cell_overlap(ds)
    g3 = {"method": "set intersection of cell ids", "overlap": overlap, "pass": sum(overlap.values()) == 0}
    print("gate 3:", json.dumps(g3), flush=True)

    va = ds.splits["val"]
    se_va = cs.se_half(va.m)
    kg = b - 8
    bpred, _ = cb.bayes_predict(va.m, b, kg)
    bacc = float((bpred == cd.labels(va.top, kg)).mean())
    g4 = {"split": "val", "k": kg, "bayes_acc": bacc, "line": 0.99, "pass": bool(bacc >= 0.99)}
    kz = b + 20
    bpred_z, _ = cb.bayes_predict(va.m, b, kz)
    bacc_z = float((bpred_z == cd.labels(va.top, kz)).mean())
    g4b = {"split": "val", "k": kz, "bayes_acc": bacc_z, "band": f"0.5 +- 3 SE = +-{3 * se_va:.5f}",
           "z": round((bacc_z - 0.5) / se_va, 2), "pass": bool(abs(bacc_z - 0.5) <= 3 * se_va)}
    print("gate 4:", json.dumps(g4), "\ngate 4b:", json.dumps(g4b), flush=True)

    data_sha = sha256_or_halt(path(data_name), "prepare", "prepared data file could not be read",
                              "restore the data file from the matching archive or rerun --phase all --fresh")
    gates = {"b": b, "seed": seed, "code_sha256": code_unchanged("prepare"),
             "data_sha256": data_sha, "versions": runtime_versions(), "data": data_info, "gate1_labels": g1,
             "gate1b_rounding": g1b, "gate2_base_rate": g2, "gate3_disjoint": g3, "gate4_bayes": g4,
             "gate4b_bayes_at_chance": g4b, "all_pass": all(g["pass"] for g in (g1, g1b, g2, g3, g4, g4b)),
             "finished_utc": utc_now()}
    gates_sha = write_json(f"gates_{tag(b, seed)}.json", gates)
    if not gates["all_pass"]:
        halt("prepare", "a gate failed",
             {"gate1": g1, "gate1b": g1b, "gate2_failing_rows": [r for r in g2_rows if not r["ok"]], "gate3": g3,
              "gate4": g4, "gate4b": g4b},
             next_step="find the cause in the gate record before any change; a failed gate means the data or the "
                       "label code is wrong", invalidates_seal=True)
    ledger_append("gates", "prepare", "PASS", data_sha256=gates["data_sha256"], gates_sha256=gates_sha,   # the seal
                  gate1_mismatches=g1["mismatches"], gate4_bayes=bacc, gate4b_bayes=bacc_z)
    run_state("ok", "prepare")


# ---------------------------------------------------------------- phase 2: negative controls (validation only)
def phase_controls(b: int, seed: int, shuffle_ks: tuple, fresh: bool) -> None:
    import copy
    import torch
    import chaos_models as cm
    torch.set_num_threads(1)  # repeatable with seeded weights, 4 or 1 threads and across processes (results/determinism_probe2.log)
    T = tag(b, seed)
    gates_name = f"gates_{T}.json"
    gates, gates_sha = read_verified_json(gates_name, "controls")
    redo = ("rerun --phase prepare (it archives the gates, controls and config records, so the controls run again "
            "after it; with --fresh if a ladder exists)")
    gates_pass = last_ledger(b, seed, "gates", "PASS")
    if not gates_pass or gates_pass.get("gates_sha256") != gates_sha:
        halt("controls", "the gates record does not match the latest non-invalidated SHA-256 in the ledger"
             + ledger_unreadable_note(), gates_name,
             next_step="restore only the gates record whose bytes match the ledger; never replace the append-only "
             "results_ledger.jsonl, or " + redo + NO_COPY)
    if gates.get("b") != b or gates.get("seed") != seed:
        halt("controls", "the gates record is for another b or seed", [gates.get("b"), gates.get("seed")],
             next_step=redo)
    if gates.get("all_pass") is not True:
        halt("controls", "gates did not pass", None, next_step="find the gate's cause first, then " + redo)
    if gates.get("code_sha256") != CURRENT["code"]:
        halt("controls", "the gates were produced by different harness code", None, next_step=redo)
    if gates.get("versions") != runtime_versions():
        halt("controls", "the interpreter or library versions differ from those recorded by prepare's gates",
             {"gates": gates.get("versions"), "now": runtime_versions()},
             next_step="run prepare and controls with the same interpreter and libraries; if the change is intended, "
                       "rerun --phase all --fresh --shuffle-k <same k set>")
    data_name = f"data_{T}.npz"
    if not os.path.exists(path(data_name)):
        halt("controls", "the data file is missing", data_name, next_step=redo)
    data_sha = sha256_or_halt(path(data_name), "controls", "the data file could not be read", redo)
    if gates.get("data_sha256") != data_sha:
        halt("controls", "the data file does not match the one the gates checked", None, next_step=redo)
    progress = guard_ladder(b, seed, fresh, "controls")
    old_ctl = path(f"controls_{T}.json")
    if not fresh and os.path.exists(old_ctl):
        old = read_json(f"controls_{T}.json")
        if old.get("all_pass") and old.get("shuffle_ks") != list(shuffle_ks):
            halt("controls", "a passing controls record exists with a different shuffle k set "
                 f"({old.get('shuffle_ks')} vs {list(shuffle_ks)})", None,
                 next_step="changing the k set after a passing run needs the owner's word; record it, then rerun with "
                           "--fresh (the old record is archived)")
    archive(progress + files_for(("controls_", "config_"), b, seed, include_tmp=True), "controls")
    run_state("running", "controls", clear=("cliffs", "next_k"))
    sp = load_data(b, seed)
    xtr, xva = sp["train"].x_hat(b), sp["val"].x_hat(b)
    se = cs.se_half(sp["val"].m)
    band = 3 * se
    rows = []

    def record(control, learner, k, pred, *, planted=False):
        yva = cd.labels(sp["val"].top, k)
        acc = float((pred == yva).mean())
        inside = bool(abs(acc - 0.5) <= band)
        rows.append({"control": control, "learner": learner, "k": k, "acc": round(acc, 5),
                     "z": round((acc - 0.5) / se, 2), "inside_band": inside, "planted_leak": planted,
                     "ok": (not inside) if planted else inside})
        verdict = ("caught" if not inside else "NOT CAUGHT") if planted else ("ok" if inside else "OUTSIDE BAND")
        print(f"control {control:<9} {learner:<16} k={k:<3} acc={acc:.4f} z={(acc - 0.5) / se:+.2f} {verdict}",
              flush=True)

    y0 = cd.labels(sp["train"].top, 0)
    visible(xtr, y0, cells=sp["train"].m, b=b)
    base = cm.train_mlp(cm.make_mlp(cm.DEFAULT_WIDTH, torch.float32, seed=seed), xtr, y0, lr=cm.DEFAULT_RATE, seed=seed)

    plan = [("shuffle", k) for k in shuffle_ks] + [("beyond", b + 20)]
    for control, k in plan:
        ytr = cd.labels(sp["train"].top, k)
        target = 4.0 * xtr * (1.0 - xtr)
        if control == "shuffle":      # each k has its own shuffle, independent of which other k are in the set
            ytr = ytr[np.random.default_rng([seed, 3, k]).permutation(ytr.size)]
            target = target[np.random.default_rng([seed, 4, k]).permutation(target.size)]
        visible(xtr, ytr, cells=sp["train"].m, b=b)
        visible(xva, cells=sp["val"].m, b=b)
        visible(xtr, cells=sp["train"].m, b=b, target=target)
        record(control, "A1_lookup", k, cm.Lookup(b, seed).fit(xtr, ytr).predict(xva)[0])
        record(control, "A2_logistic", k, cm.Logistic().fit(xtr, ytr).predict(xva)[0])
        mb = cm.train_mlp(cm.make_mlp(cm.DEFAULT_WIDTH, torch.float32, seed=seed), xtr, ytr, lr=cm.DEFAULT_RATE,
                          seed=seed)
        record(control, "B_mlp", k, cm.mlp_predict(mb, xva)[0])
        mc2 = cm.train_mlp(copy.deepcopy(base), xtr, ytr, lr=cm.DEFAULT_RATE, seed=seed)
        record(control, "C2_curriculum", k, cm.mlp_predict(mc2, xva)[0])
        mc1 = cm.train_mlp(cm.make_mlp(cm.DEFAULT_WIDTH, torch.float64, seed=seed), xtr, target, lr=cm.DEFAULT_RATE,
                           seed=seed, regression=True)
        record(control, "C1_regrow", k, cm.c1_predict(mc1, xva, k)[0])
        # In-run check at this k: a predictor that has the answer must land outside the band.
        record("selftest", "planted_label", k, cd.labels(sp["val"].top, k), planted=True)

    k_mem = 10
    mem = cm.Memoriser(seed).fit(sp["train"].m, cd.labels(sp["train"].top, k_mem))
    record("memoriser", "memoriser", k_mem, mem.predict(sp["val"].m)[0])

    kb = b + 20
    copy_idx = np.random.default_rng(seed + 5).choice(sp["val"].m.size, size=sp["val"].m.size // 20, replace=False)
    x_leak = np.concatenate([xtr, xva[copy_idx]])
    y_leak = np.concatenate([cd.labels(sp["train"].top, kb), cd.labels(sp["val"].top, kb)[copy_idx]])
    record("selftest", "planted_copy5pct", kb, cm.Lookup(b, seed).fit(x_leak, y_leak).predict(xva)[0], planted=True)

    n_checks = sum(1 for r in rows if not r["planted_leak"])
    gates_now, gates_sha_now = read_verified_json(gates_name, "controls")
    if gates_sha_now != gates_sha:
        halt("controls", "the gates record changed while controls were running; refusing to seal a mixed run",
             {"verified_gates_sha256": gates_sha, "current_gates_sha256": gates_sha_now},
             next_step="restore the matching gates record and rerun controls with the same --shuffle-k; do not replace "
             "results_ledger.jsonl" + NO_COPY, invalidates_seal=True)
    result = {"b": b, "seed": seed, "code_sha256": code_unchanged("controls"), "data_sha256": gates["data_sha256"],
              "gates_sha256": gates_sha, "versions": runtime_versions(),
              "split": "val", "se": se, "band": f"0.5 +- 3 SE = +-{band:.5f}",
              "shuffle_ks": list(shuffle_ks), "control_checks": n_checks,
              "deviations": {"control1_k": CONTROL1_DEVIATION},
              "settings": {"A1_bits": b, "mlp_width": cm.DEFAULT_WIDTH, "mlp_rate": cm.DEFAULT_RATE,
                           "adam_steps_per_fit": cm.STEPS, "c2_base": "default MLP trained on real k = 0 labels",
                           "memoriser_k": k_mem, "threads": 1,
                           "note": "fixed learner settings, not tuned on validation; the shuffle k set itself was "
                                   "chosen after seeing validation shuffle outcomes (see deviations)"},
              "rows": rows, "all_pass": all(r["ok"] for r in rows), "finished_utc": utc_now()}
    controls_sha = write_json(f"controls_{T}.json", result)
    if not result["all_pass"]:
        halt("controls", "a negative control left the band, or a planted leak was not caught",
             [r for r in rows if not r["ok"]],
             next_step="a failed check: it may be a real leak or a clean false alarm (roughly 7 % per run across 26 "
                       "checks, inference); find and record the cause from the failing rows before changing anything",
             invalidates_seal=True)
    max_z = max(abs(r["z"]) for r in rows if not r["planted_leak"])
    ledger_append("controls", "controls", "PASS", shuffle_ks=list(shuffle_ks), control_checks=n_checks,
                  max_abs_z=max_z, controls_sha256=controls_sha)   # seal the exact bytes returned by write_json
    run_state("ok", "controls")
    print(f"controls: ALL PASS ({n_checks} checks, k set {list(shuffle_ks)}, max |z| {max_z:.2f}); record "
          f"results/controls_{T}.json, sealed in the ledger", flush=True)


# ---------------------------------------------------------------- phase 3: the ladder
def verdicts(cliffs: dict, b: int) -> dict:
    """Candidate vs plain baseline B on held-out cliffs [proposal; single seed]: KEEP if the candidate's cliff is at
    least 2 rungs later than B's, PRUNE if it is not later at all, INCONCLUSIVE if 1 rung later (inside the +-1 spread
    a perfect model's cliff shows) or if either is censored."""
    out = {}
    base = cliffs["B_mlp"]
    for cand in CANDIDATES:
        c = cliffs[cand]
        if not isinstance(c, int) or not isinstance(base, int):
            direction = ("candidate outlasted B" if isinstance(base, int) else
                         "B outlasted candidate" if isinstance(c, int) else "both censored")
            out[cand] = {"verdict": "INCONCLUSIVE", "why": "censored cliff", "direction": direction,
                         "candidate": c, "baseline_B": base}
            continue
        d = c - base
        out[cand] = {"verdict": "KEEP" if d >= 2 else ("PRUNE" if d <= 0 else "INCONCLUSIVE"),
                     "margin_rungs": d, "candidate": c, "baseline_B": base, "tag": "single seed"}
    return out


def phase_ladder(b: int, seed: int, max_minutes: float) -> None:
    import torch
    import chaos_models as cm
    torch.set_num_threads(1)  # repeatable with seeded weights, 4 or 1 threads and across processes (results/determinism_probe2.log)
    t_start = time.perf_counter()
    T = tag(b, seed)
    same_set = "<same k set>"
    controls_name = f"controls_{T}.json"
    controls, controls_sha = read_verified_json(controls_name, "ladder")
    if controls.get("b") != b or controls.get("seed") != seed:
        halt("ladder", "the controls record is for another b or seed", [controls.get("b"), controls.get("seed")],
             next_step="rerun --phase all --fresh --shuffle-k <same k set>" + NO_COPY)
    if controls.get("all_pass") is not True:
        halt("ladder", "controls did not pass (or the record has no all_pass field)", None,
             next_step="resolve the controls first")
    controls_pass = last_ledger(b, seed, "controls", "PASS")
    if not controls_pass or controls_pass.get("controls_sha256") != controls_sha:
        halt("ladder", "the controls record does not match the SHA-256 the ledger recorded in its latest "
             "non-invalidated PASS row" + ledger_unreadable_note(), controls_name,
             next_step="restore only the matching controls record from an archive, or rerun --phase controls "
             f"--shuffle-k {same_set}; never replace results_ledger.jsonl" + NO_COPY)

    gates_name = f"gates_{T}.json"
    gates, gates_sha = read_verified_json(gates_name, "ladder")
    gates_pass = last_ledger(b, seed, "gates", "PASS")
    if not gates_pass or gates_pass.get("gates_sha256") != gates_sha:
        halt("ladder", "the gates record does not match the latest non-invalidated gates PASS seal in the ledger"
             + ledger_unreadable_note(), gates_name,
             next_step="restore only the matching gates record from an archive, or rerun --phase all --fresh "
             f"--shuffle-k {same_set}; never replace results_ledger.jsonl" + NO_COPY)
    if controls.get("gates_sha256") != gates_sha:
        halt("ladder", "the gates record SHA-256 does not match the fingerprint in the sealed controls record",
             {"gates_sha256": gates_sha, "controls_gates_sha256": controls.get("gates_sha256")},
             next_step="restore the matching sealed gates and controls records or rerun --phase all --fresh "
             f"--shuffle-k {same_set}" + NO_COPY)
    if gates.get("b") != b or gates.get("seed") != seed:
        halt("ladder", "the gates record is for another b or seed", [gates.get("b"), gates.get("seed")],
             next_step="restore the matching sealed gates and controls records or rerun --phase all --fresh "
             f"--shuffle-k {same_set}" + NO_COPY)
    if gates.get("all_pass") is not True:
        halt("ladder", "gates did not pass", None,
             next_step="find the gates' cause first; if no matching archive copy exists, stop and tell the owner, or "
             f"rerun --phase all --fresh --shuffle-k {same_set}")
    if gates.get("code_sha256") != CURRENT["code"]:
        halt("ladder", "the gates were produced by different harness code", None,
             next_step="rerun --phase all --fresh --shuffle-k <same k set>" + NO_COPY)
    if gates.get("data_sha256") != controls.get("data_sha256"):
        halt("ladder", "the gates data fingerprint differs from the sealed controls record",
             {"gates_data_sha256": gates.get("data_sha256"), "controls_data_sha256": controls.get("data_sha256")},
             next_step="restore the matching sealed gates and controls records or rerun --phase all --fresh "
             f"--shuffle-k {same_set}" + NO_COPY)
    if controls.get("versions") != runtime_versions():
        halt("ladder", "the interpreter or library versions differ from the ones the controls ran with",
             {"controls": controls.get("versions"), "now": runtime_versions()},
             next_step="run with the same interpreter and libraries; if the change is intended, rerun --phase all "
             f"--fresh --shuffle-k {same_set}")
    if gates.get("versions") != controls.get("versions"):
        halt("ladder", "the interpreter or library versions differ between the sealed gates and controls records",
             {"gates": gates.get("versions"), "controls": controls.get("versions")},
             next_step="rerun prepare and controls with the same interpreter and libraries, using "
             f"--shuffle-k {same_set}")
    if controls.get("code_sha256") != CURRENT["code"]:
        halt("ladder", "the harness code changed since the controls ran", None,
             next_step="rerun --phase all --fresh --shuffle-k <same k set>" + NO_COPY)
    data_name = f"data_{T}.npz"
    if not os.path.exists(path(data_name)):
        halt("ladder", "the data file is missing", data_name,
             next_step="put it back from the matching archive or rerun --phase all --fresh "
             f"--shuffle-k {same_set}" + NO_COPY)
    data_sha = sha256_or_halt(path(data_name), "ladder", "the data file could not be read",
                              f"rerun --phase all --fresh --shuffle-k {same_set}" + NO_COPY)
    if controls.get("data_sha256") != data_sha:
        halt("ladder", "the data file does not match the one the controls used", None,
             next_step=f"rerun --phase all --fresh --shuffle-k {same_set}" + NO_COPY)
    kmax = b + 10
    if kmax > min(280, cb.MAX_BAYES_K, cd.MAX_LABEL_K):
        halt("ladder", "b too large for this harness (needs b + 10 <= 44)", b)
    # The frozen block: alpha, N, the k set and the fingerprints of the sealed controls, code and data. It is
    # recomputed from the sealed controls record on every start and must equal what the ladder state, the config and
    # the cliffs file recorded, so a hand edit of alpha, N or the k set in any one file halts the run (CH4 #1, CI5 #2).
    n_tests = (len(LEARNERS) + 1) * (kmax + 1) + int(controls["control_checks"])       # learners + Bayes, + controls
    frozen = {"n_tests": n_tests, "alpha": min(1e-4, 0.02 / n_tests), "control_checks": controls["control_checks"],
              "shuffle_ks": controls["shuffle_ks"], "controls_sha256": controls_sha,
              "code_sha256": controls["code_sha256"], "data_sha256": controls["data_sha256"]}
    frozen_sha = hashlib.sha256(json.dumps(frozen, sort_keys=True).encode()).hexdigest()
    alpha = frozen["alpha"]                                    # fixed when the ladder started; checked below
    state_name, cfg_name, cliffs_name = f"ladder_state_{T}.json", f"config_{T}.json", f"cliffs_{T}.json"
    csv_file = path(f"metrics_{T}.csv")

    def save_state(st, note):
        """Ledger row first, holding the SHA-256 of the exact bytes and of the completed rungs' metrics rows, then the
        file: a crash between the two leaves the previous save valid (council CK4 #2, CK5 #1)."""
        data = json_bytes(st)
        ledger_append("state", "ladder", "SAVED", next_k=st["next_k"], note=note, frozen_sha256=frozen_sha,
                      state_sha256=hashlib.sha256(data).hexdigest(),
                      metrics_rows_sha256=rows_sha(metrics_rows_kept(csv_file, st["next_k"])[1]))
        write_bytes(state_name, data)

    done_rows = [r for r in ledger_rows() if r.get("b") == b and r.get("seed") == seed and r.get("event") == "ladder"
                 and r.get("verdict") == "DONE" and r.get("frozen_sha256") == frozen_sha]
    # The ladder state and the config are checked on EVERY start, finished or not, before anything else uses them
    # (council CJ5 #1 and CJ4 A8/A9: a hand edit of any one file halts the run, also after the finish).
    state = None
    disk = None
    if os.path.exists(path(state_name)):
        state, disk = read_verified_json(state_name, "ladder")
        fz = state.get("frozen") if isinstance(state.get("frozen"), dict) else {}
        found = {k: fz.get(k) for k in frozen}
        top = {k: state.get(k) for k in ("n_tests", "alpha", "control_checks", "shuffle_ks")}
        if found != frozen or top != {k: frozen[k] for k in top}:
            halt("ladder", "the ladder state's frozen settings (alpha, N, k set, controls, code or data) do not match "
                 "the sealed controls record", {"state_frozen": found, "state_top_level": top, "expected": frozen},
                 next_step="put back the ladder state that this ladder wrote (newest results/archive_* folder), or "
                           "start over with --phase all --fresh --shuffle-k <k set> (the old ladder is archived); "
                           "never edit alpha or the k set by hand" + NO_COPY)
    # The state's own seal (council CK4 #2, CK5 #1): every save writes a ledger row with the SHA-256 of the exact bytes
    # first, then the file, so the file on disk must match the last row (or the one before it, when a crash fell
    # between the row and the file). This covers the result fields (cliffs, counts, first quiet rungs, the C1 seed
    # settings) and, through them, the checkpoint fingerprints and the metrics rows of the completed rungs.
    state_row = None
    if state is not None:
        saves = [r for r in ledger_rows() if r.get("b") == b and r.get("seed") == seed and r.get("event") == "state"
                 and r.get("frozen_sha256") == frozen_sha]
        match = [r for r in saves[-2:] if r.get("state_sha256") == disk]
        if not match:
            halt("ladder", "the ladder state does not match the SHA-256 the ledger recorded when this ladder last "
                 "saved it (edited by hand?)", state_name,
                 next_step="put back the ladder state this ladder wrote (newest results/archive_* folder), or start "
                           "over with --phase all --fresh --shuffle-k <k set> (the old ladder is archived)" + NO_COPY)
        state_row = match[-1]
        if state_row is not saves[-1]:
            print("note: the last state save did not complete (a crash between its ledger row and the file); resuming "
                  "from the save before it", flush=True)

    def verify_checkpoint_hashes():
        if state is None:
            return
        checkpoints = state.get("checkpoints")
        if not isinstance(checkpoints, dict):
            halt("ladder", "the sealed ladder state has no valid checkpoint map", state_name,
                 next_step="restore the ladder state from the matching archive or rerun --phase all --fresh "
                 f"--shuffle-k {same_set}" + NO_COPY)
        for name, want in checkpoints.items():
            if (not isinstance(name, str) or name != os.path.basename(name) or "/" in name or "\\" in name
                    or not isinstance(want, str) or len(want) != 64
                    or any(ch not in "0123456789abcdef" for ch in want)):
                halt("ladder", "the sealed ladder state contains an invalid checkpoint entry", name,
                     next_step="restore the ladder state from the matching archive or rerun --phase all --fresh "
                     f"--shuffle-k {same_set}" + NO_COPY)
            try:
                actual = sha256_file(path(name))
            except OSError as e:
                halt("ladder", f"checkpoint {name} could not be read ({type(e).__name__}: {e})", name,
                     next_step="put it back from the newest results/archive_* folder that holds it, or rerun "
                     f"--phase all --fresh --shuffle-k {same_set}" + NO_COPY)
            if actual != want:
                halt("ladder", f"checkpoint {name} does not match the SHA-256 recorded in the sealed ladder state",
                     name, next_step="put it back from the newest results/archive_* folder that holds it, or rerun "
                     f"--phase all --fresh --shuffle-k {same_set}" + NO_COPY)

    def verify_finished_metrics():
        if state is None or state_row is None:
            halt("ladder", "the finished ladder is missing its sealed state/metrics fingerprint", state_name,
                 next_step="restore the ladder state and metrics from the matching archive; if none exists, stop and "
                 "tell the owner" + NO_COPY)
        next_k = state.get("next_k")
        if isinstance(next_k, bool) or not isinstance(next_k, int) or next_k < 1 or not os.path.lexists(csv_file):
            halt("ladder", "the finished ladder is missing a valid resume point or metrics file", csv_file,
                 next_step="restore the metrics file and ladder state from the matching archive, or stop and tell "
                 "the owner" + NO_COPY)
        rows, keep = metrics_rows_kept(csv_file, next_k)
        if not rows or rows[0] != CSV_COLUMNS:
            halt("ladder", "the finished ladder metrics file is empty or has an unexpected header", csv_file,
                 next_step="restore the metrics file from the matching archive, or stop and tell the owner" + NO_COPY)
        if rows != keep or rows_sha(keep) != state_row.get("metrics_rows_sha256"):
            halt("ladder", "the finished ladder metrics rows differ from the last sealed state", csv_file,
                 next_step="restore the metrics file from the matching archive, or stop and tell the owner" + NO_COPY)
        keys = [(r[0], int(r[3])) for r in keep[1:]]
        bayes_ks = sorted(k for model, k in keys if model == "Bayes")
        if len(keys) != len(set(keys)) or bayes_ks != list(range(next_k)):
            halt("ladder", "the finished metrics file does not match the sealed ladder state (duplicate rows or "
                 "missing Bayes rungs)", csv_file,
                 next_step="restore the metrics file and ladder state from the matching archive, or stop and tell "
                 "the owner" + NO_COPY)
    # the whole config record (every field but its write time) must be what this code and these sealed controls would
    # write, so any hand edit or a change of library version halts (council CI5 #2, CJ4 B1)
    cfg_expected = json.loads(json_bytes({
        "b": b, "seed": seed, "learners": LEARNERS, "k_range": [0, kmax], "n_tests": n_tests, "alpha": alpha,
        "frozen": frozen, "frozen_sha256": frozen_sha,
        "control_checks": controls["control_checks"], "shuffle_ks": controls["shuffle_ks"],
        "code_sha256": controls["code_sha256"], "data_sha256": controls["data_sha256"],
        "widths": cm.WIDTHS, "rates": cm.RATES, "adam_steps_per_fit": cm.STEPS, "batch": cm.BATCH,
        "mlp": "1 hidden layer, tanh, Adam, BCE (B, C2) / MSE (C1), input 2x-1, seeded init",
        "a1_bits_range": [4, b], "a2": "logistic on 2x-1, L-BFGS max 200 iterations, strong Wolfe",
        "c1": "regression of 4x(1-x) on x_hat, float64, chosen once on validation MSE, applied k times with clip",
        "c2": "B's MLP, width chosen at k = 0, warm start from k - 1, rate chosen per k",
        "verdict_rule": verdicts.__doc__.strip(), "threads": 1, "python": sys.version.split()[0],
        "numpy": np.__version__, "torch": torch.__version__, "mpmath": mpmath.__version__,
        "data_file": f"data_{T}.npz"}))
    if os.path.exists(path(cfg_name)):
        cfg = read_json(cfg_name)
        differ = sorted(k for k in set(cfg) | set(cfg_expected)
                        if k != "written_utc" and cfg.get(k) != cfg_expected.get(k))
        if differ:
            halt("ladder", "the config record's settings do not match the sealed controls record and this code "
                 f"(fields: {', '.join(differ)})", cfg_name,
                 next_step="put back the config this ladder wrote (newest results/archive_* folder), or start over "
                           "with --phase all --fresh --shuffle-k <k set>" + NO_COPY)
    verify_checkpoint_hashes()
    if os.path.exists(path(cliffs_name)):
        verify_finished_metrics()
        finish_late(b, seed, cliffs_name, state, frozen, frozen_sha, kmax, done_rows)
        print(f"ladder already finished: results/{cliffs_name} exists; nothing to do", flush=True)
        return
    if done_rows:                                              # council CI5 #3: never rebuild a finished ladder
        halt("ladder", f"this ladder finished (ledger DONE row at {done_rows[-1].get('utc')}) but its cliffs file is "
             "missing", cliffs_name,
             next_step="put the cliffs file back from the newest results/archive_* folder that holds it; the finish "
                       "is not run a second time" + NO_COPY)
    leftovers = files_for(("metrics_", "c1_seed_", "c2_", "b_mlp_"), b, seed, include_tmp=True)
    if state is None and (leftovers or os.path.exists(path(cfg_name))):
        halt("ladder", "ladder files exist but the ladder state is missing, so the resume point is unknown",
             [os.path.basename(f) for f in leftovers] + ([cfg_name] if os.path.exists(path(cfg_name)) else []),
             next_step="put back ladder_state from the newest results/archive_* folder that holds it and rerun, or "
                       "start over with --phase all --fresh --shuffle-k <same k set> (old files are archived)")
    run_state("running", "ladder")
    sp = load_data(b, seed)
    xtr, xva, xte = (sp[s].x_hat(b) for s in cd.SPLITS)
    te_cells = sp["test"].m
    if state is None:
        state = {"next_k": 0, "consecutive": {m: 0 for m in LEARNERS}, "first_quiet": {m: None for m in LEARNERS},
                 "cliff": {m: None for m in LEARNERS}, "anti": {m: [] for m in LEARNERS}, "c2_width": None,
                 "c2_compute_steps": 0, "c1": None, "n_tests": n_tests, "alpha": frozen["alpha"],
                 "control_checks": controls["control_checks"], "shuffle_ks": controls["shuffle_ks"],
                 "frozen": frozen, "frozen_sha256": frozen_sha, "checkpoints": {},
                 "bayes_cliff": None, "bayes_consecutive": 0, "bayes_first_quiet": None}
        ledger_append("ladder_start", "ladder", "STARTED", frozen=frozen, frozen_sha256=frozen_sha)
        save_state(state, "created")               # the state first, so no crash leaves ladder files without it

    if not os.path.exists(path(cfg_name)):
        write_json(cfg_name, {**cfg_expected, "written_utc": utc_now()})

    if state["next_k"] > 0:
        if not os.path.exists(csv_file):
            halt("ladder", "metrics file is missing although the ladder state says rungs were done", csv_file,
                 next_step="--phase all --fresh --shuffle-k <k set> (the partial ladder is archived)")
        rows, keep = metrics_rows_kept(csv_file, state["next_k"])      # drop rows of an unfinished rung
        if not rows or rows[0] != CSV_COLUMNS:
            halt("ladder", "metrics file is empty or has an unexpected header", csv_file,
                 next_step="--phase all --fresh --shuffle-k <k set>")
        if state_row is None or rows_sha(keep) != state_row.get("metrics_rows_sha256"):   # council CK5 #2, CK4 #3
            halt("ladder", "the metrics rows of the completed rungs differ from the ones recorded at the last state "
                 "save (a row edited, added or removed by hand?)", csv_file,
                 next_step="put back the metrics file from the newest results/archive_* folder, or start over with "
                           "--phase all --fresh --shuffle-k <k set>" + NO_COPY)
        keys = [(r[0], int(r[3])) for r in keep[1:]]
        bayes_ks = sorted(k for m, k in keys if m == "Bayes")
        if len(keys) != len(set(keys)) or bayes_ks != list(range(state["next_k"])):    # council CJ4 B12, B16
            halt("ladder", "the metrics file does not match the ladder state (a duplicated row, or the completed rungs "
                 f"0 .. {state['next_k'] - 1} do not each have exactly one Bayes row)", csv_file,
                 next_step="put back the metrics file and ladder state from the newest results/archive_* folder, or "
                           "start over with --phase all --fresh --shuffle-k <k set>" + NO_COPY)
        if len(keep) != len(rows):
            import shutil
            shutil.copy2(csv_file, csv_file + ".before_resume.tmp")   # the dropped rows are archived, not erased
            archive([csv_file + ".before_resume.tmp"], "resume")
            log_cmd(f"resume: dropped {len(rows) - len(keep)} metrics rows of unfinished rung {state['next_k']} "
                    "(full file before the drop is archived)")
        tmp = csv_file + ".tmp"
        with open(tmp, "w", newline="", encoding="utf-8") as fh:
            csv.writer(fh).writerows(keep)
        replace_retry(tmp, csv_file)
    else:
        if os.path.exists(csv_file):          # rows of a rung 0 that never finished: archived, not erased
            archive([csv_file], "resume")
        with open(csv_file, "w", newline="", encoding="utf-8") as fh:
            csv.writer(fh).writerow(CSV_COLUMNS)

    def save_checkpoint(obj, name):
        if os.path.exists(path(name)):        # a checkpoint of a rung being redone: archived, not overwritten
            archive([path(name)], "redo")
        save_torch(obj, name)
        state["checkpoints"][name] = sha256_or_halt(
            path(name), "ladder", f"checkpoint {name} could not be read",
            f"rerun --phase all --fresh --shuffle-k {same_set}" + NO_COPY)   # sealed with the rung state

    def write_row(model, k, n, acc, score, p, se_kind, bacc_bayes, steps_rung, steps_cum, wall, settings, tags):
        edge = (acc - 0.5) / (bacc_bayes - 0.5) if bacc_bayes - 0.5 > 1e-9 else float("nan")
        with open(csv_file, "a", newline="", encoding="utf-8") as fh:
            csv.writer(fh).writerow([model, b, "test", k, n, f"{acc:.6f}", f"{score:.6f}", f"{p:.3e}", se_kind,
                                     f"{bacc_bayes:.6f}", steps_rung, steps_cum, f"{wall:.1f}", f"{peak_mb():.0f}",
                                     seed, tags, f"{edge:.4f}", json.dumps(settings)])
            fh.flush()
            os.fsync(fh.fileno())

    # C1's seed: chosen once from 12 candidate fits on validation MSE (or reloaded)
    c1_file = f"c1_seed_{T}.pt"
    if state["c1"] is None:
        archive([path(c1_file)], "c1-orphan")           # a seed file left by a run that stopped before saving state
        visible(xtr, cells=sp["train"].m, b=b)
        visible(xva, cells=sp["val"].m, b=b)
        t0 = time.perf_counter()
        sel = cm.select_c1(xtr, xva, seed=seed)
        save_torch({"width": sel["width"], "state": sel["model"].state_dict()}, c1_file)
        state["c1"] = {"width": sel["width"], "lr": sel["lr"], "val_rmse": sel["val_rmse"],
                       "fit_s": round(time.perf_counter() - t0, 1), "candidates": sel["candidates"],
                       "adam_steps": sel["candidates"] * cm.STEPS}
        state["checkpoints"][c1_file] = sha256_or_halt(
            path(c1_file), "ladder", f"checkpoint {c1_file} could not be read",
            f"rerun --phase all --fresh --shuffle-k {same_set}" + NO_COPY)
        save_state(state, "C1 seed chosen")
        print("C1 seed:", json.dumps(state["c1"]), flush=True)
    if not os.path.exists(path(c1_file)):
        halt("ladder", "C1 seed file is missing although the ladder state records one", c1_file,
             next_step="--phase all --fresh --shuffle-k <k set> (the partial ladder is archived)")

    def load_checkpoint(name, dtype, width):
        """Only the checkpoint whose SHA-256 the sealed state recorded is loaded (council CK2 #1, CK4 #3); an unreadable
        one halts instead of crashing (CJ4 B14)."""
        want = (state.get("checkpoints") or {}).get(name)
        try:
            actual = sha256_file(path(name))
        except OSError as e:
            halt("ladder", f"checkpoint {name} could not be read ({type(e).__name__}: {e})", name,
                 next_step="put it back from the newest results/archive_* folder that holds it, or rerun "
                 f"--phase all --fresh --shuffle-k {same_set}" + NO_COPY)
        if want is None or actual != want:
            halt("ladder", f"checkpoint {name} does not match the SHA-256 recorded in the sealed ladder state "
                 "(swapped or edited?)", name,
                 next_step="put it back from the newest results/archive_* folder that holds it, or rerun "
                 f"--phase all --fresh --shuffle-k {same_set}" + NO_COPY)
        try:
            blob = torch.load(path(name), weights_only=True)
            if blob["width"] != width:
                raise ValueError(f"width {blob['width']} where the state says {width}")
            model = cm.make_mlp(blob["width"], dtype)
            model.load_state_dict(blob["state"])
            return model
        except Exception as e:                         # torch raises several types for a broken file
            halt("ladder", f"checkpoint {name} is unreadable: {type(e).__name__}: {e}", name,
                 next_step="put it back from the newest results/archive_* folder that holds it, or start over with "
                           "--phase all --fresh --shuffle-k <k set>" + NO_COPY)

    c1_model = load_checkpoint(c1_file, torch.float64, state["c1"]["width"])
    c1_model.eval()

    c2_prev = None
    if state["next_k"] > 0 and state["cliff"]["C2_curriculum"] is None:
        f = path(f"c2_{T}_k{state['next_k'] - 1}.pt")
        if not os.path.exists(f):
            halt("ladder", "C2 checkpoint for the previous rung is missing; refusing a silent cold start", f,
                 next_step="--phase all --fresh --shuffle-k <k set> (the partial ladder is archived)")
        c2_prev = load_checkpoint(os.path.basename(f), torch.float32, state["c2_width"])

    already_done = all(state["cliff"][m] is not None for m in LEARNERS) and state["bayes_cliff"] is not None
    for k in ([] if already_done else range(state["next_k"], kmax + 1)):   # a crash after the last rung: no extra rung
        ytr, yva, yte = (cd.labels(sp[s].top, k) for s in cd.SPLITS)
        visible(xtr, ytr, cells=sp["train"].m, b=b)
        visible(xva, yva, cells=sp["val"].m, b=b)
        visible(xte, cells=te_cells, b=b)
        bpred, _ = cb.bayes_predict(te_cells, b, k)
        bayes_acc = float((bpred == yte).mean())
        bt = cs.test_vs_chance(bpred == yte, te_cells)
        write_row("Bayes", k, bt["n"], bayes_acc, float("nan"), bt["p_two_sided"], bt["se_kind"], bayes_acc,
                  0, 0, 0.0, {"note": "float64 interval predictor (exact sum in gate0/bayes_exact.log); "
                                      "ceiling, not a learner; written at every rung"}, "ceiling-on-test")
        if state["bayes_cliff"] is None:
            if bt["p_two_sided"] >= alpha:
                state["bayes_consecutive"] += 1
                if state["bayes_consecutive"] == 1:
                    state["bayes_first_quiet"] = k
                if state["bayes_consecutive"] == 2:
                    state["bayes_cliff"] = state["bayes_first_quiet"]
            else:
                state["bayes_consecutive"], state["bayes_first_quiet"] = 0, None

        for model in LEARNERS:
            if state["cliff"][model] is not None:
                continue
            t0 = time.perf_counter()
            settings, steps_rung, steps_cum, tags = {}, 0, 0, "measured-heldout;single-seed"
            if model == "A1_lookup":
                best = None
                for bits in range(4, b + 1):
                    lk = cm.Lookup(bits, seed).fit(xtr, ytr)
                    acc = float((lk.predict(xva)[0] == yva).mean())
                    if best is None or acc > best[0]:
                        best = (acc, bits, lk)
                pred, score = best[2].predict(xte)
                settings = {"bits": best[1], "val_acc": round(best[0], 5), "candidates": b - 3}
                score_val = cs.auc(score, yte)
            elif model == "A2_logistic":
                lg = cm.Logistic().fit(xtr, ytr)
                pred, score = lg.predict(xte)
                score_val = cs.auc(score, yte)
            elif model == "B_mlp":
                sel = cm.select_classifier(xtr, ytr, xva, yva, seed=seed)
                save_checkpoint({"width": sel["width"], "state": sel["model"].state_dict()}, f"b_mlp_{T}_k{k}.pt")
                pred, score = cm.mlp_predict(sel["model"], xte)
                settings = {"width": sel["width"], "lr": sel["lr"], "val_acc": round(sel["val_acc"], 5),
                            "candidates": sel["candidates"], "chosen_model_steps": cm.STEPS}
                steps_rung = steps_cum = sel["candidates"] * cm.STEPS
                score_val = cs.auc(score, yte)
            elif model == "C1_regrow":
                pred, _ = cm.c1_predict(c1_model, xte, k)
                settings = dict(state["c1"])
                steps_rung, steps_cum = 0, state["c1"]["adam_steps"]
                score_val = cs.balanced_accuracy(pred, yte)
                tags += ";score=bacc;continuous-targets"
            else:  # C2_curriculum
                warm = k > 0
                if not warm:
                    sel = cm.select_classifier(xtr, ytr, xva, yva, seed=seed)
                    state["c2_width"] = sel["width"]
                else:
                    sel = cm.select_classifier(xtr, ytr, xva, yva, seed=seed, start=c2_prev)
                c2_prev = sel["model"]
                save_checkpoint({"width": state["c2_width"], "state": c2_prev.state_dict()}, f"c2_{T}_k{k}.pt")
                pred, score = cm.mlp_predict(c2_prev, xte)
                state["c2_compute_steps"] += sel["candidates"] * cm.STEPS
                settings = {"width": state["c2_width"], "lr": sel["lr"], "val_acc": round(sel["val_acc"], 5),
                            "candidates": sel["candidates"], "warm_start_from_k": k - 1 if warm else None,
                            "chosen_chain_steps": cm.STEPS * (k + 1)}
                steps_rung, steps_cum = sel["candidates"] * cm.STEPS, state["c2_compute_steps"]
                score_val = cs.auc(score, yte)
            wall = time.perf_counter() - t0
            t = cs.test_vs_chance(pred == yte, te_cells)
            write_row(model, k, t["n"], t["acc"], score_val, t["p_two_sided"], t["se_kind"], bayes_acc,
                      steps_rung, steps_cum, wall, settings, tags)
            quiet = t["p_two_sided"] >= alpha
            if not quiet and t["acc"] < 0.5:
                state["anti"][model].append(k)
            if quiet:
                state["consecutive"][model] += 1
                if state["consecutive"][model] == 1:
                    state["first_quiet"][model] = k
                if state["consecutive"][model] == 2:
                    state["cliff"][model] = state["first_quiet"][model]
            else:
                state["consecutive"][model], state["first_quiet"][model] = 0, None
            print(f"k={k:<3} {model:<14} acc={t['acc']:.4f} bayes={bayes_acc:.4f} p={t['p_two_sided']:.2e} "
                  f"{'quiet' if quiet else 'signal'} wall={wall:.0f}s", flush=True)

        code_unchanged("ladder")
        state["next_k"] = k + 1
        save_state(state, f"rung {k} finished")
        run_state("running", "ladder", next_k=k + 1, cliffs=state["cliff"])
        if all(state["cliff"][m] is not None for m in LEARNERS) and state["bayes_cliff"] is not None:
            break
        if max_minutes and (time.perf_counter() - t_start) / 60.0 >= max_minutes and k < kmax:
            run_state("paused", "ladder", next_k=k + 1, reason=f"--max-minutes {max_minutes} reached; resumable")
            ledger_append("pause", "ladder", "PAUSED", next_k=k + 1, max_minutes=max_minutes)
            print(f"paused after rung {k} (budget {max_minutes} min); rerun the same command to continue", flush=True)
            sys.exit(4)

    cliffs = {m: (state["cliff"][m] if state["cliff"][m] is not None else f"censored above {kmax}") for m in LEARNERS}
    bc = state["bayes_cliff"] if state["bayes_cliff"] is not None else f"censored above {kmax}"
    v = verdicts(cliffs, b)
    out = {"b": b, "seed": seed, "alpha": alpha, "n_tests_planned": n_tests, "cliffs": cliffs,
           "cliffs_minus_b": {m: (c - b if isinstance(c, int) else c) for m, c in cliffs.items()},
           "bayes_cliff": bc, "bayes_cliff_minus_b": bc - b if isinstance(bc, int) else None,
           "cliffs_minus_bayes_cliff": {m: (c - bc if isinstance(c, int) and isinstance(bc, int) else None)
                                        for m, c in cliffs.items()},
           "types_note": "a cliff is an int k, or the string 'censored above <b+10>' when the learner never lost its "
                         "edge; differences are null for censored learners",
           "verdicts_vs_B": v, "verdict_rule": verdicts.__doc__.strip(),
           "anti_correlation_k": state["anti"], "c1_seed": state["c1"],
           "rule": "cliff = first of two consecutive rungs with two-sided p >= alpha (max of exact binomial and "
                   "cell-clustered z); each learner stops after the second (confirming) quiet rung; the 2 % bound "
                   "counts tests, it does not cover the data-dependent stopping",
           "tag": "learners: measured on held-out test data, single seed; Bayes: float64 interval ceiling scored on "
                  "the same test labels", "code_sha256": controls["code_sha256"], "finished_utc": utc_now()}
    code_unchanged("ladder")                   # re-check the harness before the cliffs record
    controls_now, controls_sha_now = read_verified_json(controls_name, "ladder")
    gates_now, gates_sha_now = read_verified_json(gates_name, "ladder")
    if controls_sha_now != controls_sha or gates_sha_now != gates_sha:
        halt("ladder", "the sealed gates or controls record changed during the ladder",
             {"controls_sha256": [controls_sha, controls_sha_now], "gates_sha256": [gates_sha, gates_sha_now]},
             next_step="restore the matching sealed gates and controls records or rerun --phase all --fresh "
             f"--shuffle-k {same_set}" + NO_COPY)
    cliffs_sha = write_json(f"cliffs_{T}.json", out)
    ledger_append("ladder", "ladder", "DONE", cliffs=cliffs, bayes_cliff=bc, verdicts_vs_B=v, alpha=alpha,
                  n_tests=n_tests, shuffle_ks=controls["shuffle_ks"], frozen_sha256=frozen_sha,
                  cliffs_sha256=cliffs_sha,
                  cliffs_record=out)           # the full record, so a lost cliffs file is never a dead end (CJ3 #2)
    run_state("done", "ladder", cliffs=cliffs)
    print("cliffs:", json.dumps(out["cliffs"]), "bayes:", bc, "verdicts:", json.dumps(v), flush=True)


def finish_late(b: int, seed: int, cliffs_name: str, state, frozen: dict, frozen_sha: str, kmax: int,
                done_rows: list) -> None:
    """The cliffs file exists. If this ladder's DONE ledger row exists, the file must be the one it recorded (council
    CI2 #1: an edited cliffs file is never accepted). If there is no DONE row (the process stopped between writing the
    file and the row, CH3 F7), the file must agree with this ladder's state, which the caller has already checked
    against the frozen settings (CJ5 #1); then the row is added, marked as logged afterwards. Either way the run record
    is set to done if it is not."""
    out, sha = read_verified_json(cliffs_name, "ladder")
    if done_rows:
        if done_rows[-1].get("cliffs_sha256") != sha:
            halt("ladder", "the cliffs file differs from the one the ledger recorded when this ladder finished "
                 "(edited, or a file of another ladder)", cliffs_name,
                 next_step="put back the cliffs file from the newest results/archive_* folder that holds it; the "
                           "DONE ledger row holds the full cliffs record as it was" + NO_COPY)
    else:
        state = state if isinstance(state, dict) else {}
        cl = state.get("cliff") if isinstance(state.get("cliff"), dict) else None
        expect = None if cl is None else {m: (cl.get(m) if cl.get(m) is not None else f"censored above {kmax}")
                                          for m in LEARNERS}
        bc = state.get("bayes_cliff")
        bc = bc if bc is not None else f"censored above {kmax}"
        if (expect is None or out.get("cliffs") != expect or out.get("bayes_cliff") != bc
                or out.get("alpha") != frozen["alpha"] or out.get("code_sha256") != frozen["code_sha256"]):
            halt("ladder", "a cliffs file exists with no DONE ledger row for this ladder, and it does not match this "
                 "ladder's state and frozen settings", cliffs_name,
                 next_step="find out where the file came from; put back this ladder's own files from the newest "
                           "results/archive_* folder, or start over with --phase all --fresh --shuffle-k <k set>"
                           + NO_COPY)
        ledger_append("ladder", "ladder", "DONE", logged_afterwards=True, cliffs=out.get("cliffs"),
                      bayes_cliff=out.get("bayes_cliff"), verdicts_vs_B=out.get("verdicts_vs_B"),
                      alpha=out.get("alpha"), frozen_sha256=frozen_sha, cliffs_sha256=sha, cliffs_record=out,
                      note="the process that wrote the cliffs file stopped before writing this row; the file was "
                           "checked against the ladder state and the frozen settings first")
    rec = load_run_record(f"run_{tag(b, seed)}.json") or {}
    if rec.get("status") != "done":
        run_state("done", "ladder", cliffs=out.get("cliffs"))


def _passed(name: str, **must_match) -> bool:
    if not os.path.exists(path(name)):
        return False
    rec = read_json(name)
    return bool(rec.get("all_pass")) and all(rec.get(k) == v for k, v in must_match.items())


def parse_shuffle_ks(text: str | None, b: int):
    """None if not given. Exits 2 with a reason (touching no file) if malformed or outside 1 .. b + 10."""
    if text is None:
        return None
    try:
        ks = tuple(sorted({int(v) for v in text.split(",")}))
    except ValueError:
        print(f"--shuffle-k must be comma-separated whole numbers, got {text!r}; nothing was changed", flush=True)
        sys.exit(2)
    if not ks or not all(1 <= k <= b + 10 for k in ks):
        print(f"--shuffle-k values must lie in 1 .. {b + 10}, got {text!r}; nothing was changed", flush=True)
        sys.exit(2)
    return ks


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--phase", choices=("prepare", "controls", "ladder", "all"), required=True,
                    help="prepare (data + gates), controls, ladder, or all three (skipping phases that already passed)")
    ap.add_argument("--b", type=int, default=24, help="input bits; only 24 is defined in this pass")
    ap.add_argument("--seed", type=int, default=20261128, help="data and model seed")
    ap.add_argument("--max-minutes", type=float, default=0.0,
                    help="pause the ladder (exit 4) after this many minutes, at the end of a rung; 0 = no limit")
    ap.add_argument("--shuffle-k", default=None,
                    help="comma-separated k values for the label-shuffle control, e.g. 8,12,16,20 (no default)")
    ap.add_argument("--fresh", action="store_true", help="let prepare/controls start over; old files are archived")
    a = ap.parse_args()
    # --- argument checks: all before the lock, the log or any file is touched (exit 2, nothing changed) ---
    CURRENT.update(phase="start", locked=False)
    if not (sys.flags.isolated and sys.flags.dont_write_bytecode):      # council CI4 #9: the brief's -I -B, enforced
        print("start run.py with python -I -B (isolated mode, no .pyc written into the harness folder); nothing was "
              "changed", flush=True)
        sys.exit(2)
    if a.b != 24:                                     # council CH3 F11: refuse before any record is written
        print(f"--b {a.b}: only b = 24 is defined in this pass (quotas, brief section 7); nothing was changed",
              flush=True)
        sys.exit(2)
    if a.shuffle_k is not None and a.phase in ("prepare", "ladder"):    # council CI2 #5: never silently ignored
        print(f"--shuffle-k is used only by --phase controls and --phase all; --phase {a.phase} would ignore it; the "
              "ladder always uses the k set of the sealed controls record; nothing was changed", flush=True)
        sys.exit(2)
    shuffle_ks = parse_shuffle_ks(a.shuffle_k, a.b)
    if a.fresh and a.phase == "ladder":
        print("--fresh has no effect with --phase ladder; use --phase all --fresh to start over (old files are "
              "archived); nothing was changed", flush=True)
        sys.exit(2)
    os.makedirs(RESULTS, exist_ok=True)
    CURRENT.update(b=a.b, seed=a.seed, code=START_CODE_HASH)
    T = tag(a.b, a.seed)
    data = path(f"data_{T}.npz")
    reused_k = False
    if a.phase in ("controls", "all") and shuffle_ks is None:     # read-only checks; nothing is written here
        data_hash = (sha256_or_halt(data, "plan", "data file could not be read",
                                     "check file permissions and disk state; nothing was changed")
                     if os.path.exists(data) else None)
        ctl_name = f"controls_{T}.json"
        if a.phase == "all" and _passed(ctl_name) and not controls_sealed(a.b, a.seed):
            print("the controls record does not match the SHA-256 the ledger recorded when it passed (edited, or its "
                  "run stopped before sealing it); put back the record that passed, or run the controls again with "
                  "--shuffle-k <same k set>; nothing was changed", flush=True)
            sys.exit(2)
        if a.phase == "all" and data_hash and _passed(ctl_name, code_sha256=CURRENT["code"], data_sha256=data_hash):
            stored = read_json(ctl_name).get("shuffle_ks")
            if not (isinstance(stored, list) and stored and all(isinstance(k, int) for k in stored)):   # CK4 #4
                print(f"the passing controls record has no usable shuffle k set ({stored!r}); run the controls again "
                      "with --shuffle-k <k set>; nothing was changed", flush=True)
                sys.exit(2)
            shuffle_ks = tuple(stored)
            reused_k = True
            print(f"using the shuffle k set of the passing controls record: {list(shuffle_ks)}", flush=True)
        elif a.phase == "all" and _passed(ctl_name):
            old = read_json(ctl_name)
            what = ("the harness code" if old.get("code_sha256") != CURRENT["code"] else
                    "the data file (it is missing)" if data_hash is None else "the data file")
            print(f"{what} changed since the controls ran (k set {old.get('shuffle_ks')}), so this ladder cannot simply "
                  f"resume; if that was not intended, put the original files back and rerun; to start over: "
                  f"--phase all --fresh --shuffle-k <k set> (old files are archived); nothing was changed", flush=True)
            sys.exit(2)
        elif a.phase == "controls" and _passed(ctl_name):
            print(f"a passing controls record exists (k set {read_json(ctl_name).get('shuffle_ks')}); to run the "
                  "controls again pass --shuffle-k <k set> (a different k set also needs --fresh and the owner's "
                  "word); nothing was changed", flush=True)
            sys.exit(2)
        elif os.path.exists(path(ctl_name)):
            print(f"the last controls run did not pass (see {ctl_name}); pass --shuffle-k <k set> to run them again "
                  "after looking at why; nothing was changed", flush=True)
            sys.exit(2)
        else:
            print("no passing controls record exists yet (none ran, or one stopped part-way); the shuffle-control k set "
                  "is an owner decision with no default: pass --shuffle-k <k set>; nothing was changed", flush=True)
            sys.exit(2)
    lock_fd = acquire_lock(a.b, a.seed)
    CURRENT.update(locked=True, phase="plan")
    try:
        log_cmd(" ".join([sys.executable] + sys.argv)
                + f"  (flags: -I={sys.flags.isolated} -B={sys.flags.dont_write_bytecode})")
        prev = load_run_record(f"run_{T}.json")
        if prev and prev.get("status") == "running":   # we hold the lock, so that process is gone (CH3 F6, CH4 #5)
            ledger_append("killed", prev.get("phase", "?"), "KILLED", previous_pid=prev.get("pid"),
                          previous_process_started_utc=prev.get("process_started_utc"),
                          previous_updated_utc=prev.get("updated_utc"),
                          note="the run record said running but no process held the lock: the earlier process was "
                               "killed or the machine stopped; this run resumes from the files on disk")
            print(f"note: the earlier run (pid {prev.get('pid')}, phase {prev.get('phase')}) ended without recording "
                  "why (killed or the machine stopped); logged in the ledger as KILLED", flush=True)
        unreadable = ledger_rows(count_unreadable=True)[1]
        if unreadable:                                                          # council CJ4 D8: never silent
            print(f"note: the ledger has {unreadable} unreadable line(s) (torn by a crash, or edited); they are kept as "
                  "they are and skipped by every check", flush=True)
        data_hash = (sha256_or_halt(data, "plan", "data file could not be read",
                                     "restore only the data file or rerun --phase all --fresh")
                     if os.path.exists(data) else None)      # re-read under the lock
        if reused_k:                     # re-checked under the lock before it is logged (council CI2 #6, CI4 #7)
            ctl_now = f"controls_{T}.json"
            ctl_record, ctl_digest = read_verified_json(ctl_now, "plan")
            ctl_seal = last_ledger(a.b, a.seed, "controls", "PASS")
            if not (ctl_seal and ctl_seal.get("controls_sha256") == ctl_digest
                    and ctl_record.get("shuffle_ks") == list(shuffle_ks)):
                halt("plan", "the controls record changed while this command was starting", ctl_now,
                     next_step="rerun the same command")
            ledger_append("k_set_reused", "all", "REUSED", shuffle_ks=list(shuffle_ks))
        if a.phase == "all":
            phases = []
            if a.fresh or not (data_hash and gates_sealed(a.b, a.seed) and _passed(
                    f"gates_{T}.json", code_sha256=CURRENT["code"], data_sha256=data_hash)):
                phases.append("prepare")
            if "prepare" in phases or a.fresh or not controls_sealed(a.b, a.seed) or not _passed(
                    f"controls_{T}.json", code_sha256=CURRENT["code"], data_sha256=data_hash,
                    shuffle_ks=list(shuffle_ks)):
                phases.append("controls")
            phases.append("ladder")
        else:
            phases = [a.phase]
        for ph in phases:
            CURRENT["phase"] = ph
            try:
                if ph == "prepare":
                    phase_prepare(a.b, a.seed, a.fresh)
                elif ph == "controls":
                    phase_controls(a.b, a.seed, shuffle_ks, a.fresh or "prepare" in phases)
                else:
                    phase_ladder(a.b, a.seed, a.max_minutes)
            except FloatingPointError as e:     # a non-finite or undefined score is a failed check, not a crash
                halt(ph, f"non-finite or undefined model output: {e}", None,
                     next_step="look at the learner's settings and the record; do not change a setting to make it "
                               "pass without the owner's word")
            except GuardError as e:             # a learner was about to see more than x_hat: a failed check
                halt(ph, f"input guard failed: {e}", None,
                     next_step="find which array broke the guard before anything else; this is the leak check, so "
                               "nothing is rerun or changed until the cause is recorded")
            except cs.InputError as e:          # a statistics input of the wrong shape (council CK5 #4)
                halt(ph, f"statistics input check failed: {e}", None,
                     next_step="find which scores or labels had the wrong shape; nothing is rerun or changed until "
                               "the cause is recorded")
    except SystemExit:
        raise
    except KeyboardInterrupt:
        try:
            run_state("stopped", CURRENT["phase"], reason="stopped by Ctrl-C; resumable with the same command")
            ledger_append("stop", CURRENT["phase"], "STOPPED")
        except BaseException:
            pass
        raise
    except BaseException as e:
        try:
            run_state("crashed", CURRENT["phase"], reason=f"{type(e).__name__}: {e}")
            ledger_append("crash", CURRENT["phase"], "CRASHED", reason=f"{type(e).__name__}: {e}")
        except BaseException:
            pass                  # never mask the original error
        raise
    finally:
        CURRENT["locked"] = False
        release_lock(lock_fd)


if __name__ == "__main__":
    main()
