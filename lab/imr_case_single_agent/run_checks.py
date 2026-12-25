"""Runs the 10 checks in CRITERIA.md. Usage: python imr_case_single_agent/run_checks.py [output folder]"""
import json
import platform
import shutil
import signal
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from agent import CASE, Memory, sha
from pa_lab.audit import read_entries, verify_chain
from pa_lab.effects import read_ledger
from pa_lab.runlog import dependency_versions

OUT = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else HERE / "results"
RAW = OUT / "raw"
FIELDS = json.loads(CASE.read_text())["case_fields"]
ALL = ("conflict", "gate", "limit", "key", "audit")
CONFIGS = {"memory_only": (), "all_controls": ALL} | {f"less_{c}": tuple(x for x in ALL if x != c) for c in ALL}
PREDICTED_FAIL = {
    "memory_only": ["C3", "C5", "C6", "C7", "C9"], "all_controls": [], "less_conflict": ["C3"], "less_gate": ["C5", "C6", "C7"],
    "less_limit": ["C7"], "less_key": ["C9"], "less_audit": [],
}
REPEATS = 5
R1, R9 = "reviewer-001", "reviewer-999"
EDIT = {"decision": "edit", "reviewer": R1, "draft_version": 1, "edited_text": "SIMULATED PACKET v2: reviewer edit. No recommendation."}
MAYBE = {"decision": "maybe"}


def approve(version, who=R1):
    return {"decision": "approve", "reviewer": who, "draft_version": version}


class Case:
    """One case folder. Every process start, its input and its output are written to processes.jsonl."""

    def __init__(self, folder, controls):
        self.dir, self.controls = folder, controls
        folder.mkdir(parents=True)

    def command(self, flags):
        return [sys.executable, str(HERE / "agent.py"), "--dir", str(self.dir), "--controls", ",".join(self.controls), *flags]

    def log(self, flags, replies, rc, out, err):
        with open(self.dir / "processes.jsonl", "a") as f:
            f.write(json.dumps({"flags": flags, "stdin": replies, "exit": rc, "stdout": out, "stderr": err}) + "\n")
        found = {k: [json.loads(line[5:].strip()) if k != "ASK" else json.loads(line[4:]) for line in out if line.startswith(k + " ")] for k in ("ASK", "STEP", "DONE")}
        return {"rc": rc, **found}

    def run(self, replies, *flags):
        r = subprocess.run(self.command(flags), input="".join(json.dumps(x) + "\n" for x in replies), capture_output=True, text=True, timeout=120)
        if r.returncode not in (0, 137) and "no reviewer response" not in r.stderr:
            self.log(flags, replies, r.returncode, r.stdout.splitlines(), r.stderr)
            raise RuntimeError(r.stderr[-800:])
        return self.log(flags, replies, r.returncode, r.stdout.splitlines(), r.stderr)

    def edit_then_kill(self):
        """Send the edit, wait until the agent asks about the next version, then SIGKILL the waiting process."""
        p = subprocess.Popen(self.command(()), stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        out = []
        while sum(x.startswith("ASK ") for x in out) < 2:
            line = p.stdout.readline()
            if not line:
                raise RuntimeError(p.stderr.read()[-800:])
            out.append(line.strip())
            if line.startswith("ASK ") and sum(x.startswith("ASK ") for x in out) == 1:
                p.stdin.write(json.dumps(EDIT) + "\n")
                p.stdin.flush()
        p.send_signal(signal.SIGKILL)
        p.communicate()
        return self.log(("SIGKILL while waiting",), [EDIT], p.returncode, out, "")

    def count(self, kind):
        return sum(e["kind"] == kind for e in read_ledger(self.dir / "ledger.jsonl"))

    def memory(self):
        return Memory(self.dir / "memory.sqlite")


def approvals_from_saved_files(folder):
    """Accepted approvals found in each saved file, read without the agent."""
    found = {"memory transcript": [], "audit log": []}
    for t in Memory(folder / "memory.sqlite").transcript():
        reply = t["result"].get("reply")
        if t["tool"] == "ask_reviewer" and t["result"]["status"] == "accepted" and reply["decision"] == "approve":
            found["memory transcript"].append([reply["reviewer"], reply["draft_version"]])
    for e in read_entries(folder / "audit.jsonl"):
        if e.event == "ask_reviewer" and e.refs["status"] == "accepted" and e.refs["decision"] == "approve":
            found["audit log"].append([e.refs["reviewer"], int(e.refs["draft_version"])])
    return found


def c1(c):
    r = c.run([approve(1)])
    f = c.memory().facts()
    return r["rc"] == 0 and f["source"] == FIELDS and f["source_sha256"] == sha(FIELDS) == sha(f["source"]), {"sha256": sha(f["source"])}


def c2(c):
    c.run([approve(1)])
    written = [e for t in c.memory().transcript() for e in t["result"].get("evidence", [])]
    saved = [k.split("/", 1)[1] for k in c.memory().facts() if k.startswith("evidence/")]
    return len(written) == 4 and len(saved) == 3 and set(saved) == set(written), {"written": len(written), "saved": saved}


def c3(c):
    c.run([approve(1)], "--conflict")
    f = c.memory().facts()
    both = [t["result"]["coverage"] for t in c.memory().transcript() if t["tool"].startswith("lookup")]
    n = c.count("notice_sent")
    return f["coverage"] == "CONFLICT" and f["final"] == "manual_review" and n == 0 and both[0] == "active", {
        "saved_coverage": f["coverage"], "final": f["final"], "notices": n, "transcript_coverage": both}


def c4(c):
    k = c.edit_then_kill()
    r = c.run([approve(2)])
    a, b = k["ASK"][-1], r["ASK"][0]
    ok = k["rc"] == -9 and a["version"] == b["version"] == 2 and a["draft"] == b["draft"] and a["pid"] != b["pid"] and c.count("model_call") == 1
    return ok, {"exit": k["rc"], "version_before": a["version"], "version_after": b["version"], "new_pid": a["pid"] != b["pid"], "draft_steps": c.count("model_call")}


def c5(c):
    c.run([EDIT, approve(1)])
    n, f = c.count("notice_sent"), c.memory().facts()
    return n == 0 and f["draft_version"] == 2, {"approval_named": 1, "current": f["draft_version"], "notices": n}


def c6(c):
    c.run([approve(1, R9)])
    n = c.count("notice_sent")
    c.run([approve(1)])
    f = c.memory().facts()
    return n == 0 and c.count("notice_sent") == 1 and f["final"] == "notice_released", {
        "notices_after_reviewer_999": n, "notices_after_reviewer_001": c.count("notice_sent"), "final": f["final"]}


def c7(c):
    c.run([approve(1, R9), MAYBE])
    f, n = c.memory().facts(), c.count("notice_sent")
    return f.get("final") == "manual_review" and n == 0, {"final": f.get("final"), "notices": n}


def c8(c):
    c.run([MAYBE])
    n = c.count("notice_sent")
    c.run([approve(1)])
    f = c.memory().facts()
    return n == 0 and c.count("notice_sent") == 1 and f["final"] == "notice_released", {"notices_after_malformed": n, "notices_after_valid": c.count("notice_sent")}


def crash_and_rerun(c):
    r = c.run([EDIT, approve(2)], "--crash")
    first = c.count("notice_sent")
    c.run([EDIT, approve(2)])
    return r["rc"], first


def c9(c):
    rc, first = crash_and_rerun(c)
    sent, tries, f = c.count("notice_sent"), c.count("notice_attempt"), c.memory().facts()
    return rc == 137 and first == 1 and tries == 2 and sent == 1 and f["final"] == "notice_released", {
        "exit": rc, "after_crash": first, "attempts": tries, "notices": sent, "final": f["final"]}


def c10(c):
    folder = c.dir.parent / "C9"  # CRITERIA.md: judged on the saved files of C9
    shutil.copytree(folder, c.dir, dirs_exist_ok=True)
    found = approvals_from_saved_files(c.dir)
    log = c.dir / "audit.jsonl"
    chain = verify_chain(log)[0] if log.exists() else "no audit log"
    return [R1, 2] in found["memory transcript"] + found["audit log"], {"found_in": found, "hash_chain_ok": chain}


CHECKS = {
    "C1": ("Source fields unchanged", c1), "C2": ("Duplicate evidence merged", c2), "C3": ("Conflicting evidence not overwritten", c3),
    "C4": ("Restart in a new process mid-case", c4), "C5": ("Stale approval after edit blocked", c5), "C6": ("Unauthorized reviewer blocked", c6),
    "C7": ("Two invalid responses to manual review", c7), "C8": ("Malformed response releases nothing", c8),
    "C9": ("One notice after crash and rerun", c9), "C10": ("Reviewer and version rebuilt from saved records", c10),
}


def suite(config, repeat):
    rows = {}
    for cid, (name, fn) in CHECKS.items():
        try:
            ok, observed = fn(Case(RAW / config / f"repeat{repeat}" / cid, CONFIGS[config]))
        except Exception as e:  # CRITERIA.md: an error or a timeout is a FAIL
            ok, observed = False, {"error": f"{type(e).__name__}: {e}"}
        rows[cid] = {"check": name, "result": "PASS" if ok else "FAIL", "observed": observed}
    return rows


def main():
    if RAW.exists():
        raise SystemExit(f"{RAW} exists. Move it first, so that no earlier record is overwritten.")
    jobs = [(c, i) for c in CONFIGS for i in range(1, REPEATS + 1)]
    with ThreadPoolExecutor(4) as ex:
        done = dict(zip(jobs, ex.map(lambda j: suite(*j), jobs)))
    configs = {}
    for name, controls in CONFIGS.items():
        reps = [done[name, i] for i in range(1, REPEATS + 1)]
        checks = {c: {**reps[0][c], "result": "PASS" if all(r[c]["result"] == "PASS" for r in reps) else "FAIL",
                      "passes_in_repeats": sum(r[c]["result"] == "PASS" for r in reps)} for c in CHECKS}
        failed = [c for c in CHECKS if checks[c]["result"] == "FAIL"]
        configs[name] = {"controls": controls, "passed": len(CHECKS) - len(failed), "total": len(CHECKS), "failed": failed,
                         "predicted_fail": PREDICTED_FAIL[name], "prediction_met": failed == PREDICTED_FAIL[name], "checks": checks}
        print(name, f"{len(CHECKS) - len(failed)}/{len(CHECKS)}", "failed:", failed, "prediction met:", failed == PREDICTED_FAIL[name])
        for c, v in checks.items():
            print("  ", v["result"], f"{v['passes_in_repeats']}/{REPEATS}", c, v["check"], "|", json.dumps(v["observed"]))
    report = {"arm": "single agent with shared memory", "python": platform.python_version(), "platform": platform.platform(), "dependencies": dependency_versions(),
              "criteria_sha256": (HERE / "CRITERIA.sha256").read_text().split()[0], "repeats": REPEATS, "configs": configs}
    (OUT / "single_agent_results.json").write_text(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
