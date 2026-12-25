"""Code lines for this arm, with the counting functions of ../imr_case/count_lines.py. The command-line block and runner are left out, as there."""
import contextlib
import io
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
LAB = HERE.parent
sys.path.insert(0, str(LAB / "imr_case"))
with contextlib.redirect_stdout(io.StringIO()):  # the module prints its own table on import
    from count_lines import code, fn

src = (HERE / "agent.py").read_text()
main_line = next(i for i, line in enumerate(src.splitlines(), 1) if line.startswith("if __name__"))
agent = len([i for i in code(src) if i < main_line])
effects = fn(LAB / "pa_lab/effects.py")
wrappers = fn(HERE / "controls.py")
gate = fn(LAB / "experiments/l4_human_gate.py", ["validate_response"])["validate_response"]
rule = fn(LAB / "pa_lab/reducers.py", ["resolve_authoritative"])["resolve_authoritative"]
audit = sum(fn(LAB / "pa_lab/audit.py", ["AuditEntry", "_digest", "read_entries", "append_entry"]).values())
base, controls = agent + effects, wrappers + gate + rule + audit
print("single agent, memory only:", base, "= agent, memory, tools", agent, "+ notice ledger helper", effects)
print("application controls:", controls, "= wrappers", wrappers, "+ reused gate", gate, "+ reused conflict rule", rule, "+ reused audit log", audit)
print("single agent, all controls:", base + controls)
