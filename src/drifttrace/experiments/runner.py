"""Run a version over a case set and evaluate. Tracks how many agent executions were performed."""
from __future__ import annotations
import time
from typing import Optional
from pydantic import BaseModel
from drifttrace.datasets.cases import EvalCase
from drifttrace.evaluation.checks import CaseEvaluation, evaluate
from drifttrace.reference_agent.agent import SupportAgent
from drifttrace.reference_agent.tools import ToolEnv
from drifttrace.tracing.schema import RunTrace
from drifttrace.versioning.models import VersionRecord


class RunSet(BaseModel):
    run_set_id: str
    version_id: str
    fingerprint: str
    dataset_version: str
    split: str
    mode: str = "offline-deterministic"
    kind: str = "recorded"            # recorded (baseline/benchmark run) | controlled_rerun
    env: dict = {}
    traces: list[RunTrace]
    evaluations: list[CaseEvaluation]

    def eval_by_case(self) -> dict[str, CaseEvaluation]:
        return {e.case_id: e for e in self.evaluations}

    def trace_by_case(self) -> dict[str, RunTrace]:
        return {t.case_id: t for t in self.traces}


def run_version(rec: VersionRecord, cases: list[EvalCase], env: Optional[dict] = None, repetition: int = 0,
                kind: str = "recorded", split: str = "") -> RunSet:
    agent = SupportAgent(rec, ToolEnv.from_dict(env))
    traces, evals = [], []
    for c in cases:
        tr = agent.answer(c.question, c.case_id, repetition)
        traces.append(tr)
        evals.append(evaluate(c, tr))
    return RunSet(run_set_id=f"RS|{rec.version_id}|{split or 'adhoc'}|{kind}|r{repetition}", version_id=rec.version_id,
                  fingerprint=rec.fingerprint(), dataset_version=cases[0].dataset_version if cases else "", split=split,
                  kind=kind, env=env or {}, traces=traces, evaluations=evals)
