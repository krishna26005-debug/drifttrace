import json
import httpx
import pytest
from drifttrace.investigation.engine import investigate
from drifttrace.llm.assistant import LLMAssistant
from drifttrace.llm.config import LLMConfig
from drifttrace.llm.providers import (AnthropicProvider, LLMAuthError, LLMBadResponseError, LLMRateLimitError, LLMTimeoutError,
                                      LLMUnavailableError, MockProvider, OpenAICompatProvider, build_provider)

SECRET = "sk-test-SECRET-123456"


def cfg(**kw):
    d = dict(provider="anthropic", model="m", api_key=SECRET, max_retries=2, backoff_base_seconds=0.0)
    d.update(kw)
    return LLMConfig(**d)


def transport(handler):
    return httpx.MockTransport(handler)


def anth_ok(text="{}", i=11, o=7):
    return httpx.Response(200, json={"content": [{"type": "text", "text": text}], "usage": {"input_tokens": i, "output_tokens": o}})


def test_key_never_exposed():
    c = cfg()
    assert SECRET not in repr(c) and SECRET not in json.dumps(c.public()) and c.public()["api_key_configured"] is True


def test_offline_when_no_provider():
    assert build_provider(LLMConfig(provider="none")) is None
    assert build_provider(LLMConfig(provider="anthropic", api_key="")) is None
    assert build_provider(LLMConfig(provider="openai_compat", base_url="https://x", api_key="")) is None
    assert build_provider(LLMConfig(provider="openai_compat", base_url="http://localhost:11434/v1")) is not None   # local model needs no key


def test_anthropic_request_shape_and_usage():
    seen = {}

    def h(req):
        seen["h"], seen["b"] = dict(req.headers), json.loads(req.content)
        return anth_ok("hi", 21, 9)
    r = AnthropicProvider(cfg(), transport=transport(h)).complete("sys", "user", 100)
    assert (r.text, r.input_tokens, r.output_tokens) == ("hi", 21, 9)
    assert seen["h"]["x-api-key"] == SECRET and seen["b"]["max_tokens"] == 100 and seen["b"]["system"] == "sys" and seen["b"]["temperature"] == 0


def test_openai_compat_shape():
    def h(req):
        assert req.url.path.endswith("/chat/completions")
        return httpx.Response(200, json={"choices": [{"message": {"content": "ok"}}], "usage": {"prompt_tokens": 5, "completion_tokens": 3}})
    p = OpenAICompatProvider(cfg(provider="openai_compat", base_url="https://api.example/v1"), transport=transport(h))
    r = p.complete("s", "u")
    assert r.text == "ok" and (r.input_tokens, r.output_tokens) == (5, 3)


def test_invalid_key_not_retried_and_message_has_no_key():
    n = []

    def h(req):
        n.append(1)
        return httpx.Response(401, json={"error": "bad"})
    with pytest.raises(LLMAuthError) as e:
        AnthropicProvider(cfg(), transport=transport(h)).complete("s", "u")
    assert len(n) == 1 and SECRET not in str(e.value)


def test_rate_limit_retries_then_succeeds_with_backoff():
    calls, sleeps = [], []

    def h(req):
        calls.append(1)
        return httpx.Response(429, headers={"retry-after": "2"}) if len(calls) < 3 else anth_ok("done")
    p = AnthropicProvider(cfg(), transport=transport(h), sleep=sleeps.append)
    assert p.complete("s", "u").text == "done" and len(calls) == 3 and sleeps == [2.0, 2.0]


def test_rate_limit_exhausts_retries():
    with pytest.raises(LLMRateLimitError):
        AnthropicProvider(cfg(max_retries=1), transport=transport(lambda r: httpx.Response(429)), sleep=lambda s: None).complete("s", "u")


def test_outage_and_timeout_and_bad_response():
    with pytest.raises(LLMUnavailableError):
        AnthropicProvider(cfg(max_retries=0), transport=transport(lambda r: httpx.Response(503))).complete("s", "u")

    def boom(req):
        raise httpx.ReadTimeout("t", request=req)
    with pytest.raises(LLMTimeoutError):
        AnthropicProvider(cfg(max_retries=0), transport=transport(boom)).complete("s", "u")
    with pytest.raises(LLMBadResponseError):
        AnthropicProvider(cfg(), transport=transport(lambda r: httpx.Response(200, json={"nope": 1}))).complete("s", "u")


def mock_assistant(responses, **kw):
    c = cfg(provider="anthropic", **kw)
    return LLMAssistant(MockProvider(c, responses), c)


def test_valid_proposals_and_summary_integrate_without_changing_verdict(inp):
    props = json.dumps({"hypotheses": [{"unit_ids": ["doc:modified:KB-SUB-001", "prompt:policy"], "rationale": "both look relevant", "evidence_ids": ["EV-001"], "confidence": "medium"},
                                       {"unit_ids": ["doc:modified:KB-SUB-001"], "rationale": "doc edit", "evidence_ids": ["EV-001"]}]})
    summ = json.dumps({"summary": "Two hypotheses were supported by controlled reruns; see EV-001.", "cited_evidence_ids": ["EV-001"]})
    a = mock_assistant([props, summ])
    off = investigate(inp("TST-S10"))
    rep = investigate(inp("TST-S10"), llm=a)
    assert rep.verdict == off.verdict and rep.predicted_causal_units == off.predicted_causal_units       # model cannot change the verdict
    assert rep.llm.status == "ok" and rep.llm.calls == 2 and rep.llm.validation_issues == []
    assert rep.llm.proposals[0]["controlled_rerun_result"] in ("supported_within_tested_environment", "not tested as a standalone hypothesis")
    assert all(p["status"] == "unverified model suggestion" for p in rep.llm.proposals)
    assert rep.llm.usage["input_tokens"] == 200 and rep.llm.usage["estimated_cost_usd"] is None      # no pricing configured => no cost invented


def test_cost_only_with_pricing(inp):
    a = mock_assistant(["{}", "{}"], price_input_per_mtok=1.0, price_output_per_mtok=5.0)
    rep = investigate(inp("TST-S02"), llm=a)
    assert rep.llm.usage["estimated_cost_usd"] == round(200 / 1e6 * 1 + 100 / 1e6 * 5, 6) and "ESTIMATE" in rep.llm.usage["cost_note"]


def test_invalid_ids_are_dropped_and_flagged(inp):
    props = json.dumps({"hypotheses": [{"unit_ids": ["doc:added:INVENTED"], "rationale": "x", "evidence_ids": []},
                                       {"unit_ids": ["prompt:policy"], "rationale": "y", "evidence_ids": ["EV-999"]}]})
    rep = investigate(inp("TST-S06"), llm=mock_assistant([props, json.dumps({"summary": "ok", "cited_evidence_ids": []})]))
    assert rep.llm.proposals == [] and len(rep.llm.validation_issues) == 2


def test_summary_with_invented_numbers_or_overclaim_uses_fallback(inp):
    bad = json.dumps({"summary": "Root cause confirmed: 9999 cases failed.", "cited_evidence_ids": ["EV-777"]})
    rep = investigate(inp("TST-S06"), llm=mock_assistant(['{"hypotheses": []}', bad]))
    assert rep.llm.status == "fallback" and "deterministic" in rep.llm.summary and "9999" not in rep.llm.summary.split("[model summary")[0]
    assert any("numbers" in i for i in rep.llm.validation_issues) and any("overclaim" in i for i in rep.llm.validation_issues)


def test_provider_failure_falls_back_to_offline_result(inp):
    off = investigate(inp("TST-S09"))
    rep = investigate(inp("TST-S09"), llm=mock_assistant([LLMAuthError("bad key"), LLMAuthError("bad key")]))
    assert rep.llm.status == "fallback" and rep.verdict == off.verdict and rep.completed
    assert "deterministic summary" in rep.llm.summary


def test_garbage_output_falls_back(inp):
    rep = investigate(inp("TST-S09"), llm=mock_assistant(["not json at all", "still not json"]))
    assert rep.llm.status == "fallback" and rep.verdict == "identified"


def test_call_budget_enforced(inp):
    a = mock_assistant(["{}", "{}", "{}"], max_calls_per_investigation=1)
    rep = investigate(inp("TST-S09"), llm=a)
    assert a.calls == 1 and rep.llm.calls == 1 and any("budget" in i for i in rep.llm.validation_issues)
