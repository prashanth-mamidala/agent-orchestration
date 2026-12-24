"""Conflicting-evidence check for arms 1 and 2, plus a structural trace of the main flows."""

import sys, json, operator, asyncio, tempfile, sqlite3, collections
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE)]
from typing import Annotated, TypedDict
from langgraph.graph import StateGraph, START, END
from langgraph.types import Command
from pa_lab.reducers import resolve_authoritative
import case_graph as cg

case = json.load(open(HERE / "case.json"))
R = {}


def cgraph(kind):
    T = Annotated[str, resolve_authoritative] if kind == "reducer" else str
    S = TypedDict("S", {"coverage": T, "final": str}, total=False)
    b = StateGraph(S)
    b.add_node("ev_a", lambda s: {"coverage": "active"})
    b.add_node("ev_b", lambda s: {"coverage": "terminated"})
    b.add_node("draft", lambda s: {"final": "drafted"})
    b.add_node("manual_review", lambda s: {"final": "manual_review"})
    b.add_node("join", lambda s: {})
    if kind == "sequential":
        b.add_edge(START, "ev_a")
        b.add_edge("ev_a", "ev_b")
        b.add_edge("ev_b", "join")
    else:
        b.add_edge(START, "ev_a")
        b.add_edge(START, "ev_b")
        b.add_edge(["ev_a", "ev_b"], "join")
    b.add_conditional_edges("join", lambda s: "manual_review" if s["coverage"] == "CONFLICT" else "draft", ["draft", "manual_review"])
    return b.compile()


for k in ("reducer", "parallel_no_reducer", "sequential"):
    try:
        R["langgraph_conflict_" + k] = cgraph(k).invoke({})
    except Exception as e:
        R["langgraph_conflict_" + k] = type(e).__name__
import experiments.l6_autogen_resume as l6


async def ag():
    seen = []
    A = [
        l6.FnAgent("evidence_a", lambda m: "coverage=active"),
        l6.FnAgent("evidence_b", lambda m: "coverage=terminated"),
        l6.FnAgent("draft", lambda m: (seen.extend(x.to_text() for x in m), "DRAFTED")[1]),
    ]
    t = l6.RoundRobinGroupChat(A, termination_condition=l6.TextMentionTermination("DRAFTED"))
    r = await t.run(task="start")
    return {"turns": [m.source for m in r.messages], "draft_agent_received": seen}


R["autogen_conflict"] = asyncio.run(ag())
d = Path(tempfile.mkdtemp())
g = cg.build(cg.SqliteSaver(sqlite3.connect(d / "c.db", check_same_thread=False)), d, case)
cfg = {"configurable": {"thread_id": "t"}}
E = {"decision": "edit", "reviewer": "reviewer-001", "draft_version": 1, "edited_text": "v2"}
ap = lambda v: {"decision": "approve", "reviewer": "reviewer-001", "draft_version": v}
tr = []
for inp in ({"case_id": case["case_id"]}, Command(resume=E), Command(resume=ap(1)), Command(resume=ap(2))):
    tr.append([n for u in g.stream(inp, cfg, stream_mode="updates", durability="sync") for n in u])
R["langgraph_trace_per_invoke_no_crash"] = tr
R["langgraph_registered_nodes"] = [n for n in g.get_graph().nodes if not n.startswith("__")]
R["langgraph_state_fields"] = list(cg.S.__annotations__)
R["langgraph_final_state_keys"] = list(g.get_state(cfg).values)
print(json.dumps(R, indent=1))
json.dump(R, open(HERE / "results" / "conflict_and_trace.json", "w"), indent=1)
