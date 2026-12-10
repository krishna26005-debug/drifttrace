import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import plotly.graph_objects as go
import streamlit as st
from components import ui

sid = ui.setup("Regression Cases", "Same cases, two versions: which behaviors changed?")
b = ui.bundle(sid)
reg = b["regression"]
sa, sb = reg["summary_a"], reg["summary_b"]
cases = {c["case_id"]: c for c in b["base"]["cases"]}
ta = {t["case_id"]: t for t in b["base"]["run_a"]["traces"]}
tb = {t["case_id"]: t for t in b["run_b"]["traces"]}
ea = {e["case_id"]: e for e in b["base"]["run_a"]["evaluations"]}
eb = {e["case_id"]: e for e in b["run_b"]["evaluations"]}

st.subheader("Denominators")
st.dataframe([{"": "A", **{k: sa[k] for k in ("attempted", "completed", "execution_errors", "unevaluable", "evaluable", "passed", "failed")}, "pass rate": f"{sa['passed']}/{sa['evaluable']}"},
              {"": "B", **{k: sb[k] for k in ("attempted", "completed", "execution_errors", "unevaluable", "evaluable", "passed", "failed")}, "pass rate": f"{sb['passed']}/{sb['evaluable']}"}], hide_index=True, width="stretch")
st.caption("Pass = behavior check only (answer/abstention/tool). Retrieval and citation are reported separately below and are never merged into one score. 'unevaluable' = ambiguous cases the annotator excluded.")

st.subheader("Separate measures (A vs B)")
rows = []
for k, name in (("answer_ok", "Answer / behavior"), ("retrieval_ok", "Retrieval (relevant docs retrieved)"), ("citation_ok", "Citation (ID-level heuristic)"), ("abstention_ok", "Abstention correct"), ("tool_ok", "Tool succeeded")):
    ra, rb = sa["check_rates"][k], sb["check_rates"][k]
    rows.append({"measure": name, "A": f"{ra['passed']}/{ra['n']}", "B": f"{rb['passed']}/{rb['n']}"})
rows.append({"measure": "Median latency (ms, wall-clock; noisy)", "A": f'{sa["median_latency_ms"]} ms', "B": f'{sb["median_latency_ms"]} ms'})
st.dataframe(rows, hide_index=True, width="stretch")
if reg["latency_change"]["flagged"]:
    st.warning("Latency change flagged (median ratio > 2× and > 5 ms).")

st.subheader("Transitions by category")
cats = sorted(reg["by_category"])
order = [("pass_to_fail", "Pass → fail", "#FB7185"), ("fail_to_pass", "Fail → pass", "#34D399"), ("fail_fail", "Fail in both", "#FBBF24"), ("pass_pass", "Pass in both", "#4B5683"), ("unevaluable", "Unevaluable", "#8B93B8"), ("error", "Error", "#7C6CFF")]
fig = go.Figure()
for key, label, color in order:
    fig.add_bar(y=cats, x=[reg["by_category"][c].get(key, 0) for c in cats], name=label, orientation="h", marker_color=color)
from components import theme
fig.update_layout(barmode="stack", xaxis_title="cases", bargap=0.3)
theme.style_fig(fig, 380)
fig.update_traces(marker_line_width=0)
st.plotly_chart(fig, width="stretch")

st.subheader("Changed cases")
changed = [d for d in reg["deltas"] if d["regression_types"] or d["transition"] == "fail_to_pass"]
if not changed:
    st.success("No case changed behavior (no newly failing checks, no fail→pass).")
for d in changed:
    cid = d["case_id"]
    c = cases[cid]
    tag = ui.badge("pass → fail", "dt-bad") if d["transition"] == "pass_to_fail" else ui.badge("fail → pass", "dt-ok") if d["transition"] == "fail_to_pass" else ui.badge(d["transition"].replace("_", " "), "dt-warn")
    with st.expander(f"{cid} · {c['category']} · {c['question']}"):
        st.markdown(tag + "".join(ui.badge(t + " regression", "dt-bad") for t in d["regression_types"]), unsafe_allow_html=True)
        k1, k2 = st.columns(2)
        for col, name, t, e in ((k1, "A", ta[cid], ea[cid]), (k2, "B", tb[cid], eb[cid])):
            with col:
                st.markdown(f"**Version {name}** — status: `{e['status']}`")
                st.write(t["answer"])
                st.caption(f"citations: {t['citations'] or 'none'} · retrieved docs: {list(dict.fromkeys(r['doc_id'] for r in t['retrieved'])) or 'none'} · tools: {[x['status'] for x in t['tool_calls']] or 'none'}")
                st.caption("checks: " + ", ".join(f"{k}={v}" for k, v in e["checks"].items() if v is not None))
                if e["failure_reasons"]:
                    st.caption("why: " + "; ".join(e["failure_reasons"]))
        st.caption(f"Expected: {c['expected_behavior']} · must include {c['must_include']} · must not include {c['must_not_include']} · relevant docs {c['relevant_doc_ids']}")
