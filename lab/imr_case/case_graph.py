"""One-step-per-process LangGraph runner for a single published case record.

SOURCE = case_fields in case.json: six dataset fields plus two extracted from the Findings text. SIMULATED = every workflow event (draft, reviewer, edit, notice, crash).
The published outcome is held out: it is never given to the graph.
"""
from __future__ import annotations
import argparse, hashlib, json, operator, os, sqlite3, sys
from pathlib import Path
from typing import Annotated, Any, TypedDict
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt
from pa_lab.audit import append_entry
from pa_lab.effects import append_effect
from pa_lab.reducers import dedupe_append
from experiments.l4_human_gate import validate_response, ASSIGNED, MAX_INVALID


def sha(obj: Any) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True).encode()).hexdigest()


class S(TypedDict, total=False):
    case_id: str
    source: dict[str, str]
    source_sha256: str
    evidence_ids: Annotated[list[str], dedupe_append]
    draft: str
    draft_version: int
    decision: str
    gate_result: str
    invalid_attempts: int
    pending_edit: str
    final: str
    audit: Annotated[list[str], operator.add]


def build(cp, d: Path, case: dict, validate=True, keyed=True, crash=False):
    ledger, log = d / "ledger.jsonl", d / "audit.jsonl"
    cid, src = case["case_id"], case["case_fields"]

    def aud(event, **refs):
        append_entry(log, event, {"case_id": cid, **{k: str(v) for k, v in refs.items()}})

    def intake(s):
        aud("intake", source_sha256=sha(src))
        return {"case_id": cid, "source": src, "source_sha256": sha(src), "invalid_attempts": 0, "audit": ["intake"]}

    def ev_a(s): return {"evidence_ids": [f"{cid}#request", f"{cid}#category"]}
    def ev_b(s): return {"evidence_ids": [f"{cid}#request", f"{cid}#stage"]}

    def draft(s):
        append_effect(ledger, "model_call")
        aud("draft", version=1)
        text = f"SIMULATED PACKET v1 for {cid}: {s['source'][case['service_field']]}. No recommendation."
        return {"draft": text, "draft_version": 1, "audit": ["draft:v1"]}

    def human_review(s):
        r = interrupt({"draft": s["draft"], "draft_version": s["draft_version"], "assigned_reviewer": ASSIGNED})
        res = validate_response(r, s) if validate else "valid"
        who = r.get("reviewer", "?") if isinstance(r, dict) else "?"
        ver = r.get("draft_version", "?") if isinstance(r, dict) else "?"
        if res != "valid":
            aud("gate_blocked", reason=res, reviewer=who, response_version=ver, current_version=s["draft_version"])
            return {"gate_result": res, "invalid_attempts": s["invalid_attempts"] + 1, "audit": [f"gate_blocked:{res}"]}
        aud("review", decision=r["decision"], reviewer=who, response_version=ver, current_version=s["draft_version"])
        return {"gate_result": "valid", "decision": r["decision"], "pending_edit": r.get("edited_text", ""),
                "audit": [f"review:{r['decision']}:{who}:v{s['draft_version']}"]}

    def route(s):
        if s["gate_result"] != "valid":
            return "manual_review" if s["invalid_attempts"] >= MAX_INVALID else "human_review"
        return {"approve": "notify", "reject": "reject", "edit": "apply_edit"}[s["decision"]]

    def apply_edit(s):
        v = s["draft_version"] + 1
        aud("edit_applied", version=v)
        return {"draft": s["pending_edit"], "draft_version": v, "audit": [f"edit_applied:v{v}"]}

    def notify(s):
        key = f"{cid}:notice:v{s['draft_version']}"
        append_effect(ledger, "notice_attempt")
        sent = append_effect(ledger, "notice_sent", key=key, once=keyed)
        if crash:
            os._exit(137)  # hard kill after the effect, before audit entry and checkpoint
        aud("notice", key=key, result="sent" if sent else "already_sent_key_matched")
        return {"final": "notice_released", "audit": [f"notify:v{s['draft_version']}"]}

    def reject(s): aud("closed_rejected"); return {"final": "rejected", "audit": ["reject"]}
    def manual(s): aud("escalated"); return {"final": "manual_review", "audit": ["escalated"]}

    b = StateGraph(S)
    for n, f in dict(intake=intake, ev_a=ev_a, ev_b=ev_b, draft=draft, human_review=human_review, apply_edit=apply_edit,
                     notify=notify, reject=reject, manual_review=manual).items():
        b.add_node(n, f)
    b.add_edge(START, "intake"); b.add_edge("intake", "ev_a"); b.add_edge("intake", "ev_b"); b.add_edge(["ev_a", "ev_b"], "draft")
    b.add_edge("draft", "human_review")
    b.add_conditional_edges("human_review", route, ["human_review", "notify", "reject", "apply_edit", "manual_review"])
    b.add_edge("apply_edit", "human_review")
    for n in ("notify", "reject", "manual_review"): b.add_edge(n, END)
    return b.compile(checkpointer=cp)


def snap(g, cfg):
    st = g.get_state(cfg)
    return {"next": list(st.next), "values": st.values, "n_checkpoints": len(list(g.get_state_history(cfg)))}


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--dir"); p.add_argument("--case"); p.add_argument("--thread", default="t1"); p.add_argument("--op")
    p.add_argument("--resp", default="null"); p.add_argument("--novalidate", action="store_true")
    p.add_argument("--unkeyed", action="store_true"); p.add_argument("--crash", action="store_true"); p.add_argument("--durability", default="sync")
    a = p.parse_args(); d = Path(a.dir); case = json.loads(Path(a.case).read_text())
    g = build(SqliteSaver(sqlite3.connect(str(d / "cp.sqlite"), check_same_thread=False)), d, case, not a.novalidate, not a.unkeyed, a.crash)
    cfg = {"configurable": {"thread_id": a.thread}}
    before = snap(g, cfg)
    if a.op == "start": g.invoke({"case_id": case["case_id"]}, cfg, durability=a.durability)
    elif a.op == "resume": g.invoke(Command(resume=json.loads(a.resp)), cfg, durability=a.durability)
    elif a.op == "continue": g.invoke(None, cfg, durability=a.durability)
    print(json.dumps({"pid": os.getpid(), "before": before, "after": snap(g, cfg)}))
