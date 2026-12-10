import sys, json
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import plotly.graph_objects as go
import streamlit as st
from components import ui
from drifttrace.utils.paths import SAMPLE_RUNS_DIR

ui.setup("Benchmark Results", "Baseline vs. enhanced investigation on synthetic scenarios (recorded offline results).")
p = SAMPLE_RUNS_DIR / "benchmark_summary.json"
if not p.exists():
    st.error("benchmark_summary.json missing. Run `python scripts/run_benchmark.py`.")
    st.stop()
S = json.loads(p.read_text(encoding="utf-8"))["splits"]
split = st.radio("Split", ["test", "dev"], horizontal=True, format_func=lambda s: "Held-out (test)" if s == "test" else "Development (used while building)")
agg, rows = S[split], S[split + "_rows"]
st.warning("Synthetic scenarios authored by the same person who built the investigator; results show recovery of *injected* changes in a controlled setting, not real-world root-cause accuracy. "
           "Small n; no confidence intervals are claimed.")
names = {"baseline-diff-only": "Baseline: diff only", "baseline-trace-heuristic": "Baseline: trace heuristic", "drifttrace-enhanced": "DriftTrace (controlled reruns)"}
tab = []
for m in ("baseline-diff-only", "baseline-trace-heuristic", "drifttrace-enhanced"):
    a = agg[m]
    f = lambda d: f'{d["k"]}/{d["n"]}'
    tab.append({"method": names[m], "scenarios": a["n_scenarios"], "outcome correct": f(a["outcome_correct"]), "fully correct": f(a["fully_correct"]), "top-1 hit": f(a["top1_hit"]),
                "R-precision (mean, n)": f'{a["r_precision"]["mean"]:.2f} ({a["r_precision"]["n"]})' if a["r_precision"]["mean"] is not None else "n/a",
                "unsupported causal claims": a["false_support_total"], "decoys flagged": a["decoys_flagged_total"],
                "mean experiments": round(a["mean_experiments"], 1), "mean case runs": round(a["mean_case_runs"], 1), "mean runtime ms": round(a["mean_runtime_ms"], 1)})
st.dataframe(tab, hide_index=True, width="stretch")
st.caption("'Fully correct' = right outcome AND exactly the causal units (see Methodology). Runtime is wall-clock offline compute; model cost = none (no model calls).")

st.subheader("By expected outcome (denominators shown)")
kinds = sorted({r["expected_outcome"] for r in rows})
fig = go.Figure()
from components import theme
colors = {"baseline-diff-only": "#8B93B8", "baseline-trace-heuristic": "#22D3EE", "drifttrace-enhanced": "#7C6CFF"}
for m in names:
    ys, txt = [], []
    for k in kinds:
        sub = [r for r in rows if r["method"] == m and r["expected_outcome"] == k]
        ok = sum(1 for r in sub if r["fully_correct"])
        ys.append(100 * ok / len(sub)); txt.append(f"{ok}/{len(sub)}")
    fig.add_bar(x=[f"{k} (n={len([r for r in rows if r['method'] == m and r['expected_outcome'] == k])})" for k in kinds], y=ys, name=names[m], text=txt, textposition="outside", marker_color=colors[m])
fig.update_layout(yaxis=dict(title="% fully correct", range=[0, 115]), bargap=0.25)
theme.style_fig(fig, 380)
fig.update_traces(marker_line_width=0, textfont_color="#E8EBF8")
st.plotly_chart(fig, width="stretch")
st.caption("Baselines cannot output 'inconclusive', so they score 0 on the inconclusive scenarios by construction.")

st.subheader("Per-scenario results (evaluator view; includes ground truth labels)")
by = {}
for r in rows:
    by.setdefault(r["scenario_id"], {"scenario": r["scenario_id"], "category": r["category"], "expected": r["expected_outcome"]})[r["method"]] = ("✓" if r["fully_correct"] else "✗") + " " + r["predicted_outcome"]
st.dataframe([{**v, "diff-only": v.get("baseline-diff-only"), "trace-heuristic": v.get("baseline-trace-heuristic"), "enhanced": v.get("drifttrace-enhanced")} for v in by.values()],
             hide_index=True, width="stretch", column_order=["scenario", "category", "expected", "diff-only", "trace-heuristic", "enhanced"])
st.caption("Single-change scenarios are trivially solved by any method (one differing unit). Discrimination comes from decoy, interaction and inconclusive scenarios.")
