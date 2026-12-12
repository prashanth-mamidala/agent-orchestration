"""L7: failure injection. A node exception, a model failure and a mid-run process crash, each expected to end in manual review (never a silent approval)
with the case state intact and no duplicate notice. Also: LangGraph pending writes (S3-15), retry/error-handler order (S3-30), durability modes (S3-16).

Expectations are declared in each variant before it runs. Results support mechanism claims only.
Run from lab/:  .venv-l1l3/bin/python -m experiments.l7_failure_injection
Phases (separate OS processes, SQLite file): --phase start|resume|recover
"""
from __future__ import annotations

import argparse
import json
import operator
import sqlite3
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path
from typing import Annotated, Any, TypedDict

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command

from experiments._common import RUNS_DIR, attempt, setup_logging
from pa_lab.effects import append_effect, read_ledger
from pa_lab.fixtures import MRI_CASE
from pa_lab.pipeline import FaultPlan, ToolUnavailable, build_pipeline
from pa_lab.runlog import RunRecord, make_record

LAB_ROOT = Path(__file__).resolve().parent.parent
LIMIT = ("Synthetic pipeline, injected faults, local machine, SQLite file or in-memory checkpointer, deterministic stand-in model. Says nothing about real tool or model "
         "failure rates, other backends, or what a regulator would accept as a fallback.")
CLAIM = "Mechanism claim about failure handling, state intactness and effect duplication in the pinned version; fallbacks to manual review are this lab's application policy."
APPROVE = {"decision": "approve", "reviewer": "reviewer-001"}
CFG = {"configurable": {"thread_id": "thread-fail"}}


def kinds(ledger: Path) -> Counter[str]:
    return Counter(e["kind"] for e in read_ledger(ledger))


def counts(counter: Path) -> dict[str, int]:
    return json.loads(counter.read_text()) if counter.exists() else {}


def rec(runs: Path, name: str, config: dict[str, Any], expected: str, observed: dict[str, Any], met: bool | None, inp: dict[str, Any] | None = None) -> RunRecord:
    return make_record(experiment="L7", variant=name, config=config, synthetic_input=inp or {"case_id": MRI_CASE.case_id, "approval": APPROVE},
                       expected=expected, observed=json.dumps(observed, default=str), expectation_met=met, limits=LIMIT, claim_supported=CLAIM, runs_dir=runs)


def escalate(graph: Any, cfg: dict[str, Any], reason: str, durability: str = "sync") -> dict[str, Any]:
    """Application policy: mark an error and re-enter the graph after the eligibility node so routing sends the case to manual review."""
    graph.update_state(cfg, {"error": reason, "audit": [f"escalated:app:{reason}"]}, as_node="eligibility")
    return graph.invoke(None, cfg, durability=durability)


def inproc(tmp: Path, name: str, plan: FaultPlan, **opts: Any) -> tuple[Any, Path, Path]:
    ledger, counter = tmp / f"{name}.jsonl", tmp / f"{name}.counter"
    plan = FaultPlan(plan.point, plan.kind, plan.times, counter)
    return build_pipeline(InMemorySaver(), ledger, plan, **opts), ledger, counter


def v_a1(runs: Path, tmp: Path) -> RunRecord:
    expected = ("Uncaught node exception, no handler. RuntimeError is in LangGraph's default no-retry list, so a retry policy does not retry it (1 attempt). The run raises; "
                "get_state shows the case state intact (audit ['intake'], eligibility pending); the application escalates and the case ends in manual_review with no draft call and no notice.")
    graph, ledger, counter = inproc(tmp, "a1", FaultPlan("eligibility", "nonretryable", 99), retry_attempts=3)
    status, out = attempt(lambda: graph.invoke({"case_id": MRI_CASE.case_id}, CFG))
    snap = graph.get_state(CFG)
    final = escalate(graph, CFG, "RuntimeError at eligibility")
    k = kinds(ledger)
    met = status == "error" and "RuntimeError" in str(out) and counts(counter).get("eligibility") == 1 and snap.values.get("audit") == ["intake"] \
        and list(snap.next) == ["eligibility"] and final.get("final") == "manual_review" and k["model_attempt"] == 0 and k["notice_sent"] == 0
    return rec(runs, "a1_node_exception_uncaught_escalated", {"fault": "RuntimeError", "retry_policy": "max_attempts=3", "handler": False},
               expected, {"raised": out if status == "error" else None, "eligibility_attempts": counts(counter).get("eligibility"), "state_after_failure": {"audit": snap.values.get("audit"), "next": list(snap.next)},
                          "final": final.get("final"), "audit": final.get("audit"), "ledger": dict(k)}, bool(met))


def v_a2(runs: Path, tmp: Path) -> RunRecord:
    expected = "A retryable failure (ToolUnavailable) twice, retry policy of 3 attempts: the node succeeds on the third attempt (3 attempts counted) and the run reaches the human gate with no escalation."
    graph, ledger, counter = inproc(tmp, "a2", FaultPlan("eligibility", "retryable", 2), retry_attempts=3)
    out = graph.invoke({"case_id": MRI_CASE.case_id}, CFG)
    snap = graph.get_state(CFG)
    met = counts(counter).get("eligibility") == 3 and "__interrupt__" in out and list(snap.next) == ["human_review"] and snap.values.get("audit") == ["intake", "eligibility", "draft:v1"]
    return rec(runs, "a2_retryable_failure_recovers", {"fault": "ToolUnavailable x2", "retry_policy": "max_attempts=3"}, expected,
               {"eligibility_attempts": counts(counter).get("eligibility"), "next": list(snap.next), "audit": snap.values.get("audit")}, bool(met))


def v_a3(runs: Path, tmp: Path) -> RunRecord:
    expected = ("A retryable failure that never clears, 2 attempts, error handler configured: after the second attempt the handler runs (S3-30) and routes to manual_review inside the same run: "
                "no exception reaches the caller, audit keeps ['intake'] plus an error_handler entry, no draft call, no notice.")
    graph, ledger, counter = inproc(tmp, "a3", FaultPlan("eligibility", "retryable", 99), retry_attempts=2, handler=True)
    out = graph.invoke({"case_id": MRI_CASE.case_id}, CFG)
    k = kinds(ledger)
    met = out.get("final") == "manual_review" and counts(counter).get("eligibility") == 2 and out["audit"][0] == "intake" \
        and "error_handler:eligibility:ToolUnavailable" in out["audit"] and k["model_attempt"] == 0 and k["notice_sent"] == 0
    return rec(runs, "a3_retries_exhausted_error_handler_to_manual_review", {"fault": "ToolUnavailable always", "retry_policy": "max_attempts=2", "handler": True},
               expected, {"final": out.get("final"), "audit": out.get("audit"), "eligibility_attempts": counts(counter).get("eligibility"), "ledger": dict(k)}, bool(met))


def v_a4(runs: Path, tmp: Path) -> RunRecord:
    expected = ("A non-retryable exception (RuntimeError) with a retry policy AND an error handler: no retry (1 attempt), the handler fires immediately and routes to manual_review.")
    graph, ledger, counter = inproc(tmp, "a4", FaultPlan("eligibility", "nonretryable", 99), retry_attempts=3, handler=True)
    out = graph.invoke({"case_id": MRI_CASE.case_id}, CFG)
    met = out.get("final") == "manual_review" and counts(counter).get("eligibility") == 1 and "error_handler:eligibility:RuntimeError" in out["audit"] and kinds(ledger)["notice_sent"] == 0
    return rec(runs, "a4_nonretryable_error_handler_fires_immediately", {"fault": "RuntimeError", "retry_policy": "max_attempts=3", "handler": True}, expected,
               {"final": out.get("final"), "audit": out.get("audit"), "eligibility_attempts": counts(counter).get("eligibility")}, bool(met))


def v_b1(runs: Path, tmp: Path) -> RunRecord:
    expected = "Model failure (ModelUnavailable) twice with a 3-attempt retry policy: the draft node succeeds on attempt 3 (3 model attempts counted), the draft is in state, and the run reaches the gate."
    graph, ledger, counter = inproc(tmp, "b1", FaultPlan("draft", "retryable", 2), retry_attempts=3)
    out = graph.invoke({"case_id": MRI_CASE.case_id}, CFG)
    snap = graph.get_state(CFG)
    met = kinds(ledger)["model_attempt"] == 3 and bool(snap.values.get("draft")) and list(snap.next) == ["human_review"]
    return rec(runs, "b1_model_failure_retry_recovers", {"fault": "ModelUnavailable x2", "retry_policy": "max_attempts=3"}, expected,
               {"model_attempts": kinds(ledger)["model_attempt"], "has_draft": bool(snap.values.get("draft")), "next": list(snap.next), "interrupted": "__interrupt__" in out}, bool(met))


def v_b2(runs: Path, tmp: Path) -> RunRecord:
    expected = ("Model failure that never clears, 2 attempts, handler: the case reaches manual_review inside the run; state keeps intake and eligibility, has NO draft field (no fabricated draft), "
                "2 model attempts, no notice.")
    graph, ledger, counter = inproc(tmp, "b2", FaultPlan("draft", "retryable", 99), retry_attempts=2, handler=True)
    out = graph.invoke({"case_id": MRI_CASE.case_id}, CFG)
    k = kinds(ledger)
    met = out.get("final") == "manual_review" and "draft" not in out and k["model_attempt"] == 2 and k["notice_sent"] == 0 \
        and out["audit"][:2] == ["intake", "eligibility"] and "error_handler:draft:ModelUnavailable" in out["audit"]
    return rec(runs, "b2_model_failure_permanent_handler_to_manual_review", {"fault": "ModelUnavailable always", "retry_policy": "max_attempts=2", "handler": True}, expected,
               {"final": out.get("final"), "has_draft": "draft" in out, "audit": out.get("audit"), "ledger": dict(k)}, bool(met))


def v_b3(runs: Path, tmp: Path) -> RunRecord:
    expected = ("Model failure with no retry policy and no handler: the run raises; state is intact with the draft step pending; the application's escalation (update_state as eligibility, then resume) "
                "reaches manual_review with no draft and no notice.")
    graph, ledger, counter = inproc(tmp, "b3", FaultPlan("draft", "retryable", 99))
    status, out = attempt(lambda: graph.invoke({"case_id": MRI_CASE.case_id}, CFG))
    snap = graph.get_state(CFG)
    final = escalate(graph, CFG, "ModelUnavailable at draft")
    met = status == "error" and "ModelUnavailable" in str(out) and list(snap.next) == ["draft"] and snap.values.get("audit") == ["intake", "eligibility"] \
        and final.get("final") == "manual_review" and "draft" not in final and kinds(ledger)["notice_sent"] == 0
    return rec(runs, "b3_model_failure_uncaught_escalated", {"fault": "ModelUnavailable always", "retry_policy": None, "handler": False}, expected,
               {"raised": out if status == "error" else None, "state_after_failure": {"audit": snap.values.get("audit"), "next": list(snap.next)}, "final": final.get("final"), "audit": final.get("audit")}, bool(met))


class ParState(TypedDict, total=False):
    ok: str
    flaky: str
    joined: str
    audit: Annotated[list[str], operator.add]


def v_d(runs: Path, tmp: Path) -> RunRecord:
    expected = ("Pending writes (S3-15): two parallel nodes in one super-step, one fails once. After the failure, a second invoke(None) re-runs ONLY the failed node: ok_branch runs once in total, "
                "flaky_branch twice, and the join then completes.")
    ledger, counter = tmp / "d.jsonl", tmp / "d.counter"
    plan = FaultPlan("parallel_b", "retryable", 1, counter)

    def ok_branch(s: ParState) -> dict[str, Any]:
        append_effect(ledger, "ok_branch_run")
        return {"ok": "done", "audit": ["ok_branch"]}

    def flaky_branch(s: ParState) -> dict[str, Any]:
        append_effect(ledger, "flaky_branch_run")
        from pa_lab.pipeline import _bump
        if _bump(counter, "parallel_b") <= plan.times:
            raise ToolUnavailable("injected at parallel_b")
        return {"flaky": "done", "audit": ["flaky_branch"]}

    builder = StateGraph(ParState)
    builder.add_node("ok_branch", ok_branch)
    builder.add_node("flaky_branch", flaky_branch)
    builder.add_node("join", lambda s: {"joined": "yes", "audit": ["join"]})
    builder.add_edge(START, "ok_branch")
    builder.add_edge(START, "flaky_branch")
    builder.add_edge(["ok_branch", "flaky_branch"], "join")
    builder.add_edge("join", END)
    graph = builder.compile(checkpointer=InMemorySaver())
    status, out = attempt(lambda: graph.invoke({}, CFG))
    snap = graph.get_state(CFG)
    final = graph.invoke(None, CFG)
    k = kinds(ledger)
    met = status == "error" and k["ok_branch_run"] == 1 and k["flaky_branch_run"] == 2 and final.get("joined") == "yes"
    return rec(runs, "d_pending_writes_successful_branch_not_rerun", {"fault": "ToolUnavailable once in flaky_branch", "retry_policy": None}, expected,
               {"first_run": out if status == "error" else "ok", "state_after_failure_next": list(snap.next), "ledger": dict(k), "final": final}, bool(met), {"graph": "ok_branch || flaky_branch -> join"})


def open_graph(db: Path, ledger: Path, plan: FaultPlan, **opts: Any) -> Any:
    return build_pipeline(SqliteSaver(sqlite3.connect(str(db), check_same_thread=False)), ledger, plan, **opts)


def phase(a: argparse.Namespace) -> dict[str, Any]:
    plan = FaultPlan(a.fail_point or None, a.fail_kind, a.fail_times, Path(a.counter) if a.counter else None)
    graph = open_graph(Path(a.db), Path(a.ledger), plan)
    dur = a.durability
    if a.phase == "start":
        out = graph.invoke({"case_id": MRI_CASE.case_id}, CFG, durability=dur)
        return {"interrupted": "__interrupt__" in out}
    if a.phase == "resume":
        out = graph.invoke(Command(resume=APPROVE), CFG, durability=dur)
        return {"final": out.get("final")}
    snap = graph.get_state(CFG)  # recover
    waiting_for_human = any(t.interrupts for t in snap.tasks)
    before = {"next": list(snap.next), "audit": snap.values.get("audit"), "has_draft": "draft" in snap.values, "reviewer_decision": snap.values.get("reviewer_decision"),
              "waiting_for_human": waiting_for_human}
    if not snap.next or waiting_for_human:
        return {"before": before, "action": "none", "final": snap.values.get("final")}
    if a.policy == "none":  # inspect only
        return {"before": before, "action": "inspect_only"}
    if a.policy == "manual":
        out = escalate(graph, CFG, "crash recovery: run did not complete", dur)
        return {"before": before, "action": "escalated_to_manual_review", "final": out.get("final"), "audit": out.get("audit")}
    out = graph.invoke(None, CFG, durability=dur)
    return {"before": before, "action": "auto_resumed", "final": out.get("final"), "audit": out.get("audit")}


def call(name: str, db: Path, ledger: Path, counter: Path, *, fail_point: str = "", fail_times: int = 0, durability: str = "sync", policy: str = "manual") -> tuple[int, dict[str, Any]]:
    cmd = [sys.executable, "-m", "experiments.l7_failure_injection", "--phase", name, "--db", str(db), "--ledger", str(ledger), "--counter", str(counter),
           "--fail-point", fail_point, "--fail-kind", "crash", "--fail-times", str(fail_times), "--durability", durability, "--policy", policy]
    done = subprocess.run(cmd, cwd=LAB_ROOT, capture_output=True, text=True, timeout=180)
    lines = done.stdout.strip().splitlines()
    return done.returncode, (json.loads(lines[-1]) if done.returncode == 0 and lines else {"stderr": done.stderr[-300:]})


def crash_case(tmp: Path, name: str) -> tuple[Path, Path, Path]:
    return tmp / f"{name}.sqlite", tmp / f"{name}.jsonl", tmp / f"{name}.counter"


def v_c1(runs: Path, tmp: Path) -> RunRecord:
    expected = ("Hard crash (exit 137) inside the draft node, durability='sync'. A new process finds the checkpoint through eligibility intact (audit ['intake','eligibility'], draft pending, not waiting for a human), "
                "applies the manual-review policy, and the case ends in manual_review: no draft, no notice.")
    db, ledger, counter = crash_case(tmp, "c1")
    rc1, _ = call("start", db, ledger, counter, fail_point="draft", fail_times=1)
    rc2, rec2 = call("recover", db, ledger, counter, policy="manual")
    k = kinds(ledger)
    b = rec2.get("before", {})
    met = rc1 == 137 and rc2 == 0 and b.get("audit") == ["intake", "eligibility"] and b.get("next") == ["draft"] and not b.get("waiting_for_human") \
        and rec2.get("final") == "manual_review" and k["notice_sent"] == 0 and not b.get("has_draft")
    return rec(runs, "c1_crash_in_draft_manual_review_fallback", {"fault": "os._exit(137) in draft", "durability": "sync", "recovery_policy": "manual"}, expected,
               {"exit_code_process_1": rc1, "recover": rec2, "ledger": dict(k)}, bool(met))


def v_c2(runs: Path, tmp: Path) -> RunRecord:
    expected = ("Hard crash in notify AFTER the keyed notice was recorded but before the step was checkpointed, durability='sync'. A new process finds notify pending with the approval and earlier audit intact; "
                "the manual-review policy ends the case in manual_review. Exactly ONE notice exists in the ledger (the fallback sends none), so there is no duplicate; the reviewer must reconcile that one notice already went out.")
    db, ledger, counter = crash_case(tmp, "c2")
    call("start", db, ledger, counter)
    rc1, _ = call("resume", db, ledger, counter, fail_point="notify_after_effect", fail_times=1)
    rc2, rec2 = call("recover", db, ledger, counter, policy="manual")
    k = kinds(ledger)
    b = rec2.get("before", {})
    met = rc1 == 137 and rc2 == 0 and b.get("next") == ["notify"] and b.get("reviewer_decision") == "approve" and "review:approve:reviewer-001" in (b.get("audit") or []) \
        and rec2.get("final") == "manual_review" and k["notice_sent"] == 1
    return rec(runs, "c2_crash_after_notice_effect_manual_review_fallback", {"fault": "os._exit(137) after the notice effect", "durability": "sync", "recovery_policy": "manual"}, expected,
               {"exit_code_resume_process": rc1, "recover": rec2, "ledger": dict(k)}, bool(met))


def v_c3(runs: Path, tmp: Path) -> RunRecord:
    expected = ("Same crash as c2 but the recovery policy is automatic resume: notify re-runs, the keyed notice is NOT duplicated (notice_sent == 1) while the unkeyed attempt counter shows 2 attempts; final approved.")
    db, ledger, counter = crash_case(tmp, "c3")
    call("start", db, ledger, counter)
    rc1, _ = call("resume", db, ledger, counter, fail_point="notify_after_effect", fail_times=1)
    rc2, rec2 = call("recover", db, ledger, counter, policy="auto")
    k = kinds(ledger)
    met = rc1 == 137 and rc2 == 0 and rec2.get("action") == "auto_resumed" and rec2.get("final") == "approved" and k["notice_sent"] == 1 and k["notice_attempt"] == 2
    return rec(runs, "c3_crash_after_effect_auto_resume_idempotent", {"fault": "os._exit(137) after the notice effect", "durability": "sync", "recovery_policy": "auto"}, expected,
               {"exit_code_resume_process": rc1, "recover": rec2, "ledger": dict(k)}, bool(met))


def v_c5(runs: Path, tmp: Path) -> RunRecord:
    expected = ("Durability modes (S3-16), crash in notify during the resume. With durability='sync' the human_review step is checkpointed before the crash: afterwards next == ['notify'] and the approval is in state. "
                "With durability='exit' nothing from the resume invocation is saved: afterwards next == ['human_review'] and no approval in state (the approval progress is lost). In both cases the keyed notice count is 1.")
    out: dict[str, Any] = {}
    for mode in ("sync", "exit"):
        db, ledger, counter = crash_case(tmp, f"c5_{mode}")
        call("start", db, ledger, counter)
        rc, _ = call("resume", db, ledger, counter, fail_point="notify_after_effect", fail_times=1, durability=mode)
        _, rec2 = call("recover", db, ledger, counter, policy="none", durability=mode)
        out[mode] = {"exit_code": rc, "state": rec2.get("before"), "notices": kinds(ledger)["notice_sent"]}
    s, e = out["sync"]["state"] or {}, out["exit"]["state"] or {}
    met = out["sync"]["exit_code"] == 137 and out["exit"]["exit_code"] == 137 and s.get("next") == ["notify"] and s.get("reviewer_decision") == "approve" \
        and e.get("next") == ["human_review"] and e.get("reviewer_decision") is None and out["sync"]["notices"] == 1 and out["exit"]["notices"] == 1
    return rec(runs, "c5_durability_sync_vs_exit_after_crash", {"modes": ["sync", "exit"], "fault": "os._exit(137) after the notice effect"}, expected, out, bool(met))


def v_c4(runs: Path, tmp: Path) -> RunRecord:
    expected = ("OBSERVATION ONLY (no prediction judged): with the default durability, crash in draft right after eligibility; count over 5 repeats how often the eligibility checkpoint survived. "
                "Docs (S3-16) say the async default carries a small risk of unwritten checkpoints on a crash. The crash here is injected within microseconds of the step, which is the worst case for a background write.")
    survived = []
    for i in range(5):
        db, ledger, counter = crash_case(tmp, f"c4_{i}")
        cmd = [sys.executable, "-m", "experiments.l7_failure_injection", "--phase", "start", "--db", str(db), "--ledger", str(ledger), "--counter", str(counter),
               "--fail-point", "draft", "--fail-kind", "crash", "--fail-times", "1", "--durability", "default"]
        done = subprocess.run(cmd, cwd=LAB_ROOT, capture_output=True, text=True, timeout=180)
        _, rec2 = call("recover", db, ledger, counter, policy="none")
        survived.append({"exit_code": done.returncode, "audit_after_crash": (rec2.get("before") or {}).get("audit"), "next": (rec2.get("before") or {}).get("next")})
    intact = sum(1 for s in survived if s["audit_after_crash"] == ["intake", "eligibility"])
    return rec(runs, "c4_default_durability_crash_observation", {"durability": "library default (the library docstring says it defaults to async)", "repeats": 5}, expected,
               {"eligibility_checkpoint_survived_in": f"{intact} of 5", "runs": survived}, None)


def run(runs: Path = RUNS_DIR) -> list[RunRecord]:
    setup_logging("L7", runs)
    with tempfile.TemporaryDirectory(prefix="l7_") as tmpdir:
        tmp = Path(tmpdir)
        return [fn(runs, tmp) for fn in (v_a1, v_a2, v_a3, v_a4, v_b1, v_b2, v_b3, v_d, v_c1, v_c2, v_c3, v_c5, v_c4)]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--phase", choices=["start", "resume", "recover"])
    for flag, default in (("--db", ""), ("--ledger", ""), ("--counter", ""), ("--fail-point", ""), ("--fail-kind", "crash"), ("--durability", "sync"), ("--policy", "manual")):
        parser.add_argument(flag, default=default)
    parser.add_argument("--fail-times", type=int, default=0)
    args = parser.parse_args()
    if args.phase:
        if args.durability == "default":
            args.durability = None
        print(json.dumps(phase(args), default=str))
        return
    for r in run():
        print(f"{r.variant:56} met={r.expectation_met!s:5} observed={r.observed[:150]}")


if __name__ == "__main__":
    main()
