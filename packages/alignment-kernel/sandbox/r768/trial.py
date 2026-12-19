"""R7.68 conditional measurement study. No LLM, live game, user data or wall clock."""
from collections import Counter
from hashlib import sha256
from pathlib import Path
from random import Random
from statistics import mean
import json
import zlib

from witness import PLAYERS, Witness, TICKS, identity, ledger, reduce_world, require

CASES = [(h, seed) for h in range(1, 19) for seed in range(3)]
RATES = (1, 4, 12)
CHANNELS = range(6)
UNKNOWN, ABSENT = -2, -1


def script(h, seed):
    time = 6 + (7*h + 11*seed) % 24
    cause = ABSENT if h == 6 else (h-1) % 4 if h <= 12 else 4 + h % 2
    return time+2, cause


def generate():
    """Capture masks never depend on the planted pulse. Effort is private to Gert."""
    for i, (hole, seed) in enumerate(CASES):
        cue, cause = script(hole, seed)
        for t in range(TICKS):
            pulse = (1 << cause) if t == cue-2 and cause >= 0 else 0
            # The cue is public. A separate frame gives both players the same clock.
            gert = 63
            lerato = 31 if hole % 3 else 30  # sight also occluded on every third hole
            yield (i, t), bytes([pulse, gert, lerato])


def sampled(through, rate, mode, read):
    """Retrospective decision after the cue. Flush the last partial drain at the boundary."""
    result, pending = {}, {}
    for tick in range(through+1):
        for c in CHANNELS:
            if mode == "buffer" or (tick+c) % rate == 0:
                pending[tick, c] = read(tick, c)
        if (tick+1) % rate == 0 or tick == through:
            result.update(pending)
            pending.clear()
    return tuple(result.get((through-2, c)) for c in CHANNELS)


def player(values):
    found = [c for c in CHANNELS if values[c] is True]
    require(len(found) <= 1, "ambiguous planted cause")
    return found[0] if found else UNKNOWN if None in values else ABSENT


def observer(values, policy, memory):
    """Uniform one-query alternatives. Each option is a separate counterfactual."""
    gaps = tuple(c for c in CHANNELS if values[c] is None)
    if policy == "neutral" or not gaps:
        return tuple(CHANNELS)
    if policy == "directed" and memory in gaps:
        return (memory,)
    return gaps


def evaluate(values, tick, read, truth, policy, memory):
    # Only the evaluator sees truth. Each candidate starts with the same frozen observation.
    options = observer(values, policy, memory)
    counts = Counter()
    for c in options:
        answer = read(tick, c)
        updated = list(values)
        updated[c] = answer
        choice = player(updated)
        require(choice in (UNKNOWN, truth), "invented cause or false absence")
        counts["exact"] += choice == truth
        counts["unavailable"] += answer is None
        counts["already_read"] += values[c] is not None
        counts["unknown"] += choice == UNKNOWN
        counts["missed_pulse"] += choice == UNKNOWN and truth >= 0
    return {k: v/len(options) for k,v in counts.items()}


def flat_reader(raw, case, p):
    def read(t, c):
        offset = 3*(case*TICKS+t)
        if not (raw[offset+p+1] >> c) % 2:
            return None
        return bool((raw[offset] >> c) % 2)
    return read


def trials(world, original):
    rows = []
    for i,(h,seed) in enumerate(CASES):
        cue, truth = script(h, seed)
        time = cue-2
        for p,name in enumerate(PLAYERS):
            read, ref = world.reader(i,name,cue), flat_reader(original,i,p)
            for t in range(cue+1):
                for c in CHANNELS:
                    require(read(t,c) is ref(t,c), "regrowth disagreement")
            for rate in RATES:
                for mode in ("poll","buffer"):
                    vals = sampled(cue,rate,mode,read)
                    expected = tuple(ref(time,c) if mode == "buffer" or (time+c)%rate == 0
                                     else None for c in CHANNELS)
                    require(vals == expected, "sampling disagreement")
                    before = player(vals)
                    require(before in (UNKNOWN,truth), "bad inference")
                    if mode == "buffer" or rate == 1:
                        require(all(vals[c] is ref(time,c) for c in CHANNELS), "lost captured event")
                    hint = (h-1)%4
                    outputs = {label:evaluate(vals,time,read,truth,policy,memory)
                               for label,policy,memory in (("neutral","neutral",None),
                                   ("gap","gap",None),("directed","directed",hint),
                                   ("next","directed",(hint+1)%4),("empty","directed",None))}
                    require(outputs["empty"] == outputs["gap"], "empty prior")
                    rows.append(dict(hole=h,seed=seed,player=name,rate=rate,mode=mode,
                                     before=int(before==truth),**outputs))
    require(len(rows)==648, "cell count")
    return rows


def metrics(rows):
    return {"cells":len(rows), "before":mean(r["before"] for r in rows),
            **{pol:{k:mean(r[pol][k] for r in rows) for k in rows[0][pol]}
               for pol in ("neutral","gap","directed","next","empty")}}


def decision(rows):
    def gain(rs):
        return mean(r["directed"]["exact"]-r["gap"]["exact"] for r in rs)
    held = [r for r in rows if r["hole"]>12]
    require(len(held)==216, "holdout size")
    differences = [gain([r for r in held if r["hole"]==h]) for h in range(13,19)]
    rng = Random(768)
    bootstrap = sorted(mean(rng.choices(differences,k=6)) for _ in range(10000))
    one_tick = gain([r for r in held if r["rate"]==1])
    return dict(delta=gain(held),per_hole=differences,bootstrap95=[bootstrap[249],bootstrap[9749]],
                one_tick_delta=one_tick,
                passed=gain(held)>=.15 and abs(one_tick)<=.02 and bootstrap[249]>0)


def pressure(rate, load):
    """FIFO with capacity 12. Every sample carries its own original position."""
    queue, received = [], []
    for tick in range(TICKS):
        for c in range(load):
            if len(queue)<12:
                queue.append((tick,c))
        if (tick+1)%rate == 0:
            received.extend(queue)
            queue.clear()
    dropped = TICKS*load - len(received)
    require(dropped==max(0,rate*load-12)*(TICKS//rate) and not queue, "queue accounting")
    return dict(interval=rate,load=load,kept=len(received),dropped=dropped,backlog=len(queue))


def archive(raw):
    blob = reduce_world(raw)
    card = identity(blob)
    host = Witness(blob,card)
    require(host.regrow()==raw, "memory mismatch")
    return host, dict(flat=len(raw),recursive=len(blob),zlib_flat=len(zlib.compress(raw,9)),
                      zlib_recursive=len(zlib.compress(blob,9)),saturn_card=len(card),
                      tables=[len(level) for level in host.levels],sha256=sha256(blob).hexdigest())


def run():
    raw = ledger(generate())
    require(ledger(reversed(list(generate())))==raw,"insertion order")
    world, report = archive(raw)
    rng = Random(768)
    noise = bytes(rng.randrange(64) for _ in raw)
    rows = trials(world,raw)
    groups = {}
    for label, held in [("practice",False),("reserved",True)]:
        subset = [r for r in rows if (r["hole"]>12)==held]
        groups[label] = metrics(subset)
        for mode in ("poll","buffer"):
            for rate in RATES:
                groups[f"{label}_{mode}_{rate}"] = metrics([r for r in subset
                    if r["mode"]==mode and r["rate"]==rate])
    return dict(storage=dict(course=report, repeated=archive(raw*8)[1],
                             noise=archive(noise)[1]),decision=decision(rows),groups=groups,
                queue=[pressure(rate,n) for rate in RATES for n in (1,2,3,6)],
                cells_sha256=sha256(json.dumps(rows,sort_keys=True).encode()).hexdigest())


if __name__=="__main__":
    print(json.dumps(run(),sort_keys=True,indent=2))
