import warnings
import pytest
from drifttrace.versioning.builder import build_base_version
from drifttrace.benchmarking.scenarios import list_scenarios, materialize

warnings.filterwarnings("ignore", message=".*httpx.*")


@pytest.fixture(scope="session")
def base():
    return build_base_version()


@pytest.fixture(scope="session")
def scn():
    return {s["scenario_id"]: s for s in list_scenarios("dev") + list_scenarios("test")}


@pytest.fixture(scope="session")
def inp(base, scn):
    cache = {}

    def get(sid):
        if sid not in cache:
            cache[sid] = materialize(scn[sid], base)
        return cache[sid]
    return get


@pytest.fixture(autouse=True)
def _no_live_llm_by_default(monkeypatch):
    """Tests must not depend on a developer's local .env (which may configure a real provider)."""
    monkeypatch.setenv("LLM_PROVIDER", "none")
    monkeypatch.delenv("LLM_API_KEY", raising=False)
