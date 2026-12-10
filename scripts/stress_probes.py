"""Exploratory probes OUTSIDE the scored benchmark: situations the investigator is not designed for.
Results are descriptive (no ground-truth scoring) and feed reports/FAILURE_ANALYSIS.md.   python scripts/stress_probes.py
"""
import _bootstrap  # noqa: F401
import json
from drifttrace.benchmarking.artifacts import write_json
from drifttrace.datasets.cases import load_cases
from drifttrace.experiments.controlled import Budget
from drifttrace.experiments.runner import run_version
from drifttrace.investigation.engine import investigate
from drifttrace.investigation.inputs import InvestigationInput
from drifttrace.reference_agent.tools import ToolEnv
from drifttrace.utils.paths import REPORTS_DIR
from drifttrace.versioning.builder import apply_ops, build_base_version

base = build_base_version()
cases = load_cases("test")


def make(name, ops, env=None, unrecord=()):
    rec, e, true = apply_ops(base, ops, f"V-PROBE-{name}")
    ra = run_version(base, cases, split="test")
    rb = run_version(true, cases, env=env, split="test")
    for s in unrecord:
        setattr(rec, s, None)
    rb.version_id, rb.fingerprint = rec.version_id, rec.fingerprint()
    return InvestigationInput(scenario_id=f"PROBE-{name}", version_a=base, version_b=rec, cases=cases, run_a=ra, run_b=rb)


def summarize(name, desc, rep):
    out = {"probe": name, "description": desc, "verdict": rep.verdict, "predicted_causal_units": rep.predicted_causal_units, "residual_cases": rep.residual_cases,
           "hypotheses": [{"units": h.change_units, "kind": h.kind, "result": h.result} for h in rep.hypotheses], "experiments": rep.budget["experiments_used"], "reason": rep.verdict_reason}
    print(json.dumps(out, indent=1)[:1800]); print()
    return out


results = []
S = lambda path, v: {"op": "set", "path": path, "value": v}
# P1 -- two leaves of ONE config section changed; only one matters. Granularity limit: the section is the unit.
inp = make("same-section-decoy-leaf", [S("retrieval.top_k", 1), S("retrieval.k1", 1.5)])
results.append(summarize("P1 same-section decoy leaf", "retrieval.top_k 4->1 (matters) and retrieval.k1 1.2->1.5 changed together; units are whole sections", investigate(inp)))
# P2 -- real cause + unrecorded environment outage in the same version
inp = make("cause-plus-env", [{"op": "replace_doc", "file": "modified/KB-SET-001.md"}], env={"service_status_fail": True})
results.append(summarize("P2 real cause + unrecorded env fault", "doc edit (recorded) AND status-backend outage (unrecorded) both regress different cases", investigate(inp)))
# P3 -- three redundant causes for one case: pairs cannot isolate
pool = {"stale_exp": {"op": "add_doc", "file": "stale/KB-SET-003L.md"}, "mod_exp": {"op": "replace_doc", "file": "modified/KB-SET-003.md"}}
inp = make("triple-redundant", [pool["stale_exp"], pool["mod_exp"], S("retrieval.min_score", 99.0)])   # third change breaks everything (no retrieval)
results.append(summarize("P3 three overlapping causes", "stale doc + modified doc + retrieval.min_score=99 (retrieval returns nothing): later cause masks earlier ones", investigate(inp)))
# P4 -- budget too small
inp = make("budget", [{"op": "add_doc", "file": "stale/KB-SET-004L.md"}, S("generation.max_sentences", 2)])
results.append(summarize("P4 tiny budget (max 3 experiments)", "interaction scenario TST-S13 style with budget 3", investigate(inp, budget=Budget(max_experiments=3, max_case_runs=10_000))))
# P5 -- missing tools metadata only
inp = make("tools-unrecorded", [S("tools.service_status.enabled", False)], unrecord=("tools",))
results.append(summarize("P5 tool config unrecorded", "status tool disabled, but tools section not recorded in B", investigate(inp)))
write_json(REPORTS_DIR / "stress_probes.json", results)
