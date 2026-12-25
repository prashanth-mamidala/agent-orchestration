"""Single agent with shared memory: one scripted model, one tool loop, one SQLite memory. No role agents and no workflow graph.

Application controls live in controls.py and are off unless named with --controls.
SIMULATED: draft, reviewer replies, edit, notice, crash and the conflicting coverage values.
"""
import argparse
import hashlib
import json
import os
import sqlite3
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from pa_lab.effects import append_effect

CASE = HERE.parent / "imr_case" / "case.json"


def sha(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True).encode()).hexdigest()


class Memory:
    """Shared memory: facts by key (a later write to a key replaces the earlier one) and a transcript of every step."""

    def __init__(self, path):
        self.db = sqlite3.connect(path)
        with self.db:
            self.db.execute("CREATE TABLE IF NOT EXISTS facts (key TEXT PRIMARY KEY, value TEXT)")
            self.db.execute("CREATE TABLE IF NOT EXISTS transcript (seq INTEGER PRIMARY KEY, pid INTEGER, tool TEXT, result TEXT)")

    def facts(self):
        return {k: json.loads(v) for k, v in self.db.execute("SELECT key, value FROM facts ORDER BY rowid")}

    def transcript(self):
        return [{"seq": s, "pid": p, "tool": t, "result": json.loads(r)} for s, p, t, r in self.db.execute("SELECT * FROM transcript ORDER BY seq")]

    def save(self, tool, writes, result):
        with self.db:  # facts and transcript are saved together
            for k, v in writes.items():
                self.db.execute("INSERT INTO facts VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value", (k, json.dumps(v)))
            self.db.execute("INSERT INTO transcript (pid, tool, result) VALUES (?, ?, ?)", (os.getpid(), tool, json.dumps(result)))


def scripted_model(m):
    """Stands in for the model: reads the memory and names one tool. It checks nothing about reviewer, version, conflict or notices."""
    if m.get("final"):
        return None
    for fact, tool in (("source", "read_case"), ("lookup_a", "lookup_a"), ("lookup_b", "lookup_b"), ("draft", "write_draft")):
        if fact not in m:
            return tool
    reply = m.get("reply")
    decision = reply.get("decision") if isinstance(reply, dict) else None
    return {"edit": "apply_edit", "approve": "send_notice", "reject": "close_case"}.get(decision, "ask_reviewer")


def make_tools(case, ledger, conflict=False, crash=False):
    """Each tool takes the memory facts and returns (facts to write, result for the transcript)."""
    cid = case["case_id"]

    def read_case(m):
        return {"source": case["case_fields"], "source_sha256": sha(case["case_fields"])}, {"source_sha256": sha(case["case_fields"])}

    def lookup(name, refs, coverage):
        def tool(m):
            w = {f"evidence/{cid}#{r}": True for r in refs} | {name: True}
            if conflict:  # SIMULATED: the two lookups disagree
                w["coverage"] = coverage
            return w, {"evidence": [f"{cid}#{r}" for r in refs], "coverage": w.get("coverage")}
        return tool

    def write_draft(m):
        append_effect(ledger, "model_call")
        text = f"SIMULATED PACKET v1 for {cid}: {m['source'][case['service_field']]}. No recommendation."
        return {"draft": text, "draft_version": 1}, {"version": 1}

    def ask_reviewer(m):
        print("ASK " + json.dumps({"pid": os.getpid(), "draft": m["draft"], "version": m["draft_version"]}), flush=True)
        line = sys.stdin.readline()
        if not line:
            raise SystemExit("no reviewer response")
        reply = json.loads(line)
        return {"reply": reply}, {"reply": reply, "shown_version": m["draft_version"], "status": "accepted"}

    def apply_edit(m):
        v = m["draft_version"] + 1
        return {"draft": m["reply"]["edited_text"], "draft_version": v, "reply": None}, {"version": v}

    def send_notice(m, key=None):
        append_effect(ledger, "notice_attempt")
        sent = append_effect(ledger, "notice_sent", key=key, once=key is not None)
        if crash:
            os._exit(137)  # SIMULATED hard kill after the notice, before the memory is saved
        return {"final": "notice_released"}, {"sent": sent, "version": m["draft_version"], "key": key}

    def close_case(m):
        return {"final": "rejected"}, {}

    return {
        "read_case": read_case,
        "lookup_a": lookup("lookup_a", ("request", "category"), "active"),
        "lookup_b": lookup("lookup_b", ("request", "stage"), "terminated"),
        "write_draft": write_draft,
        "ask_reviewer": ask_reviewer,
        "apply_edit": apply_edit,
        "send_notice": send_notice,
        "close_case": close_case,
    }


def run_agent(memory, tools):
    while (tool := scripted_model(memory.facts())) is not None:
        writes, result = tools[tool](memory.facts())
        memory.save(tool, writes, result)
        print("STEP " + json.dumps({"tool": tool, "result": result}), flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--dir", type=Path, required=True)
    p.add_argument("--controls", default="", help="comma separated: conflict,gate,limit,key,audit")
    p.add_argument("--conflict", action="store_true")
    p.add_argument("--crash", action="store_true")
    a = p.parse_args()
    case = json.loads(CASE.read_text())
    memory = Memory(a.dir / "memory.sqlite")
    tools = make_tools(case, a.dir / "ledger.jsonl", a.conflict, a.crash)
    on = set(filter(None, a.controls.split(",")))
    if on:
        from controls import add_controls

        tools = add_controls(tools, on, case["case_id"], a.dir / "audit.jsonl")
    run_agent(memory, tools)
    print("DONE " + json.dumps({"pid": os.getpid(), "final": memory.facts().get("final"), "langgraph_imported": "langgraph" in sys.modules}), flush=True)
