"""Scenario loading and materialisation (benchmark harness side).

Hidden-label isolation: ONLY this package reads benchmarks/ground_truth/*. The investigator receives an
``InvestigationInput`` (versions as recorded, recorded runs, evaluation cases) and nothing else.
"""
from __future__ import annotations
import json
from pathlib import Path
from typing import Optional
from pydantic import BaseModel
from drifttrace.datasets.cases import EvalCase, load_cases
from drifttrace.experiments.runner import RunSet, run_version
from drifttrace.investigation.inputs import InvestigationInput
from drifttrace.utils.paths import BENCH_DIR
from drifttrace.versioning.builder import apply_ops, build_base_version
from drifttrace.versioning.models import VersionRecord

VISIBLE_KEYS_FORBIDDEN = {"causal_units", "decoy_units", "expected_outcome", "hidden_ops", "joint_groups", "ground_truth"}


class GroundTruth(BaseModel):
    scenario_id: str
    category: str
    expected_outcome: str             # identified | no_regression | inconclusive
    causal_units: list[str]
    decoy_units: list[str]
    joint_groups: list[list[str]] = []
    hidden_ops: list[dict] = []
    notes: str = ""


def list_scenarios(split: str) -> list[dict]:
    d = BENCH_DIR / "scenarios" / ("dev" if split in ("dev", "development") else "test")
    return [json.loads(p.read_text(encoding="utf-8")) for p in sorted(d.glob("*.json"))]


def load_ground_truth(scenario_id: str) -> GroundTruth:
    raw = json.loads((BENCH_DIR / "ground_truth" / f"{scenario_id}.json").read_text(encoding="utf-8"))
    raw.pop("_warning", None)
    return GroundTruth(**raw)


def materialize(scenario: dict, base: Optional[VersionRecord] = None) -> InvestigationInput:
    base = base or build_base_version()
    gt = load_ground_truth(scenario["scenario_id"])
    ops = scenario["recorded_change_ops"] + gt.hidden_ops
    recorded_b, env, true_b = apply_ops(base, ops, scenario["changed_version_id"], f"Scenario {scenario['scenario_id']} changed version")
    split = scenario["case_split"]
    cases = load_cases(split)
    run_a = run_version(base, cases, env=None, kind="recorded", split=split)
    run_b = run_version(true_b, cases, env=env, kind="recorded", split=split)   # recorded run uses the TRUE config + env
    run_b.version_id = recorded_b.version_id
    run_b.fingerprint = recorded_b.fingerprint()
    return InvestigationInput(scenario_id=scenario["scenario_id"], version_a=base, version_b=recorded_b, cases=cases, run_a=run_a, run_b=run_b)
