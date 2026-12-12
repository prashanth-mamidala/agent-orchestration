"""Shared LangGraph pipeline with injectable faults, used by L7 (failure injection) and L8 (replay and metrics).

intake -> eligibility -> (draft | manual_review) -> human_review (one interrupt) -> notify.  Everything is synthetic and deterministic.
"""
from __future__ import annotations

import json
import operator
import os
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, Any, TypedDict

from langchain_core.language_models.fake_chat_models import FakeListChatModel
from langgraph.errors import NodeError
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, RetryPolicy, interrupt

from pa_lab.effects import append_effect, read_ledger
from pa_lab.fixtures import DRAFT_TEXT, MRI_CASE


class ToolUnavailable(Exception):
    """Not in LangGraph's default no-retry list, so the default retry policy retries it."""


class ModelUnavailable(Exception):
    """Same: retryable by default."""


@dataclass(frozen=True)
class FaultPlan:
    point: str | None = None   # eligibility | draft | notify_before_effect | notify_after_effect | parallel_b
    kind: str = "retryable"    # retryable | nonretryable | crash
    times: int = 0             # how many calls at this point fail (counted across processes via the counter file)
    counter: Path | None = None


def _bump(counter: Path, point: str) -> int:
    data = json.loads(counter.read_text()) if counter.exists() else {}
    data[point] = data.get(point, 0) + 1
    counter.write_text(json.dumps(data))
    return int(data[point])


def maybe_fail(plan: FaultPlan, point: str) -> None:
    if plan.point != point or plan.times <= 0 or plan.counter is None:
        return
    if _bump(plan.counter, point) > plan.times:
        return
    if plan.kind == "crash":
        os._exit(137)  # hard kill: no cleanup, no checkpoint write for the running step
    if plan.kind == "nonretryable":
        raise RuntimeError(f"injected non-retryable failure at {point}")
    raise (ModelUnavailable if point == "draft" else ToolUnavailable)(f"injected retryable failure at {point}")


class StandInModel:
    """Fake deterministic model. varying=True makes each call differ (a deterministic stand-in for a nondeterministic live model)."""

    def __init__(self, ledger: Path, plan: FaultPlan, varying: bool = False) -> None:
        self._llm = FakeListChatModel(responses=[DRAFT_TEXT])
        self._ledger, self._plan, self._varying = ledger, plan, varying

    def draft(self, prompt: str) -> str:
        append_effect(self._ledger, "model_attempt")
        maybe_fail(self._plan, "draft")
        text = self._llm.invoke(prompt).content
        if self._varying:
            text = f"{text} [variant #{sum(1 for e in read_ledger(self._ledger) if e['kind'] == 'model_attempt')}]"
        return text


def count_tokens(*texts: str) -> int:
    """Whitespace-token proxy. No real tokenizer or billing is involved."""
    return sum(len(t.split()) for t in texts)


class PipeState(TypedDict, total=False):
    case_id: str
    eligibility: str
    draft: str
    draft_version: int
    reviewer_decision: str
    final: str
    error: str
    audit: Annotated[list[str], operator.add]


def build_pipeline(checkpointer: Any, ledger: Path, plan: FaultPlan | None = None, *, retry_attempts: int = 0, handler: bool = False,
                   varying: bool = False, timings: list[tuple[str, float]] | None = None) -> Any:
    plan = plan or FaultPlan()
    model = StandInModel(ledger, plan, varying)

    def timed(name: str, fn: Callable[..., Any]) -> Callable[..., Any]:
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            start = time.perf_counter()
            try:
                return fn(*args, **kwargs)
            finally:
                if timings is not None:
                    timings.append((name, time.perf_counter() - start))
        wrapper.__name__ = name
        return wrapper

    def intake(state: PipeState) -> dict[str, Any]:
        return {"case_id": MRI_CASE.case_id, "audit": ["intake"]}

    def eligibility(state: PipeState) -> dict[str, Any]:
        maybe_fail(plan, "eligibility")
        return {"eligibility": "eligible (fixture)", "audit": ["eligibility"]}

    def route_after_eligibility(state: PipeState) -> str:
        return "manual_review" if state.get("error") or str(state.get("eligibility", "")).startswith("unknown") else "draft"

    def draft(state: PipeState) -> dict[str, Any]:
        return {"draft": model.draft("draft"), "draft_version": 1, "audit": ["draft:v1"]}

    def human_review(state: PipeState) -> dict[str, Any]:
        response = interrupt({"draft": state["draft"], "draft_version": state["draft_version"]})
        return {"reviewer_decision": response["decision"], "audit": [f"review:{response['decision']}:{response['reviewer']}"]}

    def notify(state: PipeState) -> dict[str, Any]:
        maybe_fail(plan, "notify_before_effect")
        append_effect(ledger, "notice_attempt")
        append_effect(ledger, "notice_sent", key=f"{state['case_id']}:notice:v{state['draft_version']}", once=True)
        maybe_fail(plan, "notify_after_effect")
        return {"final": "approved", "audit": ["notify"]}

    def manual_review(state: PipeState) -> dict[str, Any]:
        return {"final": "manual_review", "audit": [f"escalated:manual_review:{state.get('error') or state.get('eligibility') or 'unspecified'}"]}

    def on_error(state: PipeState, error: NodeError) -> Command:
        tag = f"{error.node}:{type(error.error).__name__}"
        return Command(update={"error": tag, "audit": [f"error_handler:{tag}"]}, goto="manual_review")

    retry = RetryPolicy(max_attempts=retry_attempts, initial_interval=0.01, jitter=False) if retry_attempts > 1 else None
    guard = {"retry_policy": retry, **({"error_handler": on_error} if handler else {})}
    builder = StateGraph(PipeState)
    builder.add_node("intake", timed("intake", intake))
    builder.add_node("eligibility", timed("eligibility", eligibility), **guard)
    builder.add_node("draft", timed("draft", draft), **guard)
    builder.add_node("human_review", timed("human_review", human_review))
    builder.add_node("notify", timed("notify", notify))
    builder.add_node("manual_review", timed("manual_review", manual_review))
    builder.add_edge(START, "intake")
    builder.add_edge("intake", "eligibility")
    builder.add_conditional_edges("eligibility", route_after_eligibility, {"draft": "draft", "manual_review": "manual_review"})
    builder.add_edge("draft", "human_review")
    builder.add_edge("human_review", "notify")
    builder.add_edge("notify", END)
    builder.add_edge("manual_review", END)
    return builder.compile(checkpointer=checkpointer)
