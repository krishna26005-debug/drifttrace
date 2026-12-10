"""Checks on the real-data (MkDocs 1.5.0 -> 1.6.0) run, using the committed snapshot results.

These read data/real/mkdocs/results.json (produced offline by scripts/run_real_data.py);
they do not need network access.
"""
import json
import pytest
from drifttrace.utils.paths import ROOT

RES = ROOT / "data" / "real" / "mkdocs" / "results.json"
pytestmark = pytest.mark.skipif(not RES.exists(), reason="run scripts/run_real_data.py first")


@pytest.fixture(scope="module")
def res():
    return json.loads(RES.read_text(encoding="utf-8"))


def test_units_are_exactly_the_three_changed_docs(res):
    assert sorted(u["unit_id"] for u in res["units"]) == [
        "doc:modified:MK-choosing-your-theme",
        "doc:modified:MK-configuration",
        "doc:modified:MK-getting-started",
    ]


def test_regressed_cases(res):
    deltas = res["regression"]["deltas"]
    reg = sorted(d["case_id"] for d in deltas if d["transition"] == "pass_to_fail")
    assert reg == ["MK-001", "MK-002", "MK-003", "MK-004", "MK-005"]


def test_mode_is_labelled_honestly(res):
    assert "no ground truth" in res["mode"] and "offline" in res["mode"]
    assert res["source"]["license"].startswith("BSD-2-Clause")


def test_attribution_matches_manually_checked_diff(res):
    inv = res["investigations"]["drifttrace-enhanced"]
    got = {tuple(h["change_units"]): sorted(h["explained_cases"]) for h in inv["hypotheses"]}
    assert inv["verdict"] == "identified"
    assert got.get(("doc:modified:MK-configuration",)) == ["MK-004", "MK-005"]
    assert got.get(("doc:modified:MK-getting-started",)) == ["MK-001", "MK-002"]
    assert got.get(("doc:modified:MK-choosing-your-theme",)) == ["MK-003"]


MULTI = ROOT / "data" / "real" / "mkdocs_multi" / "results.json"


@pytest.mark.skipif(not MULTI.exists(), reason="run scripts/run_real_data_multi.py first")
def test_multi_pair_run_is_consistent():
    r = json.loads(MULTI.read_text(encoding="utf-8"))
    assert len(r["pairs"]) == 6 and "no human labels" in r["mode"]
    assert sum(p["n_cases"] for p in r["pairs"]) == 523
    for p in r["pairs"]:
        assert p["validation"] == []
        assert p["n_local"] + p["n_nonlocal"] == p["n_regressed"]
        assert p["methods"]["drifttrace-enhanced"]["recall"] in (1.0, None)   # reported, not tuned
    assert sum(p["n_regressed"] for p in r["pairs"]) == 36
