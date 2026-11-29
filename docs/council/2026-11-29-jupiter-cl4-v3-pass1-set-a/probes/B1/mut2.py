import sys
p,which=sys.argv[1],sys.argv[2]
s=open(p,encoding="utf-8",newline="").read()
M={"742":('"results_ledger.jsonl, or " + redo + NO_COPY)','"results_ledger.jsonl, or " + redo)'),
 "950":('f"rerun --phase all --fresh --shuffle-k {same_set}" + NO_COPY)\n    if controls.get("data_sha256") != data_sha','f"rerun --phase all --fresh --shuffle-k {same_set}")\n    if controls.get("data_sha256") != data_sha'),
 "720":('"label code is wrong", invalidates_seal=True)','"label code is wrong")'),
 "1528":('ctl_record, ctl_digest = read_verified_json(ctl_now, "plan")','ctl_record = read_json(ctl_now); ctl_digest = sha256_or_halt(path(ctl_now), "plan", "x", "y")')}
o,n=M[which]; assert o in s; open(p,"w",encoding="utf-8",newline="").write(s.replace(o,n))
