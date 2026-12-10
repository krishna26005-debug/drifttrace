"""Baselines that never run controlled reruns.

diff-only        : report changed-case count + configuration differences; rank units by a fixed prior.
trace-heuristic  : rank units by how well each unit's footprint matches observed trace differences
                   (static evidence only, same function the enhanced investigator uses for ordering).
Neither baseline can say "supported", "weakened" or "inconclusive": they always emit candidate explanations
whenever a regression exists. That is a structural limitation of the method, reported as such.
"""
from __future__ import annotations
import time
from drifttrace.investigation.inputs import InvestigationInput
from drifttrace.comparison.regression import compare_runs
from drifttrace.investigation.engine import regression_signatures
from drifttrace.investigation.models import Evidence, InvestigationReport
from drifttrace.investigation.static_evidence import static_link_scores, unit_prior_rank
from drifttrace.versioning.diff import diff_versions


def _base(inp, method, t0, regressed, units, ranked, predicted, reason, ev):
    return InvestigationReport(investigation_id=f"INV-{inp.scenario_id}-{method}", scenario_id=inp.scenario_id, method=method,
                               version_a=inp.version_a.version_id, version_b=inp.version_b.version_id, n_cases=len(inp.cases),
                               regressed_cases=regressed, verdict="no_regression" if not regressed else "candidates_only",
                               verdict_reason=reason, ranked_units=ranked, predicted_causal_units=predicted, evidence=ev,
                               budget={"experiments_used": 0, "case_runs_used": 0}, runtime_ms=round((time.perf_counter() - t0) * 1000, 3),
                               limitations=["Baseline: no controlled reruns; cannot confirm, weaken or declare inconclusive."])


def baseline_diff_only(inp: InvestigationInput) -> InvestigationReport:
    t0 = time.perf_counter()
    sigs = regression_signatures(inp)
    units = diff_versions(inp.version_a, inp.version_b).units
    ranked = [u.unit_id for u in unit_prior_rank(units)]
    ev = [Evidence(evidence_id="EV-001", kind="version_diff", summary=f"{len(units)} differing units; {len(sigs)} regressed cases.", unit_ids=ranked)]
    return _base(inp, "baseline-diff-only", t0, sorted(sigs), units, ranked, ranked if sigs else [],
                 f"{len(sigs)} regressed cases; all {len(units)} recorded differences are listed as candidates (fixed-prior ranking).", ev)


def baseline_trace_heuristic(inp: InvestigationInput) -> InvestigationReport:
    t0 = time.perf_counter()
    sigs = regression_signatures(inp)
    units = diff_versions(inp.version_a, inp.version_b).units
    sc = static_link_scores(units, inp, sigs) if sigs else {}
    prior = {u.unit_id: i for i, u in enumerate(unit_prior_rank(units))}
    ranked = [u.unit_id for u in sorted(units, key=lambda u: (-sc.get(u.unit_id, 0), prior[u.unit_id]))]
    top = max(sc.values(), default=0)
    pred = [u for u in ranked if top > 0 and sc.get(u, 0) >= 0.5 * top] if sigs else []
    ev = [Evidence(evidence_id="EV-001", kind="trace_diff", summary="Static link scores: " + ", ".join(f"{u}={sc.get(u, 0):.2f}" for u in ranked), unit_ids=ranked)]
    return _base(inp, "baseline-trace-heuristic", t0, sorted(sigs), units, ranked, pred,
                 f"{len(sigs)} regressed cases; units whose footprint matches the trace differences are listed (no reruns).", ev)
