"""Run records: date, code version, dependency versions, configuration, input, expected, observed, location, limits."""
from __future__ import annotations

import hashlib
import json
import platform
import sys
import uuid
from dataclasses import asdict, dataclass, replace
from datetime import datetime, timezone
from importlib import metadata
from pathlib import Path
from typing import Any

PACKAGES = (
    "langgraph", "langchain", "langchain-core", "langgraph-checkpoint",
    "langgraph-checkpoint-sqlite", "langgraph-prebuilt", "langsmith",
    "autogen-agentchat", "autogen-core", "autogen-ext",
)
LAB_ROOT = Path(__file__).resolve().parent.parent


@dataclass(frozen=True)
class RunRecord:
    run_id: str
    experiment: str
    variant: str
    date_utc: str
    code_version: str
    python: str
    platform: str
    dependencies: dict[str, str]
    config: dict[str, Any]
    synthetic_input: dict[str, Any]
    expected: str
    observed: str
    expectation_met: bool | None
    log_location: str
    limits: str
    claim_supported: str


def dependency_versions() -> dict[str, str]:
    out: dict[str, str] = {}
    for name in PACKAGES:
        try:
            out[name] = metadata.version(name)
        except metadata.PackageNotFoundError:
            out[name] = "not installed"
    return out


def code_version(roots: tuple[str, ...] = ("pa_lab", "experiments")) -> str:
    """No git repository here, so the code version is a SHA-256 over all lab source files."""
    digest = hashlib.sha256()
    for root in roots:
        for path in sorted((LAB_ROOT / root).glob("*.py")):
            digest.update(path.name.encode())
            digest.update(path.read_bytes())
    return digest.hexdigest()[:16]


def make_record(
    *, experiment: str, variant: str, config: dict[str, Any], synthetic_input: dict[str, Any],
    expected: str, observed: str, expectation_met: bool | None, limits: str, claim_supported: str,
    runs_dir: Path,
) -> RunRecord:
    now = datetime.now(timezone.utc)
    record = RunRecord(
        run_id=f"{experiment}-{variant}-{now.strftime('%Y%m%dT%H%M%S')}-{uuid.uuid4().hex[:6]}",
        experiment=experiment, variant=variant, date_utc=now.isoformat(timespec="seconds"),
        code_version=code_version(), python=sys.version.split()[0], platform=platform.platform(),
        dependencies=dependency_versions(), config=config, synthetic_input=synthetic_input,
        expected=expected, observed=observed, expectation_met=expectation_met,
        log_location="", limits=limits, claim_supported=claim_supported,
    )
    runs_dir.mkdir(parents=True, exist_ok=True)
    path = runs_dir / f"{record.run_id}.json"
    record = replace(record, log_location=str(path))
    path.write_text(json.dumps(asdict(record), indent=2, default=str))
    return record
