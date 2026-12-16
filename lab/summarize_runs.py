"""Write RUN_SUMMARY.md from runs/*.json (current code version only)."""
from __future__ import annotations

import json
import re
from pathlib import Path

from pa_lab.runlog import code_version

RUNS = Path(__file__).parent / "runs"

# Run records declare expectations with pointers to private evidence-row ids (pattern S3-nn, S4-nn).
# The records themselves are left untouched (they are the evidence); the generated summary drops
# the pointers so it stands alone.
_ROW_ID = re.compile(r"(?:,\s*)?\bS[34]-\d{2}\b(?:\s*[,/]\s*S[34]-\d{2})*:?")


def scrub(text: str) -> str:
    out = _ROW_ID.sub("", text)
    out = re.sub(r"[ ]+\(\s*\)", "", out)
    return re.sub(r"[ ]{2,}", " ", out).strip()


def main() -> None:
    current = code_version()
    records = [json.loads(p.read_text()) for p in sorted(RUNS.glob("L*.json"))]
    records = [r for r in records if r["code_version"] == current]
    first = records[0]
    lines = [
        "# Lab run summary: L1 to L8 (mechanism tests on synthetic data)",
        "",
        f"- Code version (SHA-256 prefix over lab source files; no git repository here): `{current}`",
        f"- Python {first['python']}; platform {first['platform']}",
        f"- Dependencies: {', '.join(f'{k} {v}' for k, v in first['dependencies'].items())}",
        "- Environment: fresh virtual environment `lab/.venv-l1l3` created 11 Dec 2026 from `lab/requirements.lock` (the earlier `lab/.venv` was created 10 Dec 2026).",
        "- Model: `FakeListChatModel` (deterministic, no API key, no network). No real patient, payer or employer data.",
        "- Lab results support mechanism claims only; they say nothing about real turnaround, denial rates or reviewer agreement.",
        f"- Records: {len(records)} (earlier runs on older code are kept in `runs/superseded/`).",
        "",
    ]
    for exp in sorted({r["experiment"] for r in records}):
        lines.append(f"## {exp}")
        for r in (x for x in records if x["experiment"] == exp):
            verdict = {True: "expectation met", False: "EXPECTATION NOT MET", None: "not judged"}[r["expectation_met"]]
            lines += [
                f"### {r['variant']}: {verdict}",
                f"- Run ID / date (UTC): `{r['run_id']}` / {r['date_utc']}",
                f"- Configuration: `{json.dumps(r['config'], default=str)}`",
                f"- Synthetic input: `{json.dumps(r['synthetic_input'], default=str)}`",
                f"- Expected (declared before the run): {scrub(r['expected'])}",
                f"- Observed: {scrub(r['observed'])[:700]}{' …(full text in the JSON record)' if len(scrub(r['observed'])) > 700 else ''}",
                f"- Log location: `{r['log_location']}`",
                f"- Failure or limit: {scrub(r['limits'])}",
                "",
            ]
    (Path(__file__).parent / "RUN_SUMMARY.md").write_text("\n".join(lines))
    print(f"wrote RUN_SUMMARY.md with {len(records)} records")


if __name__ == "__main__":
    main()
