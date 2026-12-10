"""Evaluation case schema and loader (versioned JSONL, separate dev/test splits)."""
from __future__ import annotations
import json
from pathlib import Path
from typing import Optional
from pydantic import BaseModel, Field
from drifttrace.utils.paths import BENCH_DIR

CATEGORIES = ["single_passage", "multi_passage", "ambiguous", "absent_answer", "conflicting_docs", "citation_sensitive",
              "chunk_boundary", "retrieval_ranking", "tool_dependent", "abstention_required"]


class EvalCase(BaseModel):
    case_id: str
    dataset_version: str
    split: str                       # development | test
    question: str
    category: str
    expected_behavior: str           # answer | abstain
    relevant_doc_ids: list[str] = []
    must_include: list[list[str]] = Field(default_factory=list)   # AND over groups, OR within a group
    must_not_include: list[str] = []
    forbidden_doc_ids: list[str] = []  # cited docs that make the citation check fail (e.g. superseded docs)
    expected_tool: Optional[str] = None
    evaluable: bool = True
    annotation_method: str = "author-written, synthetic"
    reviewer_notes: str = ""

    @property
    def expects_abstain(self) -> bool:
        return self.expected_behavior == "abstain"


def load_cases(split: str) -> list[EvalCase]:
    folder = {"development": "development", "dev": "development", "test": "test"}[split]
    path = BENCH_DIR / folder / "cases.jsonl"
    cases = [EvalCase(**json.loads(l)) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]
    return cases


def validate_cases(cases: list[EvalCase]) -> list[str]:
    errs, seen = [], set()
    for c in cases:
        if c.case_id in seen:
            errs.append(f"duplicate case id {c.case_id}")
        seen.add(c.case_id)
        if c.category not in CATEGORIES:
            errs.append(f"{c.case_id}: unknown category {c.category}")
        if c.evaluable and c.expected_behavior == "answer" and not c.must_include:
            errs.append(f"{c.case_id}: answerable evaluable case needs must_include criteria")
    return errs
