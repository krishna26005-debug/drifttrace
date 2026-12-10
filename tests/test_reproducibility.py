"""Committed artifacts must match what the current code produces (scores/verdicts; runtime fields ignored)."""
import json
from drifttrace.benchmarking.scenarios import list_scenarios, load_ground_truth, materialize
from drifttrace.benchmarking.scoring import aggregate, score
from drifttrace.investigation.baselines import baseline_diff_only, baseline_trace_heuristic
from drifttrace.investigation.engine import investigate
from drifttrace.utils.paths import SAMPLE_RUNS_DIR

IGNORE = {"runtime_ms"}


def _rows(split, base):
    rows = []
    for sc in list_scenarios(split):
        inp = materialize(sc, base)
        gt = load_ground_truth(sc["scenario_id"])
        for r in (investigate(inp), baseline_diff_only(inp), baseline_trace_heuristic(inp)):
            rows.append(score(r, gt))
    return rows


def test_committed_summary_matches_fresh_run(base):
    committed = json.loads((SAMPLE_RUNS_DIR / "benchmark_summary.json").read_text(encoding="utf-8"))["splits"]
    for split in ("dev", "test"):
        fresh = _rows(split, base)
        old = committed[split + "_rows"]
        strip = lambda rows: [{k: v for k, v in r.items() if k not in IGNORE} for r in rows]
        assert strip(fresh) == strip(old), f"{split}: committed artifacts are stale; rerun scripts/run_benchmark.py"
        assert {m: aggregate([r for r in fresh if r["method"] == m])["fully_correct"] for m in ("drifttrace-enhanced",)} == \
               {m: committed[split][m]["fully_correct"] for m in ("drifttrace-enhanced",)}


def test_two_independent_investigations_identical(inp):
    a, b = investigate(inp("TST-S13")), investigate(inp("TST-S13"))
    ja, jb = a.model_dump(), b.model_dump()
    for j in (ja, jb):
        j.pop("runtime_ms")
        for w in j["workflow"]:
            w.pop("duration_ms")
    assert ja == jb
