"""CI5 adversarial live break on COPIES only. Every attack runs in its own folder under scratch-CI5\\w\\<name>\\
(harness copy + drive.py + results copy). All numbers come from the fake learners in drive.py.
usage: python.exe -I -B attack.py <attack-name> [<attack-name> ...]
"""
import csv
import glob
import json
import os
import shutil
import subprocess
import sys
import time

S = r"C:\Fidelity\experiments\chaos-horizon\council\scratch-CI5"
PY = r"C:\MarbleGp\tools\python312\python.exe"
W = os.path.join(S, "w")
TAG = "b24_s20261128"
REF = os.path.join(S, "ref_done")
PARTIAL = os.path.join(S, "partial")     # ladder paused after rung 0 (built once by build_partial)


def res(d, name):
    return os.path.join(d, "results", name)


def setup(name, src=None):
    d = os.path.join(W, name)
    if os.path.exists(d):
        shutil.rmtree(d)
    os.makedirs(d)
    shutil.copytree(os.path.join(S, "harness"), os.path.join(d, "harness"))
    shutil.copy(os.path.join(S, "drive.py"), d)
    shutil.copytree(src or os.path.join(S, "base_ctl"), os.path.join(d, "results"))
    return d


def spawn(d, args, sleep=None):
    cmd = [PY, "-I", "-B", os.path.join(d, "drive.py")]
    if sleep:
        cmd += ["--sleep", str(sleep)]
    cmd += ["--"] + args
    out = open(os.path.join(d, "out.txt"), "w", encoding="utf-8")
    return subprocess.Popen(cmd, stdout=out, stderr=subprocess.STDOUT), out


def run(d, args, sleep=None, timeout=900):
    p, out = spawn(d, args, sleep)
    try:
        rc = p.wait(timeout=timeout)
    finally:
        out.close()
    return rc, p.pid


def run_kill(d, args, sleep, cond, name):
    """Start, poll cond() every 20 ms, hard-kill (TerminateProcess, same as Stop-Process -Force) when it is true."""
    p, out = spawn(d, args, sleep)
    t0 = time.time()
    while p.poll() is None:
        if cond():
            p.kill()
            break
        if time.time() - t0 > 600:
            p.kill()
            break
        time.sleep(0.02)
    rc = p.wait()
    out.close()
    alive = subprocess.run(["tasklist", "/FI", f"PID eq {p.pid}"], capture_output=True, text=True).stdout
    return rc, p.pid, ("python" in alive.lower())


def ledger(d):
    rows = []
    p = res(d, "results_ledger.jsonl")
    if os.path.exists(p):
        with open(p, encoding="utf-8") as fh:
            for line in fh:
                try:
                    rows.append(json.loads(line))
                except ValueError:
                    rows.append({"TORN": line[:60]})
    return rows


def metrics(d):
    p = res(d, f"metrics_{TAG}.csv")
    if not os.path.exists(p):
        return None
    with open(p, encoding="utf-8") as fh:
        rows = list(csv.reader(fh))
    if not rows:
        return {"rows": 0}
    hdr = rows[0]
    body = rows[1:]
    mi, ki = hdr.index("model"), hdr.index("k")
    keys = [(r[mi], r[ki]) for r in body if len(r) > max(mi, ki)]
    dup = len(keys) - len(set(keys))
    import hashlib
    digest = hashlib.sha256(json.dumps(sorted(keys)).encode()).hexdigest()[:16]
    return {"rows": len(body), "dup_model_k": dup, "keys_digest": digest}


def report(d, rc, label, extra=None):
    rec = {"attack": label, "exit": rc}
    out = os.path.join(d, "out.txt")
    txt = open(out, encoding="utf-8", errors="replace").read() if os.path.exists(out) else ""
    rec["traceback"] = "Traceback" in txt
    lines = [l for l in txt.splitlines() if l.strip()]
    rec["last_out"] = lines[-2:] if lines else []
    rp = res(d, f"run_{TAG}.json")
    if os.path.exists(rp):
        try:
            r = json.load(open(rp, encoding="utf-8"))
            rec["run"] = {k: r.get(k) for k in ("status", "phase", "reason", "previous_record_unreadable") if k in r}
        except ValueError as e:
            rec["run"] = f"UNREADABLE {e}"
    else:
        rec["run"] = None
    led = ledger(d)
    rec["ledger"] = [f"{r.get('event')}/{r.get('verdict')}" + ("(logged_afterwards)" if r.get("logged_afterwards") else "")
                     for r in led]
    rec["ledger_done_rows"] = sum(1 for r in led if r.get("event") == "ladder" and r.get("verdict") == "DONE")
    arch = sorted(glob.glob(os.path.join(d, "results", "archive_*")))
    rec["archives"] = {os.path.basename(a): sorted(os.listdir(a)) for a in arch}
    rec["metrics"] = metrics(d)
    cp = res(d, f"cliffs_{TAG}.json")
    if os.path.exists(cp):
        try:
            c = json.load(open(cp, encoding="utf-8"))
            if isinstance(c, dict):
                rec["cliffs"] = c.get("cliffs")
                rec["bayes_cliff"] = c.get("bayes_cliff")
                rec["alpha"] = c.get("alpha")
            else:
                rec["cliffs"] = f"WRONG SHAPE {type(c).__name__}"
        except ValueError as e:
            rec["cliffs"] = f"UNREADABLE {e}"
    else:
        rec["cliffs"] = None
    rec["results_files"] = sorted(f for f in os.listdir(os.path.join(d, "results")) if not f.startswith("archive_"))
    if extra:
        rec.update(extra)
    print(json.dumps(rec, indent=1, default=str), flush=True)
    return rec


def ref_metrics():
    return metrics(REF)


def edit_json(path_, fn):
    with open(path_, encoding="utf-8") as fh:
        obj = json.load(fh)
    obj = fn(obj)
    with open(path_, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, indent=1)


def write_text(path_, text):
    with open(path_, "w", encoding="utf-8") as fh:
        fh.write(text)


def build_partial():
    """A ladder paused after its first rung (exit 4). Built once, copied for the tamper attacks."""
    d = setup("_partial_build")
    rc, _ = run(d, ["--phase", "ladder", "--max-minutes", "0.0001"])
    if os.path.exists(PARTIAL):
        shutil.rmtree(PARTIAL)
    shutil.copytree(os.path.join(d, "results"), PARTIAL)
    return rc


def from_partial(name):
    d = setup(name, src=PARTIAL)
    return d


# ---------------------------------------------------------------- attacks

ATT = {}


def att(f):
    ATT[f.__name__] = f
    return f


@att
def build_partial_only(_):
    rc = build_partial()
    print("partial built, exit", rc, flush=True)


# A. controls record edited after it passed (base = passed controls, no ladder)
@att
def A1_kset_edited(name):
    d = setup(name)
    edit_json(res(d, f"controls_{TAG}.json"), lambda o: {**o, "shuffle_ks": [8, 16]})
    rc, _ = run(d, ["--phase", "ladder"])
    return report(d, rc, name)


@att
def A2_allpass_false_edited(name):
    d = setup(name)
    edit_json(res(d, f"controls_{TAG}.json"), lambda o: {**o, "all_pass": False})
    rc, _ = run(d, ["--phase", "ladder"])
    return report(d, rc, name)


@att
def A3_codehash_edited(name):
    d = setup(name)
    edit_json(res(d, f"controls_{TAG}.json"), lambda o: {**o, "code_sha256": "0" * 64})
    rc, _ = run(d, ["--phase", "ladder"])
    return report(d, rc, name)


@att
def A4_kset_edit_plus_ledger_reseal(name):
    """Two files: controls record AND the controls row's sha in the ledger (documented limit, measured here)."""
    d = setup(name)
    cpath = res(d, f"controls_{TAG}.json")
    edit_json(cpath, lambda o: {**o, "shuffle_ks": [8, 16]})
    import hashlib
    sha = hashlib.sha256(open(cpath, "rb").read()).hexdigest()
    lines = open(res(d, "results_ledger.jsonl"), encoding="utf-8").read().splitlines()
    new = []
    for l in lines:
        r = json.loads(l)
        if r.get("event") == "controls":
            r["controls_sha256"] = sha
            r["shuffle_ks"] = [8, 16]
        new.append(json.dumps(r))
    write_text(res(d, "results_ledger.jsonl"), "\n".join(new) + "\n")
    rc, _ = run(d, ["--phase", "ladder"])
    return report(d, rc, name)


@att
def A5_phase_all_different_kset(name):
    d = setup(name)
    rc, _ = run(d, ["--phase", "all", "--shuffle-k", "8,16"])
    return report(d, rc, name)


# B. ladder state / config edited mid-ladder (partial = paused after rung 0)
@att
def B1_state_alpha_top_edited(name):
    d = from_partial(name)
    edit_json(res(d, f"ladder_state_{TAG}.json"), lambda o: {**o, "alpha": 0.01})
    rc, _ = run(d, ["--phase", "ladder"])
    return report(d, rc, name)


@att
def B2_state_frozen_alpha_only(name):
    d = from_partial(name)

    def f(o):
        o["frozen"] = {**o["frozen"], "alpha": 0.01}
        return o
    edit_json(res(d, f"ladder_state_{TAG}.json"), f)
    rc, _ = run(d, ["--phase", "ladder"])
    return report(d, rc, name)


@att
def B3_state_and_config_frozen_same_edit(name):
    """Two files, same tampered alpha and n_tests in ladder_state (top and frozen) and config frozen."""
    d = from_partial(name)

    def f(o):
        o["alpha"] = 0.01
        o["n_tests"] = 5
        o["frozen"] = {**o["frozen"], "alpha": 0.01, "n_tests": 5}
        return o
    edit_json(res(d, f"ladder_state_{TAG}.json"), f)
    edit_json(res(d, f"config_{TAG}.json"), lambda o: {**o, "frozen": {**o["frozen"], "alpha": 0.01, "n_tests": 5},
                                                      "alpha": 0.01, "n_tests": 5})
    rc, _ = run(d, ["--phase", "ladder"])
    return report(d, rc, name)


@att
def B4_config_toplevel_alpha_only(name):
    """Config top-level alpha and n_tests edited, frozen block untouched (is the record checked?)."""
    d = from_partial(name)
    edit_json(res(d, f"config_{TAG}.json"), lambda o: {**o, "alpha": 0.01, "n_tests": 5})
    rc, _ = run(d, ["--phase", "ladder"])
    return report(d, rc, name)


@att
def B5_config_frozen_kset_edited(name):
    d = from_partial(name)
    edit_json(res(d, f"config_{TAG}.json"), lambda o: {**o, "frozen": {**o["frozen"], "shuffle_ks": [8, 16]}})
    rc, _ = run(d, ["--phase", "ladder"])
    return report(d, rc, name)


@att
def B6_state_top_alpha_only_config_alpha_match(name):
    """Top-level alpha in ladder_state edited, config top-level alpha edited to the same value."""
    d = from_partial(name)
    edit_json(res(d, f"ladder_state_{TAG}.json"), lambda o: {**o, "alpha": 0.01})
    edit_json(res(d, f"config_{TAG}.json"), lambda o: {**o, "alpha": 0.01})
    rc, _ = run(d, ["--phase", "ladder"])
    return report(d, rc, name)


# C. truncation / wrong-shape records at different moments
def corrupt(path_, mode):
    raw = open(path_, "rb").read()
    if mode == "truncate_half":
        open(path_, "wb").write(raw[: len(raw) // 2])
    elif mode == "empty":
        open(path_, "wb").write(b"")
    elif mode == "list":
        open(path_, "w", encoding="utf-8").write("[]")
    elif mode == "null":
        open(path_, "w", encoding="utf-8").write("null")
    elif mode == "badbytes":
        open(path_, "wb").write(b"\xff\xfe\x00garbage{")


@att
def C1_gates_truncated_before_controls(name):
    d = setup(name)
    corrupt(res(d, f"gates_{TAG}.json"), "truncate_half")
    rc, _ = run(d, ["--phase", "controls", "--shuffle-k", "8,12"])
    return report(d, rc, name)


@att
def C2_controls_truncated_before_ladder(name):
    d = setup(name)
    corrupt(res(d, f"controls_{TAG}.json"), "truncate_half")
    rc, _ = run(d, ["--phase", "ladder"])
    return report(d, rc, name)


@att
def C3_controls_list_before_ladder(name):
    d = setup(name)
    corrupt(res(d, f"controls_{TAG}.json"), "list")
    rc, _ = run(d, ["--phase", "ladder"])
    return report(d, rc, name)


@att
def C4_gates_null_before_controls(name):
    d = setup(name)
    corrupt(res(d, f"gates_{TAG}.json"), "null")
    rc, _ = run(d, ["--phase", "controls", "--shuffle-k", "8,12"])
    return report(d, rc, name)


@att
def C5_ladder_state_truncated_midladder(name):
    d = from_partial(name)
    corrupt(res(d, f"ladder_state_{TAG}.json"), "truncate_half")
    rc, _ = run(d, ["--phase", "ladder"])
    return report(d, rc, name)


@att
def C6_ladder_state_list_midladder(name):
    d = from_partial(name)
    corrupt(res(d, f"ladder_state_{TAG}.json"), "list")
    rc, _ = run(d, ["--phase", "ladder"])
    return report(d, rc, name)


@att
def C7_config_truncated_midladder(name):
    d = from_partial(name)
    corrupt(res(d, f"config_{TAG}.json"), "truncate_half")
    rc, _ = run(d, ["--phase", "ladder"])
    return report(d, rc, name)


@att
def C8_run_record_truncated_midladder(name):
    d = from_partial(name)
    corrupt(res(d, f"run_{TAG}.json"), "truncate_half")
    rc, _ = run(d, ["--phase", "ladder"])
    return report(d, rc, name)


@att
def C9_run_record_badbytes_midladder(name):
    d = from_partial(name)
    corrupt(res(d, f"run_{TAG}.json"), "badbytes")
    rc, _ = run(d, ["--phase", "ladder"])
    return report(d, rc, name)


@att
def C10_cliffs_truncated_after_done(name):
    d = setup(name, src=REF)
    corrupt(res(d, f"cliffs_{TAG}.json"), "truncate_half")
    rc, _ = run(d, ["--phase", "ladder"])
    return report(d, rc, name)


@att
def C11_cliffs_list_after_done(name):
    d = setup(name, src=REF)
    corrupt(res(d, f"cliffs_{TAG}.json"), "list")
    rc, _ = run(d, ["--phase", "ladder"])
    return report(d, rc, name)


@att
def C12_run_record_truncated_after_done(name):
    d = setup(name, src=REF)
    corrupt(res(d, f"run_{TAG}.json"), "truncate_half")
    rc, _ = run(d, ["--phase", "ladder"])
    return report(d, rc, name)


@att
def C13_ledger_torn_last_line(name):
    d = setup(name)
    with open(res(d, "results_ledger.jsonl"), "a", encoding="utf-8") as fh:
        fh.write('{"event": "controls", "verdict": "PA')
    rc, _ = run(d, ["--phase", "ladder"])
    return report(d, rc, name)


# D. ladder_state deleted with progress present; cliffs / run record / config deleted
@att
def D1_state_deleted_with_progress(name):
    d = from_partial(name)
    os.remove(res(d, f"ladder_state_{TAG}.json"))
    rc, _ = run(d, ["--phase", "ladder"])
    return report(d, rc, name)


@att
def D2_state_deleted_phase_all_fresh(name):
    d = from_partial(name)
    os.remove(res(d, f"ladder_state_{TAG}.json"))
    rc, _ = run(d, ["--phase", "all", "--fresh", "--shuffle-k", "8,12"])
    return report(d, rc, name)


@att
def D3_cliffs_deleted_after_done(name):
    d = setup(name, src=REF)
    os.remove(res(d, f"cliffs_{TAG}.json"))
    rc, _ = run(d, ["--phase", "ladder"])
    return report(d, rc, name)


@att
def D4_config_deleted_midladder(name):
    d = from_partial(name)
    os.remove(res(d, f"config_{TAG}.json"))
    rc, _ = run(d, ["--phase", "ladder"])
    return report(d, rc, name)


@att
def D5_run_record_deleted_midladder(name):
    d = from_partial(name)
    os.remove(res(d, f"run_{TAG}.json"))
    rc, _ = run(d, ["--phase", "ladder"])
    return report(d, rc, name)


# E. hard kill (TerminateProcess) mid-rung, and during the finish; then resume
@att
def E1_kill_midrung_then_resume(name):
    d = setup(name)
    def cond():
        p = res(d, f"metrics_{TAG}.csv")
        if not os.path.exists(p):
            return False
        return sum(1 for _ in open(p, encoding="utf-8")) >= 8    # header + ~7 rows, mid-ladder
    rc, pid, alive = run_kill(d, ["--phase", "ladder"], 0.3, cond, name)
    killed = report(d, rc, name + "_after_kill", {"pid": pid, "still_alive_after_kill": alive})
    rc2, _ = run(d, ["--phase", "ladder"])
    return resume_compare(d, rc2, name)


@att
def E2_kill_at_cliffs_then_resume(name):
    d = setup(name)
    def cond():
        return os.path.exists(res(d, f"cliffs_{TAG}.json"))
    rc, pid, alive = run_kill(d, ["--phase", "ladder"], 0.0, cond, name)
    report(d, rc, name + "_after_kill", {"pid": pid, "still_alive_after_kill": alive})
    rc2, _ = run(d, ["--phase", "ladder"])
    return resume_compare(d, rc2, name)


@att
def E3_kill_midrung_twice(name):
    d = setup(name)
    def cond1():
        p = res(d, f"metrics_{TAG}.csv")
        return os.path.exists(p) and sum(1 for _ in open(p, encoding="utf-8")) >= 5
    rc, pid, alive = run_kill(d, ["--phase", "ladder"], 0.3, cond1, name)
    def cond2():
        p = res(d, f"metrics_{TAG}.csv")
        return os.path.exists(p) and sum(1 for _ in open(p, encoding="utf-8")) >= 14
    rc1b, pid1b, alive1b = run_kill(d, ["--phase", "ladder"], 0.3, cond2, name)
    report(d, rc1b, name + "_after_2nd_kill", {"pids": [pid, pid1b], "alive": [alive, alive1b]})
    rc2, _ = run(d, ["--phase", "ladder"])
    return resume_compare(d, rc2, name)


def resume_compare(d, rc, name):
    ref = ref_metrics()
    mine = metrics(d)
    same_cliffs = None
    rp = res(d, f"cliffs_{TAG}.json")
    if os.path.exists(rp):
        a = json.load(open(rp, encoding="utf-8"))
        b = json.load(open(os.path.join(REF, f"cliffs_{TAG}.json"), encoding="utf-8"))
        same_cliffs = (a.get("cliffs") == b.get("cliffs") and a.get("bayes_cliff") == b.get("bayes_cliff")
                       and a.get("verdicts_vs_B") == b.get("verdicts_vs_B"))
    same_rows = None
    if mine and ref:
        same_rows = mine.get("keys_digest") == ref.get("keys_digest") and mine.get("rows") == ref.get("rows")
    return report(d, rc, name + "_resumed", {"cliffs_equal_ref": same_cliffs, "metrics_equal_ref": same_rows})


# F. other: wrong seed records, data edited, harness code edited mid-run, restore
@att
def F1_gates_record_other_seed(name):
    d = setup(name)
    edit_json(res(d, f"gates_{TAG}.json"), lambda o: {**o, "seed": 1})
    rc, _ = run(d, ["--phase", "controls", "--shuffle-k", "8,12"])
    return report(d, rc, name)


@att
def F2_controls_record_other_b_seed(name):
    d = setup(name)
    edit_json(res(d, f"controls_{TAG}.json"), lambda o: {**o, "seed": 1})
    rc, _ = run(d, ["--phase", "ladder"])
    return report(d, rc, name)


@att
def F3_renamed_other_seed_files(name):
    """Controls/gates/data renamed to another seed tag; ladder run with --seed 999 (records of another run)."""
    d = setup(name)
    for stem in ("gates", "controls", "data"):
        ext = ".npz" if stem == "data" else ".json"
        os.rename(res(d, f"{stem}_{TAG}{ext}"), res(d, f"{stem}_b24_s999{ext}"))
    rc, _ = run(d, ["--phase", "ladder", "--seed", "999"])
    return report(d, rc, name)


@att
def F4_data_file_byte_appended(name):
    d = setup(name)
    with open(res(d, f"data_{TAG}.npz"), "ab") as fh:
        fh.write(b"\x00")
    rc, _ = run(d, ["--phase", "ladder"])
    return report(d, rc, name)


@att
def F5_harness_code_edited_midrun_then_restored(name):
    d = setup(name)
    runpy = os.path.join(d, "harness", "run.py")
    orig = open(runpy, "rb").read()

    def cond():
        p = res(d, f"metrics_{TAG}.csv")
        return os.path.exists(p) and sum(1 for _ in open(p, encoding="utf-8")) >= 6
    p, out = spawn(d, ["--phase", "ladder"], sleep=0.3)
    t0 = time.time()
    while not cond() and time.time() - t0 < 300:
        time.sleep(0.05)
    with open(runpy, "ab") as fh:
        fh.write(b"\n# CI5 edit mid-run\n")
    rc = p.wait(timeout=900)
    out.close()
    rep1 = report(d, rc, name + "_after_edit")
    with open(runpy, "wb") as fh:
        fh.write(orig)
    rc2, _ = run(d, ["--phase", "ladder"])
    return resume_compare(d, rc2, name)


@att
def F6_harness_code_edited_then_fresh_restart_no_fresh_flag(name):
    """Code changed on disk after a paused ladder, no restore: plain --phase ladder must halt, leave files alone."""
    d = from_partial(name)
    with open(os.path.join(d, "harness", "run.py"), "ab") as fh:
        fh.write(b"\n# CI5 edit after pause\n")
    rc, _ = run(d, ["--phase", "ladder"])
    return report(d, rc, name)


if __name__ == "__main__":
    names = sys.argv[1:]
    if not names:
        print("\n".join(ATT))
        sys.exit(0)
    for n in names:
        if n == "all":
            for k in ATT:
                if k != "build_partial_only":
                    ATT[k](k)
            continue
        if n == "partial":
            build_partial()
            continue
        ATT[n](n)
