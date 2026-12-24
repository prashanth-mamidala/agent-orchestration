"""Supplementary: the same plain script after hand-written fixes (standard library only). Not arm 3."""
import hashlib
import json
import os
import sqlite3
import sys

ASSIGNED, MAX_INVALID = "reviewer-001", 2


# FIX restart
def save(db, state):
    with db:
        db.execute("INSERT OR REPLACE INTO state VALUES (?, ?)", (state["case_id"], json.dumps(state)))


# FIX restart
def load(db, case_id):
    db.execute("CREATE TABLE IF NOT EXISTS state (case_id TEXT PRIMARY KEY, body TEXT)")
    row = db.execute("SELECT body FROM state WHERE case_id = ?", (case_id,)).fetchone()
    return json.loads(row[0]) if row else None


# FIX gate
def check_reply(reply, state):
    if not {"decision", "reviewer", "draft_version"} <= set(reply) or reply["decision"] not in ("approve", "edit", "reject"):
        return "malformed"
    if reply["reviewer"] != ASSIGNED:
        return "unauthorized"
    return "valid" if reply["draft_version"] == state["version"] else "stale"


# FIX notice
def already_sent(ledger, key):
    if not os.path.exists(ledger):
        return False
    with open(ledger) as f:
        return any(json.loads(line).get("key") == key for line in f)


# FIX audit
def audit(path, event, **refs):
    lines = open(path).read().splitlines() if os.path.exists(path) else []
    entry = {"seq": len(lines) + 1, "event": event, **refs, "prev": json.loads(lines[-1])["hash"] if lines else ""}
    entry["hash"] = hashlib.sha256(json.dumps(entry, sort_keys=True).encode()).hexdigest()
    with open(path, "a") as f:
        f.write(json.dumps(entry) + "\n")


# FIX conflict
def merge(a, b):
    return a if a == b else "CONFLICT"


def main(case_file, ledger, conflict=False, crash=False):
    case = json.load(open(case_file))
    db, log = sqlite3.connect(ledger + ".db"), ledger + ".audit"
    state = load(db, case["case_id"])
    if state is None:
        state = {"case_id": case["case_id"], "source": case["case_fields"], "invalid": 0, "step": "review", "version": 1}
        audit(log, "intake")
        if conflict:
            state["coverage"] = merge("active", "terminated")
        if state.get("coverage") == "CONFLICT":
            state["step"], state["final"] = "end", "manual_review"
            audit(log, "conflict")
        else:
            state["draft"] = f"SIMULATED PACKET v1 for {state['case_id']}: {state['source']['RequestedService']}. No recommendation."
            print("STEP draft v1", flush=True)
            audit(log, "draft", version=1)
        save(db, state)
    while state["step"] == "review":
        print("ASK " + json.dumps({"draft": state["draft"], "version": state["version"]}), flush=True)
        line = sys.stdin.readline()
        if not line:
            raise SystemExit("no reviewer response")
        reply = json.loads(line)
        result = check_reply(reply, state)
        audit(log, "review", result=result, decision=reply.get("decision"), reviewer=reply.get("reviewer"), version=reply.get("draft_version"))
        if result != "valid":
            state["invalid"] += 1
            if state["invalid"] >= MAX_INVALID:
                state["step"], state["final"] = "end", "manual_review"
        elif reply["decision"] == "edit":
            state["draft"], state["version"] = reply["edited_text"], state["version"] + 1
        elif reply["decision"] == "approve":
            state["step"] = "notify"
        else:
            state["step"], state["final"] = "end", "rejected"
        save(db, state)
    if state["step"] == "notify":
        key = f"{state['case_id']}:notice:v{state['version']}"
        sent_before = already_sent(ledger, key)
        if not sent_before:
            with open(ledger, "a") as f:
                f.write(json.dumps({"kind": "notice_sent", "key": key, "text": state["draft"]}) + "\n")
        if crash:
            os._exit(137)
        audit(log, "notice", key=key, already_sent=sent_before)
        state["step"], state["final"] = "end", "notice_released"
        save(db, state)
    print("DONE " + json.dumps(state), flush=True)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], "--conflict" in sys.argv, "--crash" in sys.argv)
