"""Application controls. Each one wraps a tool. None of them is supplied by the agent, its memory or the scripted model.

The rules are the functions the LangGraph lab already uses. Only the attempt counter and the wrapping are new here.
Importing validate_response loads the langgraph package, because that function lives in an experiment file. No graph is built.
"""
from experiments.l4_human_gate import MAX_INVALID, validate_response
from pa_lab.audit import append_entry
from pa_lab.reducers import CONFLICT, resolve_authoritative

NAMES = ("conflict", "gate", "limit", "key", "audit")


def with_conflict_rule(tool):
    def wrapped(m):
        writes, result = tool(m)
        if "coverage" in writes:
            writes["coverage"] = resolve_authoritative(m.get("coverage"), writes["coverage"])
            if writes["coverage"] == CONFLICT:
                writes["final"], result["status"] = "manual_review", "conflict"
        return writes, result
    return wrapped


def with_gate(tool, limit):
    def wrapped(m):
        writes, result = tool(m)
        verdict = validate_response(writes["reply"], m)
        if verdict != "valid":
            writes["reply"], result["status"] = None, f"blocked:{verdict}"
            if limit:
                writes["invalid_attempts"] = m.get("invalid_attempts", 0) + 1
                if writes["invalid_attempts"] >= MAX_INVALID:
                    writes["final"] = "manual_review"
        return writes, result
    return wrapped


def with_notice_key(tool, case_id):
    return lambda m: tool(m, key=f"{case_id}:notice:v{m['draft_version']}")


def with_audit(name, tool, case_id, log):
    def wrapped(m):
        writes, result = tool(m)
        reply = result.get("reply")
        refs = {k: reply[k] for k in ("decision", "reviewer", "draft_version") if k in reply} if isinstance(reply, dict) else {}
        refs |= {k: result[k] for k in ("status", "shown_version", "version", "key", "sent", "source_sha256") if k in result}
        if writes.get("final"):
            refs["final"] = writes["final"]
        append_entry(log, name, {"case_id": case_id, **{k: str(v) for k, v in refs.items()}})
        return writes, result
    return wrapped


def add_controls(tools, on, case_id, log):
    if on - set(NAMES):
        raise SystemExit(f"unknown control: {on - set(NAMES)}")
    tools = dict(tools)
    if "conflict" in on:
        tools["lookup_b"] = with_conflict_rule(tools["lookup_b"])
    if "gate" in on:
        tools["ask_reviewer"] = with_gate(tools["ask_reviewer"], "limit" in on)
    if "key" in on:
        tools["send_notice"] = with_notice_key(tools["send_notice"], case_id)
    if "audit" in on:
        tools = {name: with_audit(name, tool, case_id, log) for name, tool in tools.items()}
    return tools
