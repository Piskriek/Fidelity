import csv, sys
a = list(csv.DictReader(open(sys.argv[1], encoding="utf-8")))
b = list(csv.DictReader(open(sys.argv[2], encoding="utf-8")))
n = 0
for x, y in zip(a, b):
    if x["settings"] != y["settings"]:
        n += 1
        if n <= 1:
            print(x["model"], x["k"], "REF:", x["settings"][:260])
            print(x["model"], x["k"], "RES:", y["settings"][:260])
print("rows differing in settings:", n)
