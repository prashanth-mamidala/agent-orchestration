"""L1: state schema and reducers, including conflicting parallel updates.

Expectations are declared in each variant before the graph runs. Results support mechanism claims only.
Run from lab/:  .venv-l1l3/bin/python -m experiments.l1_state_reducers
"""
from __future__ import annotations

import operator
from pathlib import Path
from typing import Annotated, Any, TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.types import Overwrite

from experiments._common import RUNS_DIR, attempt, setup_logging
from pa_lab.fixtures import MRI_CASE
from pa_lab.reducers import CONFLICT, dedupe_append, resolve_authoritative
from pa_lab.runlog import RunRecord, make_record

LIMIT = "Synthetic two- and three-node graphs with deterministic nodes; proves mechanism behaviour in this pinned version only."
CLAIM = "Mechanism claim about LangGraph state-merge behaviour in the pinned version; no claim about clinical accuracy or real turnaround."
INPUT = {"case_id": MRI_CASE.case_id}


class PlainState(TypedDict, total=False):
    case_id: str
    eligibility: str


class EvidenceState(TypedDict, total=False):
    case_id: str
    evidence_ids: Annotated[list[str], dedupe_append]


class AuthState(TypedDict, total=False):
    case_id: str
    eligibility: Annotated[str, resolve_authoritative]
    status: str
    audit: Annotated[list[str], operator.add]


class NotesState(TypedDict, total=False):
    notes: Annotated[list[str], operator.add]


def _fan_out(state_type: type, nodes: dict[str, Any], *, sequential: bool = False) -> Any:
    builder = StateGraph(state_type)
    names = list(nodes)
    for name, fn in nodes.items():
        builder.add_node(name, fn)
    if sequential:
        builder.add_edge(START, names[0])
        for left, right in zip(names, names[1:]):
            builder.add_edge(left, right)
        builder.add_edge(names[-1], END)
    else:
        for name in names:
            builder.add_edge(START, name)
            builder.add_edge(name, END)
    return builder


def variant_sequential_no_reducer(runs: Path) -> RunRecord:
    expected = "Sequential writes to a key without a reducer: the later write replaces the earlier (docs, S3-09). Final eligibility == 'unknown'."
    graph = _fan_out(PlainState, {
        "elig_a": lambda s: {"eligibility": "eligible"},
        "elig_b": lambda s: {"eligibility": "unknown"},
    }, sequential=True).compile()
    status, out = attempt(lambda: graph.invoke(INPUT))
    observed = f"{status}: {out}"
    met = status == "ok" and out.get("eligibility") == "unknown"
    return make_record(experiment="L1", variant="a1_sequential_no_reducer", config={"reducer": None, "topology": "sequential"},
                       synthetic_input=INPUT, expected=expected, observed=observed, expectation_met=met, limits=LIMIT, claim_supported=CLAIM, runs_dir=runs)


def variant_parallel_no_reducer(runs: Path) -> RunRecord:
    expected = ("Two parallel nodes write different values to the same key with no reducer. Docs passages read say only 'replace' (S3-09); "
                "prior knowledge of LangGraph channels predicts InvalidUpdateError. Predicted: InvalidUpdateError.")
    graph = _fan_out(PlainState, {
        "elig_a": lambda s: {"eligibility": "eligible"},
        "elig_b": lambda s: {"eligibility": "unknown"},
    }).compile()
    status, out = attempt(lambda: graph.invoke(INPUT))
    observed = f"{status}: {out}"
    met = status == "error" and "InvalidUpdateError" in str(out)
    return make_record(experiment="L1", variant="a2_parallel_no_reducer", config={"reducer": None, "topology": "parallel fan-out from START"},
                       synthetic_input=INPUT, expected=expected, observed=observed, expectation_met=met, limits=LIMIT, claim_supported=CLAIM, runs_dir=runs)


def variant_parallel_reducer_merge(runs: Path) -> RunRecord:
    expected = "Two parallel evidence nodes append overlapping IDs through dedupe_append. Final set == {EV-NOTE, EV-IMAGING-ORDER, EV-PT-LOG}, no duplicates. Order is recorded, not predicted."
    graph = _fan_out(EvidenceState, {
        "policy_evidence": lambda s: {"evidence_ids": ["EV-NOTE", "EV-IMAGING-ORDER"]},
        "clinical_evidence": lambda s: {"evidence_ids": ["EV-NOTE", "EV-PT-LOG"]},
    }).compile()
    status, out = attempt(lambda: graph.invoke(INPUT))
    ids = out.get("evidence_ids", []) if status == "ok" else []
    observed = f"{status}: evidence_ids={ids}"
    met = status == "ok" and sorted(ids) == sorted({"EV-NOTE", "EV-IMAGING-ORDER", "EV-PT-LOG"}) and len(ids) == len(set(ids))
    return make_record(experiment="L1", variant="b_parallel_reducer_merge", config={"reducer": "pa_lab.reducers.dedupe_append"},
                       synthetic_input=INPUT, expected=expected, observed=observed, expectation_met=met, limits=LIMIT, claim_supported=CLAIM, runs_dir=runs)


def variant_merge_order_stability(runs: Path, repeats: int = 10) -> RunRecord:
    expected = f"Merge order of parallel reducer updates is recorded over {repeats} identical runs. Predicted: one distinct ordering (deterministic scheduling); if more than one appears, the merge order must not be relied on."
    graph = _fan_out(EvidenceState, {
        "policy_evidence": lambda s: {"evidence_ids": ["EV-NOTE", "EV-IMAGING-ORDER"]},
        "clinical_evidence": lambda s: {"evidence_ids": ["EV-NOTE", "EV-PT-LOG"]},
    }).compile()
    orders = [tuple(graph.invoke(INPUT)["evidence_ids"]) for _ in range(repeats)]
    distinct = sorted(set(orders))
    observed = f"{len(distinct)} distinct ordering(s) in {repeats} runs: {distinct}"
    return make_record(experiment="L1", variant="b2_merge_order_stability", config={"repeats": repeats, "reducer": "pa_lab.reducers.dedupe_append"},
                       synthetic_input=INPUT, expected=expected, observed=observed, expectation_met=len(distinct) == 1,
                       limits=LIMIT + " Same process, same machine; says nothing about order across versions or under real concurrency.", claim_supported=CLAIM, runs_dir=runs)


def variant_authoritative_conflict_rule(runs: Path, logger: Any) -> RunRecord:
    expected = ("Application-defined conflict rule: contradictory authoritative eligibility values merge to CONFLICT (no silent overwrite); "
                "a gate node then sets status=manual_review and appends an audit entry; the conflict is also logged.")

    def gate(state: AuthState) -> dict[str, Any]:
        if state.get("eligibility") == CONFLICT:
            logger.warning("conflict on eligibility for %s -> manual_review", state.get("case_id"))
            return {"status": "manual_review", "audit": ["eligibility conflict: routed to manual review"]}
        return {"status": "auto"}

    builder = StateGraph(AuthState)
    builder.add_node("elig_a", lambda s: {"eligibility": "eligible"})
    builder.add_node("elig_b", lambda s: {"eligibility": "unknown"})
    builder.add_node("gate", gate)
    builder.add_edge(START, "elig_a")
    builder.add_edge(START, "elig_b")
    builder.add_edge(["elig_a", "elig_b"], "gate")
    builder.add_edge("gate", END)
    status, out = attempt(lambda: builder.compile().invoke(INPUT))
    observed = f"{status}: {out}"
    met = status == "ok" and out.get("eligibility") == CONFLICT and out.get("status") == "manual_review" and bool(out.get("audit"))
    return make_record(experiment="L1", variant="c_authoritative_conflict_rule", config={"reducer": "pa_lab.reducers.resolve_authoritative", "log": "runs/L1.log"},
                       synthetic_input=INPUT, expected=expected, observed=observed, expectation_met=met, limits=LIMIT, claim_supported=CLAIM, runs_dir=runs)


def variant_two_overwrites(runs: Path) -> RunRecord:
    expected = "Two parallel nodes both return Overwrite for the same key in one super-step: InvalidUpdateError (docs, S3-10)."
    graph = _fan_out(NotesState, {
        "n1": lambda s: {"notes": Overwrite(["from n1"])},
        "n2": lambda s: {"notes": Overwrite(["from n2"])},
    }).compile()
    status, out = attempt(lambda: graph.invoke({}))
    observed = f"{status}: {out}"
    met = status == "error" and "InvalidUpdateError" in str(out)
    return make_record(experiment="L1", variant="d_two_overwrites", config={"reducer": "operator.add", "writes": "Overwrite x2"},
                       synthetic_input={"initial_state": "empty (no fields set)"}, expected=expected, observed=observed, expectation_met=met, limits=LIMIT, claim_supported=CLAIM, runs_dir=runs)


def variant_overwrite_vs_regular(runs: Path) -> RunRecord:
    expected = "One Overwrite plus one regular update on the same key in one super-step: docs say Overwrite discards the regular update, so notes == ['from overwrite'] (S3-10)."
    graph = _fan_out(NotesState, {
        "n_over": lambda s: {"notes": Overwrite(["from overwrite"])},
        "n_reg": lambda s: {"notes": ["from regular"]},
    }).compile()
    status, out = attempt(lambda: graph.invoke({}))
    observed = f"{status}: {out}"
    met = status == "ok" and out.get("notes") == ["from overwrite"]
    return make_record(experiment="L1", variant="e_overwrite_vs_regular", config={"reducer": "operator.add", "writes": "Overwrite + regular"},
                       synthetic_input={"initial_state": "empty (no fields set)"}, expected=expected, observed=observed, expectation_met=met, limits=LIMIT, claim_supported=CLAIM, runs_dir=runs)


def run(runs: Path = RUNS_DIR) -> list[RunRecord]:
    logger = setup_logging("L1", runs)
    return [
        variant_sequential_no_reducer(runs), variant_parallel_no_reducer(runs), variant_parallel_reducer_merge(runs), variant_merge_order_stability(runs),
        variant_authoritative_conflict_rule(runs, logger), variant_two_overwrites(runs), variant_overwrite_vs_regular(runs),
    ]


if __name__ == "__main__":
    for rec in run():
        print(f"{rec.variant:34} met={rec.expectation_met!s:5} observed={rec.observed[:160]}")
