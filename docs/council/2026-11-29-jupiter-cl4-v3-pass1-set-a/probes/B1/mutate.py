import sys
p=sys.argv[1]; kind=sys.argv[2]
s=open(p,encoding="utf-8",newline="").read()
if kind=="lastledger":
    old='''        and r.get("phase") in invalidating_phases
        and (r.get("event") == "archive"
             or (r.get("event") == "halt" and r.get("invalidates_seal") is True))'''
    new='''        and r.get("event") in ("archive", "halt") and r.get("phase") in invalidating_phases'''
elif kind=="bool":
    old='if isinstance(next_k, bool) or not isinstance(next_k, int)'
    new='if not isinstance(next_k, int)'
elif kind=="flag":
    old='''        if invalidates_seal:
            fields["invalidates_seal"] = True
'''
    new=''
assert old in s, kind
open(p,"w",encoding="utf-8",newline="").write(s.replace(old,new))
