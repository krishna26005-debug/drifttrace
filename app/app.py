"""DriftTrace -- Streamlit entry point.  Run:  streamlit run app/app.py"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "src"))
import streamlit as st  # noqa: E402

st.set_page_config(page_title="DriftTrace", page_icon="🌀", layout="wide")
pages = [
    st.Page("pages/1_Overview.py", title="Overview", default=True),
    st.Page("pages/2_Version_Comparison.py", title="Version Comparison"),
    st.Page("pages/3_Regression_Cases.py", title="Regression Cases"),
    st.Page("pages/4_Investigation.py", title="Investigation"),
    st.Page("pages/5_Trace_Explorer.py", title="Trace Explorer"),
    st.Page("pages/6_Benchmark_Results.py", title="Benchmark Results"),
    st.Page("pages/7_Methodology.py", title="Methodology & Limitations"),
]
st.navigation(pages).run()
