import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import streamlit as st
from components import ui

sid = ui.setup("Trace Explorer", "Event-level traces for one case in both versions.")
b = ui.bundle(sid)
inv = b["investigations"]["drifttrace-enhanced"]
cases = {c["case_id"]: c for c in b["base"]["cases"]}
ta = {t["case_id"]: t for t in b["base"]["run_a"]["traces"]}
tb = {t["case_id"]: t for t in b["run_b"]["traces"]}
ea = {e["case_id"]: e for e in b["base"]["run_a"]["evaluations"]}
eb = {e["case_id"]: e for e in b["run_b"]["evaluations"]}
reg = inv["regressed_cases"]
pool = reg + [c for c in cases if c not in reg]
cid = st.selectbox("Case", pool, format_func=lambda c: f"{'⚠ ' if c in reg else ''}{c} · {cases[c]['question'][:70]}")
c = cases[cid]
st.markdown(f"**{c['question']}**  \n{ui.badge(c['category'], 'dt-muted')} {ui.badge('regressed' if cid in reg else 'unchanged/other', 'dt-bad' if cid in reg else 'dt-muted')}", unsafe_allow_html=True)

col_a, col_b = st.columns(2)
for col, name, t, e in ((col_a, "A", ta[cid], ea[cid]), (col_b, "B", tb[cid], eb[cid])):
    with col:
        st.markdown(f"### Version {name} — `{e['status']}`")
        st.caption(f"{t['version_id']} · run `{t['run_id']}` · {t['duration_ms']} ms · mode {t['mode']} · tokens: {t['token_usage'] or 'n/a (offline)'} · cost: {t['cost_usd'] if t['cost_usd'] is not None else 'n/a'}")
        st.write(t["answer"])
        if t["error"]:
            st.error(t["error"])
        st.caption(f"citations: {t['citations'] or 'none'} (ID-level only; a citation does not prove the passage supports the claim)")
        st.markdown("**Retrieved passages**")
        st.dataframe([{"rank": r["rank"], "chunk": r["chunk_id"], "doc": r["doc_id"], "score": r["score"], "snippet": r["snippet"][:90]} for r in t["retrieved"]] or [{"note": "no retrieval (tool path or none)"}],
                     hide_index=True, width="stretch")
        if t["tool_calls"]:
            st.markdown("**Tool calls**")
            st.dataframe([{"tool": x["tool"], "status": x["status"], "detail": x["detail"], "result": x["result"]} for x in t["tool_calls"]], hide_index=True, width="stretch")
        st.markdown("**Event sequence**")
        st.dataframe([{"#": x["seq"], "type": x["type"], "t_ms": x["t_ms"], "data": str(x["data"])[:140]} for x in t["events"]], hide_index=True, width="stretch")
        st.caption("checks: " + ", ".join(f"{k}={v}" for k, v in e["checks"].items() if v is not None) + (" · " + "; ".join(e["failure_reasons"]) if e["failure_reasons"] else ""))

ra, rb = [r["chunk_id"] for r in ta[cid]["retrieved"]], [r["chunk_id"] for r in tb[cid]["retrieved"]]
st.subheader("Differences")
st.markdown(f"- Retrieved only in A: `{sorted(set(ra) - set(rb)) or 'none'}`  \n- Retrieved only in B: `{sorted(set(rb) - set(ra)) or 'none'}`  \n"
            f"- Citations changed: `{ta[cid]['citations']} → {tb[cid]['citations']}`  \n- Abstained: A={ta[cid]['abstained']} B={tb[cid]['abstained']}")
related = [x for x in inv["evidence"] if cid in x["case_ids"]]
if related:
    st.subheader("Linked evidence")
    for x in related:
        st.markdown(f"- `{x['evidence_id']}` ({x['kind']}) {x['summary'][:260]}")
