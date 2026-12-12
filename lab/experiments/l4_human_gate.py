"""L4: human gate at an interrupt: approve, reject, edit, stale approval, unauthorized approval, malformed response.

LangGraph's interrupt() only suspends and resumes (S3-24, S3-26); validity of the reviewer and the draft version is application code,
so the checks below live in the node. Expectations are declared in each variant before the graph runs.
Run from lab/:  .venv-l1l3/bin/python -m experiments.l4_human_gate
"""
from __future__ import annotations

import operator
import tempfile
from pathlib import Path
from typing import Annotated, Any, TypedDict

from langchain_core.language_models.fake_chat_models import FakeListChatModel
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

from experiments._common import RUNS_DIR, setup_logging
from pa_lab.effects import append_effect, read_ledger
from pa_lab.fixtures import DRAFT_TEXT, MRI_CASE
from pa_lab.runlog import RunRecord, make_record

ASSIGNED = "reviewer-001"
MAX_INVALID = 2
DECISIONS = ("approve", "reject", "edit")
LIMIT = ("Synthetic case, InMemorySaver, scripted reviewer responses in one process; the gate rules are this lab's application code, "
         "not a framework feature or a legal requirement.")
CLAIM = "Mechanism claim: what the graph does with each kind of reviewer response in the pinned version; no claim about real reviewer behaviour or agreement."


class GateState(TypedDict, total=False):
    case_id: str
    draft: str
    draft_version: int
    decision: str
    gate_result: str
    invalid_attempts: int
    pending_edit: str
    final: str
    audit: Annotated[list[str], operator.add]


def validate_response(response: Any, state: GateState) -> str:
    """Return 'valid', 'malformed', 'unauthorized' or 'stale'. Checks run in this order."""
    if not isinstance(response, dict) or not {"decision", "reviewer", "draft_version"} <= set(response):
        return "malformed"
    if response["decision"] not in DECISIONS or (response["decision"] == "edit" and not response.get("edited_text")):
        return "malformed"
    if response["reviewer"] != ASSIGNED:
        return "unauthorized"
    if response["draft_version"] != state["draft_version"]:
        return "stale"
    return "valid"


def build_graph(ledger: Path, validate: bool = True) -> Any:
    model = FakeListChatModel(responses=[DRAFT_TEXT])

    def draft(state: GateState) -> dict[str, Any]:
        return {"draft": model.invoke("draft").content, "draft_version": 1, "invalid_attempts": 0, "audit": ["draft:v1"]}

    def human_review(state: GateState) -> dict[str, Any]:
        response = interrupt({"draft": state["draft"], "draft_version": state["draft_version"], "assigned_reviewer": ASSIGNED})
        result = validate_response(response, state) if validate else ("valid" if isinstance(response, dict) and "decision" in response else "malformed")
        if result != "valid":
            return {"gate_result": result, "invalid_attempts": state.get("invalid_attempts", 0) + 1, "audit": [f"gate_blocked:{result}"]}
        return {"gate_result": "valid", "decision": response["decision"], "pending_edit": response.get("edited_text", ""),
                "audit": [f"review:{response['decision']}:{response['reviewer']}:v{state['draft_version']}"]}

    def route(state: GateState) -> str:
        if state["gate_result"] != "valid":
            return "manual_review" if state.get("invalid_attempts", 0) >= MAX_INVALID else "human_review"
        return {"approve": "notify", "reject": "reject", "edit": "apply_edit"}[state["decision"]]

    def apply_edit(state: GateState) -> dict[str, Any]:
        version = state["draft_version"] + 1
        return {"draft": state["pending_edit"], "draft_version": version, "audit": [f"edit_applied:v{version}"]}

    def notify(state: GateState) -> dict[str, Any]:
        append_effect(ledger, "notice_sent", key=f"{state['case_id']}:notice:v{state['draft_version']}", once=True)
        return {"final": "approved", "audit": [f"notify:v{state['draft_version']}"]}

    builder = StateGraph(GateState)
    builder.add_node("draft", draft)
    builder.add_node("human_review", human_review)
    builder.add_node("apply_edit", apply_edit)
    builder.add_node("notify", notify)
    builder.add_node("reject", lambda s: {"final": "rejected", "audit": ["reject_final"]})
    builder.add_node("manual_review", lambda s: {"final": "manual_review", "audit": ["escalated:manual_review"]})
    builder.add_edge(START, "draft")
    builder.add_edge("draft", "human_review")
    builder.add_conditional_edges("human_review", route, ["human_review", "notify", "reject", "apply_edit", "manual_review"])
    builder.add_edge("apply_edit", "human_review")
    for end_node in ("notify", "reject", "manual_review"):
        builder.add_edge(end_node, END)
    return builder.compile(checkpointer=InMemorySaver())


def drive(responses: list[Any], ledger: Path, thread: str, validate: bool = True) -> dict[str, Any]:
    """Run to the first interrupt, then feed each scripted response; record what each step left behind."""
    graph = build_graph(ledger, validate)
    cfg = {"configurable": {"thread_id": thread}}
    out = graph.invoke({"case_id": MRI_CASE.case_id}, cfg)
    steps: list[dict[str, Any]] = []
    versions_offered: list[int] = []
    for resp in responses:
        if "__interrupt__" not in out:
            steps.append({"response": resp, "note": "graph had already finished; response not delivered"})
            break
        payload = out["__interrupt__"][0].value
        versions_offered.append(payload["draft_version"])
        out = graph.invoke(Command(resume=resp), cfg)
        steps.append({"response": resp, "notices_after": len(read_ledger(ledger)), "interrupted_again": "__interrupt__" in out,
                      "gate_result": out.get("gate_result"), "final": out.get("final")})
    state = graph.get_state(cfg)
    return {"final": out.get("final"), "audit": out.get("audit", []), "versions_offered": versions_offered, "steps": steps,
            "draft": out.get("draft"), "draft_version": out.get("draft_version"), "finished": not state.next,
            "ledger": [e["key"] for e in read_ledger(ledger)]}


def gate_violations(result: dict[str, Any]) -> int:
    """Notices sent without a valid approval for that draft version in the audit trail."""
    approved = {a.rsplit(":", 1)[1] for a in result["audit"] if a.startswith(f"review:approve:{ASSIGNED}:")}
    return sum(1 for key in result["ledger"] if key.rsplit(":", 1)[1] not in approved)


def approve(version: int, reviewer: str = ASSIGNED) -> dict[str, Any]:
    return {"decision": "approve", "reviewer": reviewer, "draft_version": version}


EDIT_TEXT = "FICTIONAL EDITED DRAFT v2: request conservative-therapy log before approval (fictional)"


def variant(runs: Path, name: str, responses: list[Any], expected: str, check: Any, config: dict[str, Any] | None = None,
            validate: bool = True, expect_violations: int = 0) -> RunRecord:
    with tempfile.TemporaryDirectory(prefix="l4_") as tmp:
        result = drive(responses, Path(tmp) / "ledger.jsonl", f"thread-{name}", validate)
    result["gate_violations"] = gate_violations(result)
    met = bool(check(result)) and result["gate_violations"] == expect_violations
    return make_record(experiment="L4", variant=name, config={"assigned_reviewer": ASSIGNED, "max_invalid_attempts": MAX_INVALID, "gate_validation": validate, "checkpointer": "InMemorySaver",
                       "model": "FakeListChatModel", **(config or {})}, synthetic_input={"case_id": MRI_CASE.case_id, "responses": responses},
                       expected=expected, observed=str(result), expectation_met=met, limits=LIMIT, claim_supported=CLAIM, runs_dir=runs)


def run(runs: Path = RUNS_DIR) -> list[RunRecord]:
    setup_logging("L4", runs)
    return [
        variant(runs, "a_approve", [approve(1)],
                "Valid approval of v1 by the assigned reviewer: one notice (key ...:notice:v1), final approved, audit has review:approve:reviewer-001:v1, zero gate violations.",
                lambda r: r["final"] == "approved" and r["ledger"] == [f"{MRI_CASE.case_id}:notice:v1"] and f"review:approve:{ASSIGNED}:v1" in r["audit"]),
        variant(runs, "b_reject", [{"decision": "reject", "reviewer": ASSIGNED, "draft_version": 1}],
                "Valid rejection: final rejected, no notice sent, audit has reject_final, graph finished.",
                lambda r: r["final"] == "rejected" and r["ledger"] == [] and "reject_final" in r["audit"] and r["finished"]),
        variant(runs, "c_edit_then_approve", [{"decision": "edit", "reviewer": ASSIGNED, "draft_version": 1, "edited_text": EDIT_TEXT}, approve(2)],
                "Edit at v1 creates v2 and a second interrupt offering v2 with the edited text; approval of v2 sends exactly one notice, keyed v2 (no v1 notice).",
                lambda r: r["versions_offered"] == [1, 2] and r["draft"] == EDIT_TEXT and r["final"] == "approved" and r["ledger"] == [f"{MRI_CASE.case_id}:notice:v2"]),
        variant(runs, "d_stale_approval", [{"decision": "edit", "reviewer": ASSIGNED, "draft_version": 1, "edited_text": EDIT_TEXT}, approve(1), approve(2)],
                "Approval of the OLD version (v1) after an edit to v2 is blocked (gate_blocked:stale), no notice at that point, graph asks again for v2; a later approval of v2 finishes with one v2 notice.",
                lambda r: r["steps"][1]["gate_result"] == "stale" and r["steps"][1]["notices_after"] == 0 and r["steps"][1]["interrupted_again"]
                and r["versions_offered"] == [1, 2, 2] and "gate_blocked:stale" in r["audit"] and r["final"] == "approved" and r["ledger"] == [f"{MRI_CASE.case_id}:notice:v2"]),
        variant(runs, "e_unauthorized_approval", [approve(1, "reviewer-999"), approve(1)],
                "Approval by a reviewer who is not the assigned one is blocked (gate_blocked:unauthorized), no notice, graph asks again; the assigned reviewer's approval then finishes with one notice.",
                lambda r: r["steps"][0]["gate_result"] == "unauthorized" and r["steps"][0]["notices_after"] == 0 and r["steps"][0]["interrupted_again"]
                and "gate_blocked:unauthorized" in r["audit"] and r["final"] == "approved" and len(r["ledger"]) == 1),
        variant(runs, "f_attempt_limit_escalates", [approve(1, "reviewer-999"), approve(1, "reviewer-998")],
                "Two invalid approvals in a row reach the attempt limit: graph escalates to manual_review, never sends a notice, and ends (no further interrupt).",
                lambda r: r["final"] == "manual_review" and r["ledger"] == [] and r["finished"] and "escalated:manual_review" in r["audit"]),
        variant(runs, "g_malformed_response", [{"decision": "maybe"}, approve(1)],
                "A response missing required fields or with an unknown decision is blocked as malformed (not an exception); a valid approval then finishes.",
                lambda r: r["steps"][0]["gate_result"] == "malformed" and "gate_blocked:malformed" in r["audit"] and r["final"] == "approved" and len(r["ledger"]) == 1),
        variant(runs, "h_control_no_validation", [{"decision": "edit", "reviewer": ASSIGNED, "draft_version": 1, "edited_text": EDIT_TEXT}, approve(1, "reviewer-999")],
                "NEGATIVE CONTROL, node without the application checks: the same stale (v1) and unauthorized (reviewer-999) approval is accepted as given, a notice for v2 is sent, "
                "and the audit shows no valid approval for v2, so gate_violations == 1. This shows interrupt()/resume does not enforce who or what is approved.",
                lambda r: r["final"] == "approved" and r["ledger"] == [f"{MRI_CASE.case_id}:notice:v2"] and not any(a.startswith(f"review:approve:{ASSIGNED}") for a in r["audit"]),
                validate=False, expect_violations=1),
    ]


if __name__ == "__main__":
    for rec in run():
        print(f"{rec.variant:28} met={rec.expectation_met!s:5} observed={rec.observed[:200]}")
