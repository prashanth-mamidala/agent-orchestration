"""Non-blank, non-comment, non-docstring lines used for the size comparison."""

import ast, io, tokenize, re


def code(src):
    doc = set()
    for n in ast.walk(ast.parse(src)):
        if (
            isinstance(n, (ast.Module, ast.FunctionDef, ast.ClassDef, ast.AsyncFunctionDef))
            and n.body
            and isinstance(n.body[0], ast.Expr)
            and isinstance(getattr(n.body[0], "value", None), ast.Constant)
            and isinstance(n.body[0].value.value, str)
        ):
            doc |= set(range(n.body[0].lineno, n.body[0].end_lineno + 1))
    return {i for i, l in enumerate(src.splitlines(), 1) if l.strip() and not l.strip().startswith("#") and i not in doc}


def fn(path, names=None):
    s = open(path).read()
    c = code(s)
    if not names:
        return len(c)
    o = {}
    for n in ast.walk(ast.parse(s)):
        if getattr(n, "name", None) in names:
            o[n.name] = len([i for i in c if n.lineno <= i <= n.end_lineno])
    return o


from pathlib import Path

H = Path(__file__).resolve().parent
L = H.parent
graph = (H / "case_graph.py").read_text()
main_line = next(i for i, l in enumerate(graph.splitlines(), 1) if l.startswith("if __name__"))
graph_lines = len([i for i in code(graph) if i < main_line]) - fn(H / "case_graph.py", ["snap"])["snap"]
aud = sum(fn(L / "pa_lab/audit.py", ["AuditEntry", "_digest", "read_entries", "append_entry"]).values())
eff = fn(L / "pa_lab/effects.py")
gate = fn(L / "experiments/l4_human_gate.py", ["validate_response"])["validate_response"]
ded = fn(L / "pa_lab/reducers.py", ["dedupe_append"])["dedupe_append"]
store = fn(L / "pa_lab/state_store.py")
ag = sum(fn(L / "experiments/l6_autogen_resume.py", ["FnAgent", "notify_fn", "build_team"]).values())
print("plain script", fn(H / "baseline.py"))
print("plain script fixed by hand", fn(H / "baseline_fixed.py"))
print("LangGraph arm", graph_lines + aud + eff + gate + ded, "= graph", graph_lines, "+ helpers", aud + eff + gate + ded)
print("AutoGen arm", store + ag + eff, "= store", store, "+ agents, team, gate, notice key", ag + eff)
