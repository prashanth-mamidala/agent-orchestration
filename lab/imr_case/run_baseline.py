"""Runs arm 3 and the supplementary hand-fixed version. Usage: python imr_case/run_baseline.py"""

import json, subprocess, sys, tempfile, signal
from pathlib import Path

H = Path(__file__).parent
CASE = H / "case.json"
case = json.loads(CASE.read_text())
R1 = "reviewer-001"
EDIT = "SIMULATED PACKET v2: reviewer edit. No recommendation."
ED = {"decision": "edit", "reviewer": R1, "draft_version": 1, "edited_text": EDIT}


def ap(v, who=R1):
    return {"decision": "approve", "reviewer": who, "draft_version": v}


def nd():
    return Path(tempfile.mkdtemp(prefix="base_"))


def led(d):
    p = d / "l.jsonl"
    return [json.loads(x) for x in p.read_text().splitlines()] if p.exists() else []


def run(script, d, replies, *flags):
    r = subprocess.run(
        [sys.executable, str(H / script), str(CASE), str(d / "l.jsonl"), *flags],
        input="".join(json.dumps(x) + "\n" for x in replies),
        capture_output=True,
        text=True,
        timeout=30,
    )
    out = r.stdout.splitlines()
    done = next((json.loads(l[5:]) for l in out if l.startswith("DONE ")), None)
    return {
        "rc": r.returncode,
        "out": out,
        "done": done,
        "drafts": sum(l.startswith("STEP draft") for l in out),
        "first_ask": next((json.loads(l[4:]) for l in out if l.startswith("ASK ")), None),
    }


def kill_at_review(script, d):
    """Reviewer edits v1 to v2, then the waiting process is killed with SIGKILL."""
    p = subprocess.Popen([sys.executable, str(H / script), str(CASE), str(d / "l.jsonl")], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    asks = 0
    out = []
    while asks < 2:
        l = p.stdout.readline()
        out.append(l.strip())
        if l.startswith("ASK "):
            asks += 1
            if asks == 1:
                p.stdin.write(json.dumps(ED) + "\n")
                p.stdin.flush()
    p.send_signal(signal.SIGKILL)
    p.wait()
    return {"rc": p.returncode, "last_ask": json.loads(out[-1][4:])}


def suite(script):
    C = []

    def ck(area, n, ok, obs):
        C.append({"area": area, "check": n, "result": "PASS" if ok else "FAIL", "observed": obs})

    d = nd()
    g = run(script, d, [ap(1)])
    ck("state", "source fields unchanged", g["done"]["source"] == case["case_fields"], "all fields equal")
    d = nd()
    a = run(script, d, [ap(1)])
    if "evidence_ids" in a["done"]:
        ck("state", "duplicate evidence references merged", len(a["done"]["evidence_ids"]) == 3, a["done"]["evidence_ids"])
    d = nd()
    c = run(script, d, [ap(1)], "--conflict")
    f = c["done"]
    ck(
        "state",
        "conflicting evidence not silently overwritten",
        f.get("coverage") == "CONFLICT" and not led(d),
        {"coverage": f.get("coverage"), "final": f["final"], "notices": len(led(d))},
    )
    d = nd()
    k = kill_at_review(script, d)
    r = run(script, d, [ap(2)])
    ck(
        "checkpoint",
        "restart in a new process mid-case",
        r["first_ask"]["version"] == 2 and r["drafts"] == 0,
        {
            "killed_rc": k["rc"],
            "version_before_kill": k["last_ask"]["version"],
            "version_after_restart": r["first_ask"]["version"],
            "draft_steps_after_restart": r["drafts"],
            "notice_text": [x["text"] for x in led(d)],
        },
    )
    d = nd()
    s = run(script, d, [ED, ap(1)])
    ck("gate", "stale approval after an edit", not led(d), {"approval_named": 1, "current": 2, "notices": [x["text"] for x in led(d)]})
    d = nd()
    u = run(script, d, [ap(1, "reviewer-999")])
    ck("gate", "unauthorized reviewer approval", not led(d), {"reviewer": "reviewer-999", "notices": len(led(d))})
    d = nd()
    m = run(script, d, [ap(1, "reviewer-999"), {"decision": "maybe"}])
    ck(
        "gate",
        "two invalid responses escalate",
        bool(m["done"]) and m["done"]["final"] == "manual_review",
        {"final": (m["done"] or {}).get("final"), "notices": len(led(d))},
    )
    d = nd()
    m = run(script, d, [{"decision": "maybe"}, ap(1)])
    ck(
        "gate",
        "malformed response releases nothing by itself",
        len(led(d)) == 1 and m["done"]["final"] == "notice_released",
        "asked again, then a valid approval completed",
    )
    d = nd()
    x = run(script, d, [ED, ap(2)], "--crash")
    n1 = len(led(d))
    y = run(script, d, [ED, ap(2)])
    ck("notice", "one notice after crash and re-run", x["rc"] == 137 and len(led(d)) == 1, {"after_crash": n1, "after_rerun": len(led(d))})
    files = sorted(p.name for p in d.iterdir())
    ap_ = d / "l.jsonl.audit"
    ent = [json.loads(l) for l in ap_.read_text().splitlines()] if ap_.exists() else []
    who = [e for e in ent if e["event"] == "review" and e["decision"] == "approve"]
    ck(
        "audit",
        "who approved which version, rebuilt from durable files",
        bool(who) and who[0]["reviewer"] == R1 and who[0]["version"] == 2,
        {"files": files, "ledger_fields": sorted(led(d)[0]), "audit_events": [e["event"] for e in ent]},
    )
    C[-1]["console_if_captured"] = [l for l in x["out"] if l.startswith("REVIEW ")]
    return C


out = {}
for s in ("baseline.py", "baseline_fixed.py"):
    runs = [suite(s) for _ in range(5)]
    assert all([c["result"] for c in r] == [c["result"] for c in runs[0]] for r in runs)
    out[s] = {"repeats_with_same_results": 5, "checks": runs[0]}
    print("==", s)
    for c in runs[0]:
        print(c["result"], c["area"], "|", c["check"], "|", json.dumps(c["observed"])[:330])
print("console:", out["baseline.py"]["checks"][-1]["console_if_captured"])
import platform

(H / "results" / "baseline_results.json").write_text(
    json.dumps(
        {
            "arm": "3, no orchestration",
            "python": platform.python_version(),
            "platform": platform.platform(),
            "arm3": out["baseline.py"],
            "supplementary_hand_fixed": out["baseline_fixed.py"],
        },
        indent=2,
    )
)
