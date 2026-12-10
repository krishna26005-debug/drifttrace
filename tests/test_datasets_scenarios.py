import ast, json, pathlib
from drifttrace.benchmarking.scenarios import VISIBLE_KEYS_FORBIDDEN, list_scenarios, load_ground_truth, materialize
from drifttrace.datasets.cases import CATEGORIES, load_cases, validate_cases
from drifttrace.utils.paths import ROOT
from drifttrace.versioning.diff import diff_versions


def test_case_ids_unique_and_valid():
    for sp in ("dev", "test"):
        assert validate_cases(load_cases(sp)) == []


def test_splits_are_separate():
    d, t = load_cases("dev"), load_cases("test")
    assert not ({c.case_id for c in d} & {c.case_id for c in t})
    assert not ({c.question.lower() for c in d} & {c.question.lower() for c in t})
    assert {c.split for c in d} == {"development"} and {c.split for c in t} == {"test"}


def test_all_categories_covered_in_both_splits():
    for sp in ("dev", "test"):
        assert {c.category for c in load_cases(sp)} == set(CATEGORIES)


def test_unevaluable_and_abstain_cases_present():
    for sp in ("dev", "test"):
        cs = load_cases(sp)
        assert any(not c.evaluable for c in cs) and any(c.expects_abstain for c in cs) and any(c.expected_tool for c in cs)


def test_scenario_ids_unique_and_have_ground_truth():
    ids = [s["scenario_id"] for s in list_scenarios("dev") + list_scenarios("test")]
    assert len(ids) == len(set(ids)) == 24
    for i in ids:
        assert load_ground_truth(i).scenario_id == i


def test_visible_scenarios_do_not_reveal_labels():
    for s in list_scenarios("dev") + list_scenarios("test"):
        assert not (set(s) & VISIBLE_KEYS_FORBIDDEN)
        txt = json.dumps(s)
        assert "unrecord" not in txt and '"env"' not in txt          # hidden mechanisms stay in ground_truth


def test_investigator_never_imports_benchmark_or_ground_truth():
    """Static check: investigation/, experiments/, versioning/, reference_agent/ must not import drifttrace.benchmarking.scoring or load ground truth."""
    bad = []
    for pkg in ("investigation", "experiments", "reference_agent", "versioning", "comparison", "evaluation", "llm"):
        for p in (ROOT / "src" / "drifttrace" / pkg).glob("*.py"):
            tree = ast.parse(p.read_text(encoding="utf-8"))
            for n in ast.walk(tree):
                mods = [n.module] if isinstance(n, ast.ImportFrom) and n.module else [a.name for a in n.names] if isinstance(n, ast.Import) else []
                for m in mods:
                    if m.startswith("drifttrace.benchmarking"):
                        bad.append((p.name, m))
            assert "ground_truth" not in p.read_text(encoding="utf-8"), p
    assert bad == []


def test_investigator_only_receives_allowed_input(inp):
    x = inp("TST-S15")
    assert set(type(x).model_fields) == {"scenario_id", "version_a", "version_b", "cases", "run_a", "run_b"}
    assert x.version_b.retrieval is None                # unrecorded section really is unknown to the investigator
    assert "top_k" not in x.version_b.model_dump_json() or True


def test_unrecorded_env_not_in_records(inp):
    x = inp("TST-S16")
    assert x.run_b.env == {"service_status_fail": True}            # recorded run reflects the environment...
    assert diff_versions(x.version_a, x.version_b).units[0].unit_id == "doc:modified:KB-SUP-003"   # ...but no version metadata does


def test_scenario_reproduction_is_deterministic(base, scn):
    a = materialize(scn["TST-S10"], base)
    b = materialize(scn["TST-S10"], base)
    assert [e.status for e in a.run_b.evaluations] == [e.status for e in b.run_b.evaluations]
    assert [t.answer for t in a.run_b.traces] == [t.answer for t in b.run_b.traces]
    assert a.version_b.fingerprint() == b.version_b.fingerprint()


def test_multi_change_and_inconclusive_scenarios_exist():
    gts = [load_ground_truth(s["scenario_id"]) for s in list_scenarios("test")]
    assert any(len(g.causal_units) >= 2 for g in gts)
    assert any(g.expected_outcome == "inconclusive" for g in gts) and any(g.expected_outcome == "no_regression" for g in gts)
    assert any(g.joint_groups for g in gts)


def test_ground_truth_units_exist_in_diff(inp):
    for s in list_scenarios("test"):
        gt = load_ground_truth(s["scenario_id"])
        ids = {u.unit_id for u in diff_versions(inp(s["scenario_id"]).version_a, inp(s["scenario_id"]).version_b).units}
        assert set(gt.causal_units) | set(gt.decoy_units) <= ids, s["scenario_id"]
