"""The only data an investigator may receive (no ground truth, no scenario manifests)."""
from __future__ import annotations
from pydantic import BaseModel
from drifttrace.datasets.cases import EvalCase
from drifttrace.experiments.runner import RunSet
from drifttrace.versioning.models import VersionRecord


class InvestigationInput(BaseModel):
    scenario_id: str
    version_a: VersionRecord
    version_b: VersionRecord          # as recorded (may contain unknown sections)
    cases: list[EvalCase]
    run_a: RunSet
    run_b: RunSet
