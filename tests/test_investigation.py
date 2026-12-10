import pytest
from drifttrace.experiments.controlled import Budget, ControlledRunner
from drifttrace.investigation.baselines import baseline_diff_only, baseline_trace_heuristic
from drifttrace.investigation.engine import investigate, regression_signatures
from drifttrace.investigation.models import InvestigationReport, RESULTS


def all_evidence_ids(rep):
    return {e.evidence_id for e in rep.evidence}


def test_schema_and_evidence_ids_resolve(inp):
    rep = investigate(inp("TST-S11"))
    InvestigationReport.model_validate(rep.model_dump())
    ids = all_evidence_ids(rep)
    assert len(ids) == len(rep.evidence)
    for h in rep.hypotheses:
        assert h.result in RESULTS
        assert set(h.supporting_evidence) | set(h.contradicting_evidence) <= ids
        assert set(h.controlled_tests) <= {x.experiment_id for x in rep.experiments}


def test_supported_weakened_split(inp):
    rep = investigate(inp("TST-S11"))
    res = {h.change_units[0]: h.result for h in rep.hypotheses}
    assert res["doc:modified:KB-SET-003"] == "supported_within_tested_environment"
    assert res["doc:added:KB-GEN-001"] == res["prompt:template"] == "weakened_by_available_evidence"
    assert all(h.contradicting_evidence for h in rep.hypotheses if h.result == "weakened_by_available_evidence")
    assert rep.verdict == "identified" and rep.predicted_causal_units == ["doc:modified:KB-SET-003"]


def test_no_regression_has_no_causal_claims(inp):
    rep = investigate(inp("TST-S12"))
    assert rep.verdict == "no_regression" and rep.predicted_causal_units == [] and rep.experiments == []


def test_inconclusive_missing_metadata(inp):
    rep = investigate(inp("TST-S15"))
    assert rep.verdict == "inconclusive" and "Inconclusive" in rep.verdict_reason
    assert all(h.result != "supported_within_tested_environment" for h in rep.hypotheses)
    assert all(h.result != "weakened_by_available_evidence" for h in rep.hypotheses)   # cannot weaken without testing necessity
    assert any(e.kind == "metadata_gap" for e in rep.evidence)


def test_inconclusive_unrecorded_environment_detected_by_repro_check(inp):
    rep = investigate(inp("TST-S16"))
    assert rep.verdict == "inconclusive"
    rc = [e for e in rep.evidence if e.kind == "repro_check"][0]
    assert rc.data["unreproducible"] and "unrecorded" in rep.verdict_reason


def test_joint_hypothesis_for_interaction_and_redundancy(inp):
    for sid, units in (("TST-S13", {"doc:added:KB-SET-004L", "section:generation"}), ("TST-S14", {"doc:added:KB-SET-003L", "doc:modified:KB-SET-003"})):
        rep = investigate(inp(sid))
        assert rep.verdict == "identified" and set(rep.predicted_causal_units) == units
        assert any(h.kind == "joint" and set(h.change_units) == units for h in rep.hypotheses), sid


def test_two_independent_causes_same_case_signal_level(inp):
    rep = investigate(inp("DEV-S08"))
    assert set(rep.predicted_causal_units) == {"section:chunking", "prompt:policy"} and rep.verdict == "identified"


def test_controlled_experiment_records_are_real(inp):
    x = inp("TST-S05")
    rep = investigate(x, repetitions=2)
    for e in rep.experiments:
        assert e.case_runs == len(e.case_ids) * e.repetitions
        assert e.assumptions and e.deterministic_agreement
    assert rep.budget["case_runs_used"] == sum(e.case_runs for e in rep.experiments)
    assert rep.budget["experiments_used"] == len(rep.experiments)


def test_budget_exhaustion_yields_inconclusive_not_fabrication(inp):
    rep = investigate(inp("TST-S10"), budget=Budget(max_experiments=2, max_case_runs=10_000))
    assert len(rep.experiments) <= 2
    assert rep.verdict in ("inconclusive", "partially_explained")
    assert any(w.status == "failed" and "budget" in w.detail for w in rep.workflow)
    assert not any(h.result == "supported_within_tested_environment" and not h.controlled_tests for h in rep.hypotheses)


def test_runner_isolation_variant_differs_only_by_unit(inp):
    x = inp("TST-S10")
    from drifttrace.versioning.diff import diff_versions, transplant
    d = diff_versions(x.version_a, x.version_b)
    u = d.unit("prompt:policy")
    v = transplant(x.version_a, x.version_b, u, "v")
    assert {w.unit_id for w in diff_versions(x.version_a, v).units} == {"prompt:policy"}
    assert {w.unit_id for w in diff_versions(v, x.version_b).units} == {"doc:modified:KB-SUB-001"}


def test_runner_budget_and_errors(inp):
    x = inp("TST-S05")
    sigs = regression_signatures(x)
    r = ControlledRunner(x.cases, Budget(max_experiments=1, max_case_runs=1000), 2)
    r.run("a", "repro_B", x.version_b, None, [], sorted(sigs), sigs)
    from drifttrace.experiments.controlled import BudgetExceeded
    with pytest.raises(BudgetExceeded):
        r.run("b", "repro_B", x.version_b, None, [], sorted(sigs), sigs)


def test_baselines_are_labeled_and_cannot_abstain(inp):
    for sid in ("TST-S15", "TST-S16"):
        for f in (baseline_diff_only, baseline_trace_heuristic):
            rep = f(inp(sid))
            assert rep.verdict == "candidates_only" and rep.experiments == [] and rep.budget["experiments_used"] == 0


def test_hidden_labels_not_needed(inp, monkeypatch):
    """The investigation must run with the ground-truth directory unreadable."""
    import builtins, pathlib
    orig = pathlib.Path.read_text

    def guard(self, *a, **k):
        if "ground_truth" in str(self):
            raise AssertionError("investigator touched ground truth")
        return orig(self, *a, **k)
    monkeypatch.setattr(pathlib.Path, "read_text", guard)
    assert investigate(inp("TST-S02")).verdict == "identified"
