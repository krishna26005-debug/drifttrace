"""Deterministic case evaluation. Several *separate* checks are reported; they are not merged into one opaque score.

status: pass | fail | error | unevaluable
  pass  := behaviour check passed (answerable: not abstained AND all must_include groups present AND no must_not_include;
           abstain-expected: agent abstained)
Secondary diagnostics (reported separately, NOT part of 'pass'):
  retrieval_ok : every relevant_doc_id appears in the retrieved doc ids (answerable, non-tool cases)
  citation_ok  : cited chunk ids were retrieved, cited docs cover relevant docs, and no forbidden doc is cited.
                 This is an ID-level heuristic: it does not prove the cited text semantically supports the claim.
  abstention_ok: abstained == expected_abstain
  tool_ok      : expected tool was called and succeeded
"""
from __future__ import annotations
from typing import Optional
from pydantic import BaseModel
from drifttrace.datasets.cases import EvalCase
from drifttrace.tracing.schema import RunTrace
from drifttrace.utils.text import norm

CHECKS = ("answer_ok", "retrieval_ok", "citation_ok", "abstention_ok", "tool_ok")


class CaseEvaluation(BaseModel):
    case_id: str
    run_id: str
    version_id: str
    status: str
    checks: dict[str, Optional[bool]] = {}
    failure_reasons: list[str] = []
    duration_ms: float = 0.0

    def failed_checks(self) -> set[str]:
        s = {k for k, v in self.checks.items() if v is False}
        if self.status == "fail":
            s.add("status")
        return s


def evaluate(case: EvalCase, tr: RunTrace) -> CaseEvaluation:
    base = dict(case_id=case.case_id, run_id=tr.run_id, version_id=tr.version_id, duration_ms=tr.duration_ms)
    if tr.error:
        return CaseEvaluation(status="error", failure_reasons=[tr.error], **base)
    if not case.evaluable:
        return CaseEvaluation(status="unevaluable", failure_reasons=["case marked non-evaluable by annotator"], **base)
    reasons: list[str] = []
    ans = norm(tr.answer)
    checks: dict[str, Optional[bool]] = {k: None for k in CHECKS}
    checks["abstention_ok"] = tr.abstained == case.expects_abstain
    if case.expects_abstain:
        answer_ok = tr.abstained
        if not answer_ok:
            reasons.append("answered although abstention was expected")
    else:
        answer_ok = not tr.abstained
        if tr.abstained:
            reasons.append(f"abstained ({tr.abstain_reason}) although an answer was expected")
        else:
            for grp in case.must_include:
                if not any(norm(a) in ans for a in grp):
                    answer_ok = False; reasons.append(f"missing required content: any of {grp}")
            for bad in case.must_not_include:
                if norm(bad) in ans:
                    answer_ok = False; reasons.append(f"contains disallowed content: '{bad}'")
    checks["answer_ok"] = answer_ok
    if case.expected_tool:
        tc = [t for t in tr.tool_calls if t.tool == case.expected_tool]
        checks["tool_ok"] = bool(tc and tc[0].status == "ok")
        if not checks["tool_ok"]:
            reasons.append(f"tool {case.expected_tool} not successful ({tc[0].status if tc else 'not called'})")
    elif not case.expects_abstain and case.relevant_doc_ids:
        got = set(tr.retrieved_doc_ids())
        checks["retrieval_ok"] = set(case.relevant_doc_ids) <= got
        if not checks["retrieval_ok"]:
            reasons.append(f"relevant docs not retrieved: {sorted(set(case.relevant_doc_ids) - got)}")
        if not tr.abstained:
            cited_docs = {c.split("#")[0] for c in tr.citations}
            retrieved_ids = {r.chunk_id for r in tr.retrieved}
            ok = (bool(tr.citations) and set(tr.citations) <= retrieved_ids and set(case.relevant_doc_ids) <= cited_docs
                  and not (cited_docs & set(case.forbidden_doc_ids)))
            checks["citation_ok"] = ok
            if not ok:
                reasons.append("citation check failed (missing, unretrieved, incomplete or forbidden source)")
    status = "pass" if answer_ok else "fail"
    return CaseEvaluation(status=status, checks=checks, failure_reasons=reasons, **base)
