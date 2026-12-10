import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import streamlit as st
from components import ui

sid = ui.setup("Investigation", "Candidate explanations, the evidence behind them, and what controlled reruns showed.")
b = ui.bundle(sid)
method = st.radio("Method", ["drifttrace-enhanced", "baseline-trace-heuristic", "baseline-diff-only"], horizontal=True,
                  help="Baselines never run controlled reruns and cannot say 'supported', 'weakened' or 'inconclusive'.")
inv = b["investigations"][method]
ev = {e["evidence_id"]: e for e in inv["evidence"]}
exps = {x["experiment_id"]: x for x in inv["experiments"]}

lbl, cls = ui.VERDICT_BADGE.get(inv["verdict"], (inv["verdict"], "dt-muted"))
st.markdown(f"{ui.badge(lbl, cls)} {ui.badge('Recorded offline-deterministic run', 'dt-info')} {ui.badge('Method: ' + method, 'dt-muted')}", unsafe_allow_html=True)
st.markdown(inv["verdict_reason"])
m1, m2, m3, m4 = st.columns(4)
m1.metric("Regressed cases", len(inv["regressed_cases"]))
m2.metric("Residual (unexplained)", len(inv["residual_cases"]))
m3.metric("Controlled experiments", inv["budget"].get("experiments_used", 0), help="Each experiment reruns one configuration on a set of cases (2 repetitions).")
m4.metric("Case executions", inv["budget"].get("case_runs_used", 0))

if method != "drifttrace-enhanced":
    st.warning("Baseline output: ranked candidate units only. Ranking: " + ", ".join(f"`{u}`" for u in inv["ranked_units"]))
    st.caption("Predicted causal set by this baseline: " + (", ".join(inv["predicted_causal_units"]) or "none"))
else:
    from components import theme
    g = theme.evidence_graph_3d(inv)
    if g is not None:
        st.subheader("Evidence graph (3D)")
        st.plotly_chart(g, width="stretch")
        st.caption("Drag to rotate, or press ▶ Rotate. Upper ring = change units, lower ring = regressed cases; a line means a recorded hypothesis explains that case "
                   "(green = supported within the tested environment, amber = inconclusive, red = weakened). Layout is cosmetic; links come from the recorded report.")
    st.subheader("Hypotheses")
    for h in inv["hypotheses"]:
        text, cls = ui.RESULT_BADGE[h["result"]]
        title = f'{h["hypothesis_id"]} · {" + ".join(h["change_units"])}' + (" (joint)" if h["kind"] == "joint" else "")
        with st.expander(title, expanded=h["result"] == "supported_within_tested_environment"):
            st.markdown(ui.badge(text, cls) + ui.badge(h["generated_by"], "dt-muted"), unsafe_allow_html=True)
            st.write(h["description"])
            st.write("**Result:** " + h["result_reason"])
            if h["explained_cases"]:
                st.caption("Explained cases: " + ", ".join(h["explained_cases"]))
            ca, cb = st.columns(2)
            with ca:
                st.markdown("**Supporting evidence**")
                for e in h["supporting_evidence"] or []:
                    st.markdown(f"- `{e}` {ev[e]['summary'][:230]}")
                if not h["supporting_evidence"]:
                    st.caption("none")
            with cb:
                st.markdown("**Contradicting / limiting evidence**")
                for e in h["contradicting_evidence"] or []:
                    st.markdown(f"- `{e}` {ev[e]['summary'][:230]}")
                if not h["contradicting_evidence"]:
                    st.caption("none")
            if h["limitations"]:
                st.caption("Limitations: " + " ".join(h["limitations"]))
            st.caption("Recommended next step: " + h["recommended_next_step"])

    st.subheader("Controlled reruns")
    rows = []
    for x in inv["experiments"]:
        counts = {}
        for o in x["outcomes"].values():
            counts[o["label"]] = counts.get(o["label"], 0) + 1
        rows.append({"id": x["experiment_id"], "name": x["name"], "direction": x["direction"], "cases": len(x["case_ids"]), "reps": x["repetitions"],
                     "outcomes": ", ".join(f"{k}:{v}" for k, v in counts.items()), "reps agree": x["deterministic_agreement"], "errors": len(x["errors"])})
    if rows:
        st.dataframe(rows, hide_index=True, width="stretch")
        st.caption("Assumptions on every experiment: " + " ".join(inv["experiments"][0]["assumptions"]))
    else:
        st.info("No controlled reruns were possible or needed for this scenario.")

    st.subheader("Workflow")
    st.dataframe([{"step": w["step"], "status": w["status"], "ms": w["duration_ms"], "detail": w["detail"]} for w in inv["workflow"]], hide_index=True, width="stretch")
    st.caption("A single deterministic workflow (not multiple agents). Duration values are wall-clock on the machine that produced the artifact.")

    st.subheader("Model commentary")
    llm = inv["llm"]
    if llm["status"] == "disabled":
        st.info("No LLM was used for this recorded investigation (offline deterministic mode). Live model commentary is available locally when a provider is configured "
                "(see Methodology). Model text, when present, is labeled commentary and never changes a verdict.")
    else:
        st.write(llm["summary"])

    st.subheader("Limitations & next steps for a human")
    for l in inv["limitations"]:
        st.markdown(f"- {l}")
    for n in inv["next_steps_for_human"]:
        st.markdown(f"- 👤 {n}")

    st.subheader("Human review")
    cur = ui.repo().get_review(inv["investigation_id"]) or inv["review"]
    st.markdown(f"Status: **{cur['status']}**" + (f" — by {cur.get('reviewer')}: {cur.get('note')}" if cur.get("reviewer") else ""))
    if ui.READ_ONLY:
        st.caption("Review controls are disabled in the read-only public demo. Run locally to record reviews.")
    else:
        with st.form("review"):
            status = st.selectbox("Decision", ["approved", "rejected", "needs_more_evidence"])
            who = st.text_input("Reviewer", max_chars=80)
            note = st.text_area("Note", max_chars=1000)
            if st.form_submit_button("Save review") and who.strip():
                ui.repo().set_review(inv["investigation_id"], status, who.strip(), note or None)
                st.success("Review saved to the local database.")
                st.rerun()
