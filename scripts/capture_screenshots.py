"""Capture real screenshots of the running Streamlit app with Playwright (uses installed Chrome).
   Start the app first:  DRIFTTRACE_READ_ONLY=1 streamlit run app/app.py --server.port 8578
   Then:                 python scripts/capture_screenshots.py [base_url]
"""
import sys
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8578"
OUT = Path(__file__).resolve().parents[1] / "docs" / "screenshots"
OUT.mkdir(parents=True, exist_ok=True)
PAGES = [("Overview", "01_overview"), ("Version Comparison", "02_version_comparison"), ("Regression Cases", "03_regression_cases"),
         ("Investigation", "04_investigation"), ("Trace Explorer", "05_trace_explorer"), ("Benchmark Results", "06_benchmark_results"),
         ("Methodology & Limitations", "07_methodology")]

with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome")
    pg = b.new_page(viewport={"width": 1400, "height": 1000})
    pg.goto(BASE, wait_until="networkidle")
    pg.wait_for_selector("text=DriftTrace", timeout=30000)
    for label, fname in PAGES:
        pg.get_by_role("link", name=label).first.click()
        pg.wait_for_timeout(1500)
        pg.wait_for_function("document.querySelectorAll('[data-testid=stSkeleton], [data-testid=stStatusWidget]').length === 0", timeout=30000)
        pg.wait_for_timeout(1500)
        pg.screenshot(path=str(OUT / f"{fname}.png"), full_page=True)
        errs = pg.locator("[data-testid=stException]").count()
        print(label, "exceptions on page:", errs)
    b.close()
