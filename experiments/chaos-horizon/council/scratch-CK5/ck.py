"""CK5 scratch orchestrator (council pass 11, adversarial live break on a COPY).
Works only inside scratch-CK5\\t\\<name>\\ copies. Never touches harness\\ or results\\ of the real experiment, never D:.
Every learner number comes from the fakes in drive.py (5-step MLPs, one candidate). Each run is a foreground child
process started with -I -B; a 'kill' is Popen.kill() (TerminateProcess, the same effect as Stop-Process -Force), and
every child is waited for before the function returns.
Run: C:/MarbleGp/tools/python312/python.exe -I -B ck.py <group ...>   groups: R M S C L P X
"""
import csv
import glob
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time

S = "C:/Fidelity/experiments/chaos-horizon/council/scratch-CK5"
PY = "C:/MarbleGp/tools/python312/python.exe"
T = S + "/t"
TAG = "b24_s20261128"
K4 = "8,12,16,20"
BASE_CTL = T + "/base_ctl_results_snapshot"    # controls PASS on the copy, no ladder yet (built by fake learners)
REF = T + "/base/results"                        # finished reference ladder (fake learners), read only
LEDGER = "results_ledger.jsonl"
RUNREC = "run_" + TAG + ".json"
OUT_PATH = S + "/ck5_summary.jsonl"
GROUPS = sys.argv[1:] or ["R", "M", "S", "C", "L", "P", "X"]
LIVE = []
CSV_SKIP = {12, 13}                              # wall_s (col 12) and peak_mb (col 13) differ between runs; all else must match


def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        h.update(fh.read())
    return h.hexdigest()


def mk(name, src):
    d = os.path.join(T, name)
    shutil.rmtree(d, ignore_errors=True)
    os.makedirs(d)
    shutil.copytree(S + "/harness", d + "/harness")
    shutil.copy2(S + "/drive.py", d + "/drive.py")
    shutil.copytree(src, d + "/results")
    return d


def inv(d):
    res = d + "/results"
    out = {}
    for root, _dirs, files in os.walk(res):
        for f in files:
            full = os.path.join(root, f)
            out[os.path.relpath(full, res).replace("\\", "/")] = sha(full)
    return out


def run(d, args, opts=(), kill_after=None, timeout=900):
    cmd = [PY, "-I", "-B", "drive.py"] + list(opts) + ["--"] + list(args)
    log = os.path.join(d, "console_%d.log" % int(time.time() * 1000))
    with open(log, "w", encoding="utf-8") as fh:
        p = subprocess.Popen(cmd, cwd=d, stdout=fh, stderr=subprocess.STDOUT)
        killed = False
        try:
            p.wait(timeout=kill_after if kill_after else timeout)
        except subprocess.TimeoutExpired:
            if kill_after:
                p.kill()
                killed = True
            p.wait()
    with open(log, encoding="utf-8", errors="replace") as fh:
        text = fh.read()
    return {"rc": p.returncode, "killed": killed, "text": text, "pid": p.pid}


def rec(d):
    try:
        with open(os.path.join(d, "results", RUNREC), encoding="utf-8") as fh:
            r = json.load(fh)
        return {"status": r.get("status"), "reason": str(r.get("reason", ""))[:160]} if isinstance(r, dict) else {"shape": type(r).__name__}
    except Exception as e:  # noqa: BLE001
        return {"read_error": type(e).__name__}


def ledger(d):
    rows, bad = [], 0
    p = os.path.join(d, "results", LEDGER)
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


def metrics(d):
    p = os.path.join(d, "results", "metrics_" + TAG + ".csv")
    with open(p, newline="", encoding="utf-8") as fh:
        return list(csv.reader(fh))


def metrics_cmp(d):
    """Metrics rows with the timing columns removed, compared with the reference run."""
    import re

    def norm(rows):
        out = []
        for r in rows:
            r = [c for i, c in enumerate(r) if i not in CSV_SKIP]
            r[-1] = re.sub(r'"fit_s": [0-9.]+, ', "", r[-1])      # C1 seed fit time inside settings (timing only)
            out.append(r)
        return out
    mine, ref = norm(metrics(d)), norm(metrics(REF_DIR_FOR_CMP))
    return {"rows_mine": len(mine), "rows_ref": len(ref), "identical": mine == ref}


REF_DIR_FOR_CMP = REF.replace("/results", "")


def cliffs_of(d):
    p = os.path.join(d, "results", "cliffs_" + TAG + ".json")
    if not os.path.exists(p):
        return None
    with open(p, encoding="utf-8") as fh:
        return json.load(fh).get("cliffs")


def archives(d):
    res = os.path.join(d, "results")
    return {a[:40]: sorted(os.listdir(os.path.join(res, a))) for a in sorted(os.listdir(res))
            if a.startswith("archive_") and os.path.isdir(os.path.join(res, a))}


def summarize(name, d, before, res, expect, note, extra=None):
    after = inv(d)
    lost = sorted(set(os.path.basename(k) for k in before) - set(os.path.basename(k) for k in after))
    changed = sorted(k for k in before if k in after and before[k] != after[k])
    rows, bad = ledger(d)
    lines = [l for l in res["text"].splitlines() if any(w in l for w in (
        "HALTED", "next step", "nothing was changed", "Error", "KILLED", "DIE", "PAUSED", "paused", "crash",
        "ALL PASS", "cliffs:", "already finished", "another run", "note:", "EXIT_CODE", "Traceback"))]
    s = {"name": name, "expect": expect, "rc": res["rc"], "killed_by_harness": res["killed"],
         "run_record": rec(d), "ledger_events": [[r.get("event"), r.get("verdict"), bool(r.get("logged_afterwards"))]
                                                 for r in rows][-8:], "ledger_rows": len(rows),
         "ledger_unreadable": bad, "archives": archives(d), "lost_basenames": lost,
         "changed_in_place": changed, "messages": [l[:230] for l in lines[-5:]], "note": note}
    if extra:
        s.update(extra)
    LIVE.append(s)
    with open(OUT_PATH, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(s, ensure_ascii=False) + "\n")
    print(json.dumps(s, ensure_ascii=False)[:2400], flush=True)
    return s


def attack(name, src, args, *, opts=(), kill_after=None, mutate=None, expect="", note="", check=None):
    d = mk(name, src)
    before = inv(d)
    if mutate:
        mutate(d)
    res = run(d, args, opts, kill_after=kill_after)
    extra = check(d, res) if check else None
    return summarize(name, d, before, res, expect, note, extra)


def rj(d, name):
    with open(os.path.join(d, "results", name), encoding="utf-8") as fh:
        return json.load(fh)


def wj(d, name, obj):
    with open(os.path.join(d, "results", name), "w", encoding="utf-8") as fh:
        json.dump(obj, fh, indent=2)


def state_name():
    return "ladder_state_" + TAG + ".json"


def cfg_name():
    return "config_" + TAG + ".json"


def ctl_name():
    return "controls_" + TAG + ".json"


def cliffs_name():
    return "cliffs_" + TAG + ".json"


def ladder_from_ctl(name, kill_after=None, sleep=None, extra_opts=()):
    opts = list(extra_opts)
    if sleep:
        opts = ["--sleep", str(sleep)] + opts
    return opts


def ladder_ok_check(d, res):
    return {"cliffs": cliffs_of(d), "metrics": metrics_cmp(d) if os.path.exists(os.path.join(d, "results", "metrics_" + TAG + ".csv")) else None}


# ------------------------------------------------------------------ R: crashes at every boundary of a resume
def group_R():
    # kill the ladder (fake, 0.4 s per fit) at different moments, then rerun the same command; the resumed run
    # must finish with 0 and produce the same cliffs and metric rows as the uninterrupted reference
    for i, kill in enumerate((2.0, 6.0, 12.0, 20.0)):
        name = "R%d_kill_at_%ss" % (i, kill)
        d = mk(name, BASE_CTL)
        before = inv(d)
        r1 = run(d, ["--phase", "ladder"], ["--sleep", "0.4"], kill_after=kill)
        mid = {"first_rc": r1["rc"], "first_killed": r1["killed"], "first_run_record": rec(d)}
        r2 = run(d, ["--phase", "ladder"])
        extra = dict(mid)
        extra.update({"resume_cliffs": cliffs_of(d), "resume_metrics": metrics_cmp(d)})
        extra["ref_cliffs_equal"] = cliffs_of(d) == cliffs_of(REF_DIR_FOR_CMP)
        extra["resume_text_has_halt"] = "HALTED" in r2["text"]
        summarize(name, d, before, r2, "exit 0 after the kill; cliffs and metric rows equal the reference",
                  "kill (TerminateProcess) at %.0f s, rerun the same command" % kill, extra)


def group_R2():
    # hard exit (os._exit, no finally) at the cliffs write, then resume
    d = mk("R5_die_before_cliffs", BASE_CTL)
    before = inv(d)
    r1 = run(d, ["--phase", "ladder"], ["--die", "cliffs"])
    r2 = run(d, ["--phase", "ladder"])
    summarize("R5_die_before_cliffs", d, before, r2,
              "first rc 9 (os._exit); resume exit 0 and DONE row written normally",
              "os._exit at the cliffs replace, then rerun",
              {"first_rc": r1["rc"], "cliffs": cliffs_of(d), "metrics": metrics_cmp(d),
               "ref_cliffs_equal": cliffs_of(d) == cliffs_of(REF_DIR_FOR_CMP)})
    # os._exit during the resume's own archive moves (a partial rung on disk, then a resume that archives)
    d = mk("R6_die_in_resume_archive", BASE_CTL)
    before = inv(d)
    r1 = run(d, ["--phase", "ladder"], ["--sleep", "0.4"], kill_after=30.0)    # partial rung on disk (mid-ladder; 9 s was torch import)
    r2 = run(d, ["--phase", "ladder"], ["--die", "archive:0"])                  # dies at the first archive move
    r3 = run(d, ["--phase", "ladder"])
    summarize("R6_die_in_resume_archive", d, before, r3,
              "resume after the die exits 0; no metric row lost or duplicated",
              "kill mid-rung, then os._exit at the resume's first archive move, then rerun",
              {"kill_rc": r1["rc"], "die_rc": r2["rc"], "cliffs": cliffs_of(d),
               "ref_cliffs_equal": cliffs_of(d) == cliffs_of(REF_DIR_FOR_CMP), "metrics": metrics_cmp(d)})


# ------------------------------------------------------------------ M: the new metrics checks on legitimate resumes
def group_M():
    d = mk("M1_pause_every_rung", BASE_CTL)
    before = inv(d)
    calls, last = 0, None
    while calls < 60:
        last = run(d, ["--phase", "ladder", "--max-minutes", "0.3"])
        calls += 1
        if last["rc"] != 4:
            break
    summarize("M1_pause_every_rung", d, before, last, "every call pauses after one rung (rc 4) until the end (rc 0), no false halt",
              "legitimate resume after every rung", {"calls": calls, "cliffs": cliffs_of(d),
                                                     "ref_cliffs_equal": cliffs_of(d) == cliffs_of(REF_DIR_FOR_CMP),
                                                     "metrics": metrics_cmp(d)})

    # torn last metrics line (partial row, no newline) after a pause: the resume must drop it, not halt
    d = mk("M2_torn_metrics_line", BASE_CTL)
    before = inv(d)
    r1 = run(d, ["--phase", "ladder", "--max-minutes", "1e-9"])
    r1 = run(d, ["--phase", "ladder", "--max-minutes", "1e-9"])
    with open(os.path.join(d, "results", "metrics_" + TAG + ".csv"), "a", encoding="utf-8") as fh:
        fh.write("Bayes,24,test,2,65536,0.5")                           # torn: no newline, 6 of 18 fields
    r2 = run(d, ["--phase", "ladder"])
    summarize("M2_torn_metrics_line", d, before, r2, "exit 0: the torn line is dropped and its rung redone",
              "pause twice, append a torn row, resume", {"pause_rc": r1["rc"], "cliffs": cliffs_of(d),
                                                         "ref_cliffs_equal": cliffs_of(d) == cliffs_of(REF_DIR_FOR_CMP),
                                                         "metrics": metrics_cmp(d)})

    # hand-duplicated metric row
    d = mk("M3_duplicated_metric_row", BASE_CTL)
    before = inv(d)
    run(d, ["--phase", "ladder", "--max-minutes", "1e-9"])
    run(d, ["--phase", "ladder", "--max-minutes", "1e-9"])
    p = os.path.join(d, "results", "metrics_" + TAG + ".csv")
    rows = metrics(d)
    with open(p, "a", newline="", encoding="utf-8") as fh:
        csv.writer(fh).writerow(rows[1])
    r = run(d, ["--phase", "ladder"])
    summarize("M3_duplicated_metric_row", d, before, r, "exit 2 halt (metrics do not match state)",
              "hand-added duplicate of a row", None)

    # the Bayes row of a completed rung deleted by hand
    d = mk("M4_bayes_row_deleted", BASE_CTL)
    before = inv(d)
    run(d, ["--phase", "ladder", "--max-minutes", "1e-9"])
    run(d, ["--phase", "ladder", "--max-minutes", "1e-9"])
    p = os.path.join(d, "results", "metrics_" + TAG + ".csv")
    rows = metrics(d)
    keep = [r for r in rows if not (r[0] == "Bayes" and r[3] == "0")]
    with open(p, "w", newline="", encoding="utf-8") as fh:
        csv.writer(fh).writerows(keep)
    r = run(d, ["--phase", "ladder"])
    summarize("M4_bayes_row_deleted", d, before, r, "exit 2 halt (a completed rung lacks its Bayes row)",
              "hand-deleted Bayes row of rung 0", None)


# ------------------------------------------------------------------ S: single-file edits of the ladder state
def group_S():
    # the frozen check covers alpha, N, k set, controls, code and data; cliff, consecutive, anti are not covered
    d = mk("S1_state_cliff_edit_mid_ladder", BASE_CTL)
    before = inv(d)
    run(d, ["--phase", "ladder", "--max-minutes", "1e-9"])
    run(d, ["--phase", "ladder", "--max-minutes", "1e-9"])
    run(d, ["--phase", "ladder", "--max-minutes", "1e-9"])
    ref_c = cliffs_of(REF_DIR_FOR_CMP)

    def edit(dd):
        st = rj(dd, state_name())
        st["cliff"]["C2_curriculum"] = 2          # a hand edit: C2 'lost its edge' at rung 2 (reference: 5)
        wj(dd, state_name(), st)
    d2 = d
    edit(d2)
    r = run(d2, ["--phase", "ladder"])
    summarize("S1_state_cliff_edit_mid_ladder", d2, before, r,
              "expected HALT if the state's cliffs are protected; measured: see rc and cliffs",
              "hand edit of one cliff in ladder_state.json while paused, no other file touched",
              {"reference_cliffs": ref_c, "cliffs_after_edit": cliffs_of(d2), "C2_rungs_in_metrics":
               sum(1 for x in metrics(d2)[1:] if x[0] == "C2_curriculum")})


def group_S2():
    d = mk("S2_state_consecutive_edit", BASE_CTL)
    before = inv(d)
    run(d, ["--phase", "ladder", "--max-minutes", "1e-9"])
    run(d, ["--phase", "ladder", "--max-minutes", "1e-9"])
    st = rj(d, state_name())
    st["bayes_cliff"] = 0                         # the Bayes cliff set by hand, while the ladder is running
    wj(d, state_name(), st)
    r = run(d, ["--phase", "ladder"])
    summarize("S2_state_bayes_cliff_edit", d, before, r,
              "expected HALT if the state's cliffs are protected; measured: see rc and cliffs",
              "hand edit of bayes_cliff in ladder_state.json while paused",
              {"cliffs_after_edit": cliffs_of(d), "bayes_cliff_in_cliffs_file":
               (json.load(open(os.path.join(d, "results", cliffs_name()))) .get("bayes_cliff") if os.path.exists(os.path.join(d, "results", cliffs_name())) else None)})


# ------------------------------------------------------------------ C: config and library versions
def group_C():
    d = mk("C1_config_torch_edit_mid_ladder", BASE_CTL)
    before = inv(d)
    run(d, ["--phase", "ladder", "--max-minutes", "1e-9"])
    wj(d, cfg_name(), {**rj(d, cfg_name()), "torch": "2.4.0+simulated"})
    r = run(d, ["--phase", "ladder"])
    summarize("C1_config_torch_edit_mid_ladder", d, before, r, "exit 2 halt naming the torch field",
              "config edited to a different torch version while paused (simulated library change)", None)

    # controls run on torch as installed; the ladder then starts under a simulated different torch version
    d = mk("C2_torch_version_change_before_ladder", BASE_CTL)
    before = inv(d)
    r = run(d, ["--phase", "ladder"], ["--torch-version", "2.4.0+simulated"])
    summarize("C2_torch_version_change_before_ladder", d, before, r,
              "a version change between controls and the first ladder start should halt; a clean run shows a gap",
              "controls passed on the installed torch; the ladder's first start reports a different torch version",
              {"cliffs": cliffs_of(d), "config_torch_written": (rj(d, cfg_name()).get("torch") if os.path.exists(os.path.join(d, "results", cfg_name())) else None)})

    d = mk("C3_controls_checks_edit", BASE_CTL)
    before = inv(d)
    wj(d, ctl_name(), {**rj(d, ctl_name()), "control_checks": 11})
    r = run(d, ["--phase", "ladder"])
    summarize("C3_controls_checks_edit", d, before, r, "exit 2 (controls record does not match its ledger seal)",
              "controls record edited (N field), ledger not", None)


# ------------------------------------------------------------------ L: ledger edits
def group_L():
    d = mk("L1_torn_pass_row", BASE_CTL)
    before = inv(d)
    p = os.path.join(d, "results", LEDGER)
    with open(p, encoding="utf-8") as fh:
        text = fh.read()
    with open(p, "w", encoding="utf-8") as fh:
        fh.write(text.rstrip("\n")[:-20])
    r = run(d, ["--phase", "ladder"])
    summarize("L1_torn_pass_row", d, before, r, "exit 2 naming the unreadable line (seal missing)",
              "the controls PASS row torn by a crash", None)

    d = mk("L2_torn_row_then_pause_resume", BASE_CTL)
    before = inv(d)
    run(d, ["--phase", "ladder", "--max-minutes", "1e-9"])
    p = os.path.join(d, "results", LEDGER)
    with open(p, "ab") as fh:
        fh.write(b'{"utc": "2026-11-28T12:00:00Z", "event": "ladder", "verd')   # torn append, no newline
    r = run(d, ["--phase", "ladder"])
    summarize("L2_torn_row_then_pause_resume", d, before, r, "exit 0; later rows start on a new line",
              "torn ledger line before a resume", {"cliffs": cliffs_of(d), "ledger_unreadable_after": ledger(d)[1]})


# ------------------------------------------------------------------ P: two processes at once
def group_P():
    d = mk("P1_two_ladders_at_once", BASE_CTL)
    before = inv(d)
    cmd = [PY, "-I", "-B", "drive.py", "--sleep", "0.2", "--", "--phase", "ladder"]
    logs = [open(os.path.join(d, "two_%d.log" % i), "w", encoding="utf-8") for i in (1, 2)]
    ps = [subprocess.Popen(cmd, cwd=d, stdout=logs[i], stderr=subprocess.STDOUT) for i in (0, 1)]
    rcs = [p.wait() for p in ps]
    for lg in logs:
        lg.close()
    text = "".join(open(os.path.join(d, "two_%d.log" % i), encoding="utf-8", errors="replace").read() for i in (1, 2))
    res = {"rc": sorted(rcs), "text": text, "killed": False}
    summarize("P1_two_ladders_at_once", d, before, res, "one run exit 0, the other exit 3 (lock); no double rows",
              "two ladder processes started together", {"rcs": rcs, "cliffs": cliffs_of(d),
                                                       "metrics": metrics_cmp(d), "ref_cliffs_equal":
                                                       cliffs_of(d) == cliffs_of(REF_DIR_FOR_CMP)})


# ------------------------------------------------------------------ X: records of another seed
def group_X():
    d = mk("X1_other_seed_records_copied", BASE_CTL)
    before = inv(d)
    res = os.path.join(d, "results")
    for pre in ("data_", "gates_", "controls_"):
        src = os.path.join(res, pre + TAG + (".npz" if pre == "data_" else ".json"))
        dst = os.path.join(res, pre + "b24_s7" + (".npz" if pre == "data_" else ".json"))
        shutil.copy2(src, dst)
    r = run(d, ["--phase", "ladder", "--seed", "7"])
    summarize("X1_other_seed_records_copied", d, before, r, "exit 2 (no sealed controls for seed 7 in the ledger)",
              "seed 20261128 records copied under seed 7 names; the ledger not copied", None)


def group_R3():
    # later kill points, all past the torch import (about 18 s here), so each lands inside the ladder
    for i, kill in enumerate((25.0, 35.0, 45.0)):
        name = "R7%d_kill_at_%ss" % (i, int(kill))
        d = mk(name, BASE_CTL)
        before = inv(d)
        r1 = run(d, ["--phase", "ladder"], ["--sleep", "0.4"], kill_after=kill)
        first = {"first_rc": r1["rc"], "first_run_record": rec(d)}
        r2 = run(d, ["--phase", "ladder"])
        extra = dict(first)
        extra.update({"resume_cliffs": cliffs_of(d), "ref_cliffs_equal": cliffs_of(d) == cliffs_of(REF_DIR_FOR_CMP),
                      "metrics": metrics_cmp(d)})
        summarize(name, d, before, r2, "exit 0 after the kill; cliffs and metric rows equal the reference",
                  "kill at %.0f s (inside the ladder), rerun the same command" % kill, extra)


GROUP_FNS = {"R3": (group_R3,), "R": (group_R,), "Q": (group_R2,), "M": (group_M,), "S": (group_S, group_S2), "C": (group_C,),
             "L": (group_L,), "P": (group_P,), "X": (group_X,)}

if __name__ == "__main__":
    for g in GROUPS:
        for fn in GROUP_FNS[g]:
            t0 = time.time()
            fn()
            print("== group %s done in %.0fs" % (g, time.time() - t0), flush=True)
    print("ALL DONE", len(LIVE), flush=True)
