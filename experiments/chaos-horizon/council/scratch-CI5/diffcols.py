import csv, sys
a = list(csv.reader(open(sys.argv[1], encoding="utf-8")))
b = list(csv.reader(open(sys.argv[2], encoding="utf-8")))
hdr = a[0]
ka = sorted(a[1:], key=lambda r: (r[0], r[hdr.index("k")]))
kb = sorted(b[1:], key=lambda r: (r[0], r[hdr.index("k")]))
diffcols = {}
for x, y in zip(ka, kb):
    for i, (u, v) in enumerate(zip(x, y)):
        if u != v:
            diffcols[hdr[i]] = diffcols.get(hdr[i], 0) + 1
print("rows", len(ka), len(kb), "differing values per column:", diffcols)
