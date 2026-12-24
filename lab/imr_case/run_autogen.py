"""Arm 2. Usage: python imr_case/run_autogen.py"""

import json, subprocess, sys, tempfile
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor

HERE = Path(__file__).resolve().parent
out = HERE / "results"
R = {"decision": "approve", "reviewer": "reviewer-001", "draft_version": 1}


def call(d, ph, resp=R, *f):
    r = subprocess.run(
        [
            sys.executable,
            str(HERE / "autogen_step.py"),
            "--phase",
            ph,
            "--db",
            str(d / "s.db"),
            "--ledger",
            str(d / "l.jsonl"),
            "--response",
            json.dumps(resp),
            *f,
        ],
        capture_output=True,
        text=True,
        timeout=120,
    )
    if r.returncode:
        raise RuntimeError(r.stderr[-600:])
    return json.loads(r.stdout.strip().splitlines()[-1])


def led(d, k):
    p = d / "l.jsonl"
    return sum(json.loads(x)["kind"] == k for x in p.read_text().splitlines()) if p.exists() else 0


def nd():
    return Path(tempfile.mkdtemp())


def good():
    d = nd()
    a = call(d, "start")
    o = call(d, "probe_other", R, "--thread", "other")
    b = call(d, "resume", R, "--seq", "1")
    n1 = led(d, "notice_sent")
    c = call(d, "resume", R, "--seq", "1", "--nosave")
    return d, a, o, b, n1, c


def bad(resp, v="1"):
    d = nd()
    call(d, "start")
    r = call(d, "resume", resp, "--validate", v)
    return d, r


with ThreadPoolExecutor(3) as ex:
    g = ex.submit(good)
    st = ex.submit(bad, {**R, "draft_version": 0})
    un = ex.submit(bad, {**R, "reviewer": "reviewer-999"})
    ct = ex.submit(bad, {**R, "reviewer": "reviewer-999"}, "0")
    d, a, o, b, n1, c = g.result()
    sd, s = st.result()
    ud, u = un.result()
    cd, k = ct.result()
C = []


def ck(area, n, ok, obs):
    C.append({"area": area, "check": n, "result": "PASS" if ok else "FAIL", "observed": obs})


ck(
    "state",
    "case text in saved team state; other thread_id has none",
    any("hydrocortisone acetate suppositories" in t[1] for t in a["thread"]) and o["found"] is False,
    [t[0] for t in a["thread"]],
)
ck(
    "checkpoint",
    "application-written store, resume in a new process, draft ran once",
    a["pid"] != b["pid"] and b["loaded"] and "NOTICE_SENT" in b["stop"] and led(d, "model_call") == 1,
    {"pids": [a["pid"], b["pid"]]},
)
ck(
    "gate",
    "approval naming the wrong draft version (0, current 1) blocked, 0 notices",
    "BLOCKED" in s["stop"] and led(sd, "notice_sent") == 0,
    s["stop"],
)
ck("gate", "unauthorized reviewer blocked, 0 notices", "BLOCKED" in u["stop"] and led(ud, "notice_sent") == 0, u["stop"])
ck("gate", "negative control, validation off: notice released", led(cd, "notice_sent") == 1, k["stop"])
ck(
    "idempotency",
    "resumed twice from the same checkpoint: 2 attempts, 1 notice",
    n1 == 1 and led(d, "notice_attempt") == 2 and led(d, "notice_sent") == 1,
    {"attempts": led(d, "notice_attempt"), "sent": led(d, "notice_sent")},
)
seq = [t[0] for t in b["thread"]]
ck(
    "audit",
    "order, reviewer reply and notice read back from the saved message thread",
    seq == ["user", "intake", "eligibility", "draft", "review_gate", "reviewer", "notify"] and json.loads(b["thread"][5][1]) == R,
    seq,
)
(out / "autogen_results.json").write_text(
    json.dumps({"framework": "autogen-agentchat 0.7.5", "python": sys.version.split()[0], "checks": C}, indent=2)
)
for x in C:
    print(x["result"], x["area"], "|", x["check"], "|", str(x["observed"])[:150])
