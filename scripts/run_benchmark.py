"""Run scenarios end-to-end (offline deterministic): runs, regression detection, baselines, enhanced investigation, scoring.

  python scripts/run_benchmark.py --split dev
  python scripts/run_benchmark.py --split test
  python scripts/run_benchmark.py --scenario TST-S05
Writes artifacts to data/sample_runs/<split>/ .
"""
import _bootstrap  # noqa: F401
import argparse, json, time
from drifttrace.benchmarking import artifacts as art
from drifttrace.benchmarking.scenarios import list_scenarios, load_ground_truth, materialize
from drifttrace.benchmarking.scoring import aggregate, score
from drifttrace.comparison.regression import compare_runs
from drifttrace.investigation.baselines import baseline_diff_only, baseline_trace_heuristic
from drifttrace.investigation.engine import investigate
from drifttrace.versioning.builder import build_base_version
from drifttrace.versioning.diff import diff_versions


def run_split(split: str, only: str | None = None) -> list[dict]:
    base = build_base_version()
    rows, base_written = [], False
    for sc in list_scenarios(split):
        if only and sc["scenario_id"] != only:
            continue
        inp = materialize(sc, base)
        if not base_written:
            art.write_json(art.base_path(split), {"version_a": inp.version_a.model_dump(), "run_a": inp.run_a.model_dump(), "cases": [c.model_dump() for c in inp.cases]})
            base_written = True
        gt = load_ground_truth(sc["scenario_id"])
        reg = compare_runs(inp.cases, inp.run_a, inp.run_b)
        reports = {"drifttrace-enhanced": investigate(inp), "baseline-diff-only": baseline_diff_only(inp), "baseline-trace-heuristic": baseline_trace_heuristic(inp)}
        scores = {m: score(r, gt) for m, r in reports.items()}
        art.write_json(art.scenario_path(split, sc["scenario_id"]), {
            "scenario": sc, "version_b": inp.version_b.model_dump(), "run_b": inp.run_b.model_dump(),
            "version_diff": diff_versions(inp.version_a, inp.version_b).model_dump(), "regression": reg.model_dump(),
            "investigations": {m: r.model_dump() for m, r in reports.items()},
            "evaluator_only": {"ground_truth": gt.model_dump(), "scores": scores},
            "generated": {"mode": "offline-deterministic", "llm": None}})
        for m in reports:
            rows.append(scores[m])
        e = reports["drifttrace-enhanced"]
        print(f"{sc['scenario_id']:8s} expected={gt.expected_outcome:13s} enhanced={e.verdict:20s} pred={e.predicted_causal_units} exps={e.budget['experiments_used']}")
    return rows


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", choices=["dev", "test", "all"], default="all")
    ap.add_argument("--scenario")
    a = ap.parse_args()
    splits = ["dev", "test"] if a.split == "all" and not a.scenario else ([("dev" if a.scenario.startswith("DEV") else "test")] if a.scenario else [a.split])
    allrows = {}
    for sp in splits:
        rows = run_split(sp, a.scenario)
        allrows[sp] = {m: aggregate([r for r in rows if r["method"] == m]) for m in sorted({r["method"] for r in rows})}
        allrows[sp + "_rows"] = rows
        print(f"== {sp}")
        for m, ag in allrows[sp].items():
            print(m, json.dumps({k: ag[k] for k in ("n_scenarios", "outcome_correct", "fully_correct", "top1_hit", "r_precision", "false_support_total")}))
    if not a.scenario:
        art.write_json(art.SAMPLE_RUNS_DIR / "benchmark_summary.json", {"splits": allrows, "generated_with": "offline-deterministic"})
