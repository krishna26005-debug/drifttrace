"""Same-case comparison of two runs: transitions, flipped checks, denominators, category breakdown, latency."""
from __future__ import annotations
import statistics
from collections import Counter, defaultdict
from typing import Optional
from pydantic import BaseModel
from drifttrace.datasets.cases import EvalCase
from drifttrace.evaluation.checks import CHECKS, CaseEvaluation
from drifttrace.experiments.runner import RunSet


class CaseDelta(BaseModel):
    case_id: str
    category: str
    transition: str                 # pass_to_fail | fail_to_pass | pass_pass | fail_fail | error | unevaluable
    flipped_to_fail: list[str] = []  # checks True->False
    flipped_to_pass: list[str] = []
    regression_types: list[str] = []  # answer | retrieval | citation | abstention | tool | execution
    status_a: str
    status_b: str


class RunSummary(BaseModel):
    attempted: int
    completed: int
    execution_errors: int
    unevaluable: int
    evaluable: int
    passed: int
    failed: int
    pass_rate: Optional[float]
    check_rates: dict[str, dict[str, Optional[float] | int]]
    median_latency_ms: Optional[float]
    p95_latency_ms: Optional[float]


class RegressionReport(BaseModel):
    version_a: str
    version_b: str
    n_cases: int
    deltas: list[CaseDelta]
    counts: dict[str, int]
    summary_a: RunSummary
    summary_b: RunSummary
    by_category: dict[str, dict[str, int]]
    regression_type_counts: dict[str, int]
    latency_change: dict[str, Optional[float] | bool]

    def regressed_case_ids(self) -> list[str]:
        return [d.case_id for d in self.deltas if d.regression_types]


_TYPE_OF = {"answer_ok": "answer", "retrieval_ok": "retrieval", "citation_ok": "citation", "abstention_ok": "abstention", "tool_ok": "tool"}


def summarize(rs: RunSet) -> RunSummary:
    ev = rs.evaluations
    errs = [e for e in ev if e.status == "error"]
    unev = [e for e in ev if e.status == "unevaluable"]
    scored = [e for e in ev if e.status in ("pass", "fail")]
    passed = [e for e in scored if e.status == "pass"]
    rates = {}
    for k in CHECKS:
        vals = [e.checks.get(k) for e in scored if e.checks.get(k) is not None]
        rates[k] = {"n": len(vals), "passed": sum(1 for v in vals if v), "rate": (sum(1 for v in vals if v) / len(vals)) if vals else None}
    lat = sorted(e.duration_ms for e in ev if e.status != "error")
    p95 = lat[min(len(lat) - 1, int(0.95 * len(lat)))] if lat else None
    return RunSummary(attempted=len(ev), completed=len(ev) - len(errs), execution_errors=len(errs), unevaluable=len(unev),
                      evaluable=len(scored), passed=len(passed), failed=len(scored) - len(passed),
                      pass_rate=(len(passed) / len(scored)) if scored else None, check_rates=rates,
                      median_latency_ms=round(statistics.median(lat), 3) if lat else None, p95_latency_ms=p95)


def classify(a: CaseEvaluation, b: CaseEvaluation, category: str) -> CaseDelta:
    base = dict(case_id=a.case_id, category=category, status_a=a.status, status_b=b.status)
    if "unevaluable" in (a.status, b.status):
        return CaseDelta(transition="unevaluable", **base)
    if "error" in (a.status, b.status):
        types = ["execution"] if b.status == "error" and a.status != "error" else []
        return CaseDelta(transition="error", regression_types=types, **base)
    to_fail = [k for k in CHECKS if a.checks.get(k) is True and b.checks.get(k) is False]
    to_pass = [k for k in CHECKS if a.checks.get(k) is False and b.checks.get(k) is True]
    types = sorted({_TYPE_OF[k] for k in to_fail})
    if a.status == "pass" and b.status == "fail":
        tr = "pass_to_fail"
    elif a.status == "fail" and b.status == "pass":
        tr = "fail_to_pass"
    elif a.status == "pass":
        tr = "pass_pass"
    else:
        tr = "fail_fail"
    return CaseDelta(transition=tr, flipped_to_fail=to_fail, flipped_to_pass=to_pass, regression_types=types, **base)


def compare_runs(cases: list[EvalCase], ra: RunSet, rb: RunSet) -> RegressionReport:
    ea, eb = ra.eval_by_case(), rb.eval_by_case()
    deltas = [classify(ea[c.case_id], eb[c.case_id], c.category) for c in cases if c.case_id in ea and c.case_id in eb]
    counts = dict(Counter(d.transition for d in deltas))
    by_cat: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for d in deltas:
        by_cat[d.category][d.transition] += 1
        by_cat[d.category]["n"] += 1
    rtc = Counter(t for d in deltas for t in d.regression_types)
    sa, sb = summarize(ra), summarize(rb)
    la, lb = sa.median_latency_ms, sb.median_latency_ms
    ratio = (lb / la) if la and lb else None
    lat = {"median_a_ms": la, "median_b_ms": lb, "ratio": round(ratio, 2) if ratio else None,
           "flagged": bool(ratio and ratio > 2.0 and abs(lb - la) > 5.0)}
    return RegressionReport(version_a=ra.version_id, version_b=rb.version_id, n_cases=len(deltas), deltas=deltas, counts=counts,
                            summary_a=sa, summary_b=sb, by_category={k: dict(v) for k, v in by_cat.items()},
                            regression_type_counts=dict(rtc), latency_change=lat)
