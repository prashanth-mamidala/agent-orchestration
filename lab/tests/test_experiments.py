"""Regression test: every predeclared expectation in L1 to L3 is met on the pinned environment.

A failure here means behaviour differs from what the experiment predicted (a finding to record, not to hide).
"""
from __future__ import annotations

from pathlib import Path

import pytest

from experiments import l1_state_reducers, l2_checkpoint_resume, l3_routing_cycles, l4_human_gate, l5_memory, l6_autogen_resume, l7_failure_injection, l8_replay_metrics

# Predictions that the lab falsified. They are findings, so the test pins them instead of hiding them.
KNOWN_FALSIFIED = {("L6", "b_save_during_run")}
# Recorded without a prediction (expectation_met is None by design).
OBSERVATION_ONLY = {("L7", "c4_default_durability_crash_observation")}
REQUIRED = ("date_utc", "code_version", "dependencies", "config", "synthetic_input", "expected", "observed", "log_location", "limits")


@pytest.mark.parametrize("module", [l1_state_reducers, l2_checkpoint_resume, l3_routing_cycles, l4_human_gate, l5_memory, l6_autogen_resume, l7_failure_injection, l8_replay_metrics])
def test_expectations_met_and_records_complete(module, tmp_path: Path) -> None:
    records = module.run(tmp_path)
    assert records, "experiment produced no records"
    for rec in records:
        if (rec.experiment, rec.variant) in OBSERVATION_ONLY:
            assert rec.expectation_met is None
        elif (rec.experiment, rec.variant) in KNOWN_FALSIFIED:
            assert rec.expectation_met is False, f"known finding no longer reproduces: {rec.variant}"
        else:
            assert rec.expectation_met is True, f"{rec.experiment}/{rec.variant}: {rec.observed[:300]}"
        data = rec.__dict__
        assert all(data[k] not in (None, "", {}) for k in REQUIRED), rec.variant
        assert Path(rec.log_location).exists()
