import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import streamlit as st
from components import ui

sid = ui.setup("DriftTrace", "Why did my AI application's behavior change between two versions?")
b = ui.bundle(sid)
enh = b["investigations"]["drifttrace-enhanced"]
reg = b["regression"]

st.markdown(
    "DriftTrace compares two versions of an AI application on the **same evaluation cases**, finds the cases whose behavior changed, "
    "forms **candidate explanations** from the version diff and traces, and then runs **controlled reruns** (add one change to A, revert one change in B) "
    "to see which explanations the evidence supports, weakens, or cannot decide. It is explicit about uncertainty: it can answer "
    "**“Inconclusive — more evidence is required.”**")

c1, c2, c3, c4 = st.columns(4)
sa, sb = reg["summary_a"], reg["summary_b"]
c1.metric("Cases attempted", reg["n_cases"], help="Same case set run against both versions.")
c2.metric("Evaluable (A → B)", f'{sa["evaluable"]} → {sb["evaluable"]}', help="Cases with defined pass/fail; excludes execution errors and annotator-marked unevaluable cases.")
c3.metric("Pass (A → B)", f'{sa["passed"]} → {sb["passed"]}')
c4.metric("Regressed cases", len(enh["regressed_cases"]), help="Cases with a newly failing check in B (answer, retrieval, citation, abstention or tool).")

v = ui.VERDICT_BADGE.get(enh["verdict"], (enh["verdict"], "dt-muted"))
st.markdown(f"**Selected scenario `{sid}`** &nbsp; {ui.badge(v[0], v[1])} {ui.badge('Recorded · offline deterministic', 'dt-info')}", unsafe_allow_html=True)
st.info(enh["verdict_reason"])

left, right = st.columns([3, 2])
with left:
    st.subheader("What to try first")
    st.markdown(
        "1. **Investigation** – see supported vs. weakened hypotheses for this scenario (default `TST-S11`: one real cause among decoy changes).\n"
        "2. Switch the sidebar to **`TST-S15`** or **`TST-S16`** – the two scenarios that are *inconclusive on purpose* (missing metadata / unrecorded environment change).\n"
        "3. **Regression Cases** and **Trace Explorer** – inspect the actual answers, retrieved passages and citations in A and B.\n"
        "4. **Benchmark Results** – baseline vs. enhanced investigation on the 16 held-out scenarios (with denominators).")
with right:
    st.subheader("The system under test")
    st.markdown(
        "A small **reference support agent** for a fictional product (synthetic docs): BM25 retrieval over versioned documents, a **deterministic extractive** answer generator "
        "(not an LLM), abstention on weak evidence, a status tool, and structured traces. Its documents, chunking, retrieval, prompt policy, generation and tool settings are versioned, "
        "so regressions can be injected and reproduced exactly.")
    st.caption("OrbitDesk was not available; no OrbitDesk integration is claimed.")

st.subheader("Versions in this scenario")
va, vb = b["base"]["version_a"], b["version_b"]
st.dataframe([{"role": "A (base)", "version_id": va["version_id"], "documents": len(va["documents"]), "prompt_version": (va.get("prompt") or {}).get("prompt_version"), "unrecorded sections": ", ".join(s for s in ("chunking", "retrieval", "generation", "prompt", "tools") if va.get(s) is None) or "none"},
              {"role": "B (changed)", "version_id": vb["version_id"], "documents": len(vb["documents"]), "prompt_version": (vb.get("prompt") or {}).get("prompt_version"), "unrecorded sections": ", ".join(s for s in ("chunking", "retrieval", "generation", "prompt", "tools") if vb.get(s) is None) or "none"}],
             hide_index=True, width="stretch")
st.caption("Result provenance: recorded offline-deterministic runs (no model calls). Live LLM commentary is available locally when a provider is configured; it is not part of this public view.")
