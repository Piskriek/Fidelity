"""CJ4 scratch orchestrator (council pass 10, adversarial live break). Works only inside scratch-CJ4\\t\\ copies.
Never touches harness\\ or results\\ of the real experiment. Every learner number is from the fakes in drive2.py.
Run: C:/MarbleGp/tools/python312/python.exe -I -B attack.py [group ...]
"""
import glob
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time

S = "C:/Fidelity/experiments/chaos-horizon/council/scratch-CJ4"
PY = "C:/MarbleGp/tools/python312/python.exe"
T = S + "/t"
TAG = "b24_s20261128"
BASE = S + "/base_ctl"            # controls PASS on the copy, no ladder yet
REF = T + "/ladder_ref/results"   # finished reference ladder (never modified; only copied from)
RUNREC = "run_" + TAG + ".json"
LEDGER = "results_ledger.jsonl"
K4 = "8,12,16,20"
OUT_PATH = S + "/attack_summary.jsonl"
OUT = []
GROUPS = sys.argv[1:] or ["E", "F", "G", "A", "D", "C", "B", "H"]


def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        h.update(fh.read())
    return h.hexdigest()


def mk(name, src_results):
    d = os.path.join(T, name)
    shutil.rmtree(d, ignore_errors=True)
    os.makedirs(os.path.join(d, "harness"))
    for f in glob.glob(os.path.join(S, "harness", "*.py")):
        shutil.copy2(f, os.path.join(d, "harness"))
    shutil.copy2(os.path.join(S, "drive2.py"), os.path.join(d, "drive.py"))
    shutil.copytree(src_results, os.path.join(d, "results"))
    return d


def inv(d):
    res = os.path.join(d, "results")
    out = {}
    for root, _dirs, files in os.walk(res):
        for f in files:
            full = os.path.join(root, f)
            out[os.path.relpath(full, res).replace("\\", "/")] = sha(full)
    return out


def run_drv(d, args, opts=()):
    cmd = [PY, "-I", "-B", "drive.py"] + list(opts) + ["--"] + list(args)
    p = subprocess.run(cmd, cwd=d, capture_output=True, text=True, timeout=1500)
    return p.returncode, p.stdout + p.stderr


def rec(d):
    try:
        with open(os.path.join(d, "results", RUNREC), encoding="utf-8") as fh:
            r = json.load(fh)
        return {"status": r.get("status"), "reason": str(r.get("reason", ""))[:150]} if isinstance(r, dict) else {"shape": type(r).__name__}
    except Exception as e:  # noqa: BLE001
        return {"read_error": type(e).__name__}


def ledger(d):
    rows, bad = [], 0
    p = os.path.join(d, "results", LEDGER)
    if not os.path.exists(p):
        return rows, bad
    with open(p, encoding="utf-8", errors="replace") as fh:
        for line in fh:
            if not line.strip():
                continue
            try:
                r = json.loads(line)
            except ValueError:
                bad += 1
                continue
            if isinstance(r, dict):
                rows.append([r.get("event"), r.get("verdict"), bool(r.get("logged_afterwards"))])
            else:
                bad += 1
    return rows, bad


def archives(d):
    res = os.path.join(d, "results")
    out = {}
    for a in sorted(os.listdir(res)):
        if a.startswith("archive_") and os.path.isdir(os.path.join(res, a)):
            out[a[:34]] = sorted(os.listdir(os.path.join(res, a)))
    return out


def summarize(name, d, before, rc, out, expect, note, extra=None):
    after = inv(d)
    after_names = set(os.path.basename(k) for k in after)
    lost = sorted(set(os.path.basename(k) for k in before) - after_names)
    changed = sorted(k for k in before if k in after and before[k] != after[k])
    rows, bad = ledger(d)
    base_rows, _ = ledger(os.path.dirname(os.path.join(d, "x")) and d)  # placeholder, replaced below
    keys = [l for l in out.splitlines() if any(w in l for w in (
        "HALTED", "next step", "nothing was changed", "Error", "refus", "KILLED", "DIE", "PAUSED", "paused",
        "code changed", "crash", "ALL PASS", "cliffs:", "already finished", "another run", "control checks"))]
    s = {"name": name, "expect": expect, "rc": rc, "run_record": rec(d), "ledger_tail": rows[-6:], "ledger_rows": len(rows),
         "ledger_unreadable_lines": bad, "archives": archives(d), "lost_basenames": lost,
         "changed_in_place": changed, "new_files": sorted(k for k in after if k not in before),
         "messages": [k[:220] for k in keys[:4]], "note": note}
    if extra:
        s.update(extra)
    OUT.append(s)
    with open(OUT_PATH, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(s, ensure_ascii=False) + "\n")
    print(json.dumps(s, ensure_ascii=False), flush=True)
    return s


def sc(name, src, args, opts=(), mutate=None, expect="", note="", check=None):
    d = mk(name, src)
    before = inv(d)
    if mutate:
        mutate(d)
    rc, out = run_drv(d, args, opts)
    extra = check(d) if check else None
    return summarize(name, d, before, rc, out, expect, note, extra)


# ------------------------------------------------------------ file helpers (forward slashes only)
def rj(d, name):
    with open(os.path.join(d, "results", name), encoding="utf-8") as fh:
        return json.load(fh)


def wj(d, name, obj):
    with open(os.path.join(d, "results", name), "w", encoding="utf-8") as fh:
        json.dump(obj, fh, indent=2)


def ej(d, name, fn):
    o = rj(d, name)
    fn(o)
    wj(d, name, o)


def ledger_rewrite(d, keep):
    p = os.path.join(d, "results", LEDGER)
    with open(p, encoding="utf-8") as fh:
        lines = fh.readlines()
    out = []
    for line in lines:
        try:
            r = json.loads(line)
        except ValueError:
            out.append(line)
            continue
        if keep(r):
            out.append(line)
    with open(p, "w", encoding="utf-8") as fh:
        fh.writelines(out)


def drop_done(d):
    ledger_rewrite(d, lambda r: not (isinstance(r, dict) and r.get("event") == "ladder" and r.get("verdict") == "DONE"))


def tear_last(d, frac):
    p = os.path.join(d, "results", LEDGER)
    with open(p, "rb") as fh:
        data = fh.read()
    body = data.rstrip(b"\n")
    i = body.rfind(b"\n")
    last = body[i + 1:]
    with open(p, "wb") as fh:
        fh.write(body[:i + 1] + last[:int(len(last) * frac)])


def cliffs_name():
    return "cliffs_" + TAG + ".json"


def state_name():
    return "ladder_state_" + TAG + ".json"


def cfg_name():
    return "config_" + TAG + ".json"


def ctl_name():
    return "controls_" + TAG + ".json"


def metrics_rows(d):
    import csv
    with open(os.path.join(d, "results", "metrics_" + TAG + ".csv"), newline="", encoding="utf-8") as fh:
        return list(csv.reader(fh))


def ensure_paused_base():
    d = os.path.join(T, "paused_base")
    if os.path.exists(os.path.join(d, "results", state_name())):
        return d + "/results"
    d = mk("paused_base", BASE)
    rc, out = run_drv(d, ["--phase", "ladder", "--max-minutes", "0.0001"])
    print("paused_base rc", rc, flush=True)
    return d + "/results"


def ensure_ref_finished():
    assert os.path.exists(REF + "/" + cliffs_name())
    return REF


# ------------------------------------------------------------ groups
def group_E():
    # E: -I -B refusal, run.py run directly (no driver patches). Expect exit 2 and nothing written to results.
    for name, flags in (("E1_no_flags", []), ("E2_I_only", ["-I"]), ("E3_B_only", ["-B"])):
        d = mk("E_" + name, BASE)
        before = inv(d)
        cmd = [PY] + flags + [d + "/harness/run.py", "--phase", "prepare"]
        p = subprocess.run(cmd, cwd=d, capture_output=True, text=True, timeout=600)
        pyc = sorted(glob.glob(d + "/harness/__pycache__/*")) if os.path.isdir(d + "/harness/__pycache__") else []
        summarize("E_" + name, d, before, p.returncode, p.stdout + p.stderr,
                  "exit 2, nothing changed", "pycache files in harness: %d" % len(pyc),
                  {"harness_pycache_files": [os.path.basename(x) for x in pyc][:8]})


def group_F():
    # F: --shuffle-k and argument refusals, through the real parse path (drive2 with --phase variants)
    cases = [
        (["--phase", "prepare", "--shuffle-k", "8"], "refused: shuffle-k with prepare"),
        (["--phase", "ladder", "--shuffle-k", "8"], "refused: shuffle-k with ladder"),
        (["--phase", "ladder", "--fresh"], "refused: fresh with ladder"),
        (["--phase", "prepare", "--b", "25"], "refused: b 25"),
        (["--phase", "controls", "--shuffle-k", ""], "refused: empty"),
        (["--phase", "controls", "--shuffle-k", "0"], "refused: 0"),
        (["--phase", "controls", "--shuffle-k", "35"], "refused: 35 > b+10"),
        (["--phase", "controls", "--shuffle-k", "-1"], "refused: -1"),
        (["--phase", "controls", "--shuffle-k", "8,,12"], "refused: empty item"),
        (["--phase", "controls", "--shuffle-k", "a"], "refused: non-number"),
        (["--phase", "controls", "--shuffle-k", "1.5"], "refused: float"),
    ]
    for i, (args, note) in enumerate(cases):
        # the copy holds a PASS controls record, so a refusal that is not reached would show as a passing-record refusal
        sc("F%d" % i, BASE, args, expect="exit 2, nothing changed", note=note)
    # accepted-looking forms: duplicates collapse silently, space is tolerated (parse path, no run)
    d = mk("F_parse", BASE)
    code = ("import sys; sys.path.insert(0, r'%s'); import run\n"
            "for v in ['8,8', ' 8', '08,8', '8,12,12']:\n"
            "    try: print(repr(v), run.parse_shuffle_ks(v, 24))\n"
            "    except SystemExit as e: print(repr(v), 'exit', e.code)\n") % (d + "/harness")
    p = subprocess.run([PY, "-I", "-B", "-c", code], cwd=d, capture_output=True, text=True, timeout=600)
    summarize("F_parse_forms", d, inv(d), p.returncode, p.stdout + p.stderr, "informational", "parse forms",
              {"parse_output": p.stdout.strip().splitlines()[:6]})


def group_G():
    def edit_stats(d):
        p = d + "/harness/chaos_stats.py"
        with open(p, "a", encoding="utf-8") as fh:
            fh.write("\n# CJ4 comment-only edit\n")
    sc("G1_code_changed_all", BASE, ["--phase", "all"], mutate=edit_stats,
       expect="exit 2 pre-lock or at start, nothing changed", note="comment-only edit of a harness file")

    def edit_k(d):
        ej(d, ctl_name(), lambda o: o.__setitem__("shuffle_ks", [8, 12, 16, 21]))
    sc("G2_controls_kset_edit_all", BASE, ["--phase", "all"], mutate=edit_k,
       expect="exit 2 pre-lock: record does not match ledger seal", note="controls edited, ledger not")
    sc("G3_controls_again_other_kset", BASE, ["--phase", "controls", "--shuffle-k", "8,12,16,20"],
       expect="exit 2 refuse: passing record exists", note="same k, passing record")
    sc("G4_all_other_kset", BASE, ["--phase", "all", "--shuffle-k", "8,12,16,21"],
       expect="exit 2 halt under lock: different k set", note="k set change after pass, no --fresh")


def group_A():
    def cl(fn):
        def m(d):
            ej(d, cliffs_name(), fn)
        return m

    def cliffs_b_edit(o):
        o["cliffs"]["B_mlp"] = 5

    sc("A1_cliffs_value_edit", REF, ["--phase", "ladder"], mutate=cl(cliffs_b_edit),
       expect="exit 2 halt: cliffs differ from DONE row", note="JSON valid, one value changed")

    def trunc(d):
        p = d + "/results/" + cliffs_name()
        data = open(p, "rb").read()
        open(p, "wb").write(data[:len(data) // 2])
    sc("A2_cliffs_truncated", REF, ["--phase", "ladder"], mutate=trunc, expect="exit 2 unreadable")

    def delete(d):
        os.remove(d + "/results/" + cliffs_name())
    sc("A3_cliffs_deleted", REF, ["--phase", "ladder"], mutate=delete, expect="exit 2 halt: DONE but cliffs missing")

    def other_seed(o):
        o["seed"] = 7
    sc("A4_cliffs_other_seed", REF, ["--phase", "ladder"], mutate=cl(other_seed), expect="exit 2 (sha)")

    def forge_both(d):
        drop_done(d)
        ej(d, cliffs_name(), lambda o: o["cliffs"].__setitem__("B_mlp", 5))
        ej(d, state_name(), lambda o: o["cliff"].__setitem__("B_mlp", 5))
    sc("A5_forge_cliffs_and_state_no_DONE", REF, ["--phase", "ladder"], mutate=forge_both,
       expect="if accepted: exit 0, DONE row logged_afterwards with forged B cliff",
       note="finish_late has no DONE row: compares cliffs with state only")

    def edit_only(d):
        drop_done(d)
        ej(d, cliffs_name(), lambda o: o["cliffs"].__setitem__("B_mlp", 5))
    sc("A6_cliffs_edit_no_DONE_state_untouched", REF, ["--phase", "ladder"], mutate=edit_only,
       expect="exit 2 halt: mismatch with state")

    def only_drop(d):
        drop_done(d)
    sc("A7_no_DONE_clean", REF, ["--phase", "ladder"], mutate=only_drop,
       expect="exit 0, logged_afterwards DONE row (kill-before-row case)")

    def state_only(d):
        ej(d, state_name(), lambda o: o["cliff"].__setitem__("B_mlp", 5))
    sc("A8_state_edit_with_DONE", REF, ["--phase", "ladder"], mutate=state_only,
       expect="exit 0 'already finished': state not checked when cliffs exists")

    def alpha(d):
        ej(d, state_name(), lambda o: o.__setitem__("alpha", 0.5))
    sc("A9_state_alpha_edit_finished", REF, ["--phase", "ladder"], mutate=alpha,
       expect="exit 0 (frozen check skipped on finished ladder)")

    def cliffs_list(d):
        with open(d + "/results/" + cliffs_name(), "w", encoding="utf-8") as fh:
            fh.write("[]")
    sc("A10_cliffs_list_shape", REF, ["--phase", "ladder"], mutate=cliffs_list, expect="exit 2 unreadable/not object")

    def state_list_nodone(d):
        drop_done(d)
        with open(d + "/results/" + state_name(), "w", encoding="utf-8") as fh:
            fh.write("[]")
    sc("A11_state_list_no_DONE", REF, ["--phase", "ladder"], mutate=state_list_nodone, expect="exit 2 halt")

    def rebuild(d):
        drop_done(d)
        os.remove(d + "/results/" + cliffs_name())
    sc("A12_no_DONE_no_cliffs_rebuild", REF, ["--phase", "ladder"], mutate=rebuild,
       expect="exit 0: finished ladder re-finished from state, DONE appended normally")

    for frac in (0.1, 0.5, 0.9):
        def torn(d, f=frac):
            tear_last(d, f)
        sc("A13_DONE_row_torn_%d" % int(frac * 100), REF, ["--phase", "ladder"], mutate=torn,
           expect="exit 0 logged_afterwards; torn fragment stays on its own line")


def group_D():
    def gates_list(d):
        with open(d + "/results/gates_" + TAG + ".json", "w", encoding="utf-8") as fh:
            fh.write("[1,2]")
    sc("D1_gates_list", BASE, ["--phase", "controls", "--shuffle-k", K4], mutate=gates_list,
       expect="exit 2 halt under lock (read_json)")

    def gates_noall(d):
        ej(d, "gates_" + TAG + ".json", lambda o: o.pop("all_pass"))
    sc("D2_gates_missing_all_pass", BASE, ["--phase", "controls", "--shuffle-k", K4], mutate=gates_noall,
       expect="exit 1 crash (KeyError), not a clean halt")

    def ctl_list(d):
        with open(d + "/results/" + ctl_name(), "w", encoding="utf-8") as fh:
            fh.write('"x"')
    sc("D3_controls_string_all", BASE, ["--phase", "all"], mutate=ctl_list, expect="exit 2 before lock")

    def ctl_noall(d):
        ej(d, ctl_name(), lambda o: o.pop("all_pass"))
    sc("D4_controls_missing_all_pass_ladder", BASE, ["--phase", "ladder"], mutate=ctl_noall,
       expect="exit 1 crash (KeyError)")

    def ctl_noks(d):
        ej(d, ctl_name(), lambda o: o.pop("shuffle_ks"))
    sc("D5_controls_missing_shuffle_ks_ladder", BASE, ["--phase", "ladder"], mutate=ctl_noks,
       expect="exit 1 crash (KeyError) or a halt")

    def run_list(d):
        with open(d + "/results/" + RUNREC, "w", encoding="utf-8") as fh:
            fh.write("[]")
    sc("D6_run_record_list_shape_ladder", REF, ["--phase", "ladder"], mutate=run_list,
       expect="exit 0; wrong-shape run record moved to archive, not deleted")

    def run_torn(d):
        with open(d + "/results/" + RUNREC, "w", encoding="utf-8") as fh:
            fh.write('{"status": "ok", "pha')
    sc("D7_run_record_torn_ladder", REF, ["--phase", "ladder"], mutate=run_torn,
       expect="exit 0; torn run record moved to archive")

    def ledger_junk(d):
        with open(d + "/results/" + LEDGER, "a", encoding="utf-8") as fh:
            fh.write("[]\n42\n{\"utc\": \"tor\n")
    sc("D8_ledger_nondict_and_torn_lines", REF, ["--phase", "ladder"], mutate=ledger_junk,
       expect="exit 0; junk lines skipped silently; ladder finished, nothing reported")

    def cliffs_no_b(d):
        ej(d, cliffs_name(), lambda o: o.pop("cliffs"))
    sc("D9_cliffs_missing_cliffs_key", REF, ["--phase", "ladder"], mutate=cliffs_no_b,
       expect="exit 2 (sha mismatch with DONE)")

    def state_noframe(d):
        ej(d, state_name(), lambda o: o.pop("cliff"))
    sc("D10_state_missing_cliff_key_finished", REF, ["--phase", "ladder"], mutate=state_noframe,
       expect="exit 0 (finished path does not read state)")


def group_C():
    for frac in (0.2, 0.6, 0.95):
        def m(d, f=frac):
            tear_last(d, f)
        sc("C1_PASS_torn_%d_ladder" % int(frac * 100), BASE, ["--phase", "ladder"], mutate=m,
           expect="exit 2 halt: PASS row may be torn")
    for frac in (0.6,):
        def m2(d, f=frac):
            tear_last(d, f)
        sc("C2_PASS_torn_all_noshuffle", BASE, ["--phase", "all"], mutate=m2,
           expect="exit 2 before lock, nothing changed")
    def m3(d):
        tear_last(d, 0.5)
    sc("C3_PASS_torn_all_with_kset", BASE, ["--phase", "all", "--shuffle-k", K4], mutate=m3,
       expect="controls re-run, new PASS appended after torn fragment; ladder runs (about 2 min)",
       check=None)


def group_B():
    src = ensure_paused_base()
    shutil.rmtree(T + "/paused_src_copy_dummy", ignore_errors=True)

    def cfg(fn):
        def m(d):
            ej(d, cfg_name(), fn)
        return m

    def st(fn):
        def m(d):
            ej(d, state_name(), fn)
        return m

    def cmp_ref(d):
        a = rj(d, cliffs_name())["cliffs"] if os.path.exists(d + "/results/" + cliffs_name()) else None
        r = rj(REF.replace("/results", "") + "/results", cliffs_name())["cliffs"] if False else None
        return {"cliffs": a}

    sc("B0_resume_clean", src, ["--phase", "ladder"],
       expect="exit 0; cliffs equal the reference ladder's cliffs",
       check=lambda d: {"cliffs": rj(d, cliffs_name())["cliffs"],
                        "ref_cliffs": rj(os.path.dirname(REF) + "/../ladder_ref/results", cliffs_name())["cliffs"]
                        if False else json.load(open(REF + "/" + cliffs_name(), encoding="utf-8"))["cliffs"],
                        "metrics_rows": len(metrics_rows(d))})
    sc("B1_config_widths_edit", src, ["--phase", "ladder"], mutate=cfg(lambda o: o.__setitem__("widths", [1])),
       expect="exit 0 if config fields are not checked (widths is not in the frozen comparison)")
    sc("B2_config_n_tests_edit", src, ["--phase", "ladder"], mutate=cfg(lambda o: o.__setitem__("n_tests", 9)),
       expect="exit 2 halt (top-level compare)")
    sc("B3_config_data_sha_edit", src, ["--phase", "ladder"],
       mutate=cfg(lambda o: o.__setitem__("data_sha256", "0" * 64)), expect="exit 2 halt")
    sc("B4_state_alpha_edit", src, ["--phase", "ladder"], mutate=st(lambda o: o.__setitem__("alpha", 0.5)),
       expect="exit 2 halt")
    sc("B5_state_kset_edit", src, ["--phase", "ladder"],
       mutate=st(lambda o: o.__setitem__("shuffle_ks", [8, 12, 16, 21])), expect="exit 2 halt")
    sc("B6_state_frozen_code_edit", src, ["--phase", "ladder"],
       mutate=st(lambda o: o["frozen"].__setitem__("code_sha256", "0" * 64)), expect="exit 2 halt")

    def state_list(d):
        with open(d + "/results/" + state_name(), "w", encoding="utf-8") as fh:
            fh.write("[]")
    sc("B7_state_list", src, ["--phase", "ladder"], mutate=state_list, expect="exit 2 halt")
    sc("B8_config_list", src, ["--phase", "ladder"],
       mutate=lambda d: open(d + "/results/" + cfg_name(), "w", encoding="utf-8").write("[]"), expect="exit 2 halt")
    sc("B9_controls_control_checks_edit", src, ["--phase", "ladder"],
       mutate=lambda d: ej(d, ctl_name(), lambda o: o.__setitem__("control_checks", 99)),
       expect="exit 2 (sealed mismatch)")

    def csv_garbage(d):
        with open(d + "/results/metrics_" + TAG + ".csv", "a", encoding="utf-8", newline="") as fh:
            fh.write("x,y\n")
    sc("B10_metrics_garbage_row", src, ["--phase", "ladder"], mutate=csv_garbage,
       expect="exit 0; garbage row dropped, archived copy kept")

    def csv_future(d):
        with open(d + "/results/metrics_" + TAG + ".csv", "a", encoding="utf-8", newline="") as fh:
            fh.write("Bayes,24,test,5," + ",".join(["1"] * 14) + ",{}\n")
    sc("B11_metrics_future_rung_row", src, ["--phase", "ladder"], mutate=csv_future,
       expect="exit 0; future-rung row dropped (archived)")

    def csv_dup(d):
        rows = open(d + "/results/metrics_" + TAG + ".csv", encoding="utf-8").read().splitlines()
        with open(d + "/results/metrics_" + TAG + ".csv", "a", encoding="utf-8") as fh:
            fh.write(rows[1] + "\n")
    sc("B12_metrics_duplicate_row_kept", src, ["--phase", "ladder"], mutate=csv_dup,
       expect="exit 0 with a duplicate rung row in metrics (not sealed)")

    def csv_hdr(d):
        ps = d + "/results/metrics_" + TAG + ".csv"
        txt = open(ps, encoding="utf-8").read().replace("model,b,split", "model,split,b", 1)
        open(ps, "w", encoding="utf-8").write(txt)
    sc("B13_metrics_header_changed", src, ["--phase", "ladder"], mutate=csv_hdr, expect="exit 2 halt")

    def c1_garbage(d):
        open(d + "/results/c1_seed_" + TAG + ".pt", "wb").write(b"garbage")
    sc("B14_c1_seed_garbage", src, ["--phase", "ladder"], mutate=c1_garbage,
       expect="exit 1 crash (torch.load), status crashed; nothing deleted")

    def c2_missing(d):
        os.remove(d + "/results/c2_" + TAG + "_k0.pt")
    sc("B15_c2_prev_checkpoint_missing", src, ["--phase", "ladder"], mutate=c2_missing,
       expect="exit 2 halt: refusing silent cold start (if the C2 path is reached before rung 1)")

    sc("B16_state_next_k_skips_rung", src, ["--phase", "ladder"],
       mutate=st(lambda o: o.__setitem__("next_k", 3)),
       expect="exit 0 with rungs 1-2 never run and missing from metrics (not sealed)")


def group_H():
    base_name = "H_live_base"
    # H1: lock contention while a live ladder runs
    d = mk("H1_lock", BASE)
    before = inv(d)
    p1 = subprocess.Popen([PY, "-I", "-B", "drive.py", "--sleep", "0.3", "--", "--phase", "ladder"], cwd=d,
                          stdout=open(d + "/first.log", "w"), stderr=subprocess.STDOUT)
    time.sleep(8)
    rec_mid = rec(d)
    rc2, out2 = run_drv(d, ["--phase", "ladder"])
    rec_after2 = rec(d)
    p1.wait(timeout=1200)
    summarize("H1_lock_second_run", d, before, rc2, out2, "exit 3 refused, first run unaffected",
              "first run pid %d rc %s" % (p1.pid, p1.returncode),
              {"record_before_second": rec_mid, "record_after_second": rec_after2})

    # H2: torn ledger fragment appended while the ladder is live
    d = mk("H2_torn_live", BASE)
    before = inv(d)
    p2 = subprocess.Popen([PY, "-I", "-B", "drive.py", "--sleep", "0.3", "--", "--phase", "ladder"], cwd=d,
                          stdout=open(d + "/first.log", "w"), stderr=subprocess.STDOUT)
    time.sleep(8)
    with open(d + "/results/" + LEDGER, "ab") as fh:
        fh.write(b'{"utc": "2026-11-28T11:')
    p2.wait(timeout=1200)
    summarize("H2_torn_fragment_live", d, before, p2.returncode, open(d + "/first.log").read(),
              "exit 0; fragment left on its own line, later rows parse", "live-appended fragment",
              {"fragment_line_count": sum(1 for ln in open(d + "/results/" + LEDGER, encoding="utf-8", errors="replace")
                                          if ln.startswith('{"utc": "2026-11-28T11:') and not ln.rstrip().endswith("}"))})

    # H3: harness file edited while a ladder runs
    d = mk("H3_code_edit_live", BASE)
    before = inv(d)
    p3 = subprocess.Popen([PY, "-I", "-B", "drive.py", "--sleep", "0.3", "--", "--phase", "ladder"], cwd=d,
                          stdout=open(d + "/first.log", "w"), stderr=subprocess.STDOUT)
    time.sleep(8)
    orig = open(d + "/harness/chaos_models.py", "rb").read()
    open(d + "/harness/chaos_models.py", "ab").write(b"\n# CJ4 live edit\n")
    p3.wait(timeout=1200)
    out3 = open(d + "/first.log").read()
    summarize("H3_code_edit_live", d, before, p3.returncode, out3, "exit 2 at next rung end (code changed)",
              "edit during run", {"rec_after_first": rec(d), "cliffs_present": os.path.exists(d + "/results/" + cliffs_name())})
    open(d + "/harness/chaos_models.py", "wb").write(orig)     # put the original back
    rc, out = run_drv(d, ["--phase", "ladder"])
    summarize("H3b_restore_then_resume", d, before, rc, out, "exit 0 after restoring the file",
              "resume after restore")

    # H4: hard kill (TerminateProcess, the same as Stop-Process -Force) during a live rung, then resume
    d = mk("H4_kill", BASE)
    before = inv(d)
    p4 = subprocess.Popen([PY, "-I", "-B", "drive.py", "--sleep", "0.3", "--", "--phase", "ladder"], cwd=d,
                          stdout=open(d + "/first.log", "w"), stderr=subprocess.STDOUT)
    time.sleep(12)
    p4.kill()
    p4.wait()
    rec_killed = rec(d)
    rc, out = run_drv(d, ["--phase", "ladder"])
    cl = json.load(open(d + "/results/" + cliffs_name(), encoding="utf-8"))["cliffs"] if os.path.exists(
        d + "/results/" + cliffs_name()) else None
    rows = metrics_rows(d)
    keys = [(r[0], r[3]) for r in rows[1:]]
    summarize("H4_hard_kill_then_resume", d, before, rc, out, "exit 0; KILLED row; metrics unique; cliffs as reference",
              "kill at 12 s", {"record_after_kill": rec_killed, "cliffs": cl,
                               "cliffs_equal_ref": cl == json.load(open(REF + "/" + cliffs_name(), encoding="utf-8"))["cliffs"],
                               "metrics_rows": len(rows) - 1, "metrics_duplicate_keys": len(keys) - len(set(keys))})

    # H5: die (os._exit) at the cliffs write of a finish that had no DONE row and no cliffs
    d = mk("H5_die_finish", REF)
    drop_done(d)
    os.remove(d + "/results/" + cliffs_name())
    before = inv(d)
    rc, out = run_drv(d, ["--phase", "ladder"], opts=["--die", "cliffs"])
    tmp_left = [f for f in os.listdir(d + "/results") if f.endswith(".tmp")]
    summarize("H5_die_at_cliffs_write", d, before, rc, out, "exit 9 (hard), cliffs tmp left, no DONE row",
              "os._exit before replace", {"tmp_left": tmp_left})
    rc, out = run_drv(d, ["--phase", "ladder"])
    summarize("H5b_resume_after_die", d, before, rc, out, "exit 0; DONE row; cliffs rebuilt",
              "resume")

    # H6: die in the middle of the archive moves of a --fresh restart (prepare archives first)
    d = mk("H6_die_archive", REF)
    before = inv(d)
    rc, out = run_drv(d, ["--phase", "all", "--fresh", "--shuffle-k", K4], opts=["--die", "archive:3"])
    mid = archives(d)
    summarize("H6_die_in_archive", d, before, rc, out, "exit 9; some files moved, run record running, no ARCHIVED row",
              "os._exit at 4th archive move", {"archives_after_die": {k: len(v) for k, v in mid.items()}})
    rc, out = run_drv(d, ["--phase", "all", "--fresh", "--shuffle-k", K4])
    summarize("H6b_rerun_after_archive_die", d, before, rc, out, "exit 0 after full rerun; nothing lost",
              "rerun same command")


def main():
    if os.path.exists(OUT_PATH):
        os.remove(OUT_PATH)
    for g in GROUPS:
        fn = globals()["group_" + g]
        t0 = time.time()
        print("== group", g, flush=True)
        fn()
        print("== group", g, "done in %.0fs" % (time.time() - t0), flush=True)
    print("ALL DONE", len(OUT), flush=True)


if __name__ == "__main__":
    main()
