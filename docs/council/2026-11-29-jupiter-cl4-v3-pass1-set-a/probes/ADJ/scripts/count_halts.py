import ast, sys
t = open(sys.argv[1], encoding="utf-8").read()
calls = [n for n in ast.walk(ast.parse(t)) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "halt"]
print("halt calls", len(calls))
seg = lambda n: ast.get_source_segment(t, n)
fresh_no_copy = [n.lineno for n in calls if "--fresh" in seg(n) and "NO_COPY" not in seg(n) and "tell the owner" not in seg(n)]
print("halts naming --fresh without NO_COPY or 'tell the owner':", len(fresh_no_copy), fresh_no_copy)
