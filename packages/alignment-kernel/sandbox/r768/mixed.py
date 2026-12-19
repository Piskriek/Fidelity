"""Exploratory check after the frozen study. Grid of hint reliability, no guessing."""
from trial import CHANNELS, PLAYERS, archive, ledger, evaluate, require


def control(hits):
    # Ten occurrences per true channel. Rotate the relation to each channel through
    # all six positions so the private channel cannot dominate any reliability level.
    cases = []
    for rotation in CHANNELS:
        for i in range(60):
            correct = (i+rotation) % 6
            hint = correct if i < hits else (correct + 1 + (i//6)%5) % 6
            cases.append((correct,hint))
    raw = ledger(((i,t),bytes((1 << correct if t == 13 else 0,63,31)))
                 for i,(correct,_) in enumerate(cases) for t in range(36))
    host,_ = archive(raw)
    rates = {}
    for p,name in enumerate(PLAYERS):
        n = 0
        for policy in ("neutral","directed"):
            total = 0
            for i,(correct,hint) in enumerate(cases):
                read = host.reader(i,name,15)
                result = evaluate((None,)*6,13,read,correct,policy,hint)
                total += result["exact"]
                if policy == "directed" and hint == correct:
                    n += 1
            rate = total / len(cases)
            expected = (1/6 if policy=="neutral" else hits/60)*(1 if p==0 else 5/6)
            require(abs(rate-expected)<1e-12, "unexpected blind hit rate")
            rates[name+"_"+policy] = round(rate,8)
        require(n==6*hits,"unbalanced reliability")
    return rates


if __name__=="__main__":
    for n in (0,10,20,30):
        print(n,"of 60 correct hints",control(n))
