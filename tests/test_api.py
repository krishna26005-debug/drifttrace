import warnings
import pytest
from fastapi.testclient import TestClient
from drifttrace.api.app import Settings, create_app
from drifttrace.storage.repository import Repository

warnings.filterwarnings("ignore")


def client(read_only=False, token="", llm=None):
    st = Settings()
    st.read_only, st.admin_token = read_only, token
    return TestClient(create_app(Repository(":memory:"), st))


def test_health_and_listing():
    c = client()
    h = c.get("/health").json()
    assert h["status"] == "ok" and h["n_scenarios"] == 24 and "api_key" not in str(h).lower().replace("api_key_configured", "")
    assert len(c.get("/versions").json()["versions"]) >= 10
    assert len(c.get("/scenarios").json()["scenarios"]) == 24


def test_scenarios_do_not_expose_ground_truth():
    body = client().get("/scenarios").text + client().get("/scenarios/TST-S10").text
    for k in ("causal_units", "decoy_units", "expected_outcome", "hidden_ops", "ground_truth"):
        assert k not in body


def test_comparison_and_investigation_retrieval():
    c = client()
    cmp_ = c.get("/comparisons/CMP-TST-S10").json()
    assert cmp_["regression"]["counts"]["pass_to_fail"] >= 1 and cmp_["version_diff"]["units"]
    inv = c.get("/investigations/INV-TST-S10-enhanced").json()
    assert inv["verdict"] == "identified" and inv["hypotheses"] and inv["review"]["status"] == "pending_human_review"
    tr = c.get("/investigations/INV-TST-S10-enhanced/trace").json()
    assert tr["workflow"] and tr["case_traces"]
    assert c.get("/runs/RS|V-BASE|test|recorded|r0").json()["version_id"] == "V-BASE"
    assert c.get("/versions/V-BASE").json()["documents"]


def test_missing_data_returns_404_without_stack_trace():
    c = client()
    for u in ("/versions/NOPE", "/scenarios/NOPE", "/comparisons/CMP-NOPE", "/investigations/INV-NOPE", "/runs/nope"):
        r = c.get(u)
        assert r.status_code == 404 and "Traceback" not in r.text


def test_input_validation():
    c = client()
    assert c.post("/investigations/INV-TST-S10-enhanced/review", json={"status": "bogus", "reviewer": "x"}).status_code == 422
    assert c.post("/investigations/INV-TST-S10-enhanced/review", json={"status": "approved", "reviewer": ""}).status_code == 422
    assert c.post("/comparisons", json={"scenario_id": "../../etc/passwd"}).status_code == 422
    assert c.post("/runs", json={"scenario_id": "TST-S01", "side": "C"}).status_code == 422


def test_read_only_blocks_every_write():
    c = client(read_only=True)
    assert c.post("/investigations/INV-TST-S10-enhanced/review", json={"status": "approved", "reviewer": "x"}).status_code == 403
    assert c.post("/investigations", json={"scenario_id": "TST-S01"}).status_code == 403
    assert c.post("/comparisons", json={"scenario_id": "TST-S01"}).status_code == 403
    assert c.post("/runs", json={"scenario_id": "TST-S01", "side": "A"}).status_code == 403
    assert c.get("/health").json()["read_only"] is True


def test_review_roundtrip_local():
    c = client()
    r = c.post("/investigations/INV-TST-S10-enhanced/review", json={"status": "needs_more_evidence", "reviewer": "alice", "note": "check docs"})
    assert r.status_code == 200
    assert c.get("/investigations/INV-TST-S10-enhanced").json()["review"]["status"] == "needs_more_evidence"


def test_admin_token_required_when_configured():
    c = client(token="s3cret")
    body = {"status": "approved", "reviewer": "a"}
    u = "/investigations/INV-TST-S10-enhanced/review"
    assert c.post(u, json=body).status_code == 401
    assert c.post(u, json=body, headers={"X-Admin-Token": "wrong"}).status_code == 401
    assert c.post(u, json=body, headers={"X-Admin-Token": "s3cret"}).status_code == 200


def test_create_investigation_offline_and_llm_gated():
    c = client()
    r = c.post("/investigations", json={"scenario_id": "TST-S05"})
    assert r.status_code == 201 and r.json()["verdict"] == "identified"
    iid = r.json()["investigation_id"]
    assert c.get(f"/investigations/{iid}").json()["scenario_id"] == "TST-S05"
    # no token configured / no provider configured => live LLM investigations refused
    assert c.post("/investigations", json={"scenario_id": "TST-S05", "use_llm": True}).status_code == 401
    c2 = client(token="t")
    assert c2.post("/investigations", json={"scenario_id": "TST-S05", "use_llm": True}, headers={"X-Admin-Token": "t"}).status_code == 409


def test_payload_limit_and_errors_hidden():
    c = client()
    assert c.post("/comparisons", content=b"x" * 40000, headers={"content-type": "application/json"}).status_code == 413
    app = create_app(Repository(":memory:"), Settings())

    @app.get("/boom")
    def boom():
        raise RuntimeError("secret internals")
    r = TestClient(app, raise_server_exceptions=False).get("/boom")
    assert r.status_code == 500 and "secret internals" not in r.text and r.json()["error"] == "internal_error"


def test_post_rate_limit():
    c = client(read_only=True)
    codes = [c.post("/comparisons", json={"scenario_id": "TST-S01"}).status_code for _ in range(32)]
    assert codes[-1] == 429
