"""Arm 3: plain sequential script. State lives in local variables. No framework and no orchestration layer."""
import json
import os
import sys


def collect_evidence(state, conflict):
    state["evidence_ids"] = {"request", "category"}
    state["evidence_ids"] |= {"request", "stage"}
    if conflict:  # SIMULATED: two lookups disagree
        state["coverage"] = "active"
        state["coverage"] = "terminated"


def make_draft(state):
    print("STEP draft v1", flush=True)
    return f"SIMULATED PACKET v1 for {state['case_id']}: {state['source']['RequestedService']}. No recommendation."


def ask_reviewer(state):
    print("ASK " + json.dumps({"draft": state["draft"], "version": state["version"]}), flush=True)
    line = sys.stdin.readline()
    if not line:
        raise SystemExit("no reviewer response")
    return json.loads(line)


def send_notice(state, ledger):
    with open(ledger, "a") as f:  # stands in for the outside system that receives the notice
        f.write(json.dumps({"kind": "notice_sent", "case_id": state["case_id"], "text": state["draft"]}) + "\n")


def main(case_file, ledger, conflict=False, crash=False):
    with open(case_file) as f:
        case = json.load(f)
    state = {"case_id": case["case_id"], "source": case["case_fields"]}
    print("STEP intake", flush=True)
    collect_evidence(state, conflict)
    state["draft"], state["version"] = make_draft(state), 1
    while True:
        reply = ask_reviewer(state)
        print("REVIEW " + json.dumps(reply), flush=True)
        decision = reply.get("decision")
        if decision == "edit":
            state["draft"], state["version"] = reply["edited_text"], state["version"] + 1
        elif decision == "approve":
            send_notice(state, ledger)
            if crash:
                os._exit(137)  # SIMULATED hard kill, same point as the LangGraph arm
            state["final"] = "notice_released"
            break
        elif decision == "reject":
            state["final"] = "rejected"
            break
        else:
            print("Decision not recognised, please answer again", flush=True)
    state["evidence_ids"] = sorted(state["evidence_ids"])
    print("DONE " + json.dumps(state), flush=True)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], "--conflict" in sys.argv, "--crash" in sys.argv)
