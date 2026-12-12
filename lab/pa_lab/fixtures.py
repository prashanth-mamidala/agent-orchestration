"""Fictional synthetic fixtures. Nothing here is a real patient, payer, policy or clinical criterion."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class SyntheticCase:
    case_id: str
    patient_alias: str
    payer: str
    service: str
    policy_id: str
    policy_version: str
    required_evidence: tuple[str, ...]
    provided_evidence: tuple[str, ...]

    def missing_evidence(self, have: tuple[str, ...] | list[str]) -> tuple[str, ...]:
        return tuple(e for e in self.required_evidence if e not in set(have))


# Evidence labels are opaque placeholders; they assert no clinical criteria.
MRI_CASE = SyntheticCase(
    case_id="CASE-0001",
    patient_alias="Patient A (fictional)",
    payer="Northwind Health (fictional payer)",
    service="MRI, lumbar spine (fictional policy)",
    policy_id="FP-MRI-001",
    policy_version="v1",
    required_evidence=("EV-NOTE", "EV-PT-LOG", "EV-IMAGING-ORDER"),
    provided_evidence=("EV-NOTE", "EV-IMAGING-ORDER"),
)

DRAFT_TEXT = "FICTIONAL DRAFT v1: recommend approve under fictional policy FP-MRI-001 v1"
