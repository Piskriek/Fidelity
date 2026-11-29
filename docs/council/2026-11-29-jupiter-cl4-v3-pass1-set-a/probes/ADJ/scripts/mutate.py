import sys, pathlib
src, dst, which = sys.argv[1], sys.argv[2], sys.argv[3]
t = open(src, encoding="utf-8", newline="").read()
muts = {
 "f3ctl": ('''            ctl_record, ctl_digest = read_verified_json(ctl_now, "plan")
            ctl_seal = last_ledger(a.b, a.seed, "controls", "PASS")
            if not (ctl_seal and ctl_seal.get("controls_sha256") == ctl_digest
                    and ctl_record.get("shuffle_ks") == list(shuffle_ks)):''',
           '''            if not (os.path.exists(path(ctl_now)) and controls_sealed(a.b, a.seed)
                    and read_json(ctl_now).get("shuffle_ks") == list(shuffle_ks)):'''),
 "f3state": ('''        match = [r for r in saves[-2:] if r.get("state_sha256") == disk]''',
             '''        disk = sha256_or_halt(path(state_name), "ladder", "x", "y")
        match = [r for r in saves[-2:] if r.get("state_sha256") == disk]'''),
 "f2": ('''        and (r.get("event") == "archive"
             or (r.get("event") == "halt" and r.get("invalidates_seal") is True))''',
        '''        and r.get("event") in ("archive", "halt")'''),
 "bool": ('''        if isinstance(next_k, bool) or not isinstance(next_k, int)''', '''        if not isinstance(next_k, int)'''),
 "nc742": ('"results_ledger.jsonl, or " + redo + NO_COPY)', '"results_ledger.jsonl, or " + redo)'),
 "nc950": ('f"rerun --phase all --fresh --shuffle-k {same_set}" + NO_COPY)
    if controls.get("data_sha256") != data_sha:', 'f"rerun --phase all --fresh --shuffle-k {same_set}")
    if controls.get("data_sha256") != data_sha:'),
 "flag720": ('''"label code is wrong", invalidates_seal=True)''', '''"label code is wrong")'''),
 "flag832": ('''"results_ledger.jsonl" + NO_COPY, invalidates_seal=True)''', '''"results_ledger.jsonl" + NO_COPY)'''),
 "flag850": ('''before changing anything",
             invalidates_seal=True)''', '''before changing anything")'''),
}
old, new = muts[which]
assert t.count(old) == 1, (which, t.count(old))
open(dst, "w", encoding="utf-8", newline="").write(t.replace(old, new))
print("mutated", which)
