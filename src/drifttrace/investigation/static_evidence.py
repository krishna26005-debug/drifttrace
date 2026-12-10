"""Static (no-rerun) evidence: how well does each change unit's footprint match the observed trace differences?
Shared by the enhanced investigator (ordering/evidence) and by the trace-heuristic baseline."""
from __future__ import annotations
from drifttrace.versioning.diff import ChangeUnit

_PRIOR = ["doc_modified", "doc_added", "doc_removed", "doc_unknown", "config", "prompt", "tool", "unknown"]


def unit_prior_rank(units: list[ChangeUnit]) -> list[ChangeUnit]:
    """Fixed, scenario-independent prior (used by the diff-only baseline)."""
    return sorted(units, key=lambda u: (_PRIOR.index(u.kind), u.unit_id))


def _link(unit: ChangeUnit, case, ta, tb) -> float:
    uid = unit.unit_id
    a_docs, b_docs = set(ta.retrieved_doc_ids()), set(tb.retrieved_doc_ids())
    a_chunks, b_chunks = [r.chunk_id for r in ta.retrieved], [r.chunk_id for r in tb.retrieved]
    rel = set(case.relevant_doc_ids)
    if uid.startswith("doc:added:"):
        d = uid.split(":", 2)[2]
        return 1.0 if d in b_docs and d not in a_docs else 0.0
    if uid.startswith("doc:removed:"):
        d = uid.split(":", 2)[2]
        return 1.0 if d in a_docs and d not in b_docs else (0.5 if d in rel else 0.0)
    if uid.startswith("doc:modified:"):
        d = uid.split(":", 2)[2]
        return 1.0 if (d in b_docs or d in rel) else 0.0
    if uid.startswith("doc:unknown:"):
        return 0.0
    sec = uid.split(":", 1)[1]
    if uid in ("section:retrieval", "section:chunking", "unknown:retrieval", "unknown:chunking"):
        return 1.0 if a_chunks != b_chunks else 0.0
    if uid in ("section:generation", "unknown:generation"):
        return 1.0 if a_chunks == b_chunks and ta.answer != tb.answer else 0.0
    if uid in ("prompt:policy", "unknown:prompt"):
        return 1.0 if (ta.abstained != tb.abstained or (ta.citations and not tb.citations)) else 0.0
    if uid == "prompt:template":
        return 0.0  # a template edit has no trace-observable footprint of its own
    if uid.startswith("tool:") or uid == "unknown:tools":
        return 1.0 if [t.status for t in ta.tool_calls] != [t.status for t in tb.tool_calls] else 0.0
    return 0.0


def static_link_scores(units: list[ChangeUnit], inp, sigs: dict[str, set[str]]) -> dict[str, float]:
    ta_all, tb_all = inp.run_a.trace_by_case(), inp.run_b.trace_by_case()
    cases = {c.case_id: c for c in inp.cases}
    out = {}
    for u in units:
        vals = [_link(u, cases[c], ta_all[c], tb_all[c]) for c in sigs]
        out[u.unit_id] = sum(vals) / len(vals) if vals else 0.0
    return out
