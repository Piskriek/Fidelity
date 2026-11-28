"""Read-only check of the cliff state machine copied from run.py:405-415 (lens CA2 item 6).

Reference rule (brief v3 section 6): cliff = first rung of the first pair of consecutive quiet rungs.
A quiet rung is p >= alpha. Exhaustive over all quiet/signal patterns of length <= 12.
"""
import itertools


def machine(quiet_seq):
    consecutive = 0
    first_quiet = None
    cliff = None
    for k, quiet in enumerate(quiet_seq):
        if cliff is not None:
            break  # run.py:355 skips a model once cliffed
        if quiet:
            consecutive += 1
            if consecutive == 1:
                first_quiet = k
            if consecutive == 2:
                cliff = first_quiet
        else:
            consecutive, first_quiet = 0, None
    return cliff


def reference(quiet_seq):
    for k in range(len(quiet_seq) - 1):
        if quiet_seq[k] and quiet_seq[k + 1]:
            return k
    return None


bad = 0
total = 0
for n in range(1, 13):
    for pat in itertools.product([False, True], repeat=n):
        total += 1
        if machine(pat) != reference(pat):
            bad += 1
            if bad <= 5:
                print("MISMATCH", pat, machine(pat), reference(pat))
print("patterns", total, "mismatches", bad)
