"""CK5 scratch: kill-in-controls, kill-in-rung-0 and the k-set change through --phase all. Uses ck.py helpers.
Every number comes from the fakes in drive.py. Run: C:/MarbleGp/tools/python312/python.exe -I -B ck_k.py [K1|K2|K3]
"""
import json
import os
import shutil
import sys
import time

sys.argv_saved = list(sys.argv)
import importlib.util  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("ck", os.path.join(HERE, "ck.py"))
ck = importlib.util.module_from_spec(spec)
sys.argv = ["ck.py", "NONE"]          # ck's own main is not run on import
spec.loader.exec_module(ck)
sys.argv = sys.argv_saved

WHICH = sys.argv[1:] or ["K1", "K2", "K3"]

if "K1" in WHICH:
    # a prepare-only tree: prepare on an empty results folder
    prep = ck.mk("K0_prepare_only", ck.T + "/empty")
    r = ck.run(prep, ["--phase", "prepare"])
    print("prepare-only rc", r["rc"], flush=True)
    # a controls run killed mid-way (30 s; the torch import takes about 18 s), then the same command through --phase all
    d = ck.mk("K1_controls_killed_then_all", prep + "/results")
    before = ck.inv(d)
    r1 = ck.run(d, ["--phase", "controls", "--shuffle-k", ck.K4], ["--sleep", "2.0"], kill_after=30.0)
    partial = {"killed_rc": r1["rc"], "controls_file_after_kill": os.path.exists(os.path.join(d, "results", ck.ctl_name())),
               "ledger_after_kill": [x.get("event") for x in ck.ledger(d)[0]]}
    r2 = ck.run(d, ["--phase", "all", "--shuffle-k", ck.K4])
    ck.summarize("K1_controls_killed_then_all", d, before, r2,
                 "exit 0: controls rerun from scratch, ladder finishes, no false halt",
                 "kill inside the controls (sleep 2 s per fit), rerun as --phase all", {**partial,
                 "cliffs": ck.cliffs_of(d), "ref_cliffs_equal": ck.cliffs_of(d) == ck.cliffs_of(ck.REF_DIR_FOR_CMP)})

if "K2" in WHICH:
    d = ck.mk("K2_kset_change_all", ck.BASE_CTL)
    before = ck.inv(d)
    r = ck.run(d, ["--phase", "all", "--shuffle-k", "8,12,16,21"])
    ck.summarize("K2_kset_change_all", d, before, r, "exit 2 under the lock; no file moved or changed",
                 "--phase all with a different k set after a passing controls record, no --fresh")

if "K3" in WHICH:
    d = ck.mk("K3_kill_in_rung0", ck.BASE_CTL)
    before = ck.inv(d)
    r1 = ck.run(d, ["--phase", "ladder"], ["--sleep", "2.0"], kill_after=30.0)
    st = None
    p = os.path.join(d, "results", ck.state_name())
    if os.path.exists(p):
        st = json.load(open(p, encoding="utf-8")).get("next_k")
    r2 = ck.run(d, ["--phase", "ladder"])
    ck.summarize("K3_kill_in_rung0", d, before, r2,
                 "exit 0; cliffs and metric rows equal the reference",
                 "kill inside rung 0 or the C1 seed (sleep 2 s per fit), rerun",
                 {"killed_rc": r1["rc"], "next_k_at_kill": st, "cliffs": ck.cliffs_of(d),
                  "ref_cliffs_equal": ck.cliffs_of(d) == ck.cliffs_of(ck.REF_DIR_FOR_CMP), "metrics": ck.metrics_cmp(d)})
print("K DONE", flush=True)

if "K4" in WHICH:
    # kill at 22 s: the torch import is about 18 s, so this should land in the C1 seed or rung 0 (next_k 0)
    d = ck.mk("K4_kill_at_22s_rung0", ck.BASE_CTL)
    before = ck.inv(d)
    r1 = ck.run(d, ["--phase", "ladder"], ["--sleep", "2.0"], kill_after=22.0)
    p = os.path.join(d, "results", ck.state_name())
    st = json.load(open(p, encoding="utf-8")).get("next_k") if os.path.exists(p) else None
    r2 = ck.run(d, ["--phase", "ladder"])
    ck.summarize("K4_kill_at_22s_rung0", d, before, r2, "exit 0; cliffs and metric rows equal the reference",
                 "kill at 22 s, aimed at rung 0 (sleep 2 s per fit), rerun",
                 {"killed_rc": r1["rc"], "next_k_at_kill": st, "cliffs": ck.cliffs_of(d),
                  "ref_cliffs_equal": ck.cliffs_of(d) == ck.cliffs_of(ck.REF_DIR_FOR_CMP), "metrics": ck.metrics_cmp(d)})
    print("K4 DONE", flush=True)
