"""L3: conditional routing, cycles with a retry limit, and the silent join from S3-13.

Expectations are declared in each variant before the graph runs. Results support mechanism claims only.
Run from lab/:  .venv-l1l3/bin/python -m experiments.l3_routing_cycles
"""
from __future__ import annotations

import operator
from pathlib import Path
from typing import Annotated, Any, Callable, TypedDict

from langgraph.graph import END, START, StateGraph

from experiments._common import RUNS_DIR, attempt, setup_logging
from pa_lab.fixtures import MRI_CASE
from pa_lab.reducers import dedupe_append
from pa_lab.runlog import RunRecord, make_record

MAX_RETRIES = 3
LIMIT = "Deterministic synthetic fixtures; evidence arrival is scripted. Proves routing and loop mechanics in this pinned version only."
CLAIM = "Mechanism claim about LangGraph routing, loop bounds and joins; no claim about real turnaround, denials or reviewer agreement."


class EvidenceState(TypedDict, total=False):
    case_id: str
    evidence_ids: Annotated[list[str], dedupe_append]
    missing: list[str]
    retries: int
    status: str
    trace: Annotated[list[str], operator.add]


class JoinState(TypedDict, total=False):
    need_c: bool
    done: Annotated[list[str], operator.add]


def build_retry_graph(*, supply_at: int | None, max_retries: int | None) -> Any:
    """supply_at: the request number at which missing evidence arrives (None = never). max_retries None = no application limit."""

    def check(state: EvidenceState) -> dict[str, Any]:
        return {"missing": list(MRI_CASE.missing_evidence(state.get("evidence_ids", []))), "trace": ["check"]}

    def request(state: EvidenceState) -> dict[str, Any]:
        attempt_no = state.get("retries", 0) + 1
        arrived = list(state.get("missing", [])) if supply_at is not None and attempt_no >= supply_at else []
        return {"retries": attempt_no, "evidence_ids": arrived, "trace": [f"request#{attempt_no}"]}

    def route(state: EvidenceState) -> str:
        if not state.get("missing"):
            return "draft"
        if max_retries is not None and state.get("retries", 0) >= max_retries:
            return "manual_review"
        return "request"

    builder = StateGraph(EvidenceState)
    builder.add_node("check", check)
    builder.add_node("request", request)
    builder.add_node("draft", lambda s: {"status": "drafted", "trace": ["draft"]})
    builder.add_node("manual_review", lambda s: {"status": "manual_review", "trace": ["manual_review"]})
    builder.add_edge(START, "check")
    builder.add_conditional_edges("check", route, {"draft": "draft", "manual_review": "manual_review", "request": "request"})
    builder.add_edge("request", "check")
    builder.add_edge("draft", END)
    builder.add_edge("manual_review", END)
    return builder.compile()


def retry_variant(runs: Path, name: str, *, initial: list[str], supply_at: int | None, expected: str,
                  check_fn: Callable[[dict[str, Any]], bool]) -> RunRecord:
    graph = build_retry_graph(supply_at=supply_at, max_retries=MAX_RETRIES)
    payload = {"case_id": MRI_CASE.case_id, "evidence_ids": initial}
    status, out = attempt(lambda: graph.invoke(payload, {"recursion_limit": 25}))
    met = status == "ok" and check_fn(out)
    return make_record(experiment="L3", variant=name, config={"max_retries": MAX_RETRIES, "supply_at": supply_at, "recursion_limit": 25},
                       synthetic_input={"case_id": MRI_CASE.case_id, "initial_evidence": initial, "required": list(MRI_CASE.required_evidence)},
                       expected=expected, observed=f"{status}: {out}", expectation_met=met, limits=LIMIT, claim_supported=CLAIM, runs_dir=runs)


def variant_unbounded_loop(runs: Path) -> RunRecord:
    expected = "Control with no application retry limit and evidence never arriving: the loop stops only at the framework recursion limit, raising GraphRecursionError (docs, S3-12)."
    graph = build_retry_graph(supply_at=None, max_retries=None)
    payload = {"case_id": MRI_CASE.case_id, "evidence_ids": list(MRI_CASE.provided_evidence)}
    status, out = attempt(lambda: graph.invoke(payload, {"recursion_limit": 12}))
    met = status == "error" and "GraphRecursionError" in str(out)
    return make_record(experiment="L3", variant="a5_unbounded_loop_control", config={"max_retries": None, "recursion_limit": 12},
                       synthetic_input={"initial_evidence": list(MRI_CASE.provided_evidence)}, expected=expected, observed=f"{status}: {out}",
                       expectation_met=met, limits=LIMIT, claim_supported=CLAIM, runs_dir=runs)


def build_join_graph(*, router_returns: list[str], branch_c_node: str = "c") -> Any:
    def a(state: JoinState) -> dict[str, Any]:
        return {"done": ["a"]}

    def c(state: JoinState) -> dict[str, Any]:
        return {"done": ["c" if state.get("need_c") else "c:skipped"]}

    builder = StateGraph(JoinState)
    builder.add_node("a", a)
    builder.add_node("b", lambda s: {"done": ["b"]})
    builder.add_node(branch_c_node, c)
    builder.add_node("d", lambda s: {"done": ["d"]})
    builder.add_edge(START, "a")
    builder.add_conditional_edges("a", lambda s: router_returns, {"b": "b", branch_c_node: branch_c_node})
    builder.add_edge(["b", branch_c_node], "d")
    builder.add_edge("d", END)
    return builder.compile()


def executed_nodes(graph: Any, payload: dict[str, Any]) -> list[str]:
    nodes: list[str] = []
    for chunk in graph.stream(payload, stream_mode="updates"):
        nodes.extend(chunk.keys())
    return nodes


def join_variant(runs: Path, name: str, *, router_returns: list[str], expected: str, met_fn: Callable[[dict[str, Any], list[str]], bool],
                 extra_config: dict[str, Any] | None = None) -> RunRecord:
    graph = build_join_graph(router_returns=router_returns)
    status, out = attempt(lambda: graph.invoke({"need_c": False}))
    s2, nodes = attempt(lambda: executed_nodes(graph, {"need_c": False}))
    met = status == "ok" and s2 == "ok" and met_fn(out, nodes)
    return make_record(experiment="L3", variant=name, config={"join": "add_edge(['b','c'], 'd')", "router_returns": router_returns, **(extra_config or {})},
                       synthetic_input={"need_c": False}, expected=expected,
                       observed=f"{status}: {out}; nodes executed (stream updates): {nodes if s2 == 'ok' else nodes}", expectation_met=met,
                       limits=LIMIT, claim_supported=CLAIM, runs_dir=runs)


def join_guard(final_state: dict[str, Any], required: set[str]) -> str:
    """Application-level completeness check run after the graph returns."""
    return "ok" if required <= set(final_state.get("done", [])) else "manual_review: join incomplete"


def variant_guard(runs: Path) -> RunRecord:
    expected = "Silent join plus an application-level guard after the run: the guard sees 'd' missing and returns 'manual_review: join incomplete'."
    graph = build_join_graph(router_returns=["b"])
    status, out = attempt(lambda: graph.invoke({"need_c": False}))
    verdict = join_guard(out, {"a", "b", "d"}) if status == "ok" else "n/a"
    met = status == "ok" and verdict == "manual_review: join incomplete"
    return make_record(experiment="L3", variant="b3_silent_join_with_guard", config={"router_returns": ["b"], "guard_required": ["a", "b", "d"]},
                       synthetic_input={"need_c": False}, expected=expected, observed=f"{status}: {out}; guard: {verdict}", expectation_met=met,
                       limits=LIMIT + " The guard is application code outside the graph, shown as one mitigation, not the only one.", claim_supported=CLAIM, runs_dir=runs)


def run(runs: Path = RUNS_DIR) -> list[RunRecord]:
    setup_logging("L3", runs)
    full = list(MRI_CASE.required_evidence)
    return [
        retry_variant(runs, "a1_complete_evidence", initial=full, supply_at=None,
                      expected="Complete evidence: path check -> draft; retries 0; status drafted.",
                      check_fn=lambda o: o.get("trace") == ["check", "draft"] and o.get("retries", 0) == 0 and o.get("status") == "drafted"),
        retry_variant(runs, "a2_supplied_on_second_request", initial=list(MRI_CASE.provided_evidence), supply_at=2,
                      expected="Missing evidence arrives on request 2 (limit 3): check,request#1,check,request#2,check,draft; retries 2; status drafted.",
                      check_fn=lambda o: o.get("trace") == ["check", "request#1", "check", "request#2", "check", "draft"] and o.get("retries") == 2 and o.get("status") == "drafted"),
        retry_variant(runs, "a3_supplied_at_limit", initial=list(MRI_CASE.provided_evidence), supply_at=3,
                      expected="Evidence arrives on request 3, exactly the limit: loop ends in draft, not manual_review; retries 3.",
                      check_fn=lambda o: o.get("status") == "drafted" and o.get("retries") == 3),
        retry_variant(runs, "a4_never_supplied_hits_limit", initial=list(MRI_CASE.provided_evidence), supply_at=None,
                      expected="Evidence never arrives: three requests, then manual_review; retries 3; no draft node executed.",
                      check_fn=lambda o: o.get("status") == "manual_review" and o.get("retries") == 3 and "draft" not in o.get("trace", [])),
        variant_unbounded_loop(runs),
        join_variant(runs, "b1_silent_join_reproduced", router_returns=["b"],
                     expected="S3-13: conditional edge selects only branch b; node d waits on ['b','c']; d never runs and NO error is raised. Final done == ['a','b'].",
                     met_fn=lambda o, n: o.get("done") == ["a", "b"] and "d" not in n),
        join_variant(runs, "b2_both_branches_selected", router_returns=["b", "c"],
                     expected="Router selects both branches: d runs once after both; done contains a, b, c:skipped, d with d last.",
                     met_fn=lambda o, n: set(o.get("done", [])) == {"a", "b", "c:skipped", "d"} and o["done"][-1] == "d" and n.count("d") == 1),
        variant_guard(runs),
    ]


if __name__ == "__main__":
    for rec in run():
        print(f"{rec.variant:34} met={rec.expectation_met!s:5} observed={rec.observed[:170]}")
