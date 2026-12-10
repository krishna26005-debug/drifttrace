"""Real-data experiment: MkDocs docs, real release 1.5.0 (version A) vs real release 1.6.0 (version B).
No injected changes and NO ground-truth labels: findings are validated by manual inspection against the real diff.
   python scripts/real_data_prepare.py   # once (network)
   python scripts/run_real_data.py       # offline from the snapshots
"""
import _bootstrap  # noqa: F401
import json
from pathlib import Path
from drifttrace.benchmarking.artifacts import write_json
from drifttrace.comparison.regression import compare_runs
from drifttrace.datasets.cases import EvalCase, validate_cases
from drifttrace.experiments.runner import run_version
from drifttrace.investigation.baselines import baseline_diff_only, baseline_trace_heuristic
from drifttrace.investigation.engine import investigate
from drifttrace.investigation.inputs import InvestigationInput
from drifttrace.utils.paths import ROOT
from drifttrace.versioning.builder import build_base_version
from drifttrace.versioning.diff import diff_versions
from drifttrace.versioning.models import DocumentRecord

RDIR = ROOT / "data" / "real" / "mkdocs"


def version_from_snapshot(tag: str, base):
    v = base.model_copy(deep=True)
    v.version_id, v.description, v.eval_dataset_version = f"MKDOCS-{tag}", f"MkDocs {tag} documentation (real, BSD-2-Clause)", "mkdocs-real-cases-v1"
    v.documents = {}
    for p in sorted((RDIR / tag).glob("*.md")):
        text = p.read_text(encoding="utf-8")
        did = "MK-" + p.stem.replace("user-guide__", "").replace("__", "-")
        v.documents[did] = DocumentRecord.from_text(did, p.stem, text)
    v.tools = {}                      # no tools for this corpus
    return v


if __name__ == "__main__":
    base = build_base_version()
    A, B = version_from_snapshot("1.5.0", base), version_from_snapshot("1.6.0", base)
    cases = [EvalCase(**json.loads(l)) for l in (ROOT / "benchmarks" / "real" / "mkdocs_cases.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    print("case validation:", validate_cases(cases))
    ra, rb = run_version(A, cases, split="real"), run_version(B, cases, split="real")
    inp = InvestigationInput(scenario_id="REAL-MKDOCS-1.5.0-to-1.6.0", version_a=A, version_b=B, cases=cases, run_a=ra, run_b=rb)
    reg = compare_runs(cases, ra, rb)
    d = diff_versions(A, B)
    reports = {"drifttrace-enhanced": investigate(inp), "baseline-diff-only": baseline_diff_only(inp), "baseline-trace-heuristic": baseline_trace_heuristic(inp)}
    out = {"source": json.loads((RDIR / "SOURCE.json").read_text(encoding="utf-8")), "n_docs": [len(A.documents), len(B.documents)],
           "units": [u.model_dump() for u in d.units], "regression": reg.model_dump(), "investigations": {k: v.model_dump() for k, v in reports.items()},
           "cases": [c.model_dump() for c in cases], "run_a": ra.model_dump(), "run_b": rb.model_dump(), "mode": "offline-deterministic; real docs; no ground truth"}
    write_json(RDIR / "results.json", out)
    print("units:", [u.unit_id for u in d.units])
    print("A:", reg.summary_a.passed, "/", reg.summary_a.evaluable, " B:", reg.summary_b.passed, "/", reg.summary_b.evaluable, " counts:", reg.counts)
    for cd in reg.deltas:
        if cd.regression_types or cd.transition == "fail_to_pass":
            print(" ", cd.case_id, cd.transition, cd.regression_types)
    e = reports["drifttrace-enhanced"]
    print("verdict:", e.verdict, "|", e.verdict_reason[:300])
    for h in e.hypotheses:
        print("  ", h.hypothesis_id, h.change_units, h.result, "explained:", h.explained_cases)
    for m in ("baseline-diff-only", "baseline-trace-heuristic"):
        print(m, "ranked:", reports[m].ranked_units, "pred:", reports[m].predicted_causal_units)
    print("budget:", e.budget)
