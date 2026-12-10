import pytest
from drifttrace.versioning.builder import apply_ops, build_base_version
from drifttrace.versioning.diff import diff_versions, transplant
from drifttrace.versioning.models import DocumentRecord
from drifttrace.utils.hashing import sha256_text


def test_base_version_has_checksums(base):
    assert len(base.documents) == 16
    for d in base.documents.values():
        assert d.checksum == sha256_text(d.text)
    assert base.is_complete() and base.eval_dataset_version


def test_reproducible_fingerprint():
    a, b = build_base_version("X1"), build_base_version("X2")
    assert a.fingerprint() == b.fingerprint()      # ids/timestamps ignored, content identical


def test_diff_added_removed_modified(base):
    v, _, _ = apply_ops(base, [{"op": "add_doc", "file": "stale/KB-BIL-002L.md"}, {"op": "remove_doc", "doc_id": "KB-SUB-001"},
                               {"op": "replace_doc", "file": "modified/KB-SET-001.md"}], "B")
    ids = {u.unit_id for u in diff_versions(base, v).units}
    assert ids == {"doc:added:KB-BIL-002L", "doc:removed:KB-SUB-001", "doc:modified:KB-SET-001"}


def test_config_and_prompt_and_tool_diffs(base):
    v, _, _ = apply_ops(base, [{"op": "set", "path": "retrieval.top_k", "value": 1}, {"op": "set", "path": "prompt.policy.cite_sources", "value": False},
                               {"op": "set", "path": "tools.service_status.enabled", "value": False}, {"op": "set", "path": "prompt.template", "value": "new text"}], "B")
    d = diff_versions(base, v)
    ids = {u.unit_id for u in d.units}
    assert ids == {"section:retrieval", "prompt:policy", "tool:service_status", "prompt:template"}
    leaf = d.unit("section:retrieval").leaf_changes[0]
    assert (leaf.path, leaf.before, leaf.after) == ("retrieval.top_k", 4, 1)
    assert "chunking" in d.unchanged_known_sections


def test_identical_versions_have_no_units(base):
    assert diff_versions(base, base.model_copy(deep=True)).units == []


def test_missing_metadata_is_unknown_not_a_change(base):
    v, _, _ = apply_ops(base, [{"op": "unrecord", "section": "retrieval"}], "B")
    d = diff_versions(base, v)
    assert [u.unit_id for u in d.units] == ["unknown:retrieval"]
    assert not d.units[0].testable and "missing" in d.units[0].untestable_reason
    assert d.missing_in_b == ["retrieval"]


def test_missing_checksum_not_inferred_as_modified(base):
    v = base.model_copy(deep=True)
    v.documents["KB-ACC-001"] = DocumentRecord(doc_id="KB-ACC-001", title="x", checksum=None, text=None)
    u = diff_versions(base, v).units
    assert [x.unit_id for x in u] == ["doc:unknown:KB-ACC-001"] and not u[0].testable


def test_transplant_makes_unit_equal_and_leaves_rest(base):
    v, _, _ = apply_ops(base, [{"op": "add_doc", "file": "stale/KB-BIL-002L.md"}, {"op": "set", "path": "retrieval.top_k", "value": 2}], "B")
    d = diff_versions(base, v)
    a_plus = transplant(base, v, d.unit("doc:added:KB-BIL-002L"), "A+")
    assert "KB-BIL-002L" in a_plus.documents and a_plus.retrieval.top_k == 4           # only that unit moved
    b_minus = transplant(v, base, d.unit("section:retrieval"), "B-")
    assert b_minus.retrieval.top_k == 4 and "KB-BIL-002L" in b_minus.documents
    both = transplant(a_plus, v, d.unit("section:retrieval"), "A++")
    assert diff_versions(both, v).units == []                                          # fully converged to B


def test_transplant_rejects_untestable(base):
    v, _, _ = apply_ops(base, [{"op": "unrecord", "section": "retrieval"}], "B")
    u = diff_versions(base, v).units[0]
    with pytest.raises(ValueError):
        transplant(base, v, u, "x")


def test_apply_ops_validation(base):
    with pytest.raises(ValueError):
        apply_ops(base, [{"op": "remove_doc", "doc_id": "NOPE"}], "B")
    with pytest.raises(ValueError):
        apply_ops(base, [{"op": "set", "path": "retrieval.nonexistent", "value": 1}], "B")
