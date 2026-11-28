"""CL4 scratch orchestrator (council pass 12, adversarial live break on COPIES only).
Every attack works in scratch-CL4\\t\\<name>\\ (a copy of the 6 harness files plus drive2.py). Nothing touches the real
harness, the real results or D:. Every learner number comes from the fakes in drive2.py.
External kills are Popen.kill() (TerminateProcess, the effect of Stop-Process -Force). Each child is a foreground
process started with -I -B and waited for before a function returns.
Run: C:/MarbleGp/tools/python312/python.exe -I -B cl.py <group ...>   groups: K E R L O
"""
import csv
import glob
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time

S = "C:/Fidelity/experiments/chaos-horizon/council/scratch-CL4"
PY = "C:/MarbleGp/tools/python312/python.exe"
T = S + "/t"
TAG = "b24_s20261128"
K4 = "8,12,16,20"
SNAP = S + "/snap_ctl"                    # controls PASS, no ladder files, no ladder ledger rows
REFRES = S + "/ref_done"                  # finished uninterrupted reference (fakes), read only
LEDGER = "results_ledger.jsonl"
OUT = S + "/cl4_summary.jsonl"
GROUPS = [a for a in sys.argv[1:] if len(a) == 1] or ["K", "E", "R", "L", "O"]
ONLY = [a for a in sys.argv[1:] if len(a) > 1]          # attack-name prefixes, e.g. K1_ext_row2 (a batch filter)
CSV_SKIP = {12, 13}                       # wall_s and peak_mb differ between runs
CODE_EXPECT = "95257243e36843bd18a0065d7d36a52921930a1b44843a21df4a053ee427f9c3"


def sha(p):
    """Returns None while the file is being replaced (a Windows sharing violation while the child writes)."""
    h = hashlib.sha256()
    try:
        with open(p, "rb") as fh:
            h.update(fh.read())
    except OSError:
        return None
    return h.hexdigest()


def mk(name, src):
    d = T + "/" + name
    shutil.rmtree(d, ignore_errors=True)
    os.makedirs(d)
    shutil.copytree(S + "/harness", d + "/harness")
    shutil.copy2(S + "/drive2.py", d + "/drive2.py")
    shutil.copytree(src, d + "/results")
    return d


def rp(d):
    return d + "/results"


def inv(d):
    out = {}
    for root, _dirs, files in os.walk(rp(d)):
        for f in files:
            full = os.path.join(root, f)
            out[os.path.relpath(full, rp(d)).replace("\\", "/")] = sha(full)
    return out


def ledger_rows(d):
    rows, bad = [], 0
    p = os.path.join(rp(d), LEDGER)
    if not os.path.exists(p):
        return rows, bad
    with open(p, "rb") as fh:
        for raw in fh:
            if not raw.strip():
                continue
            try:
                r = json.loads(raw.decode("utf-8"))
            except ValueError:
                bad += 1
                continue
            if isinstance(r, dict):
                rows.append(r)
            else:
                bad += 1
    return rows, bad


def count_state_rows(d):
    try:
        return sum(1 for r in ledger_rows(d)[0] if r.get("event") == "state")
    except OSError:                       # the ledger is being appended to: count again on the next poll
        return 0


def run(d, args, opts=(), kill=None, timeout=900):
    """kill: None, ('row', n) = external kill when the n-th new state ledger row appears (before the state file is
    replaced in most cases), ('file', n) = external kill when the state file has been replaced n times, or
    ('time', s) = after s seconds."""
    cmd = [PY, "-I", "-B", "drive2.py"] + list(opts) + ["--"] + list(args)
    log = os.path.join(d, "console_%d.log" % int(time.time() * 1000))
    base = count_state_rows(d)
    sp = os.path.join(rp(d), "ladder_state_" + TAG + ".json")
    last = sha(sp) if os.path.exists(sp) else None
    changes = 0
    killed, kill_at = False, None
    t0 = time.time()
    with open(log, "w", encoding="utf-8") as fh:
        p = subprocess.Popen(cmd, cwd=d, stdout=fh, stderr=subprocess.STDOUT)
        try:
            while p.poll() is None:
                if kill:
                    mode, n = kill
                    if mode == "row" and count_state_rows(d) - base >= n:
                        kill_at = "row %d" % n
                    elif mode == "file":
                        cur = sha(sp) if os.path.exists(sp) else None
                        if cur and cur != last:
                            changes += 1
                            last = cur
                        if changes >= n:
                            kill_at = "file %d" % n
                    elif mode == "time" and time.time() - t0 >= n:
                        kill_at = "time %s" % n
                    if kill_at:
                        p.kill()
                        killed = True
                        break
                if time.time() - t0 > timeout:
                    p.kill()
                    killed = True
                    break
                time.sleep(0.005)
        finally:
            if p.poll() is None:            # an exception in this loop must never leave the child running
                p.kill()
            p.wait()
    with open(log, encoding="utf-8", errors="replace") as fh:
        text = fh.read()
    return {"rc": p.returncode, "killed": killed, "kill_at": kill_at, "text": text, "pid": p.pid,
            "secs": round(time.time() - t0, 1)}


def rec(d):
    try:
        with open(os.path.join(rp(d), "run_" + TAG + ".json"), encoding="utf-8") as fh:
            r = json.load(fh)
        return {"status": r.get("status"), "reason": str(r.get("reason", ""))[:200]}
    except Exception as e:  # noqa: BLE001
        return {"read_error": type(e).__name__}


def cliffs_of(d):
    p = os.path.join(rp(d), "cliffs_" + TAG + ".json")
    if not os.path.exists(p):
        return None
    with open(p, encoding="utf-8") as fh:
        return json.load(fh).get("cliffs")


def metrics(folder):
    p = os.path.join(folder, "metrics_" + TAG + ".csv")
    if not os.path.exists(p):
        return None
    with open(p, newline="", encoding="utf-8") as fh:
        return list(csv.reader(fh))


def metrics_cmp(d):
    def norm(rows):
        out = []
        for r in rows or []:
            r = [c for i, c in enumerate(r) if i not in CSV_SKIP]
            if r:
                r[-1] = re.sub(r'"fit_s": [0-9.]+, ', "", r[-1])
            out.append(r)
        return out
    mine, ref = metrics(rp(d)), metrics(REFRES)
    if mine is None:
        return {"metrics_file": None}
    return {"rows_mine": len(mine), "rows_ref": len(ref), "identical_to_ref": norm(mine) == norm(ref)}


def archives(d):
    res = rp(d)
    out = {}
    for a in sorted(os.listdir(res)):
        full = os.path.join(res, a)
        if a.startswith("archive_") and os.path.isdir(full):
            out[a[:44]] = sorted(os.listdir(full))
    return out


def summarize(name, d, before, res, expect, note, extra=None):
    after = inv(d)
    lost = sorted(set(os.path.basename(k) for k in before) - set(os.path.basename(k) for k in after))
    changed = sorted(k for k in before if k in after and before[k] != after[k])
    rows, bad = ledger_rows(d)
    msgs = [l[:260] for l in res["text"].splitlines() if any(w in l for w in (
        "HALTED", "next step", "nothing was changed", "Error", "DIE", "note:", "EXIT_CODE", "Traceback",
        "already finished", "cliffs:", "another run"))]
    s = {"name": name, "expect": expect, "rc": res["rc"], "killed_by_harness": res["killed"],
         "kill_at": res.get("kill_at"), "secs": res.get("secs"), "pid": res["pid"], "run_record": rec(d),
         "ledger_events": [[r.get("event"), r.get("verdict"), bool(r.get("logged_afterwards"))] for r in rows][-6:],
         "state_rows": sum(1 for r in rows if r.get("event") == "state"),
         "ledger_rows": len(rows), "ledger_unreadable": bad, "archives": archives(d),
         "lost_basenames": lost, "changed_in_place": changed, "messages": msgs[-6:], "note": note,
         "cliffs": cliffs_of(d), "metrics": metrics_cmp(d)}
    if extra:
        s.update(extra)
    with open(OUT, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(s, ensure_ascii=False) + "\n")
    print(json.dumps(s, ensure_ascii=False)[:3000], flush=True)
    return s


def state_path(d):
    return os.path.join(rp(d), "ladder_state_" + TAG + ".json")


def ledger_path(d):
    return os.path.join(rp(d), LEDGER)


def jload(p):
    with open(p, encoding="utf-8") as fh:
        return json.load(fh)


def jdump(p, obj):
    with open(p, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, indent=2)


def ladder_attack(name, expect, note, *, sleep=True, kill=None, state_die=None, dump=None, mutate=None,
                  resume_args=("--phase", "ladder"), resume_opts=(), src=SNAP, first_args=None):
    if ONLY and not any(name.startswith(o) for o in ONLY):
        return None
    d = mk(name, src)
    before = inv(d)
    first = None
    if kill or state_die:
        opts = (["--sleep", "0.4"] if sleep else [])
        if state_die:
            opts += ["--state-die", state_die]
        if dump:
            opts += ["--dump-states", d + "/states"]
        first = run(d, first_args or ["--phase", "all", "--shuffle-k", K4], opts, kill=kill)
    extra = {"first_rc": first["rc"] if first else None, "first_kill_at": first.get("kill_at") if first else None,
             "first_run_record": rec(d)}
    if first and first["text"]:
        extra["first_messages"] = [l[:200] for l in first["text"].splitlines() if "HALTED" in l or "note:" in l][-3:]
    if mutate:
        extra["mutation"] = mutate(d)
    res = run(d, list(resume_args), list(resume_opts))
    return summarize(name, d, before, res, expect, note, extra)


# ------------------------------------------------------------------ K: hard kills around the state saves
def group_K():
    ladder_attack("K1_ext_row2", "exit 0 after a kill just after the 2nd state ledger row; cliffs and metrics equal REF",
                  "external kill at the 2nd state ledger row (file not yet replaced in most cases)",
                  kill=("row", 2))
    ladder_attack("K2_ext_row6", "exit 0; no false halt", "external kill at the 6th state ledger row",
                  kill=("row", 6))
    ladder_attack("K3_ext_row20", "exit 0; no false halt", "external kill at the 20th state ledger row",
                  kill=("row", 20))
    ladder_attack("K4_ext_file2", "exit 0; no false halt", "external kill right after the 2nd state file replace",
                  kill=("file", 2))
    ladder_attack("K5_ext_file12", "exit 0; no false halt", "external kill right after the 12th state file replace",
                  kill=("file", 12))
    ladder_attack("K6_ext_file33", "exit 0; no false halt", "external kill right after the 33rd (last) state file replace",
                  kill=("file", 33))
    ladder_attack("K7_die_row2", "exit 0; C1 seed redone (orphan archived), no false halt",
                  "in-process hard exit after the 2nd state ledger row, before its file (C1 seed file already written)",
                  state_die="row:2", sleep=False)
    ladder_attack("K8_die_file6", "exit 0; no false halt", "in-process hard exit right after the 6th state file",
                  state_die="file:6", sleep=False)
    ladder_attack("K9_die_row33", "exit 0; no false halt", "in-process hard exit after the 33rd (last) row, before its file",
                  state_die="row:33", sleep=False)


# ------------------------------------------------------------------ E: single-file edits while paused
def edit_state_semantic(d):
    p = state_path(d)
    st = jload(p)
    old = st["c2_compute_steps"]
    st["c2_compute_steps"] = old + 1000
    jdump(p, st)
    return {"edit": "state c2_compute_steps %d -> %d (a result field)" % (old, old + 1000)}


def edit_state_bytes(d):
    p = state_path(d)
    with open(p, "a", encoding="utf-8") as fh:
        fh.write("\n")
    return {"edit": "one trailing newline appended to the state file (bytes only)"}


def _metrics_path(d):
    return os.path.join(rp(d), "metrics_" + TAG + ".csv")


def edit_metric_value(d):
    p = _metrics_path(d)
    rows = metrics(rp(d))
    idx = next(i for i, r in enumerate(rows) if i > 0 and r[0] == "A1_lookup" and r[3] == "0")
    old = rows[idx][5]
    rows[idx][5] = "0.999999"
    with open(p, "w", newline="", encoding="utf-8") as fh:
        csv.writer(fh).writerows(rows)
    return {"edit": "A1_lookup k=0 acc %s -> 0.999999" % old}


def edit_metric_remove(d):
    p = _metrics_path(d)
    rows = metrics(rp(d))
    idx = next(i for i, r in enumerate(rows) if i > 0 and r[0] == "A1_lookup" and r[3] == "0")
    del rows[idx]
    with open(p, "w", newline="", encoding="utf-8") as fh:
        csv.writer(fh).writerows(rows)
    return {"edit": "A1_lookup k=0 row removed"}


def edit_metric_dup(d):
    p = _metrics_path(d)
    rows = metrics(rp(d))
    idx = next(i for i, r in enumerate(rows) if i > 0 and r[0] == "A1_lookup" and r[3] == "0")
    rows.append(list(rows[idx]))
    with open(p, "w", newline="", encoding="utf-8") as fh:
        csv.writer(fh).writerows(rows)
    return {"edit": "A1_lookup k=0 row appended a second time"}


def edit_metric_torn(d):
    p = _metrics_path(d)
    with open(p, "a", encoding="utf-8") as fh:
        fh.write("A1_lookup,24,te")
    return {"edit": "torn short line appended to the metrics file"}


def edit_checkpoint(d):
    st = jload(state_path(d))
    k = st["next_k"] - 1
    p = os.path.join(rp(d), "c2_%s_k%d.pt" % (TAG, k))
    with open(p, "ab") as fh:
        fh.write(b"\x00")
    return {"edit": "c2 checkpoint k=%d: one byte appended" % k}


def edit_gates(d):
    p = os.path.join(rp(d), "gates_" + TAG + ".json")
    g = jload(p)
    old = g.get("gate4_bayes")
    g["gate4_bayes"] = 0.5
    jdump(p, g)
    return {"edit": "gates record gate4_bayes %s -> 0.5" % old}


def edit_controls(d):
    p = os.path.join(rp(d), "controls_" + TAG + ".json")
    c = jload(p)
    key = "control_checks"
    old = c.get(key)
    c[key] = (old or 0) + 1
    jdump(p, c)
    return {"edit": "controls record %s %s -> %s" % (key, old, c[key])}


def edit_config(d):
    p = os.path.join(rp(d), "config_" + TAG + ".json")
    c = jload(p)
    old = c.get("torch")
    c["torch"] = "2.4.0"
    jdump(p, c)
    return {"edit": "config torch %s -> 2.4.0" % old}


def group_E():
    kill = ("file", 12)
    ladder_attack("E1_state_result_field", "halt (exit 2): state bytes changed",
                  "paused at state file 12; c2_compute_steps edited", kill=kill, mutate=edit_state_semantic)
    ladder_attack("E2_state_trailing_newline", "halt (exit 2): state bytes changed",
                  "paused; one trailing newline added", kill=kill, mutate=edit_state_bytes)
    ladder_attack("E3_metric_value", "halt (exit 2): completed rows differ",
                  "paused; accuracy of a completed row edited", kill=kill, mutate=edit_metric_value)
    ladder_attack("E4_metric_removed", "halt (exit 2)", "paused; a completed row removed", kill=kill,
                  mutate=edit_metric_remove)
    ladder_attack("E5_metric_duplicated", "halt (exit 2)", "paused; a completed row appended twice", kill=kill,
                  mutate=edit_metric_dup)
    ladder_attack("E6_metric_torn_line", "exit 0: a short line is not a row (dropped and archived)",
                  "paused; a torn short line appended to the metrics file", kill=kill, mutate=edit_metric_torn)
    ladder_attack("E7_checkpoint_byte", "halt (exit 2): checkpoint SHA-256 differs",
                  "paused; one byte appended to the last C2 checkpoint", kill=kill, mutate=edit_checkpoint)
    ladder_attack("E8_gates_edit", "halt (exit 2) if the ladder checks the sealed gates; record the result either way",
                  "paused; gates record edited, then --phase ladder", kill=kill, mutate=edit_gates,
                  resume_args=("--phase", "ladder"))
    def edit_c1_seed(d):
        p = os.path.join(rp(d), "c1_seed_" + TAG + ".pt")
        with open(p, "ab") as fh:
            fh.write(b"\x00")
        return {"edit": "C1 seed checkpoint: one byte appended (C1 is loaded on every start)"}
    ladder_attack("E7b_c1_seed_byte", "halt (exit 2): the C1 seed is loaded on every start and its SHA-256 differs",
                  "paused at file 12; C1 seed checkpoint edited", kill=kill, mutate=edit_c1_seed)
    ladder_attack("E8b_gates_edit_phase_all", "record: --phase all re-runs prepare (archives) or accepts the edit",
                  "paused at file 12; gates record edited, then --phase all (not --phase ladder)", kill=kill,
                  mutate=edit_gates, resume_args=("--phase", "all", "--shuffle-k", K4))
    ladder_attack("E9_controls_edit", "halt (exit 2): controls record differs from its seal",
                  "paused; controls record edited", kill=kill, mutate=edit_controls)
    ladder_attack("E10_config_edit", "halt (exit 2): config differs", "paused; config torch field edited",
                  kill=kill, mutate=edit_config)


# ------------------------------------------------------------------ R: rollbacks of the state file
def group_R():
    # R1: a genuine earlier copy (save 11) put back after save 12; the ledger has rows 11 and 12
    def restore(n):
        def f(d):
            src = d + "/states/state_%03d.json" % n
            shutil.copy2(src, state_path(d))
            return {"edit": "state file replaced with genuine save %d (from states/)" % n}
        return f
    ladder_attack("R1_rollback_one_save", "record: accepted or halted; if accepted, cliffs and metrics must equal REF",
                  "state file rolled back by one genuine save (11 for 12), then --phase ladder",
                  state_die="file:12", dump=True, sleep=False, mutate=restore(11))
    ladder_attack("R2_rollback_two_saves", "halt (exit 2): save 10 is not one of the last two ledger saves",
                  "state file rolled back by two genuine saves (10 for 12)",
                  state_die="file:12", dump=True, sleep=False, mutate=restore(10))

    # R3: a finished ladder is archived by --fresh; its old state copied back over the new one
    if ONLY and not any("R3_old_state_after_fresh".startswith(o) for o in ONLY):
        return
    d = mk("R3_old_state_after_fresh", REFRES)
    before = inv(d)
    old_state = open(state_path(d), "rb").read()
    first = run(d, ["--phase", "all", "--fresh", "--shuffle-k", K4])
    keep_old = os.path.join(d, "old_state_copy.json")
    arch = [os.path.join(rp(d), a) for a in os.listdir(rp(d)) if a.startswith("archive_")]
    stale_path = None
    for a in arch:
        cand = [f for f in os.listdir(a) if f.startswith("ladder_state_")]
        if cand:
            stale_path = os.path.join(a, cand[0])
    with open(keep_old, "wb") as fh:
        fh.write(old_state)
    extra = {"fresh_rc": first["rc"], "fresh_messages": [l[:160] for l in first["text"].splitlines()
                                                          if "HALTED" in l or "archive" in l][-3:]}
    if stale_path:
        shutil.copy2(stale_path, state_path(d))
        extra["restored_from"] = os.path.basename(os.path.dirname(stale_path))
    res = run(d, ["--phase", "all", "--shuffle-k", K4])
    summarize("R3_old_state_after_fresh", d, before, res,
              "halt (exit 2): the old finished ladder's state is not the last saved state of this ladder",
              "a finished ladder re-run with --fresh; its archived old state copied back, then --phase all", extra)


# ------------------------------------------------------------------ L: torn and deleted ledger lines around saves
def tear_last_line(d, keep_frac=0.5):
    p = ledger_path(d)
    lines = open(p, "rb").read().split(b"\n")
    while lines and not lines[-1].strip():
        lines.pop()
    last = lines[-1]
    lines[-1] = last[: max(1, int(len(last) * keep_frac))]
    with open(p, "wb") as fh:
        fh.write(b"\n".join(lines))
    return {"edit": "last ledger line torn to half (it was a state row, %d bytes)" % len(last)}


def group_L():
    ladder_attack("L1_torn_row_file_old", "exit 0: crash during the ledger write of save 12; file still at save 11",
                  "in-process exit after the ledger row of save 12, before its file; that row then torn to half",
                  state_die="row:12", sleep=False, mutate=tear_last_line)
    ladder_attack("L2_torn_row_file_new", "halt (exit 2): the file is at save 12 but its row is torn (not a crash order)",
                  "in-process exit after save 12's file; its row then torn to half",
                  state_die="file:12", sleep=False, mutate=tear_last_line)

    def drop_state_rows(d):
        p = ledger_path(d)
        rows = [l for l in open(p, "rb").read().split(b"\n") if l.strip()]
        keep = [l for l in rows if b'"event": "state"' not in l and b'"event":"state"' not in l]
        with open(p, "wb") as fh:
            fh.write(b"\n".join(keep) + b"\n")
        return {"edit": "all state rows removed from the ledger (%d removed)" % (len(rows) - len(keep))}
    ladder_attack("L3_all_state_rows_deleted", "halt (exit 2): no ledger row matches the state file",
                  "paused at save 12; every state row deleted from the ledger", kill=("file", 12),
                  mutate=drop_state_rows)

    def garbage_between(d):
        p = ledger_path(d)
        rows = [l for l in open(p, "rb").read().split(b"\n") if l.strip()]
        idx = max(i for i, l in enumerate(rows) if b'"event": "state"' in l) - 1
        rows.insert(idx, b'{"utc": "2026-11-28T14:00:00Z", "event": "sta')
        with open(p, "wb") as fh:
            fh.write(b"\n".join(rows) + b"\n")
        return {"edit": "a torn line inserted before the last state row"}
    ladder_attack("L4_torn_line_between_saves", "exit 0: a torn line is skipped; the real rows still match",
                  "paused at save 12; a torn line inserted before the last state row", kill=("file", 12),
                  mutate=garbage_between)


# ------------------------------------------------------------------ O: other records
def group_O():
    def delete_state(d):
        os.remove(state_path(d))
        return {"edit": "ladder state file deleted (ledger rows and metrics kept)"}
    ladder_attack("O1_state_file_deleted", "halt (exit 2): leftover ladder files, no state",
                  "paused at save 12; ladder state file deleted", kill=("file", 12), mutate=delete_state)


def main():
    if "K" in GROUPS:
        group_K()
    if "E" in GROUPS:
        group_E()
    if "R" in GROUPS:
        group_R()
    if "L" in GROUPS:
        group_L()
    if "O" in GROUPS:
        group_O()
    print("CL4 DONE", flush=True)


if __name__ == "__main__":
    main()
