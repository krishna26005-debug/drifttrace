"""Shared UI helpers for the DriftTrace Streamlit app."""
from __future__ import annotations
import os, sys
from pathlib import Path
import streamlit as st

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from drifttrace.llm.config import LLMConfig  # noqa: E402
from drifttrace.storage.repository import Repository  # noqa: E402

DEFAULT_SCENARIO = "TST-S11"
READ_ONLY = os.environ.get("DRIFTTRACE_READ_ONLY", "0") == "1"

from components import theme  # noqa: E402
CSS = theme.CSS

RESULT_BADGE = {
    "supported_within_tested_environment": ("Supported (within tested environment)", "dt-ok"),
    "weakened_by_available_evidence": ("Weakened by evidence", "dt-bad"),
    "inconclusive": ("Inconclusive", "dt-warn"),
}
VERDICT_BADGE = {"identified": ("Identified (within tested environment)", "dt-ok"), "partially_explained": ("Partially explained", "dt-warn"),
                 "inconclusive": ("Inconclusive — more evidence is required", "dt-warn"), "no_regression": ("No regression observed", "dt-info"),
                 "candidates_only": ("Candidates only (no reruns)", "dt-muted")}


def badge(text: str, cls: str = "dt-muted") -> str:
    return f'<span class="dt-badge {cls}">{text}</span>'


@st.cache_resource
def repo() -> Repository:
    return Repository()


def setup(title: str, subtitle: str = "") -> str:
    """Page chrome + scenario selector. Returns the selected scenario id."""
    st.markdown(CSS, unsafe_allow_html=True)
    r = repo()
    scen = r.scenarios()
    with st.sidebar:
        st.markdown("### DriftTrace")
        st.caption("AI regression investigation & reliability platform")
        ids = [s["scenario_id"] for s in scen]
        if not ids:
            st.error("No benchmark artifacts found. Run `python scripts/run_benchmark.py` first.")
            st.stop()
        labels = {s["scenario_id"]: f'{s["scenario_id"]} · {s["split"]} · {s["enhanced_verdict"]}' for s in scen}
        default = ids.index(DEFAULT_SCENARIO) if DEFAULT_SCENARIO in ids else 0
        sid = st.selectbox("Scenario", ids, index=default, format_func=lambda i: labels[i], key="scenario",
                           help="Each scenario is a pair of versions (A = base, B = changed) evaluated on the same cases. 'test' scenarios are the held-out set.")
        st.markdown(badge("Recorded results", "dt-info") + badge("Offline deterministic", "dt-muted") + badge("No live LLM", "dt-muted"), unsafe_allow_html=True)
        st.caption("Synthetic knowledge base & scenarios. Numbers shown come from `data/sample_runs` produced by `scripts/run_benchmark.py`.")
        if READ_ONLY:
            st.caption("Read-only demo: writes disabled.")
    st.title(title)
    if subtitle:
        st.caption(subtitle)
    return sid


def bundle(sid: str) -> dict:
    b = repo().bundle(sid)
    if b is None:
        st.error(f"Scenario {sid} not found.")
        st.stop()
    return b


def llm_status() -> dict:
    cfg = LLMConfig.from_env(load_dotenv_file=False)
    return cfg.public() | {"live": cfg.is_live()}
