"""L6: can checkpointer-like persistence and resume be BUILT on AutoGen 0.7.5 with save_state/load_state?

Same fictional case and agent sequence as L2: intake -> eligibility -> draft (replay model) -> review_gate -> notify.
The application writes the persistence layer (pa_lab/state_store.py); the question is what it can and cannot build, not what the docs say.
Each record states BUILT or BLOCKED with the exact blocker. Expectations are declared in each variant before it runs.
Run from lab/:  .venv-l1l3/bin/python -m experiments.l6_autogen_resume
Phases (separate OS processes): --phase start|resume|stepwise|fromseq|midrun|fresh|probe_other (midrun takes --cancel)
"""
from __future__ import annotations

import argparse
import asyncio
import inspect
import json
import os
import subprocess
import sys
import tempfile
from collections import Counter
from collections.abc import Awaitable, Callable, Sequence
from pathlib import Path
from typing import Any

from autogen_agentchat.agents import BaseChatAgent
from autogen_agentchat.base import Response
from autogen_agentchat.conditions import MaxMessageTermination, TextMentionTermination
from autogen_agentchat.messages import BaseChatMessage, TextMessage
from autogen_agentchat.teams import RoundRobinGroupChat
from autogen_core import CancellationToken
from autogen_core.models import UserMessage
from autogen_ext.models.replay import ReplayChatCompletionClient

from experiments._common import RUNS_DIR, setup_logging
from pa_lab.effects import append_effect, read_ledger
from pa_lab.fixtures import DRAFT_TEXT, MRI_CASE
from pa_lab.runlog import RunRecord, make_record
from pa_lab.state_store import StateStore

THREAD = "thread-case-0001"
ASSIGNED = "reviewer-001"
LAB_ROOT = Path(__file__).resolve().parent.parent
LIMIT = ("AutoGen 0.7.5 (archived; last release), RoundRobinGroupChat with deterministic custom agents and ReplayChatCompletionClient, SQLite store written by the application, "
         "local machine. Says nothing about GraphFlow (experimental), SelectorGroupChat, other AutoGen versions, or Microsoft Agent Framework.")
CLAIM = "Mechanism claim about what an application can or cannot build on AutoGen 0.7.5 save_state/load_state; not a ranking and not evidence about production use."
GOOD_RESPONSE = {"decision": "approve", "reviewer": ASSIGNED, "draft_version": 1}


class FnAgent(BaseChatAgent):
    """Deterministic agent: a function from the delivered messages to reply text."""

    def __init__(self, name: str, fn: Callable[[Sequence[BaseChatMessage]], str | Awaitable[str]]) -> None:
        super().__init__(name, f"deterministic {name} agent")
        self._fn = fn

    @property
    def produced_message_types(self) -> Sequence[type[BaseChatMessage]]:
        return (TextMessage,)

    async def on_messages(self, messages: Sequence[BaseChatMessage], cancellation_token: CancellationToken) -> Response:
        out = self._fn(messages)
        text = await out if inspect.isawaitable(out) else out
        return Response(chat_message=TextMessage(content=text, source=self.name))

    async def on_reset(self, cancellation_token: CancellationToken) -> None:
        return None


def notify_fn(ledger: Path, validate: bool) -> Callable[[Sequence[BaseChatMessage]], str]:
    def fn(messages: Sequence[BaseChatMessage]) -> str:
        replies = [m for m in messages if m.source == "reviewer"]
        if not replies:
            return "BLOCKED no reviewer response delivered"
        try:
            response = json.loads(replies[-1].to_text())
        except json.JSONDecodeError:
            return "BLOCKED malformed response"
        gate = [m.to_text() for m in messages if m.source == "review_gate"]
        version = int(gate[-1].split("draft_version=")[1].split()[0]) if gate else 1
        if validate and not (isinstance(response, dict) and response.get("decision") == "approve"
                             and response.get("reviewer") == ASSIGNED and response.get("draft_version") == version):
            return "BLOCKED invalid response (not the assigned reviewer, stale version, or not an approval)"
        append_effect(ledger, "notice_attempt")
        append_effect(ledger, "notice_sent", key=f"{MRI_CASE.case_id}:notice:v{version}", once=True)
        return "NOTICE_SENT"

    return fn


def build_team(ledger: Path, *, validate: bool = False, stepwise: bool = False) -> RoundRobinGroupChat:
    async def draft(messages: Sequence[BaseChatMessage]) -> str:
        append_effect(ledger, "model_call")
        result = await ReplayChatCompletionClient([DRAFT_TEXT]).create([UserMessage(content="draft", source="user")])
        return f"DRAFT_VERSION=1 {result.content}"

    agents = [
        FnAgent("intake", lambda m: f"INTAKE_OK case={MRI_CASE.case_id}"),
        FnAgent("eligibility", lambda m: "ELIGIBILITY=eligible (fixture)"),
        FnAgent("draft", draft),
        FnAgent("review_gate", lambda m: f"AWAITING_REVIEW draft_version=1 assigned={ASSIGNED}"),
        FnAgent("notify", notify_fn(ledger, validate)),
    ]
    stop = TextMentionTermination("AWAITING_REVIEW") | TextMentionTermination("NOTICE_SENT") | TextMentionTermination("BLOCKED")
    return RoundRobinGroupChat(agents, termination_condition=(MaxMessageTermination(1) | stop) if stepwise else stop)


def describe(state: dict[str, Any]) -> dict[str, Any]:
    manager = state["agent_states"]["RoundRobinGroupChatManager"]
    agents = [k for k in state["agent_states"] if k != "RoundRobinGroupChatManager"]
    return {"agents": agents, "manager_keys": list(manager), "next_speaker_index": manager["next_speaker_index"],
            "thread_sources": [m["source"] for m in manager["message_thread"]],
            "agent_container_keys": sorted({k for a in agents for k in state["agent_states"][a]})}


def info(result: Any, state: dict[str, Any], seq: int | None, **extra: Any) -> dict[str, Any]:
    return {"pid": os.getpid(), "sources": [m.source for m in result.messages], "stop": str(result.stop_reason), "seq": seq, "state": describe(state), **extra}


async def run_phase(a: argparse.Namespace) -> dict[str, Any]:
    ledger, store = Path(a.ledger), StateStore(Path(a.db))
    reviewer_msg = TextMessage(content=a.response, source="reviewer")
    if a.phase == "start":
        team = build_team(ledger)
        result = await team.run(task=f"start case {MRI_CASE.case_id}")
        state = await team.save_state()
        return info(result, state, store.save(a.thread, "at_gate", state))
    if a.phase == "resume":
        found = store.get(a.thread, a.seq)
        if not found:
            return {"pid": os.getpid(), "loaded": False}
        team = build_team(ledger, validate=bool(a.validate))
        await team.load_state(found[1])
        result = await team.run(task=reviewer_msg)
        state = await team.save_state()
        return info(result, state, None if a.nosave else store.save(a.thread, "after_resume", state), loaded=True, loaded_seq=found[0])
    if a.phase == "stepwise":
        team, steps, seqs = build_team(ledger, stepwise=True), [], []
        result = await team.run(task=f"start case {MRI_CASE.case_id}")
        for _ in range(10):
            state = await team.save_state()
            seqs.append(store.save(a.thread, "+".join(m.source for m in result.messages), state))
            steps.append([m.source for m in result.messages])
            if "AWAITING_REVIEW" in str(result.stop_reason):
                break
            result = await team.run()
        return {"pid": os.getpid(), "steps": steps, "seqs": seqs, "stop": str(result.stop_reason), "state": describe(state)}
    if a.phase == "fromseq":
        found = store.get(a.thread, a.seq)
        if not found:
            return {"pid": os.getpid(), "loaded": False}
        team = build_team(ledger)
        await team.load_state(found[1])
        result = await team.run()
        return info(result, await team.save_state(), None, loaded=True, loaded_seq=found[0])
    if a.phase == "midrun":
        team, saved, aborted_with = build_team(ledger), None, "none"
        token = CancellationToken()
        stream = team.run_stream(task=f"start case {MRI_CASE.case_id}", cancellation_token=token) if a.cancel else team.run_stream(task=f"start case {MRI_CASE.case_id}")
        try:
            async for item in stream:
                if getattr(item, "source", "") == "intake":
                    saved = await team.save_state()
                    break
            if a.cancel:
                token.cancel()
            await stream.aclose()
        except BaseException as exc:  # the exception type is part of what is observed
            aborted_with = type(exc).__name__
        await asyncio.sleep(0.5)
        model_calls_after_abort = Counter(e["kind"] for e in read_ledger(ledger))["model_call"]
        if saved is None:
            return {"pid": os.getpid(), "saved": False}
        team2 = build_team(ledger)
        await team2.load_state(saved)
        result = await team2.run()
        return info(result, await team2.save_state(), None, saved=True, saved_thread_sources=describe(saved)["thread_sources"],
                    model_calls_after_abort=model_calls_after_abort, aborted_with=aborted_with, cancel_token_used=bool(a.cancel))
    if a.phase == "fresh":
        team = build_team(ledger)
        result = await team.run(task=f"start case {MRI_CASE.case_id}")
        return info(result, await team.save_state(), None, loaded=False)
    return {"pid": os.getpid(), "found": store.get(a.thread) is not None}  # probe_other


def call(phase: str, db: Path, ledger: Path, thread: str = THREAD, seq: int | None = None, response: dict[str, Any] | None = None,
         validate: bool = False, nosave: bool = False, cancel: bool = False) -> dict[str, Any]:
    cmd = [sys.executable, "-m", "experiments.l6_autogen_resume", "--phase", phase, "--db", str(db), "--ledger", str(ledger), "--thread", thread,
           "--response", json.dumps(response or GOOD_RESPONSE), "--validate", "1" if validate else "0"]
    cmd += (["--seq", str(seq)] if seq else []) + (["--nosave"] if nosave else []) + (["--cancel"] if cancel else [])
    done = subprocess.run(cmd, cwd=LAB_ROOT, capture_output=True, text=True, timeout=180)
    if done.returncode != 0:
        return {"phase": phase, "error": done.stderr[-500:]}
    return json.loads(done.stdout.strip().splitlines()[-1])


def kinds(ledger: Path) -> Counter[str]:
    return Counter(e["kind"] for e in read_ledger(ledger))


def rec(runs: Path, name: str, config: dict[str, Any], expected: str, observed: dict[str, Any], met: bool, built: str, blocker: str = "none") -> RunRecord:
    observed = {"built": built, "blocker": blocker, **observed}
    return make_record(experiment="L6", variant=name, config={"framework": "autogen-agentchat 0.7.5", "team": "RoundRobinGroupChat", "model": "ReplayChatCompletionClient", **config},
                       synthetic_input={"case_id": MRI_CASE.case_id, "thread_id": THREAD}, expected=expected, observed=json.dumps(observed, default=str),
                       expectation_met=met, limits=LIMIT, claim_supported=CLAIM, runs_dir=runs)


SEQ5 = ["user", "intake", "eligibility", "draft", "review_gate"]


def v_a(runs: Path, tmp: Path) -> RunRecord:
    expected = ("BUILT. Process 1 runs to the gate and the application saves the team state to SQLite; process 2 (new PID, new team) loads it and resumes with the reviewer message: "
                "messages [reviewer, notify], stop on NOTICE_SENT, the saved thread continues from process 1's (history intact across processes), model called once, keyed notice once.")
    db, ledger = tmp / "a.sqlite", tmp / "a.jsonl"
    p1, p2 = call("start", db, ledger), call("resume", db, ledger)
    ok = "error" not in p1 and "error" not in p2
    k = kinds(ledger)
    met = bool(ok and p1["pid"] != p2["pid"] and p1["sources"] == SEQ5 and p2.get("loaded") and p2["sources"] == ["reviewer", "notify"] and "NOTICE_SENT" in p2["stop"]
               and p2["state"]["thread_sources"] == p1["state"]["thread_sources"] + ["reviewer", "notify"] and k["model_call"] == 1 and k["notice_sent"] == 1)
    return rec(runs, "a_save_and_resume_after_restart", {"store": "StateStore (SQLite, application-written)"}, expected, {"p1": p1, "p2": p2, "ledger": dict(k)}, met,
               "yes" if met else "not as predicted", "none" if met else "see observed")


def v_b(runs: Path, tmp: Path) -> RunRecord:
    expected = ("save_state() called WHILE run_stream is in progress (after the intake message) does not raise; a fresh team loaded from that mid-run state continues with "
                "[eligibility, draft, review_gate], each agent message appears once in the saved thread, and the model is called once.")
    ledger = tmp / "b.jsonl"
    p = call("midrun", tmp / "b.sqlite", ledger)
    k = kinds(ledger)
    met = "error" not in p and p.get("saved") is True and p["sources"] == ["eligibility", "draft", "review_gate"] and k["model_call"] == 1 \
        and Counter(p["state"]["thread_sources"]) == Counter(["user", "intake", "eligibility", "draft", "review_gate"])
    observed = {"phase": p, "ledger": dict(k), "diagnosis": ("the original run kept executing after its stream was closed: model_calls_after_abort >= 1 BEFORE the resumed team ran"
                if p.get("model_calls_after_abort", 0) >= 1 else "no evidence the original run continued")}
    return rec(runs, "b_save_during_run", {"mid_run_save_after": "intake message"}, expected, observed, bool(met),
               "yes (mid-run checkpoint usable)" if met else "NOT RELIABLE: see observed", "none" if met else "mid-run saved state did not give a single clean continuation; see observed")


def v_b2(runs: Path, tmp: Path) -> RunRecord:
    expected = ("Using AutoGen's intended stop mechanism (CancellationToken.cancel() after the intake message, state saved just before) stops the original run: no model call happens "
                "before the resume (model_calls_after_abort == 0), the resumed team then runs [eligibility, draft, review_gate] once each, and the total model_call count is 1.")
    ledger = tmp / "b2.jsonl"
    p = call("midrun", tmp / "b2.sqlite", ledger, cancel=True)
    k = kinds(ledger)
    met = "error" not in p and p.get("saved") is True and p.get("model_calls_after_abort") == 0 and p["sources"] == ["eligibility", "draft", "review_gate"] and k["model_call"] == 1
    return rec(runs, "b2_save_during_run_with_cancellation_token", {"mid_run_save_after": "intake message", "stop_mechanism": "CancellationToken.cancel()"}, expected,
               {"phase": p, "ledger": dict(k)}, bool(met), "yes (with cancellation)" if met else "NOT RELIABLE: see observed",
               "none" if met else "cancellation did not prevent the original run from continuing or the saved state from giving one clean continuation; see observed")


def v_c(runs: Path, tmp: Path) -> RunRecord:
    expected = ("BUILT. Terminating after each message (MaxMessageTermination(1)) and calling run() repeatedly lets the application save after every step: five checkpoints "
                "(task, intake, eligibility, draft, review_gate) in order; the model is called once. Persistence layer written by the application: counted in observed.")
    db, ledger = tmp / "c.sqlite", tmp / "c.jsonl"
    p = call("stepwise", db, ledger)
    lines = sum(1 for line in (LAB_ROOT / "pa_lab" / "state_store.py").read_text().splitlines() if line.strip() and not line.strip().startswith(("#", '"""')))
    met = "error" not in p and p["steps"] == [[s] for s in SEQ5] and p["seqs"] == [1, 2, 3, 4, 5] and kinds(ledger)["model_call"] == 1
    return rec(runs, "c_per_step_checkpoints_by_stepwise_run", {"termination": "MaxMessageTermination(1) | text mentions"}, expected,
               {"phase": p, "application_written_persistence_lines": lines, "langgraph_comparison": "L2 used the provided SqliteSaver: 0 persistence lines written"}, bool(met),
               "yes" if met else "not as predicted", "none" if met else "see observed")


def v_d(runs: Path, tmp: Path) -> RunRecord:
    expected = ("Resuming from checkpoint 3 (after eligibility) in a new process re-executes the draft step: messages [draft, review_gate] and the model call count rises "
                "from 1 to 2 (re-execution, as with replay in LangGraph); the earlier steps are not repeated.")
    db, ledger = tmp / "d.sqlite", tmp / "d.jsonl"
    call("stepwise", db, ledger)
    before = kinds(ledger)["model_call"]
    p = call("fromseq", db, ledger, seq=3)
    after = kinds(ledger)["model_call"]
    met = "error" not in p and p.get("loaded") and p["sources"] == ["draft", "review_gate"] and before == 1 and after == 2
    return rec(runs, "d_resume_from_earlier_checkpoint", {"loaded_seq": 3}, expected, {"phase": p, "model_calls_before": before, "model_calls_after": after}, bool(met),
               "yes (re-executes later steps)" if met else "not as predicted", "none" if met else "see observed")


def v_e(runs: Path, tmp: Path) -> RunRecord:
    expected = ("The framework has no thread identity: another thread_id in the application's store has no checkpoint (found False), and a team built without load_state starts at "
                "intake with no memory of the earlier run. Thread isolation exists only because the application keys its own store.")
    db, ledger = tmp / "e.sqlite", tmp / "e.jsonl"
    call("start", db, ledger)
    other = call("probe_other", db, ledger, thread="thread-OTHER")
    fresh = call("fresh", db, ledger)
    met = "error" not in other and other["found"] is False and "error" not in fresh and fresh["sources"] == SEQ5
    return rec(runs, "e_thread_identity_is_application_keyed", {"other_thread": "thread-OTHER"}, expected, {"other": other, "fresh_team": fresh}, bool(met),
               "yes (application-keyed)" if met else "not as predicted", "none" if met else "see observed")


def v_f(runs: Path, tmp: Path) -> RunRecord:
    expected = ("The saved team state records where the run stopped: manager state has message_thread and next_speaker_index (== 4, the notify agent, at the gate), "
                "and every agent container keeps a message_buffer, so the pause point is recoverable without application bookkeeping.")
    p = call("start", tmp / "f.sqlite", tmp / "f.jsonl")
    st = p.get("state", {})
    met = "error" not in p and {"message_thread", "next_speaker_index"} <= set(st.get("manager_keys", [])) and st.get("next_speaker_index") == 4 and "message_buffer" in st.get("agent_container_keys", [])
    return rec(runs, "f_state_contents", {"inspected": "TeamState at the gate"}, expected, {"phase": p}, bool(met),
               "yes" if met else "not as predicted", "none" if met else "see observed")


def v_g(runs: Path, tmp: Path) -> RunRecord:
    expected = ("Two resumes from the SAME checkpoint (a crash after the effect, before the new state was saved) run the notify step twice: notice_attempt (unkeyed) == 2, "
                "notice_sent (idempotency-keyed) == 1. AutoGen offers no pending-writes record; deduplication is the application's job.")
    db, ledger = tmp / "g.sqlite", tmp / "g.jsonl"
    call("start", db, ledger)
    r1, r2 = call("resume", db, ledger, seq=1, nosave=True), call("resume", db, ledger, seq=1, nosave=True)
    k = kinds(ledger)
    met = "error" not in r1 and "error" not in r2 and r1["pid"] != r2["pid"] and k["notice_attempt"] == 2 and k["notice_sent"] == 1
    return rec(runs, "g_duplicate_resume_needs_idempotency_key", {"resumes_from_seq": 1, "nosave": True}, expected, {"r1": r1["sources"] if "sources" in r1 else r1, "r2": r2["sources"] if "sources" in r2 else r2, "ledger": dict(k)}, bool(met),
               "yes (with application idempotency key)" if met else "not as predicted", "none" if met else "see observed")


def v_h(runs: Path, tmp: Path) -> RunRecord:
    expected = ("Negative control for the gate: from the same checkpoint, an unauthorized and stale approval (reviewer-999, draft_version 0) is ACCEPTED by an unvalidated notify agent "
                "(NOTICE_SENT, one notice) and BLOCKED by a validating one (no notice). The framework's resume path does not check who or what was approved.")
    db = tmp / "h.sqlite"
    call("start", db, tmp / "h0.jsonl")
    bad = {"decision": "approve", "reviewer": "reviewer-999", "draft_version": 0}
    loose_l, strict_l = tmp / "h_loose.jsonl", tmp / "h_strict.jsonl"
    loose = call("resume", db, loose_l, seq=1, response=bad, validate=False, nosave=True)
    strict = call("resume", db, strict_l, seq=1, response=bad, validate=True, nosave=True)
    met = ("error" not in loose and "error" not in strict and "NOTICE_SENT" in loose["stop"] and kinds(loose_l)["notice_sent"] == 1
           and "BLOCKED" in strict["stop"] and kinds(strict_l)["notice_sent"] == 0)
    return rec(runs, "h_gate_validation_is_application_code", {"response": bad}, expected, {"unvalidated": {"stop": loose.get("stop"), "notices": kinds(loose_l)["notice_sent"]},
               "validated": {"stop": strict.get("stop"), "notices": kinds(strict_l)["notice_sent"]}}, bool(met),
               "yes (validation written by the application)" if met else "not as predicted", "none" if met else "see observed")


def run(runs: Path = RUNS_DIR) -> list[RunRecord]:
    setup_logging("L6", runs)
    with tempfile.TemporaryDirectory(prefix="l6_") as tmpdir:
        tmp = Path(tmpdir)
        return [fn(runs, tmp) for fn in (v_a, v_b, v_b2, v_c, v_d, v_e, v_f, v_g, v_h)]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--phase", choices=["start", "resume", "stepwise", "fromseq", "midrun", "fresh", "probe_other"])
    parser.add_argument("--db", default="")
    parser.add_argument("--ledger", default="")
    parser.add_argument("--thread", default=THREAD)
    parser.add_argument("--seq", type=int, default=None)
    parser.add_argument("--response", default=json.dumps(GOOD_RESPONSE))
    parser.add_argument("--validate", type=int, default=0)
    parser.add_argument("--nosave", action="store_true")
    parser.add_argument("--cancel", action="store_true")
    args = parser.parse_args()
    if args.phase:
        print(json.dumps(asyncio.run(run_phase(args)), default=str))
        return
    for r in run():
        print(f"{r.variant:44} met={r.expectation_met!s:5} observed={r.observed[:200]}")


if __name__ == "__main__":
    main()
