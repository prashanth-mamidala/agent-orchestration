"""L2: checkpoint and resume by thread identity, including a real process restart.

Graph: intake -> eligibility -> draft (fake deterministic model) -> human_review (one interrupt) -> notify.
Side effects go to a JSON-lines ledger outside the graph so repeats are countable.
Run from lab/:  .venv-l1l3/bin/python -m experiments.l2_checkpoint_resume
Phases (used by the driver in separate OS processes): --phase start|resume|probe
"""
from __future__ import annotations

import argparse
import json
import operator
import os
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Annotated, Any, TypedDict

from langchain_core.language_models.fake_chat_models import FakeListChatModel
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

from experiments._common import RUNS_DIR, setup_logging
from pa_lab.effects import append_effect, read_ledger
from pa_lab.fixtures import DRAFT_TEXT, MRI_CASE
from pa_lab.runlog import RunRecord, make_record

LIMIT = "Single synthetic case, SQLite file backend and in-memory backend, local machine; says nothing about Postgres, scale or real latency."
CLAIM = "Mechanism claim about resume, thread identity and re-execution in the pinned version; not evidence of production durability."
RESUME_VALUE = {"decision": "approve", "reviewer": "reviewer-001", "draft_version": 1}
LAB_ROOT = Path(__file__).resolve().parent.parent


class CaseState(TypedDict, total=False):
    case_id: str
    eligibility: str
    draft: str
    draft_version: int
    reviewer_decision: str
    final: str
    audit: Annotated[list[str], operator.add]


def build_graph(checkpointer: Any, ledger: Path) -> Any:
    model = FakeListChatModel(responses=[DRAFT_TEXT])

    def intake(state: CaseState) -> dict[str, Any]:
        return {"case_id": MRI_CASE.case_id, "audit": ["intake"]}

    def eligibility(state: CaseState) -> dict[str, Any]:
        return {"eligibility": "eligible (fixture)", "audit": ["eligibility"]}

    def draft(state: CaseState) -> dict[str, Any]:
        append_effect(ledger, "model_call")
        return {"draft": model.invoke("draft").content, "draft_version": 1, "audit": ["draft"]}

    def human_review(state: CaseState) -> dict[str, Any]:
        # Code before interrupt() runs again on resume (docs, S3-24). One effect is deliberately non-idempotent, one keyed.
        append_effect(ledger, "review_ticket_NONIDEMPOTENT")
        append_effect(ledger, "review_ticket_keyed", key=f"{state['case_id']}:review-ticket:v{state['draft_version']}", once=True)
        response = interrupt({"draft": state["draft"], "draft_version": state["draft_version"]})
        return {"reviewer_decision": response["decision"], "audit": [f"review:{response['decision']}:{response['reviewer']}"]}

    def notify(state: CaseState) -> dict[str, Any]:
        append_effect(ledger, "notice_sent", key=f"{state['case_id']}:notice:v{state['draft_version']}", once=True)
        return {"final": "approved" if state["reviewer_decision"] == "approve" else "returned", "audit": ["notify"]}

    builder = StateGraph(CaseState)
    for name, fn in (("intake", intake), ("eligibility", eligibility), ("draft", draft), ("human_review", human_review), ("notify", notify)):
        builder.add_node(name, fn)
    builder.add_edge(START, "intake")
    for left, right in (("intake", "eligibility"), ("eligibility", "draft"), ("draft", "human_review"), ("human_review", "notify")):
        builder.add_edge(left, right)
    builder.add_edge("notify", END)
    return builder.compile(checkpointer=checkpointer)


def open_saver(backend: str, db: Path) -> Any:
    if backend == "sqlite":
        return SqliteSaver(sqlite3.connect(str(db), check_same_thread=False))
    return InMemorySaver()


def snapshot(graph: Any, cfg: dict[str, Any]) -> dict[str, Any]:
    state = graph.get_state(cfg)
    history = list(graph.get_state_history(cfg))
    return {
        "pid": os.getpid(), "next": list(state.next), "values_keys": sorted(state.values),
        "audit": state.values.get("audit", []), "n_checkpoints": len(history),
        "checkpoint_ids": [h.config["configurable"]["checkpoint_id"] for h in history],
    }


def phase(name: str, backend: str, db: Path, thread: str, ledger: Path) -> dict[str, Any]:
    graph = build_graph(open_saver(backend, db), ledger)
    cfg = {"configurable": {"thread_id": thread}}
    out: dict[str, Any] = {"phase": name, "pid": os.getpid()}
    if name == "start":
        result = graph.invoke({"case_id": MRI_CASE.case_id}, cfg)
        out["interrupted"] = "__interrupt__" in result
    elif name == "resume":
        out["before"] = snapshot(graph, cfg)
        result = graph.invoke(Command(resume=RESUME_VALUE), cfg)
        out["final"] = result.get("final")
    out["after"] = snapshot(graph, cfg)
    return out


def call_phase(name: str, backend: str, db: Path, thread: str, ledger: Path) -> dict[str, Any]:
    cmd = [sys.executable, "-m", "experiments.l2_checkpoint_resume", "--phase", name, "--backend", backend,
           "--db", str(db), "--thread", thread, "--ledger", str(ledger)]
    done = subprocess.run(cmd, cwd=LAB_ROOT, capture_output=True, text=True, timeout=120)
    if done.returncode != 0:
        return {"phase": name, "error": done.stderr[-400:]}
    return json.loads(done.stdout.strip().splitlines()[-1])


def variant_sqlite_restart(runs: Path, tmp: Path) -> RunRecord:
    expected = ("SQLite backend, two OS processes. Process 1 runs to the interrupt. Process 2 (new PID, new saver on the same file) sees next=['human_review'] "
                "with prior checkpoints intact, resumes, finishes. Model called once in total; keyed notice sent once; the non-idempotent ticket effect appears twice (re-execution).")
    db, ledger, thread = tmp / "case.sqlite", tmp / "ledger_a.jsonl", "thread-case-0001"
    p1 = call_phase("start", "sqlite", db, thread, ledger)
    p2 = call_phase("resume", "sqlite", db, thread, ledger)
    kinds = [e["kind"] for e in read_ledger(ledger)]
    ok = "error" not in p1 and "error" not in p2
    met = bool(ok and p1["pid"] != p2["pid"] and p1["interrupted"] and p1["after"]["next"] == ["human_review"]
               and p2["before"]["next"] == ["human_review"] and p2["before"]["audit"] == p1["after"]["audit"]
               and set(p1["after"]["checkpoint_ids"]) <= set(p2["after"]["checkpoint_ids"]) and p2["final"] == "approved"
               and kinds.count("model_call") == 1 and kinds.count("notice_sent") == 1 and kinds.count("review_ticket_keyed") == 1
               and kinds.count("review_ticket_NONIDEMPOTENT") == 2)
    observed = json.dumps({"p1": p1, "p2": p2, "ledger_kinds": kinds}, default=str)
    return make_record(experiment="L2", variant="a_sqlite_process_restart", config={"backend": "SqliteSaver (file)", "thread_id": thread, "durability": "default", "model": "FakeListChatModel"},
                       synthetic_input={"case_id": MRI_CASE.case_id, "resume_value": RESUME_VALUE}, expected=expected, observed=observed,
                       expectation_met=met, limits=LIMIT, claim_supported=CLAIM, runs_dir=runs)


def variant_other_thread(runs: Path, tmp: Path) -> RunRecord:
    expected = "A different thread_id on the same SQLite file sees no state (empty values, no next node): thread identity isolates cases."
    db, ledger = tmp / "case_b.sqlite", tmp / "ledger_b.jsonl"
    call_phase("start", "sqlite", db, "thread-case-0001", ledger)
    probe = call_phase("probe", "sqlite", db, "thread-OTHER", ledger)
    met = "error" not in probe and probe["after"]["values_keys"] == [] and probe["after"]["next"] == [] and probe["after"]["n_checkpoints"] == 0
    return make_record(experiment="L2", variant="b_other_thread_isolated", config={"backend": "SqliteSaver (file)", "probe_thread": "thread-OTHER"},
                       synthetic_input={"case_id": MRI_CASE.case_id}, expected=expected, observed=json.dumps(probe, default=str), expectation_met=met,
                       limits=LIMIT, claim_supported=CLAIM, runs_dir=runs)


def variant_inmemory_restart(runs: Path, tmp: Path) -> RunRecord:
    expected = "InMemorySaver does not survive a process restart: process 2 sees no state for the same thread_id."
    ledger = tmp / "ledger_c.jsonl"
    p1 = call_phase("start", "memory", tmp / "unused.sqlite", "thread-case-0001", ledger)
    p2 = call_phase("probe", "memory", tmp / "unused.sqlite", "thread-case-0001", ledger)
    met = "error" not in p1 and "error" not in p2 and p1["after"]["next"] == ["human_review"] and p2["after"]["values_keys"] == [] and p2["after"]["n_checkpoints"] == 0
    return make_record(experiment="L2", variant="c_inmemory_not_durable", config={"backend": "InMemorySaver", "thread_id": "thread-case-0001"},
                       synthetic_input={"case_id": MRI_CASE.case_id}, expected=expected, observed=json.dumps({"p1": p1, "p2": p2}, default=str), expectation_met=met,
                       limits=LIMIT, claim_supported=CLAIM, runs_dir=runs)


def run(runs: Path = RUNS_DIR) -> list[RunRecord]:
    setup_logging("L2", runs)
    with tempfile.TemporaryDirectory(prefix="l2_") as tmpdir:
        tmp = Path(tmpdir)
        return [variant_sqlite_restart(runs, tmp), variant_other_thread(runs, tmp), variant_inmemory_restart(runs, tmp)]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--phase", choices=["start", "resume", "probe"])
    parser.add_argument("--backend", default="sqlite")
    parser.add_argument("--db", default="")
    parser.add_argument("--thread", default="thread-case-0001")
    parser.add_argument("--ledger", default="")
    args = parser.parse_args()
    if args.phase:
        print(json.dumps(phase(args.phase, args.backend, Path(args.db), args.thread, Path(args.ledger)), default=str))
        return
    for rec in run():
        print(f"{rec.variant:28} met={rec.expectation_met!s:5} -> {rec.log_location}")


if __name__ == "__main__":
    main()
