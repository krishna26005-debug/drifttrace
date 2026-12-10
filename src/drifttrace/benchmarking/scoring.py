"""Scoring of investigation reports against ground truth. Metric definitions are fixed in
docs/EVALUATION_METHODOLOGY.md BEFORE the held-out scenarios were evaluated."""
from __future__ import annotations
from typing import Optional
from drifttrace.benchmarking.scenarios import GroundTruth
from drifttrace.investigation.models import InvestigationReport


def predicted_outcome(rep: InvestigationReport) -> str:
    if rep.method == "drifttrace-enhanced":
        return rep.verdict
    return "no_regression" if rep.verdict == "no_regression" else "identified"   # baselines always emit an explanation


def score(rep: InvestigationReport, gt: GroundTruth) -> dict:
    C, D, P = set(gt.causal_units), set(gt.decoy_units), set(rep.predicted_causal_units)
    ranked = rep.ranked_units
    R = len(C)
    out = {"scenario_id": gt.scenario_id, "category": gt.category, "method": rep.method, "expected_outcome": gt.expected_outcome,
           "predicted_outcome": predicted_outcome(rep), "completed": rep.completed}
    out["outcome_correct"] = out["predicted_outcome"] == gt.expected_outcome
    out["top1_hit"] = (ranked[0] in C) if (C and ranked) else None
    out["r_precision"] = (len(set(ranked[:R]) & C) / R) if R else None
    out["pred_precision"] = (len(P & C) / len(P)) if P else None
    out["pred_recall"] = (len(P & C) / R) if R else None
    out["false_support"] = len(P - C)
    out["decoys_flagged"] = len(P & D)
    out["joint_found"] = (all(set(g) <= P for g in gt.joint_groups) if gt.joint_groups else None)
    if gt.expected_outcome == "identified":
        out["fully_correct"] = out["outcome_correct"] and P == C
    elif gt.expected_outcome == "no_regression":
        out["fully_correct"] = out["outcome_correct"] and not P
    else:  # inconclusive expected: must not claim support for anything non-causal
        out["fully_correct"] = out["outcome_correct"] and not (P - C)
    out["experiments"] = rep.budget.get("experiments_used", 0)
    out["case_runs"] = rep.budget.get("case_runs_used", 0)
    out["runtime_ms"] = rep.runtime_ms
    return out


def _mean(xs):
    xs = [x for x in xs if x is not None]
    return (sum(xs) / len(xs), len(xs)) if xs else (None, 0)


def aggregate(rows: list[dict]) -> dict:
    n = len(rows)
    agg = {"n_scenarios": n, "completed": sum(1 for r in rows if r["completed"])}
    for key in ("outcome_correct", "fully_correct"):
        agg[key] = {"k": sum(1 for r in rows if r[key]), "n": n}
    t1 = [r["top1_hit"] for r in rows if r["top1_hit"] is not None]
    agg["top1_hit"] = {"k": sum(t1), "n": len(t1)}
    rp, nrp = _mean([r["r_precision"] for r in rows])
    agg["r_precision"] = {"mean": rp, "n": nrp}
    pp, npp = _mean([r["pred_precision"] for r in rows])
    pr, npr = _mean([r["pred_recall"] for r in rows])
    agg["pred_precision"] = {"mean": pp, "n": npp}
    agg["pred_recall"] = {"mean": pr, "n": npr}
    agg["false_support_total"] = sum(r["false_support"] for r in rows)
    agg["decoys_flagged_total"] = sum(r["decoys_flagged"] for r in rows)
    agg["mean_experiments"] = sum(r["experiments"] for r in rows) / n if n else None
    agg["mean_case_runs"] = sum(r["case_runs"] for r in rows) / n if n else None
    agg["mean_runtime_ms"] = sum(r["runtime_ms"] for r in rows) / n if n else None
    by_expected: dict[str, dict] = {}
    for e in sorted({r["expected_outcome"] for r in rows}):
        sub = [r for r in rows if r["expected_outcome"] == e]
        by_expected[e] = {"n": len(sub), "outcome_correct": sum(1 for r in sub if r["outcome_correct"]), "fully_correct": sum(1 for r in sub if r["fully_correct"])}
    agg["by_expected_outcome"] = by_expected
    return agg
