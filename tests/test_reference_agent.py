import pytest
from drifttrace.reference_agent.agent import SupportAgent, IncompleteVersionError
from drifttrace.reference_agent.tools import ToolEnv
from drifttrace.retrieval.bm25 import chunk_document
from drifttrace.versioning.builder import apply_ops


def test_chunker_overlap_and_ids():
    text = " ".join(f"w{i}" for i in range(250))
    ch = chunk_document("D", "t", text, 100, 20)
    assert [c.chunk_id for c in ch] == ["D#c0", "D#c1", "D#c2"]
    assert ch[1].text.split()[0] == "w80"                       # step = size - overlap
    assert ch[-1].text.split()[-1] == "w249"


def test_retrieval_and_source_references(base):
    t = SupportAgent(base).answer("How long is a password reset link valid?", "c1")
    assert t.retrieved[0].doc_id == "KB-ACC-002" and t.retrieved[0].rank == 1
    assert "60 minutes" in t.answer and "KB-ACC-002#c0" in t.citations and not t.abstained
    assert all(c in {r.chunk_id for r in t.retrieved} for c in t.citations)
    assert t.events[0].type == "question" and t.error is None and t.token_usage is None


def test_insufficient_evidence_abstains(base):
    t = SupportAgent(base).answer("Does Lumen integrate with Salesforce?", "c2")
    assert t.abstained and t.abstain_reason == "weak_evidence" and not t.citations


def test_abstention_policy_is_versioned(base):
    v, _, true = apply_ops(base, [{"op": "set", "path": "prompt.policy.abstain_on_weak_evidence", "value": False}], "B")
    assert not SupportAgent(true).answer("Does Lumen integrate with Salesforce?", "c").abstained


def test_cite_policy_removes_citations(base):
    _, _, true = apply_ops(base, [{"op": "set", "path": "prompt.policy.cite_sources", "value": False}], "B")
    t = SupportAgent(true).answer("How long is a password reset link valid?", "c")
    assert t.citations == [] and "[" not in t.answer


def test_tool_ok_unavailable_and_failure(base):
    q = "Is the API currently operational?"
    ok = SupportAgent(base).answer(q, "t")
    assert ok.tool_calls[0].status == "ok" and "operational" in ok.answer
    _, _, off = apply_ops(base, [{"op": "set", "path": "tools.service_status.enabled", "value": False}], "B")
    t = SupportAgent(off).answer(q, "t")
    assert t.tool_calls[0].status == "unavailable" and t.abstained and t.abstain_reason == "tool_unavailable"
    t = SupportAgent(base, ToolEnv(service_status_fail=True)).answer(q, "t")
    assert t.tool_calls[0].status == "error" and t.abstain_reason == "tool_error" and t.error is None


def test_top_k_is_version_specific(base):
    _, _, k1 = apply_ops(base, [{"op": "set", "path": "retrieval.top_k", "value": 1}], "B")
    assert len(SupportAgent(k1).answer("How long is a password reset link valid?", "c").retrieved) == 1
    assert len(SupportAgent(base).answer("How long is a password reset link valid?", "c").retrieved) == 4


def test_stale_doc_changes_retrieval(base):
    _, _, st = apply_ops(base, [{"op": "add_doc", "file": "stale/KB-BIL-002L.md"}], "B")
    t = SupportAgent(st).answer("How many days do I have to request a refund on an annual plan?", "c")
    assert "KB-BIL-002L" in t.retrieved_doc_ids() and "14 days" in t.answer


def test_prefer_recent_policy_drops_superseded(base):
    _, _, st = apply_ops(base, [{"op": "add_doc", "file": "stale/KB-BIL-002L.md"}, {"op": "set", "path": "prompt.policy.prefer_recent_docs", "value": True}], "B")
    t = SupportAgent(st).answer("How many days do I have to request a refund on an annual plan?", "c")
    assert "14 days" not in t.answer and "30 days" in t.answer


def test_incomplete_version_cannot_instantiate(base):
    v, _, _ = apply_ops(base, [{"op": "unrecord", "section": "retrieval"}], "B")
    with pytest.raises(IncompleteVersionError):
        SupportAgent(v)


def test_execution_error_is_captured_not_raised(base, monkeypatch):
    a = SupportAgent(base)
    monkeypatch.setattr(a, "_select_sentences", lambda *x, **k: (_ for _ in ()).throw(RuntimeError("boom")))
    t = a.answer("How long is a password reset link valid?", "c")
    assert t.error and "boom" in t.error


def test_deterministic_answers(base):
    q = "How do I downgrade to the Free plan and how long is my data kept after cancelling?"
    assert SupportAgent(base).answer(q, "c").answer == SupportAgent(base).answer(q, "c").answer
