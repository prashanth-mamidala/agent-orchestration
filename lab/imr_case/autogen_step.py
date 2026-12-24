"""Arm 2, one phase per process. Reuses lab/experiments/l6_autogen_resume.py with this case."""

import sys, json, asyncio, argparse
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from types import SimpleNamespace
import experiments.l6_autogen_resume as l6

c = json.load(open(HERE / "case.json"))
l6.MRI_CASE = SimpleNamespace(case_id=c["case_id"])
l6.DRAFT_TEXT = "SIMULATED PACKET v1 for " + c["case_id"] + ": " + c["case_fields"]["RequestedService"] + ". No recommendation."
p = argparse.ArgumentParser()
for x in ("phase", "db", "ledger", "response"):
    p.add_argument("--" + x)
p.add_argument("--thread", default="t1")
p.add_argument("--seq", type=int)
p.add_argument("--validate", type=int, default=1)
p.add_argument("--nosave", action="store_true")
p.add_argument("--cancel", action="store_true")
a = p.parse_args()
o = asyncio.run(l6.run_phase(a))
if a.phase != "probe_other":
    s = l6.StateStore(l6.Path(a.db)).get(a.thread)
    m = s[1]["agent_states"]["RoundRobinGroupChatManager"]["message_thread"] if s else []
    o["thread"] = [(x["source"], x["content"]) for x in m]
print(json.dumps(o))
