"""Arm 1. Usage: python imr_case/run_langgraph.py

Expectations are declared in CHECKS text; each check is judged from process output, ledger and audit files."""

from __future__ import annotations
import json, shutil, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pa_lab.audit import read_entries, verify_chain
from pa_lab.effects import read_ledger
from pa_lab.runlog import dependency_versions
from case_graph import sha

HERE = Path(__file__).parent
CASE = HERE / "case.json"
OUT = HERE / "results"
case = json.loads(CASE.read_text())
R1 = "reviewer-001"
EDIT = "SIMULATED PACKET v2: reviewer edit. No recommendation."


def ap(v, who=R1):
    return {"decision": "approve", "reviewer": who, "draft_version": v}


ED = {"decision": "edit", "reviewer": R1, "draft_version": 1, "edited_text": EDIT}


def call(d, op, resp=None, *flags, thread="t1"):
    r = subprocess.run(
        [
            sys.executable,
            str(HERE / "case_graph.py"),
            "--dir",
            str(d),
            "--case",
            str(CASE),
            "--op",
            op,
            "--thread",
            thread,
            "--resp",
            json.dumps(resp),
            *flags,
        ],
        capture_output=True,
        text=True,
        timeout=120,
    )
    if r.returncode == 137:
        return {"crashed": 137}
    if r.returncode:
        raise RuntimeError(r.stderr[-800:])
    return json.loads(r.stdout.strip().splitlines()[-1])


def newdir():
    return Path(tempfile.mkdtemp(prefix="case_"))


def n(d, kind):
    return sum(e["kind"] == kind for e in read_ledger(d / "ledger.jsonl"))


def main_flow():
    d = newdir()
    o = {"start": call(d, "start"), "other": call(d, "probe", thread="other"), "edit": call(d, "resume", ED)}
    o["stale"] = call(d, "resume", ap(1))
    o["n_after_stale"] = n(d, "notice_sent")
    o["crash"] = call(d, "resume", ap(2), "--crash")
    o["n_after_crash"] = n(d, "notice_sent")
    o["cont"] = call(d, "continue")
    o["again"] = call(d, "resume", ap(2))
    return d, o


def unauth():
    d = newdir()
    call(d, "start")
    a = call(d, "resume", ap(1, "reviewer-999"))
    k = n(d, "notice_sent")
    return d, a, k, call(d, "resume", ap(1))


def escalate():
    d = newdir()
    call(d, "start")
    call(d, "resume", ap(1, "reviewer-999"))
    return d, call(d, "resume", {"decision": "maybe"})


def ctl_gate():
    d = newdir()
    call(d, "start")
    call(d, "resume", ED)
    return d, call(d, "resume", ap(1, "reviewer-999"), "--novalidate")


def ctl_key():
    d = newdir()
    call(d, "start")
    c = call(d, "resume", ap(1), "--unkeyed", "--crash")
    return d, c, call(d, "continue", None, "--unkeyed")


def async_obs(_):
    d = newdir()
    call(d, "start")
    call(d, "resume", ap(1), "--crash", "--durability", "async")
    b = call(d, "continue")
    return {
        "next_after_kill": b["before"]["next"],
        "final": b["after"]["values"].get("final"),
        "notices": n(d, "notice_sent"),
        "review_entries_in_log": sum(e.event == "review" for e in read_entries(d / "audit.jsonl")),
    }


with ThreadPoolExecutor(3) as ex:
    obs = list(ex.map(async_obs, range(5)))
    fs = [ex.submit(f) for f in (main_flow, unauth, escalate, ctl_gate, ctl_key)]
    (d, o), (ud, ua, uk, ub), (ed, eo), (gd, go), (kd, kc, ko) = [f.result() for f in fs]
res = []


def check(area, name, expected, ok, observed):
    res.append({"area": area, "check": name, "expected": expected, "observed": observed, "result": "PASS" if ok else "FAIL"})


v1 = o["start"]["after"]
held = json.dumps(case["held_out"])
src = case["case_fields"]
check(
    "state",
    "source fields unchanged",
    "State copy equals the published record and its SHA-256 matches",
    v1["values"]["source"] == src and v1["values"]["source_sha256"] == sha(src),
    v1["values"]["source_sha256"][:16],
)
check(
    "state",
    "parallel evidence merge",
    "3 distinct evidence references from 4 parallel writes",
    len(v1["values"]["evidence_ids"]) == 3 == len(set(v1["values"]["evidence_ids"])),
    v1["values"]["evidence_ids"],
)
check(
    "state",
    "thread isolation",
    "Another thread_id sees no state",
    o["other"]["before"]["values"] == {} and o["other"]["before"]["next"] == [],
    o["other"]["before"],
)
check(
    "state",
    "published outcome held out",
    "No held-out field name or value reaches state",
    not any(k in v1["values"]["source"] for k in case["held_out"]) and case["held_out"]["Determination"] not in json.dumps(v1["values"]),
    list(case["held_out"]),
)
check(
    "checkpoint",
    "resume in a new process",
    "New PID sees next=human_review and identical state",
    o["edit"]["pid"] != o["start"]["pid"] and o["edit"]["before"] == v1 and v1["next"] == ["human_review"],
    {"pids": [o["start"]["pid"], o["edit"]["pid"]], "checkpoints": v1["n_checkpoints"]},
)
check("checkpoint", "no repeat of completed work", "Draft step ran once across all processes", n(d, "model_call") == 1, n(d, "model_call"))
check(
    "checkpoint",
    "resume after hard kill",
    "Exit 137 after the notice effect, then continue from notify to the end",
    o["crash"].get("crashed") == 137 and o["cont"]["before"]["next"] == ["notify"] and o["cont"]["after"]["values"]["final"] == "notice_released",
    {"next_after_kill": o["cont"]["before"]["next"], "final": o["cont"]["after"]["values"]["final"]},
)
s = o["stale"]["after"]
check(
    "gate",
    "stale approval blocked",
    "Approval of v1 after edit to v2 is blocked, no notice, gate asks again",
    s["values"]["gate_result"] == "stale" and o["n_after_stale"] == 0 and s["next"] == ["human_review"],
    s["values"]["audit"][-1],
)
check(
    "gate",
    "unauthorized approval blocked",
    "reviewer-999 is blocked with no notice; assigned reviewer then completes with 1 notice",
    ua["after"]["values"]["gate_result"] == "unauthorized"
    and uk == 0
    and ub["after"]["values"]["final"] == "notice_released"
    and n(ud, "notice_sent") == 1,
    ub["after"]["values"]["audit"][-3:],
)
check(
    "gate",
    "two invalid responses escalate",
    "Unauthorized then malformed ends in manual_review with 0 notices",
    eo["after"]["values"]["final"] == "manual_review" and n(ed, "notice_sent") == 0,
    eo["after"]["values"]["audit"][-3:],
)
check(
    "gate",
    "negative control, validation off",
    "The same bad approval releases 1 notice, so the block comes from application code",
    go["after"]["values"]["final"] == "notice_released" and n(gd, "notice_sent") == 1,
    go["after"]["values"]["audit"][-2:],
)
check(
    "idempotency",
    "one notice after crash and re-run",
    "2 attempts, 1 notice",
    n(d, "notice_attempt") == 2 and n(d, "notice_sent") == 1,
    {"attempts": n(d, "notice_attempt"), "sent": n(d, "notice_sent")},
)
check(
    "idempotency",
    "duplicate approval after completion",
    "Resuming a finished case adds no notice",
    o["again"]["after"]["values"]["final"] == "notice_released" and n(d, "notice_sent") == 1,
    n(d, "notice_sent"),
)
check(
    "idempotency",
    "negative control, no key",
    "Without the key the same crash gives 2 notices",
    kc.get("crashed") == 137 and n(kd, "notice_sent") == 2,
    n(kd, "notice_sent"),
)

log = d / "audit.jsonl"
es = read_entries(log)


def rebuild(entries):
    out = []
    for e in entries:
        r = e.refs
        out.append(
            {
                "intake": "intake",
                "draft": f"draft:v{r.get('version')}",
                "gate_blocked": f"gate_blocked:{r.get('reason')}",
                "review": f"review:{r.get('decision')}:{r.get('reviewer')}:v{r.get('current_version')}",
                "edit_applied": f"edit_applied:v{r.get('version')}",
                "notice": f"notify:v{str(r.get('key')).rsplit('v', 1)[-1]}",
            }[e.event]
        )
    return out


final = o["again"]["after"]["values"]["audit"]
check(
    "audit",
    "timeline rebuilt from the log alone",
    "Rebuilt events equal the checkpointed trail, and the first entry carries the source hash",
    rebuild(es) == final and es[0].refs["source_sha256"] == sha(src),
    rebuild(es),
)
check(
    "audit",
    "crash visible in the log",
    "Notice entry records that the key already existed",
    es[-1].refs.get("result") == "already_sent_key_matched",
    es[-1].refs,
)
check("audit", "hash chain intact", "Chain verifies", verify_chain(log) == (True, None), len(es))
t = newdir() / "t.jsonl"
t.write_text(log.read_text().replace('"reason": "stale"', '"reason": "valid"'))
bad = verify_chain(t)
check(
    "audit",
    "edited entry detected",
    "Changing the stale entry breaks the chain at that entry",
    bad[0] is False and es[bad[1] - 1].event == "gate_blocked",
    {"first_bad_seq": bad[1]},
)
t.write_text("\n".join(log.read_text().splitlines()[:-1]) + "\n")
check(
    "audit",
    "removed last entry",
    "Chain alone does not detect it (known limit); comparison with checkpoints does",
    verify_chain(t)[0] and rebuild(read_entries(t)) != final,
    "chain ok, checkpoint comparison differs",
)

OUT.mkdir(parents=True, exist_ok=True)
import platform

rep = {
    "case": case,
    "python": sys.version.split()[0],
    "platform": platform.platform(),
    "dependencies": dependency_versions(),
    "checks": res,
    "durability": "sync",
    "observation_default_async_durability_crash_x5": obs,
    "passed": sum(r["result"] == "PASS" for r in res),
    "total": len(res),
}
(OUT / "langgraph_results.json").write_text(json.dumps(rep, indent=2))
shutil.copy(log, OUT / "langgraph_audit_log.jsonl")
shutil.copy(d / "ledger.jsonl", OUT / "langgraph_effect_ledger.jsonl")
for r in res:
    print(r["result"], r["area"], "|", r["check"], "|", str(r["observed"])[:170])
print(rep["passed"], "/", rep["total"])
print("OBSERVATION async x5:", obs)
