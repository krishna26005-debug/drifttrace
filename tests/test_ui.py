import pathlib, warnings
import pytest
from streamlit.testing.v1 import AppTest

warnings.filterwarnings("ignore")
ROOT = pathlib.Path(__file__).resolve().parents[1]
APP = ROOT / "app"
PAGES = sorted(str(p) for p in (APP / "pages").glob("*.py"))


@pytest.fixture(autouse=True)
def no_credentials(monkeypatch):
    for k in ("LLM_API_KEY", "ANTHROPIC_API_KEY", "OPENAI_API_KEY"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("LLM_PROVIDER", "none")


@pytest.mark.parametrize("page", PAGES)
def test_every_page_renders_without_visitor_credentials(page):
    at = AppTest.from_file(page, default_timeout=60).run()
    assert not at.exception, [e.value for e in at.exception]
    assert at.title and at.title[0].value


def test_entrypoint_starts():
    at = AppTest.from_file(str(APP / "app.py"), default_timeout=60).run()
    assert not at.exception


def test_scenario_switch_changes_content_and_inconclusive_is_labelled():
    at = AppTest.from_file(str(APP / "pages" / "4_Investigation.py"), default_timeout=60).run()
    at.sidebar.selectbox(key="scenario").set_value("TST-S15").run()
    assert not at.exception
    text = " ".join(m.value for m in at.markdown)
    assert "Inconclusive" in text


def test_recorded_label_is_visible_everywhere():
    for page in PAGES:
        at = AppTest.from_file(page, default_timeout=60).run()
        assert any("Recorded results" in m.value for m in at.sidebar.markdown), page


def test_missing_artifacts_show_helpful_message(monkeypatch):
    from drifttrace.benchmarking import artifacts
    monkeypatch.setattr(artifacts, "list_bundles", lambda: [])
    at = AppTest.from_file(str(APP / "pages" / "1_Overview.py"), default_timeout=60).run()
    assert any("No benchmark artifacts" in e.value for e in at.error)
    assert not at.exception


def test_review_controls_disabled_in_read_only(monkeypatch):
    import sys
    sys.path.insert(0, str(APP))
    from components import ui
    monkeypatch.setattr(ui, "READ_ONLY", True)
    at = AppTest.from_file(str(APP / "pages" / "4_Investigation.py"), default_timeout=60).run()
    assert not at.exception
    assert any("disabled in the read-only" in c.value for c in at.caption)
    assert len(at.text_input) == 0


def test_evidence_graph_builds_for_every_scenario():
    import sys, json
    sys.path.insert(0, str(APP))
    from components import theme
    from drifttrace.utils.paths import SAMPLE_RUNS_DIR
    n = 0
    for f in sorted(SAMPLE_RUNS_DIR.glob("*/TST-*.json")) + sorted(SAMPLE_RUNS_DIR.glob("*/DEV-*.json")):
        inv = json.loads(f.read_text(encoding="utf-8"))["investigations"]["drifttrace-enhanced"]
        fig = theme.evidence_graph_3d(inv)
        if fig is not None:
            n += 1
            assert all(t.type == "scatter3d" for t in fig.data)
    assert n >= 20
