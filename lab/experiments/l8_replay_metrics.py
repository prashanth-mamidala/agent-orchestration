"""L8: replay and evaluation. Replay from an earlier checkpoint; step count, latency, token-proxy use and route/output consistency over repeated runs.

Table 3 metrics measured here are MECHANISM metrics on one fixed synthetic case with a deterministic fake model. Latency values are local-machine elapsed times
of trivial nodes: they say nothing about real turnaround, cost or clinical accuracy. Cost is N/A (no billing, no API). Tokens are a whitespace proxy.
Expectations (routes, outputs, step counts, attempt counts) are declared in each variant before it runs; latency is recorded, not judged.
Run from lab/:  .venv-l1l3/bin/python -m experiments.l8_replay_metrics
"""
from __future__ import annotations

import asyncio
import json
import statistics
import tempfile
import time
from collections import Counter
from pathlib import Path
from typing import Any

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from experiments._common import RUNS_DIR, setup_logging
from experiments.l6_autogen_resume import build_team
from pa_lab.effects import read_ledger
from pa_lab.fixtures import DRAFT_TEXT, MRI_CASE
from pa_lab.pipeline import FaultPlan, build_pipeline, count_tokens
from pa_lab.runlog import RunRecord, make_record
from pa_lab.state_store import StateStore

REPEATS = 20
LIMIT = ("One fixed synthetic case, deterministic fake model, trivial in-process nodes, InMemorySaver, local machine. Latency is elapsed time of this lab's code only and says nothing about real "
         "turnaround; cost is N/A; tokens are a whitespace proxy; consistency here means the same stand-in code gives the same path or output, not clinical correctness.")
CLAIM = "Mechanism claim about replay, fork and run-to-run consistency in the pinned versions; not a performance, cost or accuracy claim."
APPROVE = {"decision": "approve", "reviewer": "reviewer-001"}


def stats_ms(seconds: list[float]) -> dict[str, float | int]:
    ms = sorted(s * 1000 for s in seconds)
    p95 = ms[min(len(ms) - 1, max(0, round(0.95 * len(ms)) - 1))]
    return {"n": len(ms), "mean_ms": round(statistics.mean(ms), 3), "median_ms": round(statistics.median(ms), 3), "p95_ms": round(p95, 3), "min_ms": round(ms[0], 3), "max_ms": round(ms[-1], 3)}


def ratio(num: int, den: int, unit: str = "runs") -> dict[str, Any]:
    return {"numerator": num, "denominator": den, "unit": unit, "value": round(num / den, 3) if den else None}


def rec(runs: Path, name: str, config: dict[str, Any], expected: str, observed: dict[str, Any], met: bool) -> RunRecord:
    return make_record(experiment="L8", variant=name, config={"repeats": REPEATS, "case": MRI_CASE.case_id, **config},
                       synthetic_input={"case_id": MRI_CASE.case_id, "approval": APPROVE}, expected=expected, observed=json.dumps(observed, default=str),
                       expectation_met=met, limits=LIMIT, claim_supported=CLAIM, runs_dir=runs)


def path_of(graph: Any, payload: Any, cfg: dict[str, Any]) -> tuple[list[str], float]:
    """Stream node updates; return the node path (an interrupt shows as '__interrupt__') and elapsed seconds."""
    start = time.perf_counter()
    names = [next(iter(chunk)) for chunk in graph.stream(payload, cfg, stream_mode="updates")]
    return names, time.perf_counter() - start


def ledger_count(ledger: Path, kind: str) -> int:
    return sum(1 for e in read_ledger(ledger) if e["kind"] == kind)


def v_a(runs: Path, tmp: Path) -> RunRecord:
    expected = (f"{REPEATS} runs of the same case to the gate, one thread each: the path is identical in all {REPEATS} (intake, eligibility, draft, __interrupt__ = 3 node steps plus the interrupt), "
                f"the draft text is identical in all {REPEATS}, the model is attempted {REPEATS} times, and the token proxy is constant. Latency is recorded only.")
    ledger, timings = tmp / "a.jsonl", []
    graph = build_pipeline(InMemorySaver(), ledger, FaultPlan(), timings=timings)
    paths, e2e, drafts = [], [], []
    for i in range(REPEATS):
        cfg = {"configurable": {"thread_id": f"a-{i}"}}
        names, secs = path_of(graph, {"case_id": MRI_CASE.case_id}, cfg)
        paths.append(tuple(names)); e2e.append(secs); drafts.append(graph.get_state(cfg).values["draft"])
    per_node = {n: stats_ms([t for name, t in timings if name == n]) for n in ("intake", "eligibility", "draft", "human_review")}
    modal = Counter(paths).most_common(1)[0]
    tokens = {count_tokens("draft", d) for d in drafts}
    met = modal[0] == ("intake", "eligibility", "draft", "__interrupt__") and modal[1] == REPEATS and len(set(drafts)) == 1 and ledger_count(ledger, "model_attempt") == REPEATS and len(tokens) == 1
    return rec(runs, "a_baseline_repeated_runs", {"model": "deterministic", "checkpointer": "InMemorySaver"}, expected,
               {"table3": {"route_consistency": ratio(modal[1], REPEATS), "output_consistency": ratio(Counter(drafts).most_common(1)[0][1], REPEATS), "step_count_node_steps": 3,
                           "end_to_end_latency": stats_ms(e2e), "node_latency": per_node, "tokens_proxy_per_run": sorted(tokens), "cost": "N/A (fake model, no billing)"},
                "modal_path": modal[0], "model_attempts": ledger_count(ledger, "model_attempt")}, bool(met))


def checkpoint_before(graph: Any, cfg: dict[str, Any], node: str) -> dict[str, Any]:
    return next(s.config for s in graph.get_state_history(cfg) if tuple(s.next) == (node,))


def v_b(runs: Path, tmp: Path) -> RunRecord:
    expected = (f"Replay {REPEATS} times from the checkpoint taken before the draft step (deterministic model): each replay re-executes only draft and reaches the same interrupt (path ['draft','__interrupt__'], "
                f"2 steps); intake and eligibility are NOT re-executed; the replayed draft equals the original; the model is attempted 1 + {REPEATS} times in total (replay re-executes, it does not read a cache; S3-29).")
    ledger, timings = tmp / "b.jsonl", []
    graph = build_pipeline(InMemorySaver(), ledger, FaultPlan(), timings=timings)
    cfg = {"configurable": {"thread_id": "b"}}
    graph.invoke({"case_id": MRI_CASE.case_id}, cfg)
    original = graph.get_state(cfg).values["draft"]
    cp = checkpoint_before(graph, cfg, "draft")
    timings.clear()
    paths, secs, drafts = [], [], []
    for _ in range(REPEATS):
        names, s = path_of(graph, None, cp)
        paths.append(tuple(names)); secs.append(s)
        drafts.append(next(h for h in graph.get_state_history(cfg) if h.values.get("draft") and tuple(h.next) == ("human_review",)).values["draft"])
    nodes_run = Counter(name for name, _ in timings)
    modal = Counter(paths).most_common(1)[0]
    met = modal[0] == ("draft", "__interrupt__") and modal[1] == REPEATS and set(drafts) == {original} and ledger_count(ledger, "model_attempt") == 1 + REPEATS \
        and "intake" not in nodes_run and "eligibility" not in nodes_run
    return rec(runs, "b_replay_from_checkpoint_deterministic_model", {"model": "deterministic", "replay_from": "checkpoint before draft"}, expected,
               {"table3": {"route_consistency": ratio(modal[1], REPEATS), "output_consistency_vs_original": ratio(sum(1 for d in drafts if d == original), REPEATS),
                           "step_count_per_replay": 1, "replay_latency": stats_ms(secs), "tokens_proxy_per_replay": count_tokens("draft", original), "cost": "N/A (fake model, no billing)"},
                "nodes_executed_during_replays": dict(nodes_run), "model_attempts_total": ledger_count(ledger, "model_attempt")}, bool(met))


def v_c(runs: Path, tmp: Path) -> RunRecord:
    expected = ("Replay with a model stand-in whose output changes on every call (a stand-in for a live nondeterministic model): the replayed draft DIFFERS from the original (S3-28), the path is the same, "
                "and the earlier checkpoint's recorded state is unchanged by the replay. Recorded state is stable; re-executed output is not.")
    ledger = tmp / "c.jsonl"
    graph = build_pipeline(InMemorySaver(), ledger, FaultPlan(), varying=True)
    cfg = {"configurable": {"thread_id": "c"}}
    graph.invoke({"case_id": MRI_CASE.case_id}, cfg)
    original = graph.get_state(cfg).values["draft"]
    cp = checkpoint_before(graph, cfg, "draft")
    snapshot_before = graph.get_state(cp).values
    names, _ = path_of(graph, None, cp)
    replayed = graph.get_state(cfg).values["draft"]
    snapshot_after = graph.get_state(cp).values
    met = replayed != original and names == ["draft", "__interrupt__"] and snapshot_before == snapshot_after
    return rec(runs, "c_replay_with_varying_model_differs", {"model": "varying stand-in (output depends on call count)"}, expected,
               {"original_draft": original, "replayed_draft": replayed, "replay_path": names, "earlier_checkpoint_unchanged": snapshot_before == snapshot_after,
                "route_consistency_original_vs_replay": ratio(1 if names[-1] == "__interrupt__" else 0, 1, "replays")}, bool(met))


def v_d(runs: Path, tmp: Path) -> RunRecord:
    expected = "Replay from the FINAL checkpoint of a completed case is a no-op (S3-29): zero node steps, the model-attempt and notice counts do not change."
    ledger = tmp / "d.jsonl"
    graph = build_pipeline(InMemorySaver(), ledger, FaultPlan())
    cfg = {"configurable": {"thread_id": "d"}}
    graph.invoke({"case_id": MRI_CASE.case_id}, cfg)
    graph.invoke(Command(resume=APPROVE), cfg)
    final_cfg = graph.get_state(cfg).config
    before = (ledger_count(ledger, "model_attempt"), ledger_count(ledger, "notice_sent"), ledger_count(ledger, "notice_attempt"))
    names, _ = path_of(graph, None, final_cfg)
    after = (ledger_count(ledger, "model_attempt"), ledger_count(ledger, "notice_sent"), ledger_count(ledger, "notice_attempt"))
    met = names == [] and before == after
    return rec(runs, "d_replay_from_final_checkpoint_is_noop", {"replay_from": "final checkpoint"}, expected, {"steps": len(names), "ledger_before": before, "ledger_after": after}, bool(met))


def v_e(runs: Path, tmp: Path) -> RunRecord:
    expected = ("Fork (counterfactual branch): update the checkpoint before draft so eligibility is 'unknown (fork)', then resume. The branch routes to manual_review without calling the model again; "
                "every checkpoint of the original branch is still present, so the original run remains reconstructable. A fork is a new case history, not a replay.")
    ledger = tmp / "e.jsonl"
    graph = build_pipeline(InMemorySaver(), ledger, FaultPlan())
    cfg = {"configurable": {"thread_id": "e"}}
    graph.invoke({"case_id": MRI_CASE.case_id}, cfg)
    ids_before = {s.config["configurable"]["checkpoint_id"] for s in graph.get_state_history(cfg)}
    attempts_before = ledger_count(ledger, "model_attempt")
    cp = checkpoint_before(graph, cfg, "draft")
    fork_cfg = graph.update_state(cp, {"eligibility": "unknown (fork)"}, as_node="eligibility")
    names, _ = path_of(graph, None, fork_cfg)
    ids_after = {s.config["configurable"]["checkpoint_id"] for s in graph.get_state_history(cfg)}
    met = bool(names == ["manual_review"] and ids_before <= ids_after and ledger_count(ledger, "model_attempt") == attempts_before)
    return rec(runs, "e_fork_counterfactual_branch", {"fork": "eligibility set to 'unknown (fork)' at the checkpoint before draft"}, expected,
               {"fork_path": names, "original_checkpoints_still_present": ids_before <= ids_after, "checkpoints_before": len(ids_before), "checkpoints_after": len(ids_after),
                "model_attempts_unchanged": ledger_count(ledger, "model_attempt") == attempts_before}, met)


async def autogen_replays(tmp: Path) -> dict[str, Any]:
    ledger, store = tmp / "f.jsonl", StateStore(tmp / "f.sqlite")
    team = build_team(ledger, stepwise=True)
    result = await team.run(task=f"start case {MRI_CASE.case_id}")
    for _ in range(10):
        store.save("f", "+".join(m.source for m in result.messages), await team.save_state())
        if "AWAITING_REVIEW" in str(result.stop_reason):
            break
        result = await team.run()
    paths, secs, load_secs, drafts = [], [], [], []
    base_calls = sum(1 for e in read_ledger(ledger) if e["kind"] == "model_call")
    for _ in range(10):
        replay = build_team(ledger)
        t0 = time.perf_counter()
        await replay.load_state(store.get("f", 3)[1])
        t1 = time.perf_counter()
        out = await replay.run()
        secs.append(time.perf_counter() - t1); load_secs.append(t1 - t0)
        paths.append(tuple(m.source for m in out.messages)); drafts.append(out.messages[0].to_text())
    return {"paths": paths, "secs": secs, "load_secs": load_secs, "drafts": drafts, "base_calls": base_calls,
            "total_calls": sum(1 for e in read_ledger(ledger) if e["kind"] == "model_call")}


def v_f(runs: Path, tmp: Path) -> RunRecord:
    expected = ("AutoGen 0.7.5 counterpart (application-built checkpoints from L6): 10 replays from the checkpoint taken after eligibility each re-execute draft then stop at the gate "
                "(path ['draft','review_gate'], 2 messages), outputs identical across replays, and the model is attempted once per replay (1 + 10 in total). Same fixture, same stand-in model; "
                "implementation effort (36 application-written persistence lines, L6 c) is reported separately from these runtime numbers.")
    d = asyncio.run(autogen_replays(tmp))
    modal = Counter(d["paths"]).most_common(1)[0]
    met = modal[0] == ("draft", "review_gate") and modal[1] == 10 and len(set(d["drafts"])) == 1 and d["total_calls"] == d["base_calls"] + 10
    return rec(runs, "f_autogen_replay_from_application_checkpoint", {"framework": "autogen-agentchat 0.7.5", "team": "RoundRobinGroupChat", "repeats": 10, "replay_from": "application checkpoint 3"}, expected,
               {"table3": {"route_consistency": ratio(modal[1], 10), "output_consistency": ratio(Counter(d["drafts"]).most_common(1)[0][1], 10), "step_count_per_replay": 2,
                           "run_latency": stats_ms(d["secs"]), "load_state_latency": stats_ms(d["load_secs"]), "tokens_proxy_per_replay": count_tokens("draft", DRAFT_TEXT), "cost": "N/A (replay client, no billing)"},
                "model_calls_before_replays": d["base_calls"], "model_calls_total": d["total_calls"]}, bool(met))


def run(runs: Path = RUNS_DIR) -> list[RunRecord]:
    setup_logging("L8", runs)
    with tempfile.TemporaryDirectory(prefix="l8_") as tmpdir:
        tmp = Path(tmpdir)
        return [fn(runs, tmp) for fn in (v_a, v_b, v_c, v_d, v_e, v_f)]


if __name__ == "__main__":
    for r in run():
        print(f"{r.variant:48} met={r.expectation_met!s:5} observed={r.observed[:230]}")
