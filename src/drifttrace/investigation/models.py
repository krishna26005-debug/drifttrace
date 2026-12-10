"""Structured schemas for evidence, controlled experiments, hypotheses and the investigation report."""
from __future__ import annotations
from typing import Any, Optional
from pydantic import BaseModel, Field

RESULTS = ("supported_within_tested_environment", "weakened_by_available_evidence", "inconclusive")
VERDICTS = ("no_regression", "identified", "partially_explained", "inconclusive")


class Evidence(BaseModel):
    evidence_id: str
    kind: str                      # run_diff | version_diff | trace_diff | metadata_gap | repro_check | rerun
    summary: str
    case_ids: list[str] = []
    run_ids: list[str] = []
    unit_ids: list[str] = []
    experiment_id: Optional[str] = None
    data: dict[str, Any] = {}


class CaseOutcome(BaseModel):
    label: str                     # reproduced | partial | not_reproduced | restored | still_failing | error
    failed_signals: list[str] = []
    agreement: bool = True         # all repetitions agreed


class ControlledExperiment(BaseModel):
    experiment_id: str
    name: str
    direction: str                 # add_to_A | revert_in_B | repro_A | repro_B
    units: list[str]
    base_version_id: str
    variant_version_id: str
    variant_fingerprint: str
    case_ids: list[str]
    repetitions: int
    case_runs: int
    outcomes: dict[str, CaseOutcome]
    errors: list[str] = []
    deterministic_agreement: bool = True
    assumptions: list[str] = []


class Hypothesis(BaseModel):
    hypothesis_id: str
    kind: str = "single"           # single | joint
    description: str
    change_units: list[str]
    affected_cases: list[str] = []
    supporting_evidence: list[str] = []      # evidence ids
    contradicting_evidence: list[str] = []
    controlled_tests: list[str] = []         # experiment ids
    result: str = "inconclusive"
    result_reason: str = ""
    explained_cases: list[str] = []
    static_score: float = 0.0
    limitations: list[str] = []
    recommended_next_step: str = ""
    generated_by: str = "deterministic-evidence-rules"


class WorkflowStep(BaseModel):
    step: str
    status: str                    # done | skipped | failed
    detail: str = ""
    duration_ms: float = 0.0


class LLMSection(BaseModel):
    status: str = "disabled"       # disabled | ok | fallback
    provider: Optional[str] = None
    model: Optional[str] = None
    prompt_version: Optional[str] = None
    calls: int = 0
    usage: Optional[dict[str, Any]] = None
    summary: str = ""
    proposals: list[dict[str, Any]] = []
    validation_issues: list[str] = []
    note: str = "Model-generated text is commentary, not evidence. Verdicts come only from deterministic controlled reruns."


class InvestigationReport(BaseModel):
    investigation_id: str
    scenario_id: str
    method: str                    # drifttrace-enhanced | baseline-diff-only | baseline-trace-heuristic
    mode: str = "offline-deterministic"
    version_a: str
    version_b: str
    n_cases: int
    regressed_cases: list[str]
    verdict: str
    verdict_reason: str
    residual_cases: list[str] = []
    ranked_units: list[str] = []
    predicted_causal_units: list[str] = []
    hypotheses: list[Hypothesis] = []
    experiments: list[ControlledExperiment] = []
    evidence: list[Evidence] = []
    workflow: list[WorkflowStep] = []
    budget: dict[str, Any] = {}
    llm: LLMSection = LLMSection()
    review: dict[str, Any] = Field(default_factory=lambda: {"status": "pending_human_review", "reviewer": None, "note": None})
    limitations: list[str] = []
    next_steps_for_human: list[str] = []
    runtime_ms: float = 0.0
    completed: bool = True
    error: Optional[str] = None
