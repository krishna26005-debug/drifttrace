from drifttrace.comparison.regression import classify, compare_runs, summarize
from drifttrace.datasets.cases import EvalCase
from drifttrace.evaluation.checks import CaseEvaluation, evaluate
from drifttrace.experiments.runner import RunSet
from drifttrace.tracing.schema import RunTrace, RetrievedChunk


def ev(cid, status, **checks):
    full = {"answer_ok": status == "pass", "retrieval_ok": None, "citation_ok": None, "abstention_ok": True, "tool_ok": None}
    full.update(checks)
    return CaseEvaluation(case_id=cid, run_id="r", version_id="v", status=status, checks=full if status in ("pass", "fail") else {})


def mk_case(cid, cat="single_passage", **kw):
    d = dict(case_id=cid, dataset_version="t", split="test", question="q", category=cat, expected_behavior="answer", must_include=[["x"]])
    d.update(kw)
    return EvalCase(**d)


def rs(vid, evals):
    return RunSet(run_set_id=vid, version_id=vid, fingerprint="f", dataset_version="t", split="test", traces=[], evaluations=evals)


def test_transitions():
    assert classify(ev("a", "pass"), ev("a", "fail"), "c").transition == "pass_to_fail"
    assert classify(ev("a", "fail"), ev("a", "pass"), "c").transition == "fail_to_pass"
    assert classify(ev("a", "pass"), ev("a", "pass"), "c").transition == "pass_pass"
    assert classify(ev("a", "fail"), ev("a", "fail"), "c").transition == "fail_fail"


def test_secondary_check_regression_without_status_change():
    d = classify(ev("a", "pass", citation_ok=True), ev("a", "pass", citation_ok=False), "c")
    assert d.transition == "pass_pass" and d.regression_types == ["citation"] and d.flipped_to_fail == ["citation_ok"]


def test_error_and_unevaluable_are_separate():
    assert classify(ev("a", "pass"), ev("a", "error"), "c").regression_types == ["execution"]
    assert classify(ev("a", "pass"), ev("a", "unevaluable"), "c").transition == "unevaluable"


def test_denominators_and_categories():
    cases = [mk_case("a"), mk_case("b", "absent_answer"), mk_case("c"), mk_case("d"), mk_case("e")]
    A = rs("A", [ev("a", "pass"), ev("b", "pass"), ev("c", "fail"), ev("d", "pass"), ev("e", "pass")])
    B = rs("B", [ev("a", "fail"), ev("b", "pass"), ev("c", "pass"), ev("d", "error"), ev("e", "unevaluable")])
    r = compare_runs(cases, A, B)
    assert r.counts == {"pass_to_fail": 1, "pass_pass": 1, "fail_to_pass": 1, "error": 1, "unevaluable": 1}
    sb, sa = r.summary_b, r.summary_a
    assert (sa.attempted, sa.evaluable, sa.passed) == (5, 5, 4)
    assert (sb.attempted, sb.completed, sb.execution_errors, sb.unevaluable, sb.evaluable, sb.passed) == (5, 4, 1, 1, 3, 2)
    assert r.by_category["single_passage"]["n"] == 4 and r.by_category["absent_answer"]["pass_pass"] == 1


def test_evaluate_checks_are_separate_and_error_unevaluable():
    c = mk_case("a", must_include=[["60 minutes"]], relevant_doc_ids=["D1"], must_not_include=["15 minutes"])
    tr = RunTrace(run_id="r", case_id="a", version_id="v", question="q", answer="Expires after 60 minutes [D1#c0]", citations=["D1#c0"],
                  retrieved=[RetrievedChunk(rank=1, chunk_id="D1#c0", doc_id="D1", score=1, snippet="")])
    e = evaluate(c, tr)
    assert e.status == "pass" and e.checks["retrieval_ok"] and e.checks["citation_ok"]
    tr.citations = ["D9#c0"]                                    # a citation to a non-retrieved chunk must fail citation, not the answer
    e = evaluate(c, tr)
    assert e.status == "pass" and e.checks["citation_ok"] is False
    tr.answer = "expires after 15 minutes and 60 minutes"
    assert evaluate(c, tr).status == "fail"
    tr.error = "boom"
    assert evaluate(c, tr).status == "error"
    assert evaluate(mk_case("n", evaluable=False), RunTrace(run_id="r", case_id="n", version_id="v", question="q")).status == "unevaluable"


def test_valid_json_style_answer_is_not_correctness():
    # a well-formed, cited answer with the wrong content must still fail the behaviour check
    c = mk_case("a", must_include=[["60 minutes"]], relevant_doc_ids=["D1"])
    tr = RunTrace(run_id="r", case_id="a", version_id="v", question="q", answer="Expires after 15 minutes [D1#c0]", citations=["D1#c0"],
                  retrieved=[RetrievedChunk(rank=1, chunk_id="D1#c0", doc_id="D1", score=1, snippet="")])
    e = evaluate(c, tr)
    assert e.status == "fail" and e.checks["citation_ok"] is True   # citation exists but proves nothing about correctness


def test_base_run_summary_on_real_cases(inp):
    s = summarize(inp("DEV-S01").run_a)
    assert (s.attempted, s.unevaluable, s.evaluable) == (33, 2, 31) and s.passed + s.failed == s.evaluable
