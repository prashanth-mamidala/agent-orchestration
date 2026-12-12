from __future__ import annotations

import json
from pathlib import Path

from pa_lab.reducers import CONFLICT, dedupe_append, resolve_authoritative
from pa_lab.runlog import code_version, make_record


def test_dedupe_append_keeps_order_and_drops_duplicates() -> None:
    assert dedupe_append(["A", "B"], ["B", "C"]) == ["A", "B", "C"]


def test_dedupe_append_does_not_mutate_inputs() -> None:
    left = ["A"]
    result = dedupe_append(left, ["B"])
    assert left == ["A"] and result == ["A", "B"] and result is not left


def test_dedupe_append_accepts_none_and_single_string() -> None:
    assert dedupe_append(None, "A") == ["A"]
    assert dedupe_append(["A"], None) == ["A"]


def test_resolve_authoritative_agreement_and_missing() -> None:
    assert resolve_authoritative(None, "eligible") == "eligible"
    assert resolve_authoritative("", "eligible") == "eligible"
    assert resolve_authoritative("eligible", None) == "eligible"
    assert resolve_authoritative("eligible", "eligible") == "eligible"


def test_resolve_authoritative_contradiction_is_conflict_not_overwrite() -> None:
    assert resolve_authoritative("eligible", "unknown") == CONFLICT


def test_code_version_is_stable_between_calls() -> None:
    assert code_version() == code_version()


def test_make_record_writes_a_complete_json_record(tmp_path: Path) -> None:
    rec = make_record(
        experiment="T0", variant="unit", config={"k": 1}, synthetic_input={"x": 1}, expected="e",
        observed="o", expectation_met=True, limits="l", claim_supported="c", runs_dir=tmp_path,
    )
    data = json.loads(Path(rec.log_location).read_text())
    for key in ("date_utc", "code_version", "dependencies", "config", "synthetic_input", "expected", "observed", "log_location", "limits"):
        assert key in data and data[key] not in (None, "")
    assert data["dependencies"]["langgraph"] != "not installed"
